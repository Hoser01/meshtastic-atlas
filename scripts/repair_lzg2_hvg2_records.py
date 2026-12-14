#!/usr/bin/env python3
"""Repair records whose embedded receiver identity proves they came from HVG2.

The original LZG2 collector was temporarily connected to the HVG2-backed mux.
Atlas labeled those events LZG2 even though normalized event metadata retained
HVG2's numeric node identity. This migration changes only rows with that direct
evidence and leaves collector operational diagnostics intact.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path


OLD_OBSERVER = "LZG2"
NEW_OBSERVER = "HVG2"
NEW_NODE_NUM = 2687837716
NEW_NODE_ID = "!a0352614"
OPERATIONAL_EVENTS = {
    "collector_stopped",
    "observer_connected",
    "observer_connection_error",
    "observer_identity_mismatch",
}


def counts(connection: sqlite3.Connection) -> dict[str, int]:
    event_placeholders = ",".join("?" for _ in OPERATIONAL_EVENTS)
    event_count = connection.execute(
        f"""
        SELECT count(*) FROM events
        WHERE observer_id=?
          AND json_extract(raw_event, '$.observer_node_num')=?
          AND event_type NOT IN ({event_placeholders})
        """,
        (OLD_OBSERVER, NEW_NODE_NUM, *sorted(OPERATIONAL_EVENTS)),
    ).fetchone()[0]
    observation_count = connection.execute(
        """
        SELECT count(*) FROM observations
        WHERE observer_id=? AND observer_node_num=?
        """,
        (OLD_OBSERVER, NEW_NODE_NUM),
    ).fetchone()[0]
    return {"events": event_count, "observations": observation_count}


def repair(connection: sqlite3.Connection) -> dict[str, int]:
    event_placeholders = ",".join("?" for _ in OPERATIONAL_EVENTS)
    with connection:
        connection.execute("DROP TABLE IF EXISTS temp.proven_hvg2_events")
        connection.execute(
            f"""
            CREATE TEMP TABLE proven_hvg2_events AS
            SELECT event_id FROM events
            WHERE observer_id=?
              AND json_extract(raw_event, '$.observer_node_num')=?
              AND event_type NOT IN ({event_placeholders})
            """,
            (OLD_OBSERVER, NEW_NODE_NUM, *sorted(OPERATIONAL_EVENTS)),
        )
        connection.execute(
            "CREATE UNIQUE INDEX temp.proven_hvg2_events_id ON proven_hvg2_events(event_id)"
        )
        lifecycle_conflicts = connection.execute(
            """
            SELECT count(*) FROM packet_lifecycles old
            WHERE old.observer_id=?
              AND old.evidence_event_id IN (SELECT event_id FROM proven_hvg2_events)
              AND EXISTS (
                  SELECT 1 FROM packet_lifecycles new
                  WHERE new.observer_id=? AND new.packet_id=old.packet_id
              )
            """,
            (OLD_OBSERVER, NEW_OBSERVER),
        ).fetchone()[0]
        if lifecycle_conflicts:
            raise RuntimeError(f"packet lifecycle conflicts: {lifecycle_conflicts}")

        changed: dict[str, int] = {}
        cursor = connection.execute(
            """
            UPDATE events
            SET observer_id=?,
                raw_event=json_set(raw_event,
                    '$.observer_id', ?,
                    '$.observer_node_id', ?)
            WHERE event_id IN (SELECT event_id FROM proven_hvg2_events)
            """,
            (NEW_OBSERVER, NEW_OBSERVER, NEW_NODE_ID),
        )
        changed["events"] = cursor.rowcount
        cursor = connection.execute(
            """
            UPDATE observations
            SET observer_id=?,
                raw_event=json_set(raw_event,
                    '$.observer_id', ?,
                    '$.observer_node_id', ?)
            WHERE observer_id=? AND observer_node_num=?
            """,
            (NEW_OBSERVER, NEW_OBSERVER, NEW_NODE_ID, OLD_OBSERVER, NEW_NODE_NUM),
        )
        changed["observations"] = cursor.rowcount
        for table in ("rf_measurements", "telemetry", "positions", "neighbor_links"):
            cursor = connection.execute(
                f"""
                UPDATE {table} SET observer_id=?
                WHERE observer_id=?
                  AND event_id IN (SELECT event_id FROM proven_hvg2_events)
                """,
                (NEW_OBSERVER, OLD_OBSERVER),
            )
            changed[table] = cursor.rowcount
        cursor = connection.execute(
            """
            UPDATE packet_lifecycles SET observer_id=?
            WHERE observer_id=?
              AND evidence_event_id IN (SELECT event_id FROM proven_hvg2_events)
            """,
            (NEW_OBSERVER, OLD_OBSERVER),
        )
        changed["packet_lifecycles"] = cursor.rowcount
    return changed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    uri = f"file:{args.database}?mode={'rw' if args.apply else 'ro'}"
    connection = sqlite3.connect(uri, uri=True, timeout=60)
    try:
        before = counts(connection)
        output: dict[str, object] = {"proven_before": before, "applied": args.apply}
        if args.apply:
            output["changed"] = repair(connection)
            output["proven_after"] = counts(connection)
            output["integrity_check"] = connection.execute("PRAGMA integrity_check").fetchone()[0]
        print(json.dumps(output, sort_keys=True))
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
