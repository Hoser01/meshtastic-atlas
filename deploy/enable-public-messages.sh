#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
  cat >&2 <<'EOF'
Usage: sudo ./enable-public-messages.sh SERVICE [CHANNEL_MAP]

Example:
  sudo ./enable-public-messages.sh atlas-collector.service
  sudo ./enable-public-messages.sh atlas-lzg2-collector.service '{"0":"Default","1":"LZMesh","3":"LZRF"}'

This enables the public-message companion stream on an existing RF collector
without changing the collector's current MUX, observer, API, or normal spool
arguments. It writes a systemd drop-in and restarts the named service.
EOF
  exit 2
}

[[ ${EUID} -eq 0 ]] || { echo "run as root: sudo $0 ..." >&2; exit 1; }
[[ $# -ge 1 && $# -le 2 ]] || usage

service=$1
channel_map=${2:-'{"0":"Default","1":"LZMesh","3":"LZRF"}'}
[[ "$service" =~ ^[A-Za-z0-9_.@-]+\.service$ ]] || { echo "invalid service name" >&2; exit 2; }
systemctl cat "$service" >/dev/null

exec_start=$(systemctl cat "$service" | sed -n 's/^ExecStart=//p' | tail -n 1)
[[ -n "$exec_start" ]] || { echo "no ExecStart found in $service" >&2; exit 1; }
[[ "$exec_start" == *"atlas-collector"* || "$exec_start" == *"atlas-observer"* || "$exec_start" == *"atlas-muxdiag"* || "$exec_start" == *"atlas-mqttdiag"* ]] || { echo "$service is not an ATLAS message collector" >&2; exit 1; }

dropin_dir="/etc/systemd/system/${service}.d"
dropin="${dropin_dir}/public-messages.conf"

if [[ "$exec_start" == *"atlas-observer"* ]]; then
  install -d -m 0755 "$dropin_dir"
  if [[ ! -f "$dropin" ]] || ! grep -q '^Environment=ATLAS_ENABLE_MESSAGES=' "$dropin"; then
    cat >"$dropin" <<EOF
[Service]
Environment=ATLAS_ENABLE_MESSAGES=1
Environment=ATLAS_MESSAGE_CHANNELS=$channel_map
EOF
    chmod 0644 "$dropin"
  else
    echo "$service already has public messages enabled; leaving its existing drop-in unchanged"
  fi
else
  if [[ "$exec_start" != *"--enable-messages"* ]]; then
    spool=$(sed -n 's/.* --spool \([^ ]*\).*/\1/p' <<<"$exec_start")
    [[ -n "$spool" ]] || { echo "could not find the existing --spool path" >&2; exit 1; }
    private_spool="${spool%.db}.private.db"
    install -d -m 0755 "$dropin_dir"
    {
      echo '[Service]'
      echo 'ExecStart='
      if [[ "$exec_start" == *"atlas-mqttdiag"* ]]; then
        printf "ExecStart=%s --enable-messages --private-spool %s\n" "$exec_start" "$private_spool"
      else
        printf "ExecStart=%s --enable-messages --message-channels '%s' --private-spool %s\n" "$exec_start" "$channel_map" "$private_spool"
      fi
    } >"$dropin"
    chmod 0644 "$dropin"
  else
    echo "$service already has --enable-messages; leaving its existing drop-in unchanged"
  fi
fi

systemctl daemon-reload
systemctl restart "$service"
systemctl is-active --quiet "$service"
echo "Enabled public messages for $service"
echo "Approved channels: $channel_map"
