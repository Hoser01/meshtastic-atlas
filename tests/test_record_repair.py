import importlib.util
import sqlite3
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "repair_lzg2_hvg2_records", ROOT / "scripts" / "repair_lzg2_hvg2_records.py"
)
assert SPEC and SPEC.loader
repair_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(repair_module)


def test_repairs_only_rows_with_proven_hvg2_receiver(tmp_path: Path) -> None:
    database = tmp_path / "atlas.db"
    connection = sqlite3.connect(database)
    connection.executescript(
        """
        CREATE TABLE events(event_id TEXT PRIMARY KEY,event_type TEXT,observer_id TEXT,observed_at TEXT,raw_event TEXT);
        CREATE TABLE observations(event_id TEXT PRIMARY KEY,transmission_id INTEGER,observer_id TEXT,observer_node_num INTEGER,observed_at TEXT,rx_rssi INTEGER,rx_snr REAL,hop_start INTEGER,hop_limit INTEGER,source TEXT,raw_event TEXT);
        CREATE TABLE rf_measurements(event_id TEXT PRIMARY KEY,observer_id TEXT);
        CREATE TABLE telemetry(event_id TEXT PRIMARY KEY,observer_id TEXT);
        CREATE TABLE positions(event_id TEXT PRIMARY KEY,observer_id TEXT);
        CREATE TABLE neighbor_links(event_id TEXT,observer_id TEXT);
        CREATE TABLE packet_lifecycles(observer_id TEXT,packet_id INTEGER,evidence_event_id TEXT,PRIMARY KEY(observer_id,packet_id));
        """
    )
    hvg2 = '{"observer_id":"LZG2","observer_node_id":"!a2e9f268","observer_node_num":2687837716}'
    lzg2 = '{"observer_id":"LZG2","observer_node_id":"!a2e9f268","observer_node_num":2733240936}'
    connection.executemany(
        "INSERT INTO events VALUES(?,?,?,?,?)",
        [
            ("rf", "network_packet", "LZG2", "2026-01-01T00:00:00Z", hvg2),
            ("diagnostic", "observer_identity_mismatch", "LZG2", "2026-01-01T00:00:01Z", hvg2),
            ("actual_lzg2", "network_packet", "LZG2", "2026-01-01T00:00:02Z", lzg2),
        ],
    )
    connection.execute(
        "INSERT INTO observations VALUES(?,1,?,?,?,NULL,NULL,NULL,NULL,'rf',?)",
        ("rf", "LZG2", 2687837716, "2026-01-01T00:00:00Z", hvg2),
    )
    connection.execute("INSERT INTO telemetry VALUES('rf','LZG2')")
    connection.execute("INSERT INTO packet_lifecycles VALUES('LZG2',123,'rf')")
    connection.commit()

    changed = repair_module.repair(connection)

    assert changed["events"] == 1
    assert changed["observations"] == 1
    assert connection.execute("SELECT observer_id FROM events WHERE event_id='rf'").fetchone()[0] == "HVG2"
    assert connection.execute("SELECT observer_id FROM events WHERE event_id='diagnostic'").fetchone()[0] == "LZG2"
    assert connection.execute("SELECT observer_id FROM events WHERE event_id='actual_lzg2'").fetchone()[0] == "LZG2"
    assert connection.execute("SELECT observer_id FROM observations WHERE event_id='rf'").fetchone()[0] == "HVG2"
    assert connection.execute("SELECT observer_id FROM telemetry WHERE event_id='rf'").fetchone()[0] == "HVG2"
    assert connection.execute("SELECT observer_id FROM packet_lifecycles WHERE packet_id=123").fetchone()[0] == "HVG2"
    connection.close()
