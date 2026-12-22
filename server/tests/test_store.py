from datetime import datetime, timedelta, timezone

from atlas_server.store import AtlasStore, EventValidationError


def observation(event_id: str, observer: str, at: str, rssi: int) -> dict:
    return {
        "schema_version": 1,
        "event_id": event_id,
        "event": "rf_observation",
        "observer_id": observer,
        "observer_node_num": 1 if observer == "A" else 2,
        "observer_node_id": "!00000001" if observer == "A" else "!00000002",
        "observed_at": at,
        "source": "RF_OBSERVED",
        "packet_id": 42,
        "from_node": 100,
        "to_node": 0xFFFFFFFF,
        "portnum": "POSITION_APP",
        "encrypted": False,
        "rx_rssi": rssi,
        "rx_snr": 5.5,
        "hop_start": 3,
        "hop_limit": 2,
    }


def test_multiple_observers_are_retained_on_one_transmission(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        first = observation("a" * 32, "A", "2026-09-18T13:00:00.100Z", -80)
        second = observation("b" * 32, "B", "2026-09-18T13:00:00.300Z", -100)
        assert store.ingest(first)
        assert store.ingest(second)
        assert not store.ingest(second)
        assert store.stats() == {
            "transmissions": 1,
            "observations": 2,
            "events": 0,
            "positions": 0,
            "observers": 2,
            "rf_observations": 2,
            "mqtt_packets": 0,
            "positioned_nodes": 0,
        }
        value = store.transmission(42, 100, 0xFFFFFFFF)
        assert value is not None
        assert [item["observer_id"] for item in value["observations"]] == ["A", "B"]
        assert [item["rx_rssi"] for item in value["observations"]] == [-80, -100]
    finally:
        store.close()


def test_non_observation_event_is_stored_idempotently(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    event = {
        "schema_version": 1,
        "event_id": "c" * 32,
        "event": "collector_started",
        "observer_id": "A",
        "observer_node_num": 1,
        "observer_node_id": "!00000001",
        "observed_at": "2026-09-18T13:00:00Z",
    }
    try:
        assert store.ingest(event)
        assert not store.ingest(event)
    finally:
        store.close()


def test_identical_node_database_snapshots_are_suppressed_until_identity_changes(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    base = {
        "schema_version": 1,
        "event": "node_identity",
        "observer_id": "A",
        "observer_node_num": 1,
        "observer_node_id": "!00000001",
        "source": "NODE_DB",
        "from_node": 100,
        "node_info": {"long_name": "Field Node", "short_name": "FLD"},
    }
    try:
        assert store.ingest({**base, "event_id": "1" * 32, "observed_at": "2026-09-18T13:00:00Z"})
        assert not store.ingest(
            {**base, "event_id": "2" * 32, "observed_at": "2026-09-18T13:01:00Z"}
        )
        assert store.stats()["events"] == 1
        assert store.get_node_summary(100)["long_name"] == "Field Node"

        changed = {
            **base,
            "event_id": "3" * 32,
            "observed_at": "2026-09-18T13:02:00Z",
            "node_info": {"long_name": "Field Node Renamed", "short_name": "FLD"},
        }
        assert store.ingest(changed)
        assert store.stats()["events"] == 2
        assert store.get_node_summary(100)["long_name"] == "Field Node Renamed"
    finally:
        store.close()


def test_telemetry_history_and_latest_are_retained(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        first = observation("1" * 32, "A", "2026-09-18T13:00:00Z", -80)
        first["portnum"] = "TELEMETRY_APP"
        first["telemetry"] = {
            "time": 1_789_000_000,
            "variant": "device_metrics",
            "metrics": {"battery_level": 82, "voltage": 4.08},
        }
        latest = observation("2" * 32, "A", "2026-09-18T13:05:00Z", -79)
        latest["packet_id"] = 43
        latest["portnum"] = "TELEMETRY_APP"
        latest["telemetry"] = {
            "time": 1_789_000_300,
            "variant": "environment_metrics",
            "metrics": {"temperature": 24.5, "relative_humidity": 61.2},
        }
        assert store.ingest(first)
        assert store.ingest(latest)
        history = store.list_telemetry(node_num=100)
        assert len(history) == 2
        assert history[0]["metrics"]["temperature"] == 24.5
        current = store.latest_telemetry_by_node()[100]
        assert current["variant"] == "environment_metrics"
    finally:
        store.close()


def test_telemetry_rollup_is_idempotent_and_preserves_latest_metric_state(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        for index, (at, battery) in enumerate(
            (("2026-09-18T13:01:00Z", 80), ("2026-09-18T13:08:00Z", 82))
        ):
            event = observation(f"{index + 3}" * 32, "A", at, -80)
            event.update(
                packet_id=50 + index,
                portnum="TELEMETRY_APP",
                telemetry={
                    "time": 1_789_000_000 + index,
                    "variant": "device_metrics",
                    "metrics": {"battery_level": battery, "voltage": 4.0 + index / 100},
                },
            )
            assert store.ingest(event)

        window = ("2026-09-18T13:00:00Z", "2026-09-18T13:15:00Z")
        first = store.rollup_telemetry(*window)
        second = store.rollup_telemetry(*window)
        assert first == second
        rollup = store.connection.execute(
            "SELECT sample_count, value_min, value_max, last_value FROM telemetry_rollups "
            "WHERE node_num=100 AND metric='battery_level'"
        ).fetchone()
        assert tuple(rollup) == (2, 80.0, 82.0, 82.0)
        latest = store.connection.execute(
            "SELECT value FROM telemetry_latest WHERE node_num=100 AND metric='voltage'"
        ).fetchone()
        assert latest[0] == 4.01
    finally:
        store.close()


def test_stale_mqtt_payload_is_archived_but_not_presented_as_live_state(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    stale = {
        "schema_version": 1,
        "event_id": "9" * 32,
        "event": "network_packet",
        "observer_id": "PZG2",
        "observer_node_num": 710967218,
        "observer_node_id": "!2a607fb2",
        "observed_at": "2026-09-29T12:00:00Z",
        "source": "MQTT_NETWORK",
        "via_mqtt": True,
        "packet_id": 99,
        "from_node": 100,
        "to_node": 0xFFFFFFFF,
        "portnum": "POSITION_APP",
        "position": {
            "latitude": 37.1,
            "longitude": -93.2,
            "timestamp": 1_790_679_600,
        },
    }
    try:
        assert store.ingest(stale)
        archived = store.list_node_activity(100)[0]
        assert archived["historical_replay"] is True
        assert archived["payload_age_seconds"] == 3_600
        assert store.list_activity() == []
        assert store.list_positions(node_num=100) == []
        assert store.get_node_summary(100) is None
    finally:
        store.close()


def test_observer_health_counts_only_connection_errors_from_last_24_hours(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    now = datetime.now(timezone.utc)

    def timestamp(delta: timedelta) -> str:
        return (now + delta).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    heartbeat = {
        "schema_version": 1,
        "event_id": "d" * 32,
        "event": "collector_heartbeat",
        "observer_id": "A",
        "observer_node_num": 1,
        "observer_node_id": "!00000001",
        "observed_at": timestamp(timedelta()),
        "mux_connected": True,
        "delivery_queue_depth": 0,
    }
    recent_error = {
        **heartbeat,
        "event_id": "e" * 32,
        "event": "observer_connection_error",
        "observed_at": timestamp(timedelta(hours=-1)),
    }
    old_error = {
        **heartbeat,
        "event_id": "f" * 32,
        "event": "observer_connection_error",
        "observed_at": timestamp(timedelta(hours=-25)),
    }
    try:
        assert store.ingest(heartbeat)
        assert store.ingest(recent_error)
        assert store.ingest(old_error)
        assert store.list_observer_health()[0]["errors_24h"] == 1
    finally:
        store.close()


def test_packet_lifecycle_keeps_identity_and_latest_status(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    now = datetime.now(timezone.utc)
    queued = {
        "schema_version": 1,
        "event_id": "7" * 32,
        "event": "local_transmission",
        "observer_id": "A",
        "observer_node_num": 1,
        "observer_node_id": "!00000001",
        "observed_at": now.isoformat(),
        "packet_id": 77,
        "from_node": 1,
        "to_node": 2,
        "portnum": "TEXT_MESSAGE_APP",
        "lifecycle_status": "QUEUED",
    }
    forwarded = {
        "schema_version": 1,
        "event_id": "8" * 32,
        "event": "packet_lifecycle",
        "observer_id": "A",
        "observer_node_num": 1,
        "observer_node_id": "!00000001",
        "observed_at": (now + timedelta(seconds=1)).isoformat(),
        "packet_id": 77,
        "lifecycle_status": "FORWARDED",
    }
    try:
        assert store.ingest(queued)
        assert store.ingest(forwarded)
        lifecycle = store.list_packet_lifecycles()[0]
        assert lifecycle["from_node"] == 1
        assert lifecycle["to_node"] == 2
        assert lifecycle["portnum"] == "TEXT_MESSAGE_APP"
        assert lifecycle["status"] == "FORWARDED"
    finally:
        store.close()


def test_rejects_unsupported_schema(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        event = observation("d" * 32, "A", "2026-09-18T13:00:00Z", -80)
        event["schema_version"] = 99
        try:
            store.ingest(event)
        except EventValidationError as exc:
            assert "unsupported" in str(exc)
        else:
            raise AssertionError("expected validation error")
    finally:
        store.close()


def test_position_history_and_latest_node_are_retained(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        first = observation("e" * 32, "A", "2026-09-18T13:00:00Z", -80)
        first["position"] = {"latitude": 30.1, "longitude": -93.7, "altitude": 10}
        latest = observation("f" * 32, "A", "2026-09-18T13:05:00Z", -78)
        latest["packet_id"] = 43
        latest["position"] = {
            "latitude": 30.2,
            "longitude": -93.8,
            "altitude": 12,
            "sats_in_view": 8,
        }
        assert store.ingest(first)
        assert store.ingest(latest)
        assert [item["latitude"] for item in store.list_positions(node_num=100)] == [30.2, 30.1]
        assert store.list_nodes()[0]["latitude"] == 30.2
        assert store.stats()["positions"] == 2
    finally:
        store.close()


def test_newer_node_info_replaces_names_and_older_data_does_not(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        first = observation("1" * 32, "A", "2026-09-18T13:00:00Z", -80)
        first["position"] = {"latitude": 37.0, "longitude": -94.5}
        first["node_info"] = {"long_name": "Old Name", "short_name": "OLD"}
        newer = observation("2" * 32, "A", "2026-09-18T13:05:00Z", -79)
        newer["packet_id"] = 43
        newer["node_info"] = {"long_name": "New Name", "short_name": "NEW"}
        older = observation("3" * 32, "A", "2026-09-18T12:55:00Z", -78)
        older["packet_id"] = 44
        older["node_info"] = {"long_name": "Stale Name", "short_name": "BAD"}
        assert store.ingest(first)
        assert store.ingest(newer)
        assert store.ingest(older)
        node = store.list_nodes()[0]
        assert node["long_name"] == "New Name"
        assert node["short_name"] == "NEW"
    finally:
        store.close()


def test_device_metadata_enriches_node_without_erasing_identity(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        identity = observation("9" * 32, "A", "2026-09-18T13:00:00Z", -80)
        identity["node_info"] = {
            "long_name": "Field Node",
            "short_name": "FLD",
            "role": "CLIENT",
            "hardware_model": "HELTEC_V3",
            "is_licensed": True,
        }
        metadata = observation("a9" * 16, "A", "2026-09-18T13:01:00Z", -79)
        metadata["packet_id"] = 43
        metadata["device_metadata"] = {
            "firmware_version": "2.7.11.test",
            "hardware_model": "HELTEC_V3",
            "role": "CLIENT",
            "has_wifi": True,
            "has_bluetooth": True,
        }
        assert store.ingest(identity)
        assert store.ingest(metadata)
        node = store.get_node_summary(100)
        assert node is not None
        assert node["long_name"] == "Field Node"
        assert node["firmware_version"] == "2.7.11.test"
        assert node["role"] == "CLIENT"
        assert node["has_wifi"] == 1
        assert node["is_licensed"] == 1
    finally:
        store.close()


def test_node_summaries_are_unique_ordered_and_include_received_activity(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        destination_seen = observation("3" * 32, "A", "2026-09-18T12:00:00Z", -90)
        destination_seen["from_node"] = 200
        destination_seen["packet_id"] = 41
        assert store.ingest(destination_seen)
        first = observation("4" * 32, "A", "2026-09-18T13:00:00Z", -80)
        first["to_node"] = 200
        first["node_info"] = {"long_name": "Sender", "short_name": "SND"}
        second = observation("5" * 32, "A", "2026-09-18T13:05:00Z", -75)
        second["packet_id"] = 43
        second["to_node"] = 200
        assert store.ingest(first)
        assert store.ingest(second)

        summaries = store.list_node_summaries()
        assert [row["node_num"] for row in summaries] == [100, 200]
        assert summaries[0]["short_name"] == "SND"
        assert summaries[0]["display_provenance"] == "RF_OBSERVED"
        assert summaries[0]["rf_observations"] == 2
        assert summaries[0]["sent_observations"] == 2
        assert summaries[0]["last_packet_seen"] == "2026-09-18T13:05:00Z"
        assert summaries[1]["received_observations"] == 2
        assert summaries[1]["last_packet_seen"] == "2026-09-18T12:00:00Z"
        assert summaries[1]["last_heard"] == "2026-09-18T12:00:00Z"
        assert store.list_node_activity(200)[0]["node_direction"] == "received"
        assert len(store.list_node_activity(100)) == 2
        quality = store.quality_metrics()
        assert quality["unique_packets"] == 3
        assert quality["repeated_observations"] == 0
        assert quality["rf_unique_packets"] == 3
        assert quality["deduplication_rule"].endswith("RF_OBSERVED wins provenance")
    finally:
        store.close()


def test_node_detail_separates_transmission_addressed_capture_and_gateway_evidence(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        outgoing = observation("a" * 32, "A", "2026-09-18T13:00:00Z", -80)
        outgoing["telemetry"] = {
            "time": 1_789_000_000,
            "variant": "device_metrics",
            "metrics": {"battery_level": 82},
        }
        second_gateway = {**outgoing, "event_id": "b" * 32, "observer_id": "B", "observed_at": "2026-09-18T13:00:01Z"}
        addressed = observation("c" * 32, "A", "2026-09-18T13:01:00Z", -90)
        addressed.update(packet_id=44, from_node=200, to_node=100, portnum="TEXT_MESSAGE_APP")
        duplicate = {**outgoing, "event_id": "d" * 32, "observed_at": "2026-09-18T13:02:00Z"}
        assert store.ingest(outgoing)
        assert store.ingest(second_gateway)
        assert store.ingest(addressed)
        assert store.ingest(duplicate)

        detail = store.get_node_detail(100)
        assert detail is not None
        evidence = detail["rf_evidence"]
        assert evidence["last_unique_transmission"]["direction"] == "outgoing"
        assert evidence["last_unique_transmission"]["packet_id"] == 42
        assert evidence["last_unique_transmission"]["gateway_count"] == 2
        assert evidence["last_unique_transmission"]["gateway_heard"] is True
        assert evidence["last_unique_transmission"]["other_gateway_count"] == 2
        assert evidence["last_unique_transmission"]["other_gateway_heard"] is True
        assert evidence["last_addressed_packet"]["direction"] == "addressed"
        assert evidence["last_addressed_packet"]["packet_id"] == 44
        assert evidence["last_addressed_packet"]["delivery_confirmed"] is False
        assert evidence["latest_rf_capture"]["capture_status"] == "DUPLICATE"
        assert evidence["latest_rf_capture"]["duplicate_capture_count"] == 1
        assert evidence["latest_rf_capture"]["telemetry"]["variant"] == "device_metrics"
    finally:
        store.close()


def test_quality_packet_limit_selects_recent_keys_before_materializing_evidence(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        older_at = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat().replace("+00:00", "Z")
        newest_at = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat().replace("+00:00", "Z")
        older = observation("6" * 32, "A", older_at, -80)
        older["packet_id"] = 61
        newest = observation("7" * 32, "A", newest_at, -70)
        newest["packet_id"] = 62
        repeated = {**newest, "event_id": "8" * 32, "observer_id": "B"}
        assert store.ingest(older)
        assert store.ingest(newest)
        assert store.ingest(repeated)

        packets = store.list_logical_packets(limit=1, hours=24)
        assert len(packets) == 1
        assert packets[0]["packet_id"] == 62
        assert packets[0]["observation_count"] == 2
        assert packets[0]["gateway_count"] == 2
        assert packets[0]["provenance"] == "RF_OBSERVED"
    finally:
        store.close()


def test_repeat_repair_restores_unique_node_freshness_and_derivatives(tmp_path) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    try:
        first = observation("a" * 32, "A", "2026-09-18T13:00:00Z", -80)
        first["position"] = {"latitude": 37.0, "longitude": -93.0}
        repeated = observation("b" * 32, "A", "2026-09-19T13:00:00Z", 0)
        repeated["position"] = {"latitude": 38.0, "longitude": -94.0}
        assert store.ingest(first)
        assert store.ingest(repeated)

        archived = store.transmission(42, 100, 0xFFFFFFFF)
        assert archived is not None
        assert len(archived["observations"]) == 2
        assert store.get_node_summary(100)["last_heard"] == first["observed_at"]
        assert len(store.list_positions(node_num=100)) == 1

        # Simulate the pre-fix derived rows, then verify the maintenance repair.
        store._ingest_position(repeated)
        store._ingest_node_summary(repeated)
        store.connection.commit()
        assert store.get_node_summary(100)["last_heard"] == repeated["observed_at"]
        assert len(store.list_positions(node_num=100)) == 2

        repaired = store.repair_repeat_derived_state()
        assert repaired["positions"] == 1
        assert store.get_node_summary(100)["last_heard"] == first["observed_at"]
        assert len(store.list_positions(node_num=100)) == 1
        assert len(store.list_activity()) == 1
    finally:
        store.close()


def test_unknown_packet_metadata_does_not_conflict_with_decoded_value() -> None:
    base = {
        "from_node": 100,
        "packet_id": 42,
        "to_node": 0xFFFFFFFF,
        "observed_at": "2026-09-18T13:00:00Z",
        "observer_id": "LZG2",
        "source": "RF_OBSERVED",
    }
    summary = AtlasStore._logical_packet_summary(
        [
            {**base, "portnum": None},
            {
                **base,
                "observed_at": "2026-09-18T13:00:01Z",
                "observer_id": "MQTT:!a2e9f268",
                "source": "MQTT_NETWORK",
                "portnum": "NODEINFO_APP",
            },
        ]
    )
    assert summary["portnum"] == "NODEINFO_APP"
    assert summary["conflicting_portnum"] is False


def test_quality_warnings_materialize_packet_window_once(tmp_path, monkeypatch) -> None:
    store = AtlasStore(tmp_path / "atlas.db")
    calls = 0

    def load(hours):
        nonlocal calls
        calls += 1
        return []

    monkeypatch.setattr(store, "_quality_packet_events", load)
    try:
        assert store.list_quality_warnings() == []
        assert calls == 1
    finally:
        store.close()
