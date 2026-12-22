"""SQLite development store with lossless observations and logical transmissions."""

from __future__ import annotations

import json
import hashlib
import logging
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .diagnostics import RateLimitedWarning, TimedRLock

MQTT_REPLAY_MAX_AGE_SECONDS = 10 * 60
LOGGER = logging.getLogger(__name__)

SCHEMA = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS transmissions (
    id INTEGER PRIMARY KEY,
    packet_id INTEGER NOT NULL,
    from_node INTEGER NOT NULL,
    to_node INTEGER NOT NULL,
    portnum TEXT,
    encrypted INTEGER NOT NULL DEFAULT 0,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    UNIQUE(packet_id, from_node, to_node)
);
CREATE INDEX IF NOT EXISTS transmissions_last_seen_idx
ON transmissions(last_seen DESC);

CREATE TABLE IF NOT EXISTS observations (
    event_id TEXT PRIMARY KEY,
    transmission_id INTEGER NOT NULL REFERENCES transmissions(id),
    observer_id TEXT NOT NULL,
    observer_node_num INTEGER NOT NULL,
    observed_at TEXT NOT NULL,
    rx_rssi INTEGER,
    rx_snr REAL,
    hop_start INTEGER,
    hop_limit INTEGER,
    source TEXT NOT NULL,
    raw_event TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS observations_transmission_idx
ON observations(transmission_id, observed_at);
CREATE INDEX IF NOT EXISTS observations_observer_idx
ON observations(observer_id, observed_at);
CREATE INDEX IF NOT EXISTS observations_time_idx
ON observations(observed_at DESC);
CREATE INDEX IF NOT EXISTS observations_from_time_idx
ON observations(json_extract(raw_event, '$.from_node'), observed_at DESC);
CREATE INDEX IF NOT EXISTS observations_to_time_idx
ON observations(json_extract(raw_event, '$.to_node'), observed_at DESC);
CREATE INDEX IF NOT EXISTS observations_packet_idx
ON observations(json_extract(raw_event, '$.from_node'), json_extract(raw_event, '$.packet_id'));
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    observer_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    raw_event TEXT NOT NULL,
    received_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_time_idx
ON events(observed_at DESC);
CREATE INDEX IF NOT EXISTS events_from_time_idx
ON events(json_extract(raw_event, '$.from_node'), observed_at DESC);
CREATE INDEX IF NOT EXISTS events_to_time_idx
ON events(json_extract(raw_event, '$.to_node'), observed_at DESC);
CREATE INDEX IF NOT EXISTS events_packet_idx
ON events(json_extract(raw_event, '$.from_node'), json_extract(raw_event, '$.packet_id'));
CREATE INDEX IF NOT EXISTS events_network_packet_idx
ON events(event_type) WHERE event_type='network_packet';
CREATE INDEX IF NOT EXISTS events_network_packet_time_idx
ON events(observed_at DESC) WHERE event_type='network_packet';
CREATE INDEX IF NOT EXISTS events_heartbeat_observer_time_idx
ON events(observer_id, observed_at DESC) WHERE event_type='collector_heartbeat';
CREATE INDEX IF NOT EXISTS events_connection_error_observer_time_idx
ON events(observer_id, observed_at DESC) WHERE event_type='observer_connection_error';

CREATE TABLE IF NOT EXISTS node_identity_snapshots (
    observer_id TEXT NOT NULL,
    node_num INTEGER NOT NULL,
    identity_json TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    PRIMARY KEY (observer_id, node_num)
);

CREATE TABLE IF NOT EXISTS positions (
    event_id TEXT PRIMARY KEY,
    node_num INTEGER NOT NULL,
    observer_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    source TEXT NOT NULL,
    latitude REAL NOT NULL CHECK(latitude >= -90 AND latitude <= 90),
    longitude REAL NOT NULL CHECK(longitude >= -180 AND longitude <= 180),
    altitude INTEGER,
    position_timestamp INTEGER,
    precision_bits INTEGER,
    gps_accuracy INTEGER,
    sats_in_view INTEGER,
    fix_quality INTEGER,
    fix_type INTEGER,
    rx_rssi INTEGER,
    rx_snr REAL
);

CREATE INDEX IF NOT EXISTS positions_node_time_idx
ON positions(node_num, observed_at DESC);
CREATE INDEX IF NOT EXISTS positions_time_idx
ON positions(observed_at DESC);

CREATE TABLE IF NOT EXISTS telemetry (
    event_id TEXT PRIMARY KEY,
    node_num INTEGER NOT NULL,
    observer_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    source TEXT NOT NULL,
    telemetry_time INTEGER,
    variant TEXT NOT NULL,
    metrics TEXT NOT NULL,
    rx_rssi INTEGER,
    rx_snr REAL
);
CREATE INDEX IF NOT EXISTS telemetry_node_time_idx
ON telemetry(node_num, observed_at DESC);
CREATE INDEX IF NOT EXISTS telemetry_time_idx
ON telemetry(observed_at DESC);

-- Durable telemetry history is additive.  The maintenance command can populate
-- these buckets after measuring the deployed database; live ingestion never
-- depends on them.
CREATE TABLE IF NOT EXISTS telemetry_rollups (
    node_num INTEGER NOT NULL,
    observer_id TEXT NOT NULL,
    variant TEXT NOT NULL,
    metric TEXT NOT NULL,
    unit TEXT NOT NULL DEFAULT '',
    bucket_start TEXT NOT NULL,
    resolution_seconds INTEGER NOT NULL,
    sample_count INTEGER NOT NULL,
    value_sum REAL NOT NULL,
    value_min REAL NOT NULL,
    value_max REAL NOT NULL,
    last_value REAL NOT NULL,
    last_observed_at TEXT NOT NULL,
    PRIMARY KEY (node_num, observer_id, variant, metric, bucket_start, resolution_seconds)
);
CREATE INDEX IF NOT EXISTS telemetry_rollups_lookup_idx
ON telemetry_rollups(node_num, observer_id, metric, bucket_start);

CREATE TABLE IF NOT EXISTS telemetry_latest (
    node_num INTEGER NOT NULL,
    observer_id TEXT NOT NULL,
    variant TEXT NOT NULL,
    metric TEXT NOT NULL,
    value REAL NOT NULL,
    observed_at TEXT NOT NULL,
    source TEXT NOT NULL,
    unit TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (node_num, observer_id, variant, metric)
);

CREATE TABLE IF NOT EXISTS channel_messages (
    message_id TEXT PRIMARY KEY,
    channel_name TEXT NOT NULL,
    channel_index INTEGER,
    packet_id INTEGER NOT NULL,
    from_node INTEGER NOT NULL,
    to_node INTEGER NOT NULL,
    message_text TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS channel_messages_time_idx
ON channel_messages(channel_name, last_seen DESC, message_id);
CREATE TABLE IF NOT EXISTS channel_message_receptions (
    event_id TEXT PRIMARY KEY,
    message_id TEXT NOT NULL REFERENCES channel_messages(message_id),
    observer_id TEXT NOT NULL,
    observer_node_num INTEGER NOT NULL,
    observed_at TEXT NOT NULL,
    source TEXT NOT NULL,
    rx_rssi INTEGER,
    rx_snr REAL
);
CREATE INDEX IF NOT EXISTS channel_message_receptions_message_idx
ON channel_message_receptions(message_id, observed_at);

CREATE TABLE IF NOT EXISTS node_metadata (
    node_num INTEGER PRIMARY KEY,
    node_id TEXT,
    long_name TEXT,
    short_name TEXT,
    hardware_model TEXT,
    role TEXT,
    firmware_version TEXT,
    device_state_version INTEGER,
    has_wifi INTEGER,
    has_bluetooth INTEGER,
    has_ethernet INTEGER,
    has_remote_hardware INTEGER,
    has_pki INTEGER,
    is_licensed INTEGER,
    is_unmessagable INTEGER,
    updated_at TEXT NOT NULL,
    observer_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS packet_lifecycles (
    observer_id TEXT NOT NULL,
    packet_id INTEGER NOT NULL,
    from_node INTEGER,
    to_node INTEGER,
    portnum TEXT,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    evidence_event_id TEXT NOT NULL,
    PRIMARY KEY (observer_id, packet_id)
);
CREATE INDEX IF NOT EXISTS packet_lifecycles_updated_idx
ON packet_lifecycles(updated_at DESC);

CREATE TABLE IF NOT EXISTS rf_measurements (
    event_id TEXT PRIMARY KEY,
    observer_id TEXT NOT NULL,
    receiver_node INTEGER NOT NULL,
    transmitter_node INTEGER NOT NULL,
    observed_at TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    position_observed_at TEXT NOT NULL,
    rssi INTEGER,
    snr REAL,
    hops INTEGER NOT NULL,
    evidence TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS rf_measurements_time_idx ON rf_measurements(observed_at DESC);

CREATE TABLE IF NOT EXISTS neighbor_links (
    event_id TEXT NOT NULL,
    observer_id TEXT NOT NULL,
    reporter_node INTEGER NOT NULL,
    neighbor_node INTEGER NOT NULL,
    observed_at TEXT NOT NULL,
    neighbor_last_rx_time INTEGER,
    snr REAL,
    PRIMARY KEY (event_id, reporter_node, neighbor_node)
);
CREATE INDEX IF NOT EXISTS neighbor_links_time_idx ON neighbor_links(observed_at DESC);

CREATE TABLE IF NOT EXISTS node_summaries (
    node_num INTEGER PRIMARY KEY,
    first_heard TEXT NOT NULL,
    last_heard TEXT NOT NULL,
    last_event_id TEXT NOT NULL,
    last_event_type TEXT NOT NULL,
    last_source TEXT NOT NULL,
    last_observer_id TEXT NOT NULL,
    last_rssi INTEGER,
    last_snr REAL,
    last_packet_seen TEXT,
    sent_observations INTEGER NOT NULL DEFAULT 0,
    received_observations INTEGER NOT NULL DEFAULT 0,
    rf_observations INTEGER NOT NULL DEFAULT 0,
    remote_rf_observations INTEGER NOT NULL DEFAULT 0,
    mqtt_observations INTEGER NOT NULL DEFAULT 0,
    latest_rf_observer_id TEXT,
    latest_rf_observed_at TEXT
);
CREATE INDEX IF NOT EXISTS node_summaries_last_heard_idx
ON node_summaries(last_heard DESC);
"""


class EventValidationError(ValueError):
    pass


def validate_event(event: dict[str, Any]) -> None:
    required = {
        "schema_version",
        "event_id",
        "event",
        "observer_id",
        "observer_node_num",
        "observer_node_id",
        "observed_at",
    }
    missing = required - event.keys()
    if missing:
        raise EventValidationError(f"missing required fields: {', '.join(sorted(missing))}")
    if event["schema_version"] != 1:
        raise EventValidationError(f"unsupported schema_version: {event['schema_version']}")
    if not isinstance(event["event_id"], str) or len(event["event_id"]) < 16:
        raise EventValidationError("event_id must be a string of at least 16 characters")


class AtlasStore:
    def __init__(self, path: Path | str) -> None:
        self.database_path = path
        self.connection = sqlite3.connect(path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(SCHEMA)
        self.lock = TimedRLock(
            LOGGER,
            slow_seconds=float(os.environ.get("ATLAS_SLOW_LOCK_WAIT_SECONDS", "0.1")),
            interval_seconds=float(
                os.environ.get("ATLAS_DIAGNOSTIC_LOG_INTERVAL_SECONDS", "60")
            ),
        )
        self.read_warnings = RateLimitedWarning(
            LOGGER,
            float(os.environ.get("ATLAS_DIAGNOSTIC_LOG_INTERVAL_SECONDS", "60")),
        )
        self.slow_read_seconds = float(os.environ.get("ATLAS_SLOW_READ_SECONDS", "0.5"))
        self._mqtt_packet_count: tuple[float, int] | None = None
        self._ensure_node_metadata_columns()
        self._ensure_node_summary_columns()
        self._ensure_event_columns()
        self._normalize_mqtt_provenance()
        self._backfill_coverage_evidence()
        self._backfill_node_summaries()

    @contextmanager
    def read_connection(self):
        """Use an independent WAL reader so dashboard work never owns the writer lock."""
        path = str(self.database_path)
        independent = path != ":memory:" and not path.startswith("file:")
        if independent:
            uri = Path(path).resolve().as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=0.25)
            try:
                connection.row_factory = sqlite3.Row
                yield connection
            finally:
                connection.close()
        else:
            # In-memory and caller-managed URI databases cannot be reopened safely.
            with self.lock:
                yield self.connection

    def _log_read_timing(
        self,
        operation: str,
        database_seconds: float,
        materialization_seconds: float,
        row_count: int,
    ) -> None:
        total = database_seconds + materialization_seconds
        if total < self.slow_read_seconds:
            return
        self.read_warnings.emit(
            f"store-read:{operation}",
            "slow store read operation=%s database_seconds=%.3f materialization_seconds=%.3f row_count=%d total_seconds=%.3f",
            operation,
            database_seconds,
            materialization_seconds,
            row_count,
            total,
        )

    def _ensure_node_metadata_columns(self) -> None:
        existing = {
            row["name"] for row in self.connection.execute("PRAGMA table_info(node_metadata)")
        }
        additions = {
            "firmware_version": "TEXT",
            "device_state_version": "INTEGER",
            "has_wifi": "INTEGER",
            "has_bluetooth": "INTEGER",
            "has_ethernet": "INTEGER",
            "has_remote_hardware": "INTEGER",
            "has_pki": "INTEGER",
            "is_licensed": "INTEGER",
            "is_unmessagable": "INTEGER",
        }
        for column, data_type in additions.items():
            if column not in existing:
                self.connection.execute(
                    f"ALTER TABLE node_metadata ADD COLUMN {column} {data_type}"
                )
        self.connection.commit()

    def _ensure_node_summary_columns(self) -> None:
        existing = {
            row["name"] for row in self.connection.execute("PRAGMA table_info(node_summaries)")
        }
        additions = {
            "last_packet_seen": "TEXT",
            "rf_observations": "INTEGER NOT NULL DEFAULT 0",
            "remote_rf_observations": "INTEGER NOT NULL DEFAULT 0",
            "mqtt_observations": "INTEGER NOT NULL DEFAULT 0",
            "latest_rf_observer_id": "TEXT",
            "latest_rf_observed_at": "TEXT",
        }
        added_columns = {column for column in additions if column not in existing}
        for column in added_columns:
            self.connection.execute(
                f"ALTER TABLE node_summaries ADD COLUMN {column} {additions[column]}"
            )
        needs_backfill = "last_packet_seen" in added_columns or (
            self.connection.execute("SELECT count(*) FROM node_summaries").fetchone()[0] > 0
            and self.connection.execute(
                "SELECT count(*) FROM node_summaries WHERE last_packet_seen IS NOT NULL"
            ).fetchone()[0]
            == 0
        )
        if needs_backfill:
            self.connection.executescript(
                """
                CREATE TEMP TABLE atlas_packet_activity AS
                WITH packet_activity AS (
                    SELECT json_extract(raw_event, '$.from_node') AS node_num,
                           observed_at AS seen_at
                    FROM observations
                    WHERE json_type(raw_event, '$.packet_id')='integer'
                      AND coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                    UNION ALL
                    SELECT json_extract(raw_event, '$.to_node'), observed_at FROM observations
                    WHERE json_type(raw_event, '$.packet_id')='integer'
                      AND coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                    UNION ALL
                    SELECT json_extract(raw_event, '$.from_node'), observed_at
                    FROM events
                    WHERE json_type(raw_event, '$.packet_id')='integer'
                      AND coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                      AND coalesce(json_extract(raw_event, '$.historical_replay'), 0)=0
                    UNION ALL
                    SELECT json_extract(raw_event, '$.to_node'), observed_at FROM events
                    WHERE json_type(raw_event, '$.packet_id')='integer'
                      AND coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                      AND coalesce(json_extract(raw_event, '$.historical_replay'), 0)=0
                )
                SELECT node_num, max(seen_at) AS latest FROM packet_activity
                WHERE node_num IS NOT NULL AND node_num NOT IN (0, 4294967295)
                GROUP BY node_num;
                CREATE INDEX atlas_packet_activity_node_idx ON atlas_packet_activity(node_num);
                UPDATE node_summaries SET last_packet_seen=(
                    SELECT latest FROM atlas_packet_activity
                    WHERE atlas_packet_activity.node_num=node_summaries.node_num
                );
                DROP TABLE atlas_packet_activity;
                """
            )
        if added_columns & {
            "rf_observations",
            "remote_rf_observations",
            "mqtt_observations",
            "latest_rf_observer_id",
            "latest_rf_observed_at",
        }:
            self.connection.executescript(
                """
                CREATE TEMP TABLE atlas_source_counts AS
                SELECT node_num,
                       sum(CASE WHEN source='RF_OBSERVED' AND observer_id NOT LIKE 'MQTT:%'
                           THEN 1 ELSE 0 END) AS rf_observations,
                       sum(CASE WHEN source='RF_OBSERVED' AND observer_id LIKE 'MQTT:%'
                           THEN 1 ELSE 0 END) AS remote_rf_observations,
                       sum(CASE WHEN source='MQTT_NETWORK' THEN 1 ELSE 0 END)
                           AS mqtt_observations
                FROM (
                    SELECT json_extract(raw_event, '$.from_node') AS node_num,
                           source, observer_id FROM observations
                    WHERE coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                    UNION ALL
                    SELECT json_extract(raw_event, '$.from_node'),
                           json_extract(raw_event, '$.source'), observer_id FROM events
                    WHERE coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                      AND coalesce(json_extract(raw_event, '$.historical_replay'), 0)=0
                ) WHERE node_num IS NOT NULL GROUP BY node_num;
                CREATE INDEX atlas_source_counts_node_idx ON atlas_source_counts(node_num);
                UPDATE node_summaries SET
                    rf_observations=coalesce((SELECT rf_observations FROM atlas_source_counts
                        WHERE node_num=node_summaries.node_num), 0),
                    remote_rf_observations=coalesce((SELECT remote_rf_observations
                        FROM atlas_source_counts WHERE node_num=node_summaries.node_num), 0),
                    mqtt_observations=coalesce((SELECT mqtt_observations FROM atlas_source_counts
                        WHERE node_num=node_summaries.node_num), 0);
                DROP TABLE atlas_source_counts;

                CREATE TEMP TABLE atlas_latest_rf AS
                SELECT node_num, observer_id, observed_at FROM (
                    SELECT json_extract(raw_event, '$.from_node') AS node_num,
                           observer_id, observed_at,
                           row_number() OVER (PARTITION BY json_extract(raw_event, '$.from_node')
                               ORDER BY observed_at DESC) AS rank
                    FROM observations WHERE observer_id NOT LIKE 'MQTT:%'
                      AND coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                ) WHERE rank=1;
                CREATE INDEX atlas_latest_rf_node_idx ON atlas_latest_rf(node_num);
                UPDATE node_summaries SET
                    latest_rf_observer_id=(SELECT observer_id FROM atlas_latest_rf
                        WHERE node_num=node_summaries.node_num),
                    latest_rf_observed_at=(SELECT observed_at FROM atlas_latest_rf
                        WHERE node_num=node_summaries.node_num);
                DROP TABLE atlas_latest_rf;
                """
            )
        self.connection.commit()

    def _ensure_event_columns(self) -> None:
        columns = {row[1] for row in self.connection.execute("PRAGMA table_info(events)")}
        if "received_at" not in columns:
            self.connection.execute("ALTER TABLE events ADD COLUMN received_at TEXT")
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS events_heartbeat_received_idx
               ON events(observer_id, received_at DESC)
               WHERE event_type='collector_heartbeat'"""
        )
        if "received_at" not in columns:
            self.connection.commit()

    def _normalize_mqtt_provenance(self) -> None:
        """Keep detailed MQTT classification while exposing stable UI provenance."""
        self.connection.execute(
            """
            UPDATE events
            SET raw_event=json_set(raw_event, '$.source', 'MQTT_NETWORK')
            WHERE event_type='network_packet'
              AND json_extract(raw_event, '$.transport_source')='LZ_MQTT'
              AND json_extract(raw_event, '$.source')!='MQTT_NETWORK'
            """
        )
        self.connection.execute(
            """
            UPDATE positions SET source='MQTT_NETWORK'
            WHERE event_id IN (
                SELECT event_id FROM events
                WHERE event_type='network_packet'
                  AND json_extract(raw_event, '$.transport_source')='LZ_MQTT'
            ) AND source!='MQTT_NETWORK'
            """
        )
        self.connection.commit()

    def _backfill_coverage_evidence(self) -> None:
        """Seed new evidence tables from the lossless event archive on upgrade."""
        if self.connection.execute("SELECT count(*) FROM rf_measurements").fetchone()[0] == 0:
            for row in self.connection.execute(
                "SELECT raw_event FROM observations WHERE "
                "coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0"
            ):
                self._ingest_rf_measurement(json.loads(row["raw_event"]))
        if self.connection.execute("SELECT count(*) FROM neighbor_links").fetchone()[0] == 0:
            archives = (
                "SELECT raw_event FROM observations WHERE "
                "coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0 "
                "UNION ALL SELECT raw_event FROM events WHERE "
                "coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0 AND "
                "coalesce(json_extract(raw_event, '$.historical_replay'), 0)=0"
            )
            for row in self.connection.execute(archives):
                self._ingest_neighbor_info(json.loads(row["raw_event"]))
        self.connection.commit()

    def _backfill_node_summaries(self) -> None:
        if self.connection.execute("SELECT count(*) FROM node_summaries").fetchone()[0]:
            return
        archives = (
            "SELECT observed_at, raw_event FROM observations WHERE "
            "coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0 UNION ALL "
            "SELECT observed_at, raw_event FROM events WHERE "
            "coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0 AND "
            "coalesce(json_extract(raw_event, '$.historical_replay'), 0)=0 "
            "ORDER BY observed_at"
        )
        for row in self.connection.execute(archives):
            self._ingest_node_summary(json.loads(row["raw_event"]))
        self.connection.commit()

    def repair_repeat_derived_state(self) -> dict[str, int]:
        """Remove repeat-derived state and rebuild node freshness from unique evidence."""
        with self.lock:
            repeat_filter = (
                "SELECT event_id FROM observations WHERE "
                "coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=1 "
                "UNION SELECT event_id FROM events WHERE "
                "coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=1 OR "
                "coalesce(json_extract(raw_event, '$.historical_replay'), 0)=1"
            )
            removed: dict[str, int] = {}
            for table in ("positions", "telemetry", "rf_measurements", "neighbor_links"):
                cursor = self.connection.execute(
                    f"DELETE FROM {table} WHERE event_id IN ({repeat_filter})"
                )
                removed[table] = cursor.rowcount

            self.connection.execute("DELETE FROM node_summaries")
            archives = self.connection.execute(
                """
                SELECT observed_at, raw_event FROM (
                    SELECT observed_at, raw_event FROM observations
                    WHERE coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                    UNION ALL
                    SELECT observed_at, raw_event FROM events
                    WHERE coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                      AND coalesce(json_extract(raw_event, '$.historical_replay'), 0)=0
                ) ORDER BY observed_at
                """
            ).fetchall()
            for row in archives:
                self._ingest_node_summary(json.loads(row["raw_event"]))
            removed["node_summaries_rebuilt"] = self.connection.execute(
                "SELECT count(*) FROM node_summaries"
            ).fetchone()[0]
            self.connection.commit()
            return removed

    def close(self) -> None:
        self.connection.close()

    def ingest(self, event: dict[str, Any]) -> bool:
        """Ingest once by event_id. Return False when the event is a duplicate."""
        with self.lock:
            validate_event(event)
            received_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace(
                "+00:00", "Z"
            )
            self._mark_historical_mqtt_replay(event)
            if event.get("event") == "private_message":
                accepted = self._ingest_private_message(event)
                self.connection.commit()
                return accepted
            packet_id = event.get("packet_id")
            from_node = event.get("from_node")
            to_node = event.get("to_node")
            if all(isinstance(value, int) for value in (packet_id, from_node, to_node)):
                prior = self.connection.execute(
                    """
                    SELECT 1 FROM (
                        SELECT observer_id, raw_event FROM events
                        UNION ALL
                        SELECT observer_id, raw_event FROM observations
                    ) WHERE observer_id=?
                      AND json_extract(raw_event, '$.packet_id')=?
                      AND json_extract(raw_event, '$.from_node')=?
                      AND json_extract(raw_event, '$.to_node')=?
                    LIMIT 1
                    """,
                    (event["observer_id"], packet_id, from_node, to_node),
                ).fetchone()
                event["repeat_observation"] = prior is not None
            raw = json.dumps(event, separators=(",", ":"), sort_keys=True)
            if event["event"] == "rf_observation":
                return self._ingest_observation(event, raw)
            if event["event"] == "node_identity" and event.get("source") == "NODE_DB":
                self._ingest_node_info(event)
                node_num = event.get("from_node")
                if isinstance(node_num, int):
                    identity_json = json.dumps(
                        {
                            "node_info": event.get("node_info"),
                            "device_metadata": event.get("device_metadata"),
                        },
                        separators=(",", ":"),
                        sort_keys=True,
                    )
                    previous = self.connection.execute(
                        """
                        SELECT identity_json FROM node_identity_snapshots
                        WHERE observer_id=? AND node_num=?
                        """,
                        (event["observer_id"], node_num),
                    ).fetchone()
                    self.connection.execute(
                        """
                        INSERT INTO node_identity_snapshots
                            (observer_id, node_num, identity_json, observed_at)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(observer_id, node_num) DO UPDATE SET
                            identity_json=excluded.identity_json,
                            observed_at=excluded.observed_at
                        """,
                        (event["observer_id"], node_num, identity_json, event["observed_at"]),
                    )
                    if previous is not None and previous["identity_json"] == identity_json:
                        self.connection.commit()
                        return False
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO events
                    (event_id, event_type, observer_id, observed_at, raw_event, received_at)
                 VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    event["event_id"],
                    event["event"],
                    event["observer_id"],
                    event["observed_at"],
                    raw,
                    received_at,
                ),
            )
            # Preserve replayed broker evidence in the lossless archive, but do not let an old
            # retained payload masquerade as live traffic or replace current node state.
            if (
                cursor.rowcount == 1
                and not event.get("historical_replay")
                and not event.get("repeat_observation")
            ):
                self._ingest_position(event)
                self._ingest_telemetry(event)
                self._ingest_node_info(event)
                self._ingest_lifecycle(event)
                self._ingest_neighbor_info(event)
                self._ingest_node_summary(event)
            self.connection.commit()
            return cursor.rowcount == 1

    def _ingest_private_message(self, event: dict[str, Any]) -> bool:
        channel_name = event.get("channel_name")
        text = event.get("message_text")
        packet_id = event.get("packet_id")
        sender = event.get("from_node")
        destination = event.get("to_node")
        if (
            not isinstance(channel_name, str)
            or not isinstance(text, str)
            or not text
            or len(text) > 280
            or not isinstance(packet_id, int)
            or not isinstance(sender, int)
            or destination != 0xFFFFFFFF
            or event.get("source") not in {"RF_OBSERVED", "MQTT_NETWORK"}
        ):
            raise EventValidationError("invalid private message companion")
        allowed = {
            item.strip().casefold()
            for item in os.environ.get("ATLAS_PUBLIC_MESSAGE_CHANNELS", "Default,LZMesh,LZRF").split(",")
            if item.strip()
        }
        if channel_name.casefold() not in allowed:
            raise EventValidationError("message channel is not approved")
        message_id = hashlib.sha256(
            json.dumps([channel_name.casefold(), packet_id, sender, text], separators=(",", ":")).encode()
        ).hexdigest()[:32]
        self.connection.execute(
            """
            INSERT INTO channel_messages
              (message_id, channel_name, channel_index, packet_id, from_node, to_node,
               message_text, first_seen, last_seen, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(message_id) DO UPDATE SET last_seen=excluded.last_seen,
              updated_at=excluded.updated_at
            """,
            (message_id, channel_name, event.get("channel_index"), packet_id, sender, destination,
             text, event["observed_at"], event["observed_at"], event["observed_at"]),
        )
        cursor = self.connection.execute(
            """
            INSERT OR IGNORE INTO channel_message_receptions
              (event_id, message_id, observer_id, observer_node_num, observed_at, source, rx_rssi, rx_snr)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (event["event_id"], message_id, event["observer_id"], event["observer_node_num"],
             event["observed_at"], event["source"], event.get("rx_rssi"), event.get("rx_snr")),
        )
        return cursor.rowcount == 1

    def list_message_channels(self) -> list[dict[str, Any]]:
        allowed = {item.strip().casefold() for item in os.environ.get("ATLAS_PUBLIC_MESSAGE_CHANNELS", "Default,LZMesh,LZRF").split(",") if item.strip()}
        with self.read_connection() as connection:
            rows = connection.execute(
                "SELECT channel_name, count(*) AS message_count, max(last_seen) AS last_seen "
                "FROM channel_messages GROUP BY channel_name ORDER BY channel_name"
            ).fetchall()
        return [dict(row) for row in rows if row["channel_name"].casefold() in allowed]

    def list_messages(self, limit: int = 100, channel_name: str | None = None, source: str = "both", before: str | None = None) -> list[dict[str, Any]]:
        allowed = {item.strip().casefold() for item in os.environ.get("ATLAS_PUBLIC_MESSAGE_CHANNELS", "Default,LZMesh,LZRF").split(",") if item.strip()}
        params: list[Any] = []
        conditions = ["m.channel_name COLLATE NOCASE IN (" + ",".join("?" for _ in allowed) + ")"]
        params.extend(allowed)
        if channel_name:
            conditions.append("m.channel_name=?")
            params.append(channel_name)
        if before:
            conditions.append("m.last_seen < ?")
            params.append(before)
        source_condition = ""
        if source in {"rf", "mqtt"}:
            source_condition = " AND EXISTS (SELECT 1 FROM channel_message_receptions sr WHERE sr.message_id=m.message_id AND sr.source=?)"
            params.append("RF_OBSERVED" if source == "rf" else "MQTT_NETWORK")
        params.append(limit)
        with self.read_connection() as connection:
            rows = connection.execute(
                f"""
                SELECT m.*,
                       (SELECT count(*) FROM channel_message_receptions r WHERE r.message_id=m.message_id) AS reception_count,
                       (SELECT short_name FROM node_metadata nm WHERE nm.node_num=m.from_node) AS from_short_name,
                       (SELECT long_name FROM node_metadata nm WHERE nm.node_num=m.from_node) AS from_long_name
                FROM channel_messages m WHERE {' AND '.join(conditions)}{source_condition}
                ORDER BY m.last_seen DESC, m.message_id DESC LIMIT ?
                """, params
            ).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                item["receptions"] = [dict(reception) for reception in connection.execute(
                    "SELECT event_id, observer_id, observer_node_num, observed_at, source, rx_rssi, rx_snr FROM channel_message_receptions WHERE message_id=? ORDER BY observed_at",
                    (row["message_id"],),
                )]
                if source in {"rf", "mqtt"}:
                    item["receptions"] = [r for r in item["receptions"] if r["source"] == ("RF_OBSERVED" if source == "rf" else "MQTT_NETWORK")]
                result.append(item)
            return result

    def message_receptions(self, message_id: str) -> list[dict[str, Any]]:
        allowed = {item.strip().casefold() for item in os.environ.get("ATLAS_PUBLIC_MESSAGE_CHANNELS", "Default,LZMesh,LZRF").split(",") if item.strip()}
        with self.read_connection() as connection:
            message = connection.execute(
                "SELECT channel_name FROM channel_messages WHERE message_id=?", (message_id,)
            ).fetchone()
            if message is None or message["channel_name"].casefold() not in allowed:
                return []
            return [dict(row) for row in connection.execute(
                "SELECT event_id, observer_id, observer_node_num, observed_at, source, rx_rssi, rx_snr "
                "FROM channel_message_receptions WHERE message_id=? ORDER BY observed_at",
                (message_id,),
            )]

    def purge_expired_messages(self, retention_days: int = 30, now: datetime | None = None) -> int:
        if retention_days < 1:
            raise ValueError("retention_days must be positive")
        current = now or datetime.now(timezone.utc)
        cutoff = (current - timedelta(days=retention_days)).isoformat().replace("+00:00", "Z")
        with self.connection:
            self.connection.execute(
                "DELETE FROM channel_message_receptions WHERE message_id IN "
                "(SELECT message_id FROM channel_messages WHERE last_seen < ?)",
                (cutoff,),
            )
            cursor = self.connection.execute(
                "DELETE FROM channel_messages WHERE last_seen < ?", (cutoff,)
            )
        return cursor.rowcount

    @staticmethod
    def _mark_historical_mqtt_replay(event: dict[str, Any]) -> None:
        """Flag retained MQTT payloads whose embedded clock predates their arrival."""
        if event.get("source") != "MQTT_NETWORK" and not event.get("via_mqtt"):
            return
        embedded_timestamp: int | float | None = None
        position = event.get("position")
        telemetry = event.get("telemetry")
        if isinstance(position, dict):
            embedded_timestamp = position.get("timestamp")
        elif isinstance(telemetry, dict):
            embedded_timestamp = telemetry.get("time")
        # Ignore unset clocks and uptime-like values; only compare plausible Unix timestamps.
        if not isinstance(embedded_timestamp, (int, float)) or embedded_timestamp < 946_684_800:
            return
        observed = datetime.fromisoformat(str(event["observed_at"]).replace("Z", "+00:00"))
        age_seconds = observed.timestamp() - float(embedded_timestamp)
        if age_seconds <= MQTT_REPLAY_MAX_AGE_SECONDS:
            return
        event["historical_replay"] = True
        event["payload_age_seconds"] = round(age_seconds, 3)
        evidence = event.setdefault("evidence", [])
        if isinstance(evidence, list):
            evidence.append("embedded payload time predates MQTT arrival; retained replay")

    def _ingest_lifecycle(self, event: dict[str, Any]) -> None:
        status = event.get("lifecycle_status")
        packet_id = event.get("packet_id")
        if not isinstance(status, str) or not isinstance(packet_id, int):
            return
        self.connection.execute(
            """
            INSERT INTO packet_lifecycles
                (observer_id, packet_id, from_node, to_node, portnum, status,
                 created_at, updated_at, evidence_event_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(observer_id, packet_id) DO UPDATE SET
                from_node=coalesce(packet_lifecycles.from_node, excluded.from_node),
                to_node=coalesce(packet_lifecycles.to_node, excluded.to_node),
                portnum=coalesce(packet_lifecycles.portnum, excluded.portnum),
                status=excluded.status,
                updated_at=excluded.updated_at,
                evidence_event_id=excluded.evidence_event_id
            WHERE excluded.updated_at >= packet_lifecycles.updated_at
            """,
            (
                event["observer_id"],
                packet_id,
                event.get("from_node"),
                event.get("to_node"),
                event.get("portnum"),
                status,
                event["observed_at"],
                event["observed_at"],
                event["event_id"],
            ),
        )

    def list_packet_lifecycles(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.lock:
            rows = [
                dict(row)
                for row in self.connection.execute(
                    "SELECT * FROM packet_lifecycles ORDER BY updated_at DESC LIMIT ?", (limit,)
                )
            ]
        now = datetime.now(timezone.utc)
        for row in rows:
            if row["status"] in {"QUEUED", "FORWARDED", "RADIO_ACCEPTED"}:
                updated = datetime.fromisoformat(row["updated_at"].replace("Z", "+00:00"))
                if (now - updated).total_seconds() > 120:
                    row["status"] = "EXPIRED"
        return rows

    def _ingest_observation(self, event: dict[str, Any], raw: str) -> bool:
        for field in ("packet_id", "from_node", "to_node"):
            if field not in event:
                raise EventValidationError(f"rf_observation missing {field}")
        existing = self.connection.execute(
            "SELECT 1 FROM observations WHERE event_id = ?", (event["event_id"],)
        ).fetchone()
        if existing:
            return False

        self.connection.execute(
            """
            INSERT INTO transmissions
                (packet_id, from_node, to_node, portnum, encrypted, first_seen, last_seen)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(packet_id, from_node, to_node) DO UPDATE SET
                first_seen = min(first_seen, excluded.first_seen),
                last_seen = max(last_seen, excluded.last_seen),
                portnum = coalesce(transmissions.portnum, excluded.portnum),
                encrypted = max(transmissions.encrypted, excluded.encrypted)
            """,
            (
                event["packet_id"],
                event["from_node"],
                event["to_node"],
                event.get("portnum"),
                int(bool(event.get("encrypted"))),
                event["observed_at"],
                event["observed_at"],
            ),
        )
        transmission = self.connection.execute(
            "SELECT id FROM transmissions WHERE packet_id=? AND from_node=? AND to_node=?",
            (event["packet_id"], event["from_node"], event["to_node"]),
        ).fetchone()
        self.connection.execute(
            """
            INSERT INTO observations
                (event_id, transmission_id, observer_id, observer_node_num, observed_at,
                 rx_rssi, rx_snr, hop_start, hop_limit, source, raw_event)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["event_id"],
                transmission["id"],
                event["observer_id"],
                event["observer_node_num"],
                event["observed_at"],
                event.get("rx_rssi"),
                event.get("rx_snr"),
                event.get("hop_start"),
                event.get("hop_limit"),
                event.get("source", "RF_OBSERVED"),
                raw,
            ),
        )
        # Keep repeated observations in the lossless archive and quality metrics, but
        # never let cached/replayed packets refresh live node state or RF evidence.
        if not event.get("repeat_observation"):
            self._ingest_position(event)
            self._ingest_telemetry(event)
            self._ingest_node_info(event)
            self._ingest_rf_measurement(event)
            self._ingest_neighbor_info(event)
            self._ingest_node_summary(event)
        self.connection.commit()
        return True

    def _ingest_node_summary(self, event: dict[str, Any]) -> None:
        sender = event.get("from_node")
        if not isinstance(sender, int):
            return
        observed_at = event["observed_at"]
        source = str(event.get("source", "UNKNOWN"))
        observer_id = str(event["observer_id"])
        direct_rf_increment = int(source == "RF_OBSERVED" and not observer_id.startswith("MQTT:"))
        remote_rf_increment = int(source == "RF_OBSERVED" and observer_id.startswith("MQTT:"))
        mqtt_increment = int(source == "MQTT_NETWORK")
        packet_seen = observed_at if isinstance(event.get("packet_id"), int) else None
        values = (
            sender,
            observed_at,
            observed_at,
            event["event_id"],
            event["event"],
            source,
            observer_id,
            event.get("rx_rssi"),
            event.get("rx_snr"),
            packet_seen,
            direct_rf_increment,
            remote_rf_increment,
            mqtt_increment,
            observer_id if direct_rf_increment else None,
            observed_at if direct_rf_increment else None,
        )
        self.connection.execute(
            """
            INSERT INTO node_summaries
                (node_num, first_heard, last_heard, last_event_id, last_event_type,
                 last_source, last_observer_id, last_rssi, last_snr, last_packet_seen,
                 sent_observations, rf_observations, remote_rf_observations,
                 mqtt_observations, latest_rf_observer_id, latest_rf_observed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
            ON CONFLICT(node_num) DO UPDATE SET
                first_heard=min(node_summaries.first_heard, excluded.first_heard),
                last_heard=max(node_summaries.last_heard, excluded.last_heard),
                last_event_id=CASE WHEN excluded.last_heard>=node_summaries.last_heard
                    THEN excluded.last_event_id ELSE node_summaries.last_event_id END,
                last_event_type=CASE WHEN excluded.last_heard>=node_summaries.last_heard
                    THEN excluded.last_event_type ELSE node_summaries.last_event_type END,
                last_source=CASE WHEN excluded.last_heard>=node_summaries.last_heard
                    THEN excluded.last_source ELSE node_summaries.last_source END,
                last_observer_id=CASE WHEN excluded.last_heard>=node_summaries.last_heard
                    THEN excluded.last_observer_id ELSE node_summaries.last_observer_id END,
                last_rssi=CASE WHEN excluded.last_heard>=node_summaries.last_heard
                    THEN excluded.last_rssi ELSE node_summaries.last_rssi END,
                last_snr=CASE WHEN excluded.last_heard>=node_summaries.last_heard
                    THEN excluded.last_snr ELSE node_summaries.last_snr END,
                last_packet_seen=CASE
                    WHEN excluded.last_packet_seen IS NOT NULL AND
                         (node_summaries.last_packet_seen IS NULL OR
                          excluded.last_packet_seen>=node_summaries.last_packet_seen)
                    THEN excluded.last_packet_seen ELSE node_summaries.last_packet_seen END,
                sent_observations=node_summaries.sent_observations+1,
                rf_observations=node_summaries.rf_observations+excluded.rf_observations,
                remote_rf_observations=node_summaries.remote_rf_observations+
                    excluded.remote_rf_observations,
                mqtt_observations=node_summaries.mqtt_observations+excluded.mqtt_observations,
                latest_rf_observer_id=CASE WHEN excluded.latest_rf_observed_at IS NOT NULL AND
                    (node_summaries.latest_rf_observed_at IS NULL OR
                     excluded.latest_rf_observed_at>=node_summaries.latest_rf_observed_at)
                    THEN excluded.latest_rf_observer_id ELSE node_summaries.latest_rf_observer_id END,
                latest_rf_observed_at=CASE WHEN excluded.latest_rf_observed_at IS NOT NULL AND
                    (node_summaries.latest_rf_observed_at IS NULL OR
                     excluded.latest_rf_observed_at>=node_summaries.latest_rf_observed_at)
                    THEN excluded.latest_rf_observed_at ELSE node_summaries.latest_rf_observed_at END
            """,
            values,
        )
        destination = event.get("to_node")
        if not isinstance(destination, int) or destination in {0, 0xFFFFFFFF}:
            return
        # Being addressed does not prove the destination was online or received the
        # packet. Preserve its received-evidence count only when the node is already
        # known; never create or refresh destination state from another node's packet.
        self.connection.execute(
            """
            UPDATE node_summaries
            SET received_observations=received_observations+1
            WHERE node_num=?
            """,
            (destination,),
        )

    def _ingest_rf_measurement(self, event: dict[str, Any]) -> None:
        if event.get("source") != "RF_OBSERVED":
            return
        hop_start = int(event.get("hop_start") or 0)
        hop_limit = int(event.get("hop_limit") or 0)
        hops = max(0, hop_start - hop_limit)
        if hops != 0:
            return
        sender = event.get("from_node")
        receiver = event.get("observer_node_num")
        if not isinstance(sender, int) or not isinstance(receiver, int):
            return
        position = self.connection.execute(
            """
            SELECT latitude, longitude, observed_at FROM positions
            WHERE node_num=? AND observed_at<=? ORDER BY observed_at DESC LIMIT 1
            """,
            (sender, event["observed_at"]),
        ).fetchone()
        if position is None:
            return
        self.connection.execute(
            """
            INSERT OR IGNORE INTO rf_measurements
                (event_id, observer_id, receiver_node, transmitter_node, observed_at,
                 latitude, longitude, position_observed_at, rssi, snr, hops, evidence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["event_id"],
                event["observer_id"],
                receiver,
                sender,
                event["observed_at"],
                position["latitude"],
                position["longitude"],
                position["observed_at"],
                event.get("rx_rssi"),
                event.get("rx_snr"),
                hops,
                "DIRECT_RF_OBSERVATION",
            ),
        )

    def _ingest_neighbor_info(self, event: dict[str, Any]) -> None:
        info = event.get("neighbor_info")
        if not isinstance(info, dict):
            return
        reporter = info.get("reporter_node", event.get("from_node"))
        if not isinstance(reporter, int):
            return
        for neighbor in info.get("neighbors", []):
            node_num = neighbor.get("node_num") if isinstance(neighbor, dict) else None
            if not isinstance(node_num, int):
                continue
            self.connection.execute(
                """
                INSERT OR IGNORE INTO neighbor_links
                    (event_id, observer_id, reporter_node, neighbor_node, observed_at,
                     neighbor_last_rx_time, snr)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event["event_id"],
                    event["observer_id"],
                    reporter,
                    node_num,
                    event["observed_at"],
                    neighbor.get("last_rx_time"),
                    neighbor.get("snr"),
                ),
            )

    def _ingest_position(self, event: dict[str, Any]) -> None:
        position = event.get("position")
        if not isinstance(position, dict):
            return
        latitude = position.get("latitude")
        longitude = position.get("longitude")
        if not isinstance(latitude, (int, float)) or not isinstance(longitude, (int, float)):
            raise EventValidationError("position requires numeric latitude and longitude")
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise EventValidationError("position coordinates are out of range")
        node_num = event.get("from_node", event.get("local_node_num"))
        if not isinstance(node_num, int):
            raise EventValidationError("position event requires a source node")
        self.connection.execute(
            """
            INSERT OR IGNORE INTO positions
                (event_id, node_num, observer_id, observed_at, source, latitude, longitude,
                 altitude, position_timestamp, precision_bits, gps_accuracy, sats_in_view,
                 fix_quality, fix_type, rx_rssi, rx_snr)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["event_id"],
                node_num,
                event["observer_id"],
                event["observed_at"],
                event.get("source", "UNKNOWN"),
                latitude,
                longitude,
                position.get("altitude"),
                position.get("timestamp"),
                position.get("precision_bits"),
                position.get("gps_accuracy"),
                position.get("sats_in_view"),
                position.get("fix_quality"),
                position.get("fix_type"),
                event.get("rx_rssi"),
                event.get("rx_snr"),
            ),
        )

    def _ingest_telemetry(self, event: dict[str, Any]) -> None:
        telemetry = event.get("telemetry")
        node_num = event.get("from_node")
        if not isinstance(telemetry, dict) or not isinstance(node_num, int):
            return
        variant = telemetry.get("variant")
        metrics = telemetry.get("metrics")
        if not isinstance(variant, str) or not isinstance(metrics, dict):
            raise EventValidationError("telemetry requires a variant and metrics object")
        self.connection.execute(
            """
            INSERT OR IGNORE INTO telemetry
                (event_id, node_num, observer_id, observed_at, source, telemetry_time,
                 variant, metrics, rx_rssi, rx_snr)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["event_id"],
                node_num,
                event["observer_id"],
                event["observed_at"],
                event.get("source", "UNKNOWN"),
                telemetry.get("time"),
                variant,
                json.dumps(metrics, separators=(",", ":"), sort_keys=True),
                event.get("rx_rssi"),
                event.get("rx_snr"),
            ),
        )
        # Retention is maintained by the bounded rollup job, not during ingest.
        # Keeping ingestion free of a per-node row cap prevents high-frequency
        # nodes from silently deleting useful history before rollups are verified.

    def list_telemetry(self, limit: int = 500, node_num: int | None = None) -> list[dict[str, Any]]:
        with self.read_connection() as connection:
            where = " WHERE node_num=?" if node_num is not None else ""
            params: tuple[Any, ...] = (node_num, limit) if node_num is not None else (limit,)
            rows = connection.execute(
                f"SELECT * FROM telemetry{where} ORDER BY observed_at DESC LIMIT ?", params
            )
            result = [dict(row) for row in rows]
        for row in result:
            row["metrics"] = json.loads(row["metrics"])
        return result

    def latest_telemetry_by_node(self) -> dict[int, dict[str, Any]]:
        with self.read_connection() as connection:
            rows = connection.execute(
                """
                SELECT t.* FROM telemetry t
                WHERE t.event_id=(
                    SELECT latest.event_id FROM telemetry latest
                    WHERE latest.node_num=t.node_num
                    ORDER BY latest.observed_at DESC LIMIT 1
                )
                """
            )
            result = {int(row["node_num"]): dict(row) for row in rows}
        for row in result.values():
            row["metrics"] = json.loads(row["metrics"])
        return result

    @staticmethod
    def _telemetry_metric_registry() -> dict[str, tuple[str, str]]:
        return {
            "battery_level": ("Battery", "%"),
            "voltage": ("Voltage", "V"),
            "channel_utilization": ("Channel utilization", "%"),
            "air_util_tx": ("Air utilization TX", "%"),
            "uptime_seconds": ("Device uptime", "s"),
            "temperature": ("Temperature", "°C"),
            "relative_humidity": ("Relative humidity", "%"),
            "barometric_pressure": ("Barometric pressure", "hPa"),
            "ch1_voltage": ("Channel 1 voltage", "V"),
            "ch1_current": ("Channel 1 current", "A"),
            "ch2_voltage": ("Channel 2 voltage", "V"),
            "ch2_current": ("Channel 2 current", "A"),
            "ch3_voltage": ("Channel 3 voltage", "V"),
            "ch3_current": ("Channel 3 current", "A"),
        }

    def telemetry_latest_for_observers(
        self, observer_ids: list[str] | None = None, node_nums: list[int] | None = None
    ) -> list[dict[str, Any]]:
        """Return one latest value per observer/node/variant/metric.

        JSON expansion is limited to the selected managed fleet and supported
        metric registry so this remains a bounded dashboard read.
        """
        registry = self._telemetry_metric_registry()
        with self.read_connection() as connection:
            conditions = ["1=1"]
            params: list[Any] = []
            if observer_ids:
                marks = ",".join("?" for _ in observer_ids)
                conditions.append(f"t.observer_id IN ({marks})")
                params.extend(observer_ids)
            if node_nums:
                marks = ",".join("?" for _ in node_nums)
                conditions.append(f"t.node_num IN ({marks})")
                params.extend(node_nums)
            rows = connection.execute(
                f"""
                WITH latest AS (
                    SELECT node_num, observer_id, variant, max(observed_at) AS observed_at
                    FROM telemetry t
                    WHERE {' AND '.join(conditions)}
                    GROUP BY node_num, observer_id, variant
                )
                SELECT t.node_num, t.observer_id, t.variant, t.observed_at, t.source,
                       je.key AS metric, CAST(je.value AS REAL) AS value
                FROM latest
                JOIN telemetry t ON t.node_num=latest.node_num
                  AND t.observer_id=latest.observer_id
                  AND t.variant=latest.variant
                  AND t.observed_at=latest.observed_at
                JOIN json_each(t.metrics) je
                WHERE je.key IN ({','.join('?' for _ in registry)})
                  AND json_type(t.metrics, '$.' || je.key) IN ('integer', 'real')
                ORDER BY t.observer_id, t.node_num, metric
                """,
                [*params, *registry.keys()],
            ).fetchall()
        return [
            {
                **dict(row),
                "label": registry[row["metric"]][0],
                "unit": registry[row["metric"]][1],
            }
            for row in rows
        ]

    def telemetry_series(
        self,
        start: str,
        end: str,
        observer_ids: list[str] | None = None,
        node_nums: list[int] | None = None,
        metrics: list[str] | None = None,
        bucket_seconds: int = 360,
    ) -> list[dict[str, Any]]:
        registry = self._telemetry_metric_registry()
        selected_metrics = [metric for metric in (metrics or list(registry)) if metric in registry]
        if not selected_metrics:
            return []
        with self.read_connection() as connection:
            conditions = ["t.observed_at >= ?", "t.observed_at < ?"]
            params: list[Any] = [start, end]
            if observer_ids:
                conditions.append(f"t.observer_id IN ({','.join('?' for _ in observer_ids)})")
                params.extend(observer_ids)
            if node_nums:
                conditions.append(f"t.node_num IN ({','.join('?' for _ in node_nums)})")
                params.extend(node_nums)
            marks = ",".join("?" for _ in selected_metrics)
            params.extend(selected_metrics)
            rows = connection.execute(
                f"""
                SELECT t.node_num, t.observer_id, t.variant, je.key AS metric,
                       (CAST(strftime('%s', t.observed_at) AS INTEGER) / ?) * ? AS bucket,
                       avg(CAST(je.value AS REAL)) AS avg_value,
                       min(CAST(je.value AS REAL)) AS min_value,
                       max(CAST(je.value AS REAL)) AS max_value,
                       count(*) AS sample_count,
                       max(t.observed_at) AS last_observed_at
                FROM telemetry t JOIN json_each(t.metrics) je
                WHERE {' AND '.join(conditions)}
                  AND je.key IN ({marks})
                  AND json_type(t.metrics, '$.' || je.key) IN ('integer', 'real')
                GROUP BY t.node_num, t.observer_id, t.variant, je.key, bucket
                ORDER BY bucket, t.observer_id, t.node_num, metric
                """,
                [bucket_seconds, bucket_seconds, *params],
            ).fetchall()
        return [
            {
                "node_num": row["node_num"],
                "observer_id": row["observer_id"],
                "variant": row["variant"],
                "metric": row["metric"],
                "unit": registry[row["metric"]][1],
                "bucket_start_ms": int(row["bucket"] or 0) * 1000,
                "avg": row["avg_value"],
                "min": row["min_value"],
                "max": row["max_value"],
                "count": row["sample_count"],
                "last_observed_at": row["last_observed_at"],
            }
            for row in rows
        ]

    def rollup_telemetry(
        self, start: str, end: str, resolution_seconds: int = 900
    ) -> dict[str, int | str]:
        """Recompute one bounded raw-telemetry window idempotently.

        This is deliberately a maintenance operation, not part of ingest. A
        caller can process finished windows in small batches and only enable
        age-based deletion after verifying the resulting buckets.
        """
        if resolution_seconds not in (900, 3600, 86400):
            raise ValueError("telemetry rollup resolution must be 15m, 1h, or 1d")
        registry = self._telemetry_metric_registry()
        aggregates: dict[tuple[Any, ...], dict[str, Any]] = {}
        latest: dict[tuple[Any, ...], dict[str, Any]] = {}
        with self.read_connection() as connection:
            rows = connection.execute(
                """
                SELECT node_num, observer_id, source, observed_at, variant, metrics
                FROM telemetry
                WHERE observed_at >= ? AND observed_at < ?
                ORDER BY observed_at, event_id
                """,
                (start, end),
            ).fetchall()
        for row in rows:
            try:
                observed_epoch = int(datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00")).timestamp())
                metrics = json.loads(row["metrics"])
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
            if not isinstance(metrics, dict):
                continue
            bucket_epoch = (observed_epoch // resolution_seconds) * resolution_seconds
            bucket = datetime.fromtimestamp(bucket_epoch, tz=timezone.utc).isoformat().replace("+00:00", "Z")
            for metric, raw_value in metrics.items():
                if metric not in registry or not isinstance(raw_value, (int, float)) or isinstance(raw_value, bool):
                    continue
                key = (row["node_num"], row["observer_id"], row["variant"], metric, bucket, resolution_seconds)
                aggregate = aggregates.setdefault(key, {"count": 0, "sum": 0.0, "min": raw_value, "max": raw_value, "last": raw_value, "last_at": row["observed_at"]})
                aggregate["count"] += 1
                aggregate["sum"] += float(raw_value)
                aggregate["min"] = min(aggregate["min"], raw_value)
                aggregate["max"] = max(aggregate["max"], raw_value)
                if row["observed_at"] >= aggregate["last_at"]:
                    aggregate["last"], aggregate["last_at"] = raw_value, row["observed_at"]
                latest_key = (row["node_num"], row["observer_id"], row["variant"], metric)
                if latest_key not in latest or row["observed_at"] >= latest[latest_key]["observed_at"]:
                    latest[latest_key] = {"value": float(raw_value), "observed_at": row["observed_at"], "source": row["source"], "unit": registry[metric][1]}
        with self.lock:
            for key, aggregate in aggregates.items():
                node_num, observer_id, variant, metric, bucket, resolution = key
                self.connection.execute(
                    """
                    INSERT INTO telemetry_rollups
                      (node_num, observer_id, variant, metric, unit, bucket_start,
                       resolution_seconds, sample_count, value_sum, value_min,
                       value_max, last_value, last_observed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(node_num, observer_id, variant, metric, bucket_start, resolution_seconds)
                    DO UPDATE SET unit=excluded.unit, sample_count=excluded.sample_count,
                      value_sum=excluded.value_sum, value_min=excluded.value_min,
                      value_max=excluded.value_max, last_value=excluded.last_value,
                      last_observed_at=excluded.last_observed_at
                    """,
                    (node_num, observer_id, variant, metric, registry[metric][1], bucket, resolution,
                     aggregate["count"], aggregate["sum"], aggregate["min"], aggregate["max"], aggregate["last"], aggregate["last_at"]),
                )
            for (node_num, observer_id, variant, metric), value in latest.items():
                self.connection.execute(
                    """
                    INSERT INTO telemetry_latest
                      (node_num, observer_id, variant, metric, value, observed_at, source, unit)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(node_num, observer_id, variant, metric)
                    DO UPDATE SET value=excluded.value, observed_at=excluded.observed_at,
                      source=excluded.source, unit=excluded.unit
                    WHERE excluded.observed_at >= telemetry_latest.observed_at
                    """,
                    (node_num, observer_id, variant, metric, value["value"], value["observed_at"], value["source"], value["unit"]),
                )
            self.connection.commit()
        return {"start": start, "end": end, "resolution_seconds": resolution_seconds, "samples": len(rows), "rollups": len(aggregates), "latest": len(latest)}

    def _ingest_node_info(self, event: dict[str, Any]) -> None:
        node_info = event.get("node_info")
        device_metadata = event.get("device_metadata")
        node_num = event.get("from_node")
        if not isinstance(node_num, int) or not (
            isinstance(node_info, dict) or isinstance(device_metadata, dict)
        ):
            return
        node_info = node_info if isinstance(node_info, dict) else {}
        device_metadata = device_metadata if isinstance(device_metadata, dict) else {}
        self.connection.execute(
            """
            INSERT INTO node_metadata
                (node_num, node_id, long_name, short_name, hardware_model, role,
                 firmware_version, device_state_version, has_wifi, has_bluetooth,
                 has_ethernet, has_remote_hardware, has_pki, is_licensed,
                 is_unmessagable, updated_at, observer_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(node_num) DO UPDATE SET
                node_id=coalesce(excluded.node_id, node_metadata.node_id),
                long_name=coalesce(excluded.long_name, node_metadata.long_name),
                short_name=coalesce(excluded.short_name, node_metadata.short_name),
                hardware_model=coalesce(excluded.hardware_model, node_metadata.hardware_model),
                role=coalesce(excluded.role, node_metadata.role),
                firmware_version=coalesce(excluded.firmware_version, node_metadata.firmware_version),
                device_state_version=coalesce(excluded.device_state_version, node_metadata.device_state_version),
                has_wifi=coalesce(excluded.has_wifi, node_metadata.has_wifi),
                has_bluetooth=coalesce(excluded.has_bluetooth, node_metadata.has_bluetooth),
                has_ethernet=coalesce(excluded.has_ethernet, node_metadata.has_ethernet),
                has_remote_hardware=coalesce(excluded.has_remote_hardware, node_metadata.has_remote_hardware),
                has_pki=coalesce(excluded.has_pki, node_metadata.has_pki),
                is_licensed=coalesce(excluded.is_licensed, node_metadata.is_licensed),
                is_unmessagable=coalesce(excluded.is_unmessagable, node_metadata.is_unmessagable),
                updated_at=excluded.updated_at,
                observer_id=excluded.observer_id
            WHERE excluded.updated_at >= node_metadata.updated_at
            """,
            (
                node_num,
                node_info.get("node_id"),
                node_info.get("long_name"),
                node_info.get("short_name"),
                device_metadata.get("hardware_model") or node_info.get("hardware_model"),
                device_metadata.get("role") or node_info.get("role"),
                device_metadata.get("firmware_version") or None,
                device_metadata.get("device_state_version"),
                device_metadata.get("has_wifi"),
                device_metadata.get("has_bluetooth"),
                device_metadata.get("has_ethernet"),
                device_metadata.get("has_remote_hardware"),
                device_metadata.get("has_pki"),
                node_info.get("is_licensed"),
                node_info.get("is_unmessagable"),
                event["observed_at"],
                event["observer_id"],
            ),
        )

    def stats(self) -> dict[str, int]:
        with self.lock:
            result: dict[str, int] = {}
            for table in ("transmissions", "observations", "events", "positions"):
                result[table] = self.connection.execute(f"SELECT count(*) FROM {table}").fetchone()[
                    0
                ]
            result["observers"] = self.connection.execute(
                "SELECT count(DISTINCT observer_id) FROM observations"
            ).fetchone()[0]
            result["rf_observations"] = result["observations"]
            # The exact event-type scan dominates this endpoint on production data. It is a
            # dashboard summary, so retain fresh table counts while briefly reusing this one
            # expensive aggregate.
            now = time.monotonic()
            if self._mqtt_packet_count is None or now - self._mqtt_packet_count[0] >= 30:
                count = self.connection.execute(
                    "SELECT count(*) FROM events WHERE event_type='network_packet'"
                ).fetchone()[0]
                self._mqtt_packet_count = (now, count)
            result["mqtt_packets"] = self._mqtt_packet_count[1]
            result["positioned_nodes"] = self.connection.execute(
                "SELECT count(DISTINCT node_num) FROM positions"
            ).fetchone()[0]
            return result

    def list_activity(self, limit: int = 100) -> list[dict[str, Any]]:
        """Return recent normalized events, including RF observations, newest first."""
        with self.read_connection() as connection:
            rows = connection.execute(
                """
                SELECT observed_at, raw_event FROM (
                    SELECT observed_at, raw_event FROM events
                    WHERE coalesce(json_extract(raw_event, '$.historical_replay'), 0)=0
                      AND coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                    UNION ALL
                    SELECT observed_at, raw_event FROM observations
                    WHERE coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                ) ORDER BY observed_at DESC LIMIT ?
                """,
                (limit,),
            )
            return [json.loads(row["raw_event"]) for row in rows]

    def activity_timeline(self, minutes: int = 15) -> dict[str, Any]:
        """Return complete minute bins without sending every event to the browser."""
        end = datetime.now(timezone.utc)
        minute_start = end.replace(second=0, microsecond=0) - timedelta(minutes=minutes - 1)
        start = minute_start
        cutoff = start.isoformat().replace("+00:00", "Z")
        with self.read_connection() as connection:
            rows = connection.execute(
                """
                SELECT minute, source, count(*) AS event_count FROM (
                    SELECT strftime('%Y-%m-%dT%H:%M:00Z', observed_at) AS minute,
                           json_extract(raw_event, '$.source') AS source
                    FROM events WHERE observed_at>=?
                      AND coalesce(json_extract(raw_event, '$.historical_replay'), 0)=0
                      AND coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                    UNION ALL
                    SELECT strftime('%Y-%m-%dT%H:%M:00Z', observed_at) AS minute,
                           source
                    FROM observations WHERE observed_at>=?
                      AND coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                ) GROUP BY minute, source
                """,
                (cutoff, cutoff),
            ).fetchall()
        bins = [
            {
                "start": (minute_start + timedelta(minutes=index))
                .isoformat()
                .replace("+00:00", "Z"),
                "rf": 0,
                "mqtt": 0,
                "other": 0,
            }
            for index in range(minutes)
        ]
        for row in rows:
            if not row["minute"]:
                continue
            timestamp = datetime.fromisoformat(row["minute"].replace("Z", "+00:00"))
            index = int((timestamp - minute_start).total_seconds() // 60)
            if not 0 <= index < minutes:
                continue
            key = (
                "rf"
                if row["source"] == "RF_OBSERVED"
                else "mqtt"
                if row["source"] == "MQTT_NETWORK"
                else "other"
            )
            bins[index][key] += int(row["event_count"])
        return {
            "start": start.isoformat().replace("+00:00", "Z"),
            "end": end.isoformat().replace("+00:00", "Z"),
            "bins": bins,
        }

    def list_transmissions(
        self, limit: int = 100, before: str | None = None
    ) -> list[dict[str, Any]]:
        with self.read_connection() as connection:
            recent_where = " WHERE last_seen < ?" if before else ""
            query = f"""
                WITH recent AS (
                    SELECT * FROM transmissions{recent_where}
                    ORDER BY last_seen DESC LIMIT ?
                )
                SELECT r.*, count(o.event_id) AS observation_count,
                       count(DISTINCT o.observer_id) AS observer_count
                FROM recent r LEFT JOIN observations o ON o.transmission_id=r.id
                GROUP BY r.id ORDER BY r.last_seen DESC
            """
            params: list[Any] = []
            if before:
                params.append(before)
            params.append(limit)
            return [dict(row) for row in connection.execute(query, params)]

    def get_transmission(self, transmission_id: int) -> dict[str, Any] | None:
        with self.lock:
            row = self.connection.execute(
                "SELECT * FROM transmissions WHERE id=?", (transmission_id,)
            ).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["observations"] = [
                dict(value)
                for value in self.connection.execute(
                    """
                    SELECT event_id, observer_id, observer_node_num, observed_at, rx_rssi,
                           rx_snr, hop_start, hop_limit, source
                    FROM observations WHERE transmission_id=? ORDER BY observed_at
                    """,
                    (transmission_id,),
                )
            ]
            return result

    def list_observations(
        self, limit: int = 100, observer_id: str | None = None, before: str | None = None
    ) -> list[dict[str, Any]]:
        with self.read_connection() as connection:
            conditions: list[str] = []
            params: list[Any] = []
            if observer_id:
                conditions.append("o.observer_id=?")
                params.append(observer_id)
            if before:
                conditions.append("o.observed_at<?")
                params.append(before)
            where = " WHERE " + " AND ".join(conditions) if conditions else ""
            params.append(limit)
            return [
                dict(row)
                for row in connection.execute(
                    f"""
                SELECT o.event_id, o.transmission_id, o.observer_id, o.observer_node_num,
                       o.observed_at, o.rx_rssi, o.rx_snr, o.hop_start, o.hop_limit,
                       t.packet_id, t.from_node, t.to_node, t.portnum, t.encrypted
                FROM observations o JOIN transmissions t ON t.id=o.transmission_id
                {where} ORDER BY o.observed_at DESC LIMIT ?
                """,
                    params,
                )
            ]

    def list_observers(self) -> list[dict[str, Any]]:
        with self.read_connection() as connection:
            return [
                dict(row)
                for row in connection.execute(
                    """
                SELECT r.*, m.node_id, m.long_name, m.short_name, m.hardware_model, m.role
                       ,p.latitude, p.longitude, p.observed_at AS position_observed_at
                FROM (
                    SELECT o.observer_id,
                           (SELECT latest.observer_node_num FROM observations latest
                            WHERE latest.observer_id=o.observer_id
                            ORDER BY latest.observed_at DESC LIMIT 1) AS observer_node_num,
                           count(*) AS observation_count,
                           count(DISTINCT transmission_id) AS transmission_count,
                           min(observed_at) AS first_observed_at,
                           max(observed_at) AS last_observed_at,
                           round(avg(rx_rssi), 2) AS average_rssi,
                           round(avg(rx_snr), 2) AS average_snr
                    FROM observations o GROUP BY o.observer_id
                ) r
                LEFT JOIN node_metadata m ON m.node_num=r.observer_node_num
                LEFT JOIN positions p ON p.event_id=(
                    SELECT latest_position.event_id FROM positions latest_position
                    WHERE latest_position.node_num=r.observer_node_num
                    ORDER BY latest_position.observed_at DESC LIMIT 1
                )
                ORDER BY r.observer_id
                """
                )
            ]

    def list_observer_health(self) -> list[dict[str, Any]]:
        """Return the latest collector heartbeat and RF activity for each observer."""
        with self.read_connection() as connection:
            rows = connection.execute(
                """
                SELECT e.observer_id, e.observed_at AS last_heartbeat,
                       coalesce(e.received_at, e.observed_at) AS last_heartbeat_received_at,
                       json_extract(e.raw_event, '$.observer_node_num') AS observer_node_num,
                       json_extract(e.raw_event, '$.mux_connected') AS mux_connected,
                       json_extract(e.raw_event, '$.delivery_queue_depth') AS delivery_queue_depth,
                       json_extract(e.raw_event, '$.collector_uptime_seconds') AS collector_uptime_seconds,
                       json_extract(e.raw_event, '$.mux_frames') AS mux_frames,
                       json_extract(e.raw_event, '$.connection_epoch') AS connection_epoch,
                       (SELECT max(o.observed_at) FROM observations o
                        WHERE o.observer_id=e.observer_id
                          AND coalesce(json_extract(o.raw_event,
                              '$.repeat_observation'), 0)=0) AS last_rf_observation,
                       (SELECT count(*) FROM events errors
                        WHERE errors.observer_id=e.observer_id
                          AND errors.event_type='observer_connection_error'
                          AND errors.observed_at>=strftime(
                              '%Y-%m-%dT%H:%M:%fZ', 'now', '-24 hours'
                          )) AS errors_24h
                FROM events e
                JOIN (
                    SELECT observer_id, max(received_at) AS latest
                    FROM events
                    WHERE event_type='collector_heartbeat' AND received_at IS NOT NULL
                    GROUP BY observer_id
                    UNION ALL
                    SELECT legacy.observer_id, max(legacy.observed_at) AS latest
                    FROM events legacy
                    WHERE legacy.event_type='collector_heartbeat'
                      AND legacy.received_at IS NULL
                      AND NOT EXISTS (
                          SELECT 1 FROM events current
                          WHERE current.event_type='collector_heartbeat'
                            AND current.observer_id=legacy.observer_id
                            AND current.received_at IS NOT NULL
                      )
                    GROUP BY legacy.observer_id
                ) newest ON newest.observer_id=e.observer_id
                    AND ((e.received_at IS NOT NULL AND newest.latest=e.received_at)
                         OR (e.received_at IS NULL AND newest.latest=e.observed_at))
                WHERE e.event_type='collector_heartbeat'
                ORDER BY e.observer_id
                """
            )
            return [dict(row) for row in rows]

    def list_positions(
        self, limit: int = 500, node_num: int | None = None, before: str | None = None
    ) -> list[dict[str, Any]]:
        with self.read_connection() as connection:
            conditions: list[str] = []
            params: list[Any] = []
            if node_num is not None:
                conditions.append("node_num=?")
                params.append(node_num)
            if before:
                conditions.append("observed_at<?")
                params.append(before)
            where = " WHERE " + " AND ".join(conditions) if conditions else ""
            params.append(limit)
            return [
                dict(row)
                for row in connection.execute(
                    f"SELECT * FROM positions{where} ORDER BY observed_at DESC LIMIT ?",
                    params,
                )
            ]

    def list_rf_measurements(self, limit: int = 5000) -> list[dict[str, Any]]:
        with self.lock:
            return [
                dict(row)
                for row in self.connection.execute(
                    """
                SELECT r.*,
                       json_extract(o.raw_event, '$.packet_id') AS packet_id,
                       receiver.latitude AS receiver_latitude,
                       receiver.longitude AS receiver_longitude,
                       receiver.observed_at AS receiver_position_observed_at
                FROM rf_measurements r
                LEFT JOIN observations o ON o.event_id=r.event_id
                LEFT JOIN positions receiver ON receiver.event_id=(
                    SELECT p.event_id FROM positions p
                    WHERE p.node_num=r.receiver_node AND p.observed_at<=r.observed_at
                    ORDER BY p.observed_at DESC LIMIT 1
                )
                ORDER BY r.observed_at DESC LIMIT ?
                """,
                    (limit,),
                )
            ]

    def list_reachability_evidence(self, limit: int = 20000) -> list[dict[str, Any]]:
        """Return RF observations with the sender position known at reception time."""
        query = """
            SELECT o.event_id, o.observer_id, o.observer_node_num, o.observed_at,
                   o.rx_rssi, o.rx_snr, o.hop_start, o.hop_limit,
                   t.packet_id, t.from_node AS transmitter_node,
                   p.latitude, p.longitude, p.observed_at AS position_observed_at
            FROM observations o
            JOIN transmissions t ON t.id=o.transmission_id
            JOIN positions p ON p.event_id=(
                SELECT latest.event_id FROM positions latest
                WHERE latest.node_num=t.from_node AND latest.observed_at<=o.observed_at
                ORDER BY latest.observed_at DESC LIMIT 1
            )
            WHERE o.source='RF_OBSERVED'
              AND coalesce(json_extract(o.raw_event, '$.repeat_observation'), 0)=0
            ORDER BY o.observed_at DESC LIMIT ?
        """
        started = time.monotonic()
        path = str(self.database_path)
        independent = path != ":memory:" and not path.startswith("file:")
        if independent:
            uri = Path(path).resolve().as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=5)
            try:
                connection.row_factory = sqlite3.Row
                raw_rows = connection.execute(query, (limit,)).fetchall()
            finally:
                connection.close()
        else:
            # In-memory and caller-managed URI databases cannot be reopened safely.
            with self.lock:
                raw_rows = self.connection.execute(query, (limit,)).fetchall()
        queried = time.monotonic()
        rows = [dict(row) for row in raw_rows]
        materialized = time.monotonic()
        self._log_read_timing(
            "reachability_evidence",
            queried - started,
            materialized - queried,
            len(rows),
        )
        return rows

    def list_neighbor_measurements(self, limit: int = 2000) -> list[dict[str, Any]]:
        with self.lock:
            return [
                dict(row)
                for row in self.connection.execute(
                    """
                SELECT n.*,
                       tx.latitude, tx.longitude, tx.observed_at AS position_observed_at,
                       rx.latitude AS receiver_latitude, rx.longitude AS receiver_longitude,
                       rx.observed_at AS receiver_position_observed_at
                FROM neighbor_links n
                JOIN positions tx ON tx.event_id=(
                    SELECT p.event_id FROM positions p WHERE p.node_num=n.neighbor_node
                    AND p.observed_at<=n.observed_at ORDER BY p.observed_at DESC LIMIT 1)
                JOIN positions rx ON rx.event_id=(
                    SELECT p.event_id FROM positions p WHERE p.node_num=n.reporter_node
                    AND p.observed_at<=n.observed_at ORDER BY p.observed_at DESC LIMIT 1)
                ORDER BY n.observed_at DESC LIMIT ?
                """,
                    (limit,),
                )
            ]

    def list_nodes(self, limit: int = 500) -> list[dict[str, Any]]:
        """Return the latest truthful position for each node."""
        with self.read_connection() as connection:
            return [
                dict(row)
                for row in connection.execute(
                    """
                SELECT p.*, m.long_name, m.short_name, m.hardware_model, m.role,
                       CASE WHEN p.source='RF_OBSERVED' AND p.observer_id LIKE 'MQTT:%'
                            THEN 'REMOTE_GATEWAY_RF' ELSE p.source END AS map_source
                FROM positions p
                JOIN (
                    SELECT node_num, max(observed_at) AS latest
                    FROM positions GROUP BY node_num
                ) newest ON newest.node_num=p.node_num AND newest.latest=p.observed_at
                LEFT JOIN node_metadata m ON m.node_num=p.node_num
                ORDER BY p.observed_at DESC LIMIT ?
                """,
                    (limit,),
                )
            ]

    def list_node_summaries(self, limit: int = 5000) -> list[dict[str, Any]]:
        """Return one row per known node, ordered by its latest accepted evidence."""
        with self.read_connection() as connection:
            return [
                dict(row)
                for row in connection.execute(
                    """
                SELECT s.*, m.node_id, m.long_name, m.short_name, m.hardware_model, m.role,
                       m.firmware_version, m.device_state_version, m.has_wifi,
                       m.has_bluetooth, m.has_ethernet, m.has_remote_hardware,
                       m.has_pki, m.is_licensed, m.is_unmessagable,
                       m.updated_at AS identity_updated_at,
                       p.latitude, p.longitude, p.altitude,
                       p.observed_at AS position_observed_at,
                       CASE WHEN p.event_id IS NULL THEN 0 ELSE 1 END AS positioned,
                       CASE WHEN s.rf_observations>0 THEN 'RF_OBSERVED'
                            WHEN s.remote_rf_observations>0 THEN 'REMOTE_GATEWAY_RF'
                            WHEN s.mqtt_observations>0 THEN 'MQTT_NETWORK'
                            ELSE s.last_source END AS display_provenance
                FROM node_summaries s
                LEFT JOIN node_metadata m ON m.node_num=s.node_num
                LEFT JOIN positions p ON p.event_id=(
                    SELECT latest.event_id FROM positions latest
                    WHERE latest.node_num=s.node_num
                    ORDER BY latest.observed_at DESC LIMIT 1
                )
                ORDER BY s.last_heard DESC LIMIT ?
                """,
                    (limit,),
                )
            ]

    def get_node_summary(self, node_num: int) -> dict[str, Any] | None:
        with self.read_connection() as connection:
            row = connection.execute(
                """
                SELECT s.*, m.node_id, m.long_name, m.short_name, m.hardware_model, m.role,
                       m.firmware_version, m.device_state_version, m.has_wifi,
                       m.has_bluetooth, m.has_ethernet, m.has_remote_hardware,
                       m.has_pki, m.is_licensed, m.is_unmessagable,
                       p.latitude, p.longitude, p.altitude,
                       p.observed_at AS position_observed_at,
                       CASE WHEN p.event_id IS NULL THEN 0 ELSE 1 END AS positioned,
                       CASE WHEN s.rf_observations>0 THEN 'RF_OBSERVED'
                            WHEN s.remote_rf_observations>0 THEN 'REMOTE_GATEWAY_RF'
                            WHEN s.mqtt_observations>0 THEN 'MQTT_NETWORK'
                            ELSE s.last_source END AS display_provenance
                FROM node_summaries s
                LEFT JOIN node_metadata m ON m.node_num=s.node_num
                LEFT JOIN positions p ON p.event_id=(
                    SELECT latest.event_id FROM positions latest
                    WHERE latest.node_num=s.node_num
                    ORDER BY latest.observed_at DESC LIMIT 1
                )
                WHERE s.node_num=?
                """,
                (node_num,),
            ).fetchone()
            return dict(row) if row else None

    @staticmethod
    def _rf_evidence_path(event: dict[str, Any], observer_id: str) -> str:
        if event.get("source") == "RF_OBSERVED" and observer_id.startswith("MQTT:"):
            return "REMOTE_GATEWAY_RF_VIA_MQTT"
        if event.get("source") == "RF_OBSERVED":
            return "LOCAL_RF_GATEWAY"
        return str(event.get("source") or "UNKNOWN")

    def _rf_evidence_record(
        self,
        connection: sqlite3.Connection,
        row: sqlite3.Row | None,
        node_num: int,
        direction: str,
    ) -> dict[str, Any] | None:
        if row is None:
            return None
        event = json.loads(row["raw_event"])
        transmission_id = row["transmission_id"]
        gateway_rows = connection.execute(
            """
            SELECT observer_id, observer_node_num, observed_at, rx_rssi, rx_snr,
                   source, raw_event
            FROM observations
            WHERE transmission_id=? AND source='RF_OBSERVED'
            ORDER BY observed_at, rowid
            """,
            (transmission_id,),
        ).fetchall()
        gateway_observations = []
        seen_gateways: set[str] = set()
        for gateway in gateway_rows:
            gateway_event = json.loads(gateway["raw_event"])
            gateway_id = str(gateway["observer_id"])
            if gateway_id in seen_gateways:
                continue
            seen_gateways.add(gateway_id)
            gateway_observations.append(
                {
                    "observer_id": gateway_id,
                    "observer_node_num": gateway["observer_node_num"],
                    "observed_at": gateway["observed_at"],
                    "rx_rssi": gateway["rx_rssi"],
                    "rx_snr": gateway["rx_snr"],
                    "via_mqtt": gateway_id.startswith("MQTT:"),
                    "mqtt_gateway_id": gateway_event.get("mqtt_gateway_id"),
                }
            )
        capture_counts = connection.execute(
            """
            SELECT count(*) AS captures,
                   sum(CASE WHEN coalesce(json_extract(raw_event,
                       '$.repeat_observation'), 0)=0 THEN 1 ELSE 0 END) AS unique_captures,
                   sum(CASE WHEN coalesce(json_extract(raw_event,
                       '$.repeat_observation'), 0)=1 THEN 1 ELSE 0 END) AS duplicate_captures,
                   count(DISTINCT observer_id) AS observer_count
            FROM observations WHERE transmission_id=?
            """,
            (transmission_id,),
        ).fetchone()
        observer_id = str(row["observer_id"])
        repeat_observation = bool(event.get("repeat_observation"))
        other_gateway_observations = [
            item for item in gateway_observations
            if item["observer_node_num"] != node_num
        ]
        return {
            "event_id": event.get("event_id"),
            "direction": direction,
            "observed_at": row["observed_at"],
            "packet_id": event.get("packet_id"),
            "from_node": event.get("from_node"),
            "to_node": event.get("to_node"),
            "portnum": event.get("portnum"),
            "observer_id": observer_id,
            "observer_node_num": row["observer_node_num"],
            "source": event.get("source", row["source"]),
            "transport_source": event.get("transport_source"),
            "mqtt_classification": event.get("mqtt_classification"),
            "mqtt_gateway_id": event.get("mqtt_gateway_id"),
            "evidence_path": self._rf_evidence_path(event, observer_id),
            "rx_rssi": row["rx_rssi"],
            "rx_snr": row["rx_snr"],
            "hop_start": row["hop_start"],
            "hop_limit": row["hop_limit"],
            "telemetry": event.get("telemetry"),
            "repeat_observation": repeat_observation,
            "capture_status": "DUPLICATE" if repeat_observation else "UNIQUE",
            "delivery_confirmed": False,
            "packet_first_observed_at": row["first_seen"],
            "packet_last_observed_at": row["last_seen"],
            "capture_count": int(capture_counts["captures"] or 0),
            "unique_capture_count": int(capture_counts["unique_captures"] or 0),
            "duplicate_capture_count": int(capture_counts["duplicate_captures"] or 0),
            "gateway_count": len(gateway_observations),
            "gateway_heard": bool(gateway_observations),
            "other_gateway_count": len(other_gateway_observations),
            "other_gateway_heard": bool(other_gateway_observations),
            "gateway_observations": gateway_observations,
        }

    def get_node_detail(self, node_num: int) -> dict[str, Any] | None:
        """Return a node summary with separated, truthful RF evidence states."""
        summary = self.get_node_summary(node_num)
        if summary is None:
            return None
        started = time.monotonic()
        with self.read_connection() as connection:
            last_rf_rows = connection.execute(
                """
                SELECT o.*, t.first_seen, t.last_seen
                FROM observations o JOIN transmissions t ON t.id=o.transmission_id
                WHERE o.source='RF_OBSERVED'
                  AND coalesce(json_extract(o.raw_event, '$.repeat_observation'), 0)=0
                  AND (json_extract(o.raw_event, '$.from_node')=?
                    OR json_extract(o.raw_event, '$.to_node')=?)
                ORDER BY o.observed_at DESC, o.rowid DESC
                LIMIT 1
                """,
                (node_num, node_num),
            ).fetchone()
            transmission_row = connection.execute(
                """
                SELECT o.*, t.first_seen, t.last_seen
                FROM observations o JOIN transmissions t ON t.id=o.transmission_id
                WHERE o.source='RF_OBSERVED'
                  AND coalesce(json_extract(o.raw_event, '$.repeat_observation'), 0)=0
                  AND json_extract(o.raw_event, '$.from_node')=?
                ORDER BY o.observed_at DESC, o.rowid DESC LIMIT 1
                """,
                (node_num,),
            ).fetchone()
            addressed_row = connection.execute(
                """
                SELECT o.*, t.first_seen, t.last_seen
                FROM observations o JOIN transmissions t ON t.id=o.transmission_id
                WHERE o.source='RF_OBSERVED'
                  AND coalesce(json_extract(o.raw_event, '$.repeat_observation'), 0)=0
                  AND json_extract(o.raw_event, '$.to_node')=?
                  AND coalesce(json_extract(o.raw_event, '$.from_node'), -1)<>?
                ORDER BY o.observed_at DESC, o.rowid DESC LIMIT 1
                """,
                (node_num, node_num),
            ).fetchone()
            latest_capture_row = connection.execute(
                """
                SELECT o.*, t.first_seen, t.last_seen
                FROM observations o JOIN transmissions t ON t.id=o.transmission_id
                WHERE o.source='RF_OBSERVED'
                  AND (json_extract(o.raw_event, '$.from_node')=?
                    OR json_extract(o.raw_event, '$.to_node')=?)
                ORDER BY o.observed_at DESC, o.rowid DESC LIMIT 1
                """,
                (node_num, node_num),
            ).fetchone()
            heard_rows = connection.execute(
                """
                SELECT o.observer_id, o.observer_node_num,
                       max(o.observed_at) AS last_observed_at,
                       count(*) AS observation_count,
                       round(avg(o.rx_rssi), 1) AS average_rssi,
                       round(avg(o.rx_snr), 1) AS average_snr,
                       max(o.rx_rssi) AS best_rssi,
                       (SELECT max(0, coalesce(latest.hop_start, 0) - coalesce(latest.hop_limit, 0))
                        FROM observations latest
                        WHERE latest.observer_id=o.observer_id
                          AND json_extract(latest.raw_event, '$.from_node')=?
                        ORDER BY latest.observed_at DESC LIMIT 1) AS latest_hops,
                       m.node_id, m.short_name, m.long_name
                FROM observations o
                LEFT JOIN node_metadata m ON m.node_num=o.observer_node_num
                WHERE o.source='RF_OBSERVED'
                  AND coalesce(json_extract(o.raw_event, '$.repeat_observation'), 0)=0
                  AND json_extract(o.raw_event, '$.from_node')=?
                GROUP BY o.observer_id, o.observer_node_num
                ORDER BY last_observed_at DESC
                LIMIT 50
                """,
                (node_num, node_num),
            ).fetchall()
            last_unique_packet = self._rf_evidence_record(
                connection, last_rf_rows, node_num,
                "outgoing" if last_rf_rows and json.loads(last_rf_rows["raw_event"]).get("from_node") == node_num else "addressed",
            )
            last_unique_transmission = self._rf_evidence_record(
                connection, transmission_row, node_num, "outgoing"
            )
            last_addressed_packet = self._rf_evidence_record(
                connection, addressed_row, node_num, "addressed"
            )
            latest_rf_capture = self._rf_evidence_record(
                connection,
                latest_capture_row,
                node_num,
                "outgoing" if latest_capture_row and json.loads(latest_capture_row["raw_event"]).get("from_node") == node_num else "addressed",
            )
        queried = time.monotonic()
        heard = [dict(row) for row in heard_rows]
        last_rf = last_unique_packet["observed_at"] if last_unique_packet else None
        last_rf_direction = last_unique_packet["direction"] if last_unique_packet else None
        materialized = time.monotonic()
        self._log_read_timing(
            "node_detail",
            queried - started,
            materialized - queried,
            len(heard),
        )
        return {
            **summary,
            "last_any_seen": summary["last_heard"],
            "last_rf_seen": last_rf,
            "last_rf_direction": last_rf_direction,
            "rf_evidence": {
                "last_unique_packet": last_unique_packet,
                "last_unique_transmission": last_unique_transmission,
                "last_addressed_packet": last_addressed_packet,
                "latest_rf_capture": latest_rf_capture,
            },
            "recently_heard_by": heard,
        }

    def quality_metrics(self, hours: float | None = None) -> dict[str, Any]:
        """Summarize logical packets and gateway observations for an optional window."""
        day_cutoff = (
            datetime.fromtimestamp(
                datetime.now(timezone.utc).timestamp() - hours * 3600, timezone.utc
            )
            .isoformat()
            .replace("+00:00", "Z")
            if hours is not None
            else "0000-01-01T00:00:00Z"
        )
        with self.read_connection() as connection:
            packet_rows = connection.execute(
                """
                SELECT json_extract(raw_event, '$.from_node') AS sender,
                       json_extract(raw_event, '$.packet_id') AS packet_id,
                       json_extract(raw_event, '$.source') AS source,
                       json_extract(raw_event, '$.portnum') AS portnum,
                       json_extract(raw_event, '$.transport_source') AS transport_source,
                       json_extract(raw_event, '$.encrypted') AS encrypted,
                       observer_id, observed_at
                FROM observations
                WHERE observed_at>=?
                  AND json_extract(raw_event, '$.packet_id') IS NOT NULL
                  AND json_extract(raw_event, '$.from_node') IS NOT NULL
                UNION ALL
                SELECT json_extract(raw_event, '$.from_node'),
                       json_extract(raw_event, '$.packet_id'),
                       json_extract(raw_event, '$.source'),
                       json_extract(raw_event, '$.portnum'),
                       json_extract(raw_event, '$.transport_source'),
                       json_extract(raw_event, '$.encrypted'),
                       observer_id, observed_at
                FROM events
                WHERE observed_at>=?
                  AND event_type='network_packet'
                  AND json_extract(raw_event, '$.packet_id') IS NOT NULL
                  AND json_extract(raw_event, '$.from_node') IS NOT NULL
                """,
                (day_cutoff, day_cutoff),
            ).fetchall()
            connection_errors = connection.execute(
                """SELECT count(*) FROM events
                   WHERE observed_at>=? AND event_type='observer_connection_error'""",
                (day_cutoff,),
            ).fetchone()[0]

        packets: dict[tuple[int, int], list[sqlite3.Row]] = {}
        for row in packet_rows:
            key = (int(row["sender"]), int(row["packet_id"]))
            packets.setdefault(key, []).append(row)
        rf_unique = mqtt_unique = 0
        portnums: dict[str, int] = {}
        active_gateways: set[str] = set()
        mqtt_decodable = mqtt_encrypted_unknown = 0
        cutoff = datetime.now(timezone.utc).timestamp() - 3600
        for observations in packets.values():
            rf_wins = any(row["source"] == "RF_OBSERVED" for row in observations)
            if rf_wins:
                rf_unique += 1
            elif any(row["source"] == "MQTT_NETWORK" for row in observations):
                mqtt_unique += 1
            portnum = next((row["portnum"] for row in observations if row["portnum"]), "UNKNOWN")
            portnums[str(portnum)] = portnums.get(str(portnum), 0) + 1
            for row in observations:
                if row["transport_source"] != "LZ_MQTT":
                    continue
                if bool(row["encrypted"]):
                    mqtt_encrypted_unknown += 1
                else:
                    mqtt_decodable += 1
                observed = datetime.fromisoformat(str(row["observed_at"]).replace("Z", "+00:00"))
                if observed.timestamp() >= cutoff:
                    active_gateways.add(str(row["observer_id"]))
        total_observations = len(packet_rows)
        unique_packets = len(packets)
        return {
            "unique_packets": unique_packets,
            "repeated_observations": max(0, total_observations - unique_packets),
            "total_packet_observations": total_observations,
            "rf_unique_packets": rf_unique,
            "mqtt_unique_packets": mqtt_unique,
            "active_gateways_1h": len(active_gateways),
            "mqtt_decodable": mqtt_decodable,
            "mqtt_encrypted_unknown": mqtt_encrypted_unknown,
            "decrypt_success_percent": round(
                100 * mqtt_decodable / max(1, mqtt_decodable + mqtt_encrypted_unknown), 1
            ),
            "collector_errors": int(connection_errors),
            "packet_types": dict(sorted(portnums.items(), key=lambda item: item[1], reverse=True)),
            "deduplication_rule": "sender+packet_id; RF_OBSERVED wins provenance",
        }

    def _quality_packet_events(
        self,
        hours: float | None = None,
        connection: sqlite3.Connection | None = None,
    ) -> list[dict[str, Any]]:
        if connection is None:
            with self.read_connection() as reader:
                return self._quality_packet_events(hours, reader)
        conditions = ""
        params: list[Any] = []
        if hours is not None:
            cutoff = datetime.now(timezone.utc).timestamp() - hours * 3600
            cutoff_text = (
                datetime.fromtimestamp(cutoff, timezone.utc).isoformat().replace("+00:00", "Z")
            )
            conditions = " AND observed_at>=?"
            params.append(cutoff_text)
        rows = connection.execute(
            f"""
            SELECT raw_event FROM observations
            WHERE json_extract(raw_event, '$.packet_id') IS NOT NULL
              AND json_extract(raw_event, '$.from_node') IS NOT NULL {conditions}
            UNION ALL
            SELECT raw_event FROM events
            WHERE event_type='network_packet'
              AND json_extract(raw_event, '$.packet_id') IS NOT NULL
              AND json_extract(raw_event, '$.from_node') IS NOT NULL {conditions}
            """,
            params + params,
        )
        return [json.loads(row["raw_event"]) for row in rows]

    @staticmethod
    def _logical_packet_summary(group: list[dict[str, Any]]) -> dict[str, Any]:
        ordered = sorted(group, key=lambda event: event["observed_at"])
        preferred = next(
            (event for event in ordered if event.get("source") == "RF_OBSERVED"), ordered[0]
        )
        gateways = {event.get("observer_id") for event in group if event.get("observer_id")}
        rf_observations = sum(event.get("source") == "RF_OBSERVED" for event in group)
        mqtt_observations = sum(event.get("source") == "MQTT_NETWORK" for event in group)
        destinations = {event.get("to_node") for event in group if event.get("to_node") is not None}
        portnums = {event.get("portnum") for event in group if event.get("portnum")}
        resolved_destination = preferred.get("to_node")
        if resolved_destination is None:
            resolved_destination = next((value for value in destinations), None)
        resolved_portnum = preferred.get("portnum") or next(
            (event.get("portnum") for event in ordered if event.get("portnum")), "UNKNOWN"
        )
        decodable = sum(
            event.get("transport_source") == "LZ_MQTT" and not bool(event.get("encrypted"))
            for event in group
        )
        encrypted_unknown = sum(
            event.get("transport_source") == "LZ_MQTT" and bool(event.get("encrypted"))
            for event in group
        )
        return {
            "sender": preferred["from_node"],
            "packet_id": preferred["packet_id"],
            "to_node": resolved_destination,
            "portnum": resolved_portnum,
            "first_observed_at": ordered[0]["observed_at"],
            "last_observed_at": ordered[-1]["observed_at"],
            "provenance": "RF_OBSERVED"
            if rf_observations
            else "MQTT_NETWORK"
            if mqtt_observations
            else preferred.get("source", "UNKNOWN"),
            "observation_count": len(group),
            "repeat_count": max(0, len(group) - 1),
            "gateway_count": len(gateways),
            "rf_observations": rf_observations,
            "mqtt_observations": mqtt_observations,
            "decodable_observations": decodable,
            "encrypted_unknown_observations": encrypted_unknown,
            "conflicting_destination": len(destinations) > 1,
            "conflicting_portnum": len(portnums) > 1,
        }

    def list_logical_packets(self, limit: int = 100, hours: float = 24) -> list[dict[str, Any]]:
        cutoff = datetime.fromtimestamp(
            datetime.now(timezone.utc).timestamp() - hours * 3600, timezone.utc
        ).isoformat().replace("+00:00", "Z")
        started = time.monotonic()
        with self.read_connection() as connection:
            keys = connection.execute(
                """
                WITH packet_events AS (
                    SELECT json_extract(raw_event, '$.from_node') AS sender,
                           json_extract(raw_event, '$.packet_id') AS packet_id,
                           observed_at
                    FROM observations
                    WHERE observed_at>=?
                      AND json_extract(raw_event, '$.packet_id') IS NOT NULL
                      AND json_extract(raw_event, '$.from_node') IS NOT NULL
                    UNION ALL
                    SELECT json_extract(raw_event, '$.from_node'),
                           json_extract(raw_event, '$.packet_id'), observed_at
                    FROM events INDEXED BY events_network_packet_time_idx
                    WHERE observed_at>=? AND event_type='network_packet'
                      AND json_extract(raw_event, '$.packet_id') IS NOT NULL
                      AND json_extract(raw_event, '$.from_node') IS NOT NULL
                )
                SELECT sender, packet_id, max(observed_at) AS last_observed_at
                FROM packet_events
                GROUP BY sender, packet_id
                ORDER BY last_observed_at DESC
                LIMIT ?
                """,
                (cutoff, cutoff, limit),
            ).fetchall()
            if not keys:
                return []
            connection.execute(
                "CREATE TEMP TABLE atlas_quality_keys(sender INTEGER, packet_id INTEGER, PRIMARY KEY(sender, packet_id)) WITHOUT ROWID"
            )
            connection.executemany(
                "INSERT INTO atlas_quality_keys(sender, packet_id) VALUES (?, ?)",
                ((row["sender"], row["packet_id"]) for row in keys),
            )
            raw_rows = connection.execute(
                """
                SELECT o.raw_event FROM atlas_quality_keys k
                JOIN observations o
                  ON json_extract(o.raw_event, '$.from_node')=k.sender
                 AND json_extract(o.raw_event, '$.packet_id')=k.packet_id
                WHERE o.observed_at>=?
                UNION ALL
                SELECT e.raw_event FROM atlas_quality_keys k
                JOIN events e
                  ON json_extract(e.raw_event, '$.from_node')=k.sender
                 AND json_extract(e.raw_event, '$.packet_id')=k.packet_id
                WHERE e.observed_at>=? AND e.event_type='network_packet'
                """,
                (cutoff, cutoff),
            ).fetchall()
        queried = time.monotonic()
        events = [json.loads(row["raw_event"]) for row in raw_rows]
        grouped: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for event in events:
            grouped.setdefault((int(event["from_node"]), int(event["packet_id"])), []).append(event)
        summaries = [self._logical_packet_summary(group) for group in grouped.values()]
        summaries.sort(key=lambda item: item["last_observed_at"], reverse=True)
        result = summaries[:limit]
        materialized = time.monotonic()
        self._log_read_timing(
            "quality_packets",
            queried - started,
            materialized - queried,
            len(raw_rows),
        )
        return result

    def get_logical_packet(self, sender: int, packet_id: int) -> dict[str, Any] | None:
        with self.lock:
            rows = self.connection.execute(
                """
                SELECT raw_event FROM observations
                WHERE json_extract(raw_event, '$.from_node')=?
                  AND json_extract(raw_event, '$.packet_id')=?
                UNION ALL
                SELECT raw_event FROM events
                WHERE event_type='network_packet'
                  AND json_extract(raw_event, '$.from_node')=?
                  AND json_extract(raw_event, '$.packet_id')=?
                """,
                (sender, packet_id, sender, packet_id),
            )
            events = [json.loads(row["raw_event"]) for row in rows]
        if not events:
            return None
        summary = self._logical_packet_summary(events)
        summary["observations"] = sorted(events, key=lambda event: event["observed_at"])
        return summary

    def list_gateway_quality(
        self,
        hours: float = 24,
        packet_events: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        with self.read_connection() as connection:
            events = [
                event
                for event in (
                    packet_events
                    if packet_events is not None
                    else self._quality_packet_events(hours, connection)
                )
                if event.get("transport_source") == "LZ_MQTT"
            ]
            metadata = {
                int(row["node_num"]): dict(row)
                for row in connection.execute("SELECT * FROM node_metadata")
            }
            positions = {
                int(row["node_num"]): dict(row)
                for row in connection.execute(
                    """
                    SELECT p.* FROM positions p JOIN (
                        SELECT node_num, max(observed_at) latest FROM positions GROUP BY node_num
                    ) n ON n.node_num=p.node_num AND n.latest=p.observed_at
                    """
                )
            }
        grouped: dict[str, list[dict[str, Any]]] = {}
        for event in events:
            grouped.setdefault(str(event["observer_id"]), []).append(event)
        now = datetime.now(timezone.utc)
        result = []
        for observer_id, group in grouped.items():
            latest = max(group, key=lambda event: event["observed_at"])
            node_num = int(latest["observer_node_num"])
            identity = metadata.get(node_num, {})
            position = positions.get(node_num)
            position_age = None
            if position:
                timestamp = datetime.fromisoformat(position["observed_at"].replace("Z", "+00:00"))
                position_age = max(0, (now - timestamp).total_seconds())
            packet_keys = {(event["from_node"], event["packet_id"]) for event in group}
            direct = [event for event in group if event.get("source") == "RF_OBSERVED"]
            metrics = [event for event in group if event.get("rx_rssi") or event.get("rx_snr")]
            decodable = sum(not bool(event.get("encrypted")) for event in group)
            warnings = []
            if not position:
                warnings.append("MISSING_POSITION")
            elif position_age is not None and position_age > 24 * 3600:
                warnings.append("STALE_POSITION")
            if not identity.get("long_name") and not identity.get("short_name"):
                warnings.append("UNKNOWN_IDENTITY")
            if direct and not metrics:
                warnings.append("MISSING_SIGNAL_METRICS")
            repeat_ratio = max(0, len(group) - len(packet_keys)) / max(1, len(group))
            if len(group) >= 10 and repeat_ratio >= 0.5:
                warnings.append("HIGH_DUPLICATE_RATIO")
            result.append(
                {
                    "observer_id": observer_id,
                    "observer_node_num": node_num,
                    "node_id": identity.get("node_id") or f"!{node_num:08x}",
                    "short_name": identity.get("short_name"),
                    "long_name": identity.get("long_name"),
                    "hardware_model": identity.get("hardware_model"),
                    "last_report": latest["observed_at"],
                    "observation_count": len(group),
                    "unique_packets": len(packet_keys),
                    "repeat_observations": max(0, len(group) - len(packet_keys)),
                    "repeat_ratio": round(repeat_ratio, 3),
                    "direct_rf_observations": len(direct),
                    "average_rssi": round(
                        sum(event.get("rx_rssi") or 0 for event in metrics) / len(metrics), 2
                    )
                    if metrics
                    else None,
                    "average_snr": round(
                        sum(event.get("rx_snr") or 0 for event in metrics) / len(metrics), 2
                    )
                    if metrics
                    else None,
                    "decodable": decodable,
                    "encrypted_unknown": len(group) - decodable,
                    "decode_success_percent": round(100 * decodable / max(1, len(group)), 1),
                    "latitude": position.get("latitude") if position else None,
                    "longitude": position.get("longitude") if position else None,
                    "position_observed_at": position.get("observed_at") if position else None,
                    "position_age_seconds": position_age,
                    "trusted_for_coverage": bool(
                        position
                        and position_age is not None
                        and position_age <= 24 * 3600
                        and direct
                    ),
                    "warnings": warnings,
                }
            )
        result.sort(key=lambda item: item["last_report"], reverse=True)
        return result

    def get_gateway_quality(self, node_num: int, hours: float = 24) -> dict[str, Any] | None:
        gateway = next(
            (
                item
                for item in self.list_gateway_quality(hours)
                if item["observer_node_num"] == node_num
            ),
            None,
        )
        if gateway is None:
            return None
        all_events = self._quality_packet_events(hours)
        keys = {
            (int(event["from_node"]), int(event["packet_id"]))
            for event in all_events
            if event.get("observer_node_num") == node_num
        }
        grouped: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for event in all_events:
            key = (int(event["from_node"]), int(event["packet_id"]))
            if key in keys:
                grouped.setdefault(key, []).append(event)
        packets = [self._logical_packet_summary(group) for group in grouped.values()]
        packets.sort(key=lambda item: item["last_observed_at"], reverse=True)
        return {**gateway, "packets": packets[:250]}

    def list_quality_warnings(self, limit: int = 200, hours: float = 24) -> list[dict[str, Any]]:
        warnings: list[dict[str, Any]] = []
        # Gateway and packet warnings cover the same window. Materialize and decode it once;
        # production previously paid this five-second cost twice for every request.
        raw_events = self._quality_packet_events(hours)
        for gateway in self.list_gateway_quality(hours, packet_events=raw_events):
            for kind in gateway["warnings"]:
                warnings.append(
                    {
                        "severity": "high" if kind == "MISSING_POSITION" else "medium",
                        "kind": kind,
                        "scope": "gateway",
                        "observer_node_num": gateway["observer_node_num"],
                        "observer_id": gateway["observer_id"],
                        "title": kind.replace("_", " ").title(),
                        "detail": f"Gateway {gateway['node_id']} requires review before its evidence is trusted.",
                        "observed_at": gateway["last_report"],
                    }
                )
        grouped: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for event in raw_events:
            grouped.setdefault((int(event["from_node"]), int(event["packet_id"])), []).append(event)
        for group in grouped.values():
            packet = self._logical_packet_summary(group)
            if packet["conflicting_destination"] or packet["conflicting_portnum"]:
                warnings.append(
                    {
                        "severity": "high",
                        "kind": "CONFLICTING_PACKET_METADATA",
                        "scope": "packet",
                        "sender": packet["sender"],
                        "packet_id": packet["packet_id"],
                        "title": "Conflicting Packet Metadata",
                        "detail": "Observers reported different destination or application metadata.",
                        "observed_at": packet["last_observed_at"],
                    }
                )
            if any(
                event.get("source") == "RF_OBSERVED"
                and not (event.get("rx_rssi") or event.get("rx_snr"))
                for event in group
            ):
                warnings.append(
                    {
                        "severity": "high",
                        "kind": "RF_WITHOUT_SIGNAL_METRICS",
                        "scope": "packet",
                        "sender": packet["sender"],
                        "packet_id": packet["packet_id"],
                        "title": "RF Without Signal Metrics",
                        "detail": "An RF observation lacks RSSI and SNR evidence.",
                        "observed_at": packet["last_observed_at"],
                    }
                )
            if any(
                max(0, int(event.get("hop_start") or 0) - int(event.get("hop_limit") or 0)) > 7
                for event in group
            ):
                warnings.append(
                    {
                        "severity": "medium",
                        "kind": "SUSPICIOUS_HOP_COUNT",
                        "scope": "packet",
                        "sender": packet["sender"],
                        "packet_id": packet["packet_id"],
                        "title": "Suspicious Hop Count",
                        "detail": "At least one observation reports more than seven consumed hops.",
                        "observed_at": packet["last_observed_at"],
                    }
                )
            if any(
                event.get("source") == "RF_OBSERVED"
                and event.get("from_node") == event.get("observer_node_num")
                for event in group
            ):
                warnings.append(
                    {
                        "severity": "high",
                        "kind": "GATEWAY_SELF_UPLINK_AS_RF",
                        "scope": "packet",
                        "sender": packet["sender"],
                        "packet_id": packet["packet_id"],
                        "title": "Gateway Self-Uplink Classified As RF",
                        "detail": "A publishing gateway appears to have classified its own transmission as RF.",
                        "observed_at": packet["last_observed_at"],
                    }
                )
        warnings.sort(
            key=lambda item: (item["severity"] != "high", item["observed_at"]), reverse=False
        )
        return warnings[:limit]

    def list_node_activity(self, node_num: int, limit: int = 250) -> list[dict[str, Any]]:
        """Return sent and received evidence for a node without duplicating storage."""
        started = time.monotonic()
        with self.read_connection() as connection:
            rows = connection.execute(
                """
                WITH observation_from AS (
                    SELECT observed_at, raw_event FROM observations
                    WHERE coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                      AND json_extract(raw_event, '$.from_node')=?
                    ORDER BY observed_at DESC LIMIT ?
                ), observation_to AS (
                    SELECT observed_at, raw_event FROM observations
                    WHERE coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                      AND json_extract(raw_event, '$.to_node')=?
                      AND coalesce(json_extract(raw_event, '$.from_node'), -1)<>?
                    ORDER BY observed_at DESC LIMIT ?
                ), event_from AS (
                    SELECT observed_at, raw_event FROM events
                    WHERE coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                      AND json_extract(raw_event, '$.from_node')=?
                    ORDER BY observed_at DESC LIMIT ?
                ), event_to AS (
                    SELECT observed_at, raw_event FROM events
                    WHERE coalesce(json_extract(raw_event, '$.repeat_observation'), 0)=0
                      AND json_extract(raw_event, '$.to_node')=?
                      AND coalesce(json_extract(raw_event, '$.from_node'), -1)<>?
                    ORDER BY observed_at DESC LIMIT ?
                )
                SELECT observed_at, raw_event FROM (
                    SELECT * FROM observation_from UNION ALL
                    SELECT * FROM observation_to UNION ALL
                    SELECT * FROM event_from UNION ALL
                    SELECT * FROM event_to
                ) ORDER BY observed_at DESC LIMIT ?
                """,
                (
                    node_num, limit, node_num, node_num, limit,
                    node_num, limit, node_num, node_num, limit, limit,
                ),
            ).fetchall()
        queried = time.monotonic()
        result = []
        for row in rows:
            event = json.loads(row["raw_event"])
            sent = event.get("from_node") == node_num
            received = event.get("to_node") == node_num
            event["node_direction"] = (
                "both" if sent and received else "sent" if sent else "received"
            )
            result.append(event)
        materialized = time.monotonic()
        self._log_read_timing(
            "node_activity",
            queried - started,
            materialized - queried,
            len(result),
        )
        return result

    def transmission(self, packet_id: int, from_node: int, to_node: int) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT * FROM transmissions WHERE packet_id=? AND from_node=? AND to_node=?",
            (packet_id, from_node, to_node),
        ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["observations"] = [
            dict(value)
            for value in self.connection.execute(
                """
                SELECT observer_id, observer_node_num, observed_at, rx_rssi, rx_snr,
                       hop_start, hop_limit, source
                FROM observations WHERE transmission_id=? ORDER BY observed_at
                """,
                (row["id"],),
            )
        ]
        return result
