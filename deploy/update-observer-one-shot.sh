#!/usr/bin/env bash
set -Eeuo pipefail

# Update only the ATLAS observer application. This intentionally does not run
# the migration installer, edit observer.env, edit systemd drop-ins, or touch
# any Meshtastic TCP MUX service.

die() { echo "ERROR: $*" >&2; exit 1; }

service=${ATLAS_OBSERVER_SERVICE:-atlas-observer.service}
release_root=${ATLAS_RELEASE_ROOT:-/opt/atlas-observer}
manifest_url=${ATLAS_UPDATE_MANIFEST_URL:-https://github.com/Hoser01/meshtastic-atlas/releases/latest/download/observer-manifest.json}

while (($#)); do
  case "$1" in
    --manifest-url)
      [[ $# -ge 2 ]] || die "--manifest-url requires a value"
      manifest_url=$2
      shift 2
      ;;
    --help|-h)
      cat <<'EOF'
Usage: update-observer-one-shot.sh [--manifest-url RELEASE_MANIFEST]

Updates only the ATLAS observer application. The environment file, systemd
drop-ins, and Meshtastic TCP MUX services are verified before and after the
update. A failed post-update health check restores the previous observer
release.
EOF
      exit 0
      ;;
    *)
      die "unknown argument: $1"
      ;;
  esac
done

env_file=/etc/atlas-observer/observer.env
current_link="$release_root/current"
update_bin="$current_link/bin/atlas-observer-update"
dropin_dir="/etc/systemd/system/${service}.d"

[[ $EUID -eq 0 ]] || die "run as root (for example: curl ... | sudo bash)"
[[ "$service" =~ ^[A-Za-z0-9_.@-]+\.service$ ]] || die "invalid observer service name"
[[ "$manifest_url" == https://github.com/Hoser01/meshtastic-atlas/releases/* ]] || die "manifest must come from the ATLAS GitHub release path"
[[ -r "$env_file" ]] || die "missing $env_file; refusing to create or replace observer configuration"
[[ -x "$update_bin" ]] || die "missing $update_bin; install a release-managed observer before updating"
systemctl cat "$service" >/dev/null || die "observer service is not installed"

api_url=$(awk -F= '$1 == "ATLAS_API_URL" {print substr($0, index($0, "=") + 1); exit}' "$env_file")
observer_id=$(awk -F= '$1 == "ATLAS_OBSERVER_ID" {print substr($0, index($0, "=") + 1); exit}' "$env_file")
local_node=$(awk -F= '$1 == "ATLAS_LOCAL_NODE" {print substr($0, index($0, "=") + 1); exit}' "$env_file")
[[ "$api_url" == */api/v1/events ]] || die "ATLAS_API_URL has an unexpected value"
[[ "$observer_id" =~ ^[A-Za-z0-9][A-Za-z0-9_-]{1,31}$ ]] || die "ATLAS_OBSERVER_ID has an unexpected value"
[[ -n "$local_node" ]] || die "ATLAS_LOCAL_NODE is missing"
health_url="${api_url%/api/v1/events}/api/v1/observer-health"

file_hash() {
  sha256sum "$1" | awk '{print $1}'
}

directory_hash() {
  if [[ ! -d "$1" ]]; then
    echo absent
    return
  fi
  find "$1" -maxdepth 1 -type f -print0 \
    | sort -z \
    | xargs -0 -r sha256sum \
    | sha256sum \
    | awk '{print $1}'
}

env_before=$(file_hash "$env_file")
dropins_before=$(directory_hash "$dropin_dir")
previous_target=$(readlink -f "$current_link" || true)

mapfile -t mux_units < <(
  systemctl list-unit-files --type=service --no-legend \
    | awk '$1 ~ /^meshtastic-tcp-mux.*\.service$/ {print $1}'
)
declare -A mux_state_before=()
for unit in "${mux_units[@]}"; do
  mux_state_before["$unit"]=$(systemctl is-active "$unit" 2>/dev/null || true)
done

validation_started=$(date -u +%s)
echo "Updating $service from the signed release feed"
ATLAS_OBSERVER_ID="$observer_id" \
  ATLAS_LOCAL_NODE="$local_node" \
  ATLAS_API_URL="$api_url" \
ATLAS_UPDATE_MANIFEST_URL="$manifest_url" \
  ATLAS_OBSERVER_SERVICE="$service" \
  ATLAS_RELEASE_ROOT="$release_root" \
  "$update_bin"

rollback_observer() {
  [[ -n "$previous_target" && -d "$previous_target" ]] || return 0
  local rollback_link="$release_root/.current.rollback.$$"
  ln -s "$previous_target" "$rollback_link"
  mv -Tf "$rollback_link" "$current_link"
  systemctl restart "$service" || true
}

env_after=$(file_hash "$env_file")
dropins_after=$(directory_hash "$dropin_dir")
[[ "$env_after" == "$env_before" ]] || { rollback_observer; die "$env_file changed; rolled back observer release"; }
[[ "$dropins_after" == "$dropins_before" ]] || { rollback_observer; die "observer systemd drop-ins changed; rolled back observer release"; }

for unit in "${mux_units[@]}"; do
  after=$(systemctl is-active "$unit" 2>/dev/null || true)
  [[ "$after" == "${mux_state_before[$unit]}" ]] || {
    rollback_observer
    die "$unit changed state from ${mux_state_before[$unit]:-unknown} to ${after:-unknown}; rolled back observer release"
  }
done

systemctl is-active --quiet "$service" || { rollback_observer; die "$service is not active; rolled back observer release"; }

verified=false
for _ in $(seq 1 18); do
  if python3 - "$health_url" "$observer_id" "$service" "$validation_started" <<'PY'
import datetime
import json
import sys
import urllib.request

request = urllib.request.Request(sys.argv[1], headers={"User-Agent": "ATLAS-Observer-OneShot/1"})
rows = json.load(urllib.request.urlopen(request, timeout=10))
observer_id = sys.argv[2]
service = sys.argv[3]
row = next((item for item in rows if item.get("observer_id") == observer_id), None)
if row is None:
    raise SystemExit(1)
heartbeat = row.get("last_heartbeat")
if not heartbeat:
    raise SystemExit(1)
heartbeat_epoch = datetime.datetime.fromisoformat(heartbeat.replace("Z", "+00:00")).timestamp()
if heartbeat_epoch < float(sys.argv[4]):
    raise SystemExit(1)
if row.get("status") != "online" or not row.get("mux_connected"):
    raise SystemExit(1)
if row.get("delivery_queue_depth") not in (0, None):
    raise SystemExit(1)
print(
    f"verified {service}: observer={row.get('observer_id')} status={row.get('status')} "
    f"mux_connected={row.get('mux_connected')} frames={row.get('mux_frames')} "
    f"queue={row.get('delivery_queue_depth', 0)}"
)
PY
  then
    verified=true
    break
  fi
  sleep 5
done
[[ "$verified" == true ]] || { rollback_observer; die "no fresh healthy observer heartbeat; rolled back observer release"; }

echo "Observer update complete. observer.env, systemd drop-ins, and MUX service states were unchanged."
