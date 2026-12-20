#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
runtime_env="${ATLAS_WEB_ENV_FILE:-/etc/atlas/atlas-web.env}"

if [[ ! -r "${runtime_env}" ]]; then
  echo "Protected web runtime environment is missing or unreadable: ${runtime_env}" >&2
  exit 78
fi

# Load the protected value only into this build process. It is never copied to
# the repository, printed, or committed.
set -a
# shellcheck disable=SC1090
source "${runtime_env}"
set +a

if [[ -z "${NEXT_PUBLIC_CARTO_API_KEY:-}" ]]; then
  echo "NEXT_PUBLIC_CARTO_API_KEY is missing from the protected web environment; aborting build." >&2
  exit 78
fi

# Vinext's client bundle requires a Vite-prefixed compile-time variable. Keep
# the source variable name authoritative and create this alias only in memory.
export VITE_NEXT_PUBLIC_CARTO_API_KEY="${NEXT_PUBLIC_CARTO_API_KEY}"
export ATLAS_REQUIRE_CARTO_API_KEY=1
cd "${repo_root}/web"
exec npm run build
