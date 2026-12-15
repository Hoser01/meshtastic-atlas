"""Bounded, resumable Atlas maintenance operations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .store import AtlasStore


def main() -> int:
    parser = argparse.ArgumentParser(prog="atlas-server-maintenance")
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--start", help="inclusive ISO UTC timestamp")
    parser.add_argument("--end", help="exclusive ISO UTC timestamp")
    parser.add_argument("--resolution", type=int, default=900, choices=(900, 3600, 86400))
    parser.add_argument("--purge-messages", action="store_true", help="delete public message content older than the retention period")
    parser.add_argument("--message-retention-days", type=int, default=30)
    args = parser.parse_args()
    if bool(args.start) != bool(args.end) or (not args.purge_messages and not args.start):
        parser.error("--start and --end are required for telemetry rollups unless --purge-messages is used")
    args.database.parent.mkdir(parents=True, exist_ok=True)
    store = AtlasStore(args.database)
    try:
        result = {}
        if args.start:
            result["rollup"] = store.rollup_telemetry(args.start, args.end, args.resolution)
        if args.purge_messages:
            result["purged_messages"] = store.purge_expired_messages(args.message_retention_days)
        print(json.dumps(result, sort_keys=True))
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
