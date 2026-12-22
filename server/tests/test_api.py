import asyncio
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from atlas_server.api import create_app
from atlas_server.live import LiveBroker
from fastapi.testclient import TestClient

OBSERVED_AT = datetime.now(timezone.utc).replace(microsecond=0)


def iso_time(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def observation(event_id: str = "a" * 32) -> dict:
    return {
        "schema_version": 1,
        "event_id": event_id,
        "event": "rf_observation",
        "observer_id": "LZG2",
        "observer_node_num": 2733240936,
        "observer_node_id": "!a2e9f268",
        "observed_at": iso_time(OBSERVED_AT),
        "source": "RF_OBSERVED",
        "packet_id": 42,
        "from_node": 100,
        "to_node": 0xFFFFFFFF,
        "portnum": "POSITION_APP",
        "encrypted": False,
        "rx_rssi": -80,
        "rx_snr": 5.5,
        "hop_start": 3,
        "hop_limit": 2,
        "position": {
            "latitude": 30.213,
            "longitude": -93.751,
            "altitude": 12,
            "precision_bits": 20,
        },
    }


def test_cached_prediction_api(tmp_path) -> None:
    prediction = tmp_path / "prediction"
    prediction.mkdir()
    (prediction / "predicted.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": [], "metadata": {"model": "test"}}),
        encoding="utf-8",
    )
    (prediction / "metadata.json").write_text(
        json.dumps({"status": "ok", "model": "test"}), encoding="utf-8"
    )
    (prediction / "predicted.png").write_bytes(b"\x89PNG\r\n\x1a\nfixture")
    app = create_app(tmp_path / "atlas.db", prediction_dir=prediction)
    with TestClient(app) as client:
        response = client.get("/api/v1/coverage/predicted")
        assert response.status_code == 200
        assert response.json()["metadata"]["model"] == "test"
        assert response.headers["cache-control"].startswith("public, max-age=3600")
        metadata = client.get("/api/v1/coverage/predicted/metadata")
        assert metadata.json() == {"status": "ok", "model": "test"}
        raster = client.get("/api/v1/coverage/predicted.png")
        assert raster.status_code == 200
        assert raster.headers["content-type"] == "image/png"
        assert raster.headers["cache-control"].startswith("public, max-age=86400")


def test_cached_prediction_api_is_unavailable_before_first_build(tmp_path) -> None:
    app = create_app(tmp_path / "atlas.db", prediction_dir=tmp_path / "missing")
    with TestClient(app) as client:
        assert client.get("/api/v1/coverage/predicted").status_code == 503
        assert client.get("/api/v1/coverage/predicted.png").status_code == 503


def test_read_api_and_authenticated_ingestion(tmp_path) -> None:
    app = create_app(tmp_path / "atlas.db", ingest_token="secret")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").json()["single_observer_mode"]
        assert client.post("/api/v1/events", json=observation()).status_code == 401
        response = client.post(
            "/api/v1/events",
            json={
                **observation(),
                "telemetry": {
                    "time": 1_789_000_000,
                    "variant": "device_metrics",
                    "metrics": {"battery_level": 82, "voltage": 4.08},
                },
            },
            headers={"X-Atlas-Ingest-Token": "secret"},
        )
        assert response.status_code == 202
        assert response.json() == {"accepted": True, "duplicate": False}
        duplicate = client.post(
            "/api/v1/events",
            json=observation(),
            headers={"X-Atlas-Ingest-Token": "secret"},
        )
        assert duplicate.json() == {"accepted": False, "duplicate": True}

        health = client.get("/api/v1/health").json()
        assert health["transmissions"] == 1
        assert health["observations"] == 1
        assert health["multi_observer_field_validated"] is False
        assert client.get("/api/v1/observers").json()[0]["observer_id"] == "LZG2"
        assert client.get("/api/v1/activity").json()[0]["event_id"] == "a" * 32
        timeline = client.get("/api/v1/activity/timeline?minutes=15").json()
        assert len(timeline["bins"]) == 15
        assert timeline["start"] < timeline["end"]
        health = client.get("/api/v1/health").json()
        assert health["rf_observations"] == 1
        assert health["positioned_nodes"] == 1
        transmissions = client.get("/api/v1/transmissions").json()
        assert transmissions[0]["observation_count"] == 1
        detail = client.get(f"/api/v1/transmissions/{transmissions[0]['id']}").json()
        assert detail["observations"][0]["rx_rssi"] == -80
        assert client.get("/api/v1/observations").json()[0]["packet_id"] == 42
        nodes = client.get("/api/v1/nodes").json()
        assert nodes[0]["node_num"] == 100
        assert nodes[0]["latitude"] == 30.213
        summaries = client.get("/api/v1/node-summaries").json()
        assert len(summaries) == 1
        assert summaries[0]["node_num"] == 100
        compatibility = client.get("/api/v1/map-feed").json()["100"]
        assert compatibility["id"] == "0x64"
        assert compatibility["name"] is None
        assert compatibility["lat"] == 30.213
        assert compatibility["src_rf"] is True
        assert compatibility["telemetry"]["battery"] == 82
        assert compatibility["telemetry"]["voltage"] == 4.08
        telemetry = client.get("/api/v1/telemetry?node_num=100").json()
        assert telemetry[0]["variant"] == "device_metrics"
        assert telemetry[0]["metrics"]["battery_level"] == 82
        node_detail = client.get("/api/v1/nodes/100").json()
        assert node_detail["last_source"] == "RF_OBSERVED"
        assert node_detail["last_rf_seen"] == iso_time(OBSERVED_AT)
        assert node_detail["last_rf_direction"] == "outgoing"
        assert node_detail["last_any_seen"] == iso_time(OBSERVED_AT)
        assert node_detail["recently_heard_by"][0]["observer_id"] == "LZG2"
        assert node_detail["recently_heard_by"][0]["latest_hops"] == 1
        node_activity = client.get("/api/v1/nodes/100/activity").json()
        assert node_activity[0]["node_direction"] == "sent"
        quality = client.get("/api/v1/quality").json()
        assert quality["unique_packets"] == 1
        assert quality["rf_unique_packets"] == 1
        assert (
            client.get("/api/v1/quality/packets?hours=720").json()[0]["provenance"] == "RF_OBSERVED"
        )
        packet = client.get("/api/v1/quality/packets/100/42").json()
        assert packet["observation_count"] == 1
        assert len(packet["observations"]) == 1
        assert client.get("/api/v1/quality/gateways").json() == []
        assert client.get("/api/v1/quality/warnings").status_code == 200
        assert client.get("/api/v1/positions?node_num=100").json()[0]["longitude"] == -93.751


def test_activity_marks_repeated_packet_at_same_observer(tmp_path) -> None:
    app = create_app(tmp_path / "atlas.db", ingest_token="secret")
    with TestClient(app) as client:
        first = observation("a" * 32)
        repeated = {
            **observation("b" * 32),
            "observed_at": iso_time(OBSERVED_AT + timedelta(minutes=1)),
        }
        for event in (first, repeated):
            assert client.post(
                "/api/v1/events", json=event,
                headers={"X-Atlas-Ingest-Token": "secret"},
            ).status_code == 202
        # The repeated copy remains in packet evidence, but cannot masquerade as
        # fresh live activity or advance any derived node state.
        activity = client.get("/api/v1/activity").json()
        assert [item["event_id"] for item in activity] == ["a" * 32]
        summary = client.get("/api/v1/nodes/100").json()
        assert summary["last_heard"] == first["observed_at"]
        assert summary["last_packet_seen"] == first["observed_at"]
        assert len(client.get("/api/v1/positions?node_num=100").json()) == 1
        assert len(client.get("/api/v1/nodes/100/activity").json()) == 1
        packet = client.get("/api/v1/quality/packets/100/42").json()
        assert packet["observation_count"] == 2
        assert packet["repeat_count"] == 1


def test_configured_observer_position_fills_missing_radio_position(tmp_path, monkeypatch) -> None:
    node_num = 1536181987
    monkeypatch.setenv(
        "ATLAS_OBSERVER_CONFIG",
        json.dumps(
            {
                "PZWX": {
                    "observer_node_num": node_num,
                    "latitude": 37.146371,
                    "longitude": -93.035781,
                }
            }
        ),
    )
    event = observation()
    event.update(
        {
            "observer_id": "PZWX",
            "observer_node_num": node_num,
            "observer_node_id": "!5b9046e3",
            "from_node": node_num,
            "portnum": "TELEMETRY_APP",
        }
    )
    event.pop("position")
    app = create_app(tmp_path / "atlas.db", ingest_token="secret")
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/events",
                json=event,
                headers={"X-Atlas-Ingest-Token": "secret"},
            ).status_code
            == 202
        )
        summary = client.get("/api/v1/node-summaries").json()[0]
        detail = client.get(f"/api/v1/nodes/{node_num}").json()
        for row in (summary, detail):
            assert row["latitude"] == 37.146371
            assert row["longitude"] == -93.035781
            assert row["positioned"] == 1
            assert row["position_source"] == "CONFIGURED_OBSERVER"


def test_ingestion_disabled_without_token(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "atlas.db")) as client:
        assert client.post("/api/v1/events", json=observation()).status_code == 503


def test_observer_specific_ingestion_token(tmp_path) -> None:
    app = create_app(tmp_path / "atlas.db", observer_tokens={"LZG2": "site-secret"})
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/events",
                json=observation(),
                headers={"X-Atlas-Ingest-Token": "site-secret"},
            ).status_code
            == 202
        )
        other = {**observation("b" * 32), "observer_id": "OTHER"}
        assert (
            client.post(
                "/api/v1/events",
                json=other,
                headers={"X-Atlas-Ingest-Token": "site-secret"},
            ).status_code
            == 401
        )


def test_file_backed_observer_token_and_health(tmp_path, monkeypatch) -> None:
    tokens = tmp_path / "observer-tokens.json"
    tokens.write_text('{"SITE1":"site-token"}\n', encoding="utf-8")
    sites = tmp_path / "observer-sites.json"
    sites.write_text(
        '{"SITE1":{"short_name":"S1","latitude":37.1,"longitude":-93.2}}\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ATLAS_OBSERVER_TOKENS_FILE", str(tokens))
    monkeypatch.setenv("ATLAS_OBSERVER_CONFIG_FILE", str(sites))
    heartbeat = {
        "schema_version": 1,
        "event_id": "c" * 32,
        "event": "collector_heartbeat",
        "observer_id": "SITE1",
        "observer_node_num": 123,
        "observer_node_id": "!0000007b",
        "observed_at": "2026-09-20T15:00:00Z",
        "source": "UNKNOWN",
        "mux_connected": True,
        "delivery_queue_depth": 0,
        "collector_uptime_seconds": 120,
        "mux_frames": 42,
        "connection_epoch": 2,
    }
    with TestClient(create_app(tmp_path / "atlas.db")) as client:
        assert (
            client.post(
                "/api/v1/events",
                json=heartbeat,
                headers={"X-Atlas-Ingest-Token": "site-token"},
            ).status_code
            == 202
        )
        health = client.get("/api/v1/observer-health").json()[0]
        assert health["observer_id"] == "SITE1"
        assert health["short_name"] == "S1"
        assert health["latitude"] == 37.1
        assert health["mux_frames"] == 42
        assert health["delivery_queue_depth"] == 0


def test_private_message_compatibility_derives_missing_observer_node_id(tmp_path) -> None:
    message = {
        "schema_version": 1,
        "event_id": "m" * 32,
        "event": "private_message",
        "observer_id": "BCE2",
        "observer_node_num": 3179322675,
        "observed_at": "2026-12-19T18:51:17.451Z",
        "source": "RF_OBSERVED",
        "channel_name": "Default",
        "channel_index": 0,
        "packet_id": 1541232248,
        "from_node": 2872975609,
        "to_node": 0xFFFFFFFF,
        "message_text": "Yet another Bolivar Test.",
        "rx_rssi": -40,
        "rx_snr": 6.5,
    }
    app = create_app(tmp_path / "atlas.db", observer_tokens={"BCE2": "bce2-secret"})
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/messages/events",
            json=message,
            headers={"X-Atlas-Ingest-Token": "bce2-secret"},
        )
        assert response.status_code == 202
        assert response.json() == {"accepted": True, "duplicate": False}
        messages = client.get("/api/v1/messages?channel=Default&source=rf").json()["messages"]
        assert messages[0]["message_text"] == "Yet another Bolivar Test."
        receptions = client.get(f"/api/v1/messages/{messages[0]['message_id']}/receptions").json()
        assert receptions[0]["observer_id"] == "BCE2"


def test_observer_health_uses_server_receipt_time_for_future_heartbeat(tmp_path) -> None:
    heartbeat = {
        "schema_version": 1,
        "event_id": "z" * 32,
        "event": "collector_heartbeat",
        "observer_id": "PRBS",
        "observer_node_num": 123,
        "observer_node_id": "!0000007b",
        "observed_at": "2099-01-01T00:00:00Z",
        "source": "UNKNOWN",
        "mux_connected": True,
        "delivery_queue_depth": 0,
    }
    with TestClient(create_app(tmp_path / "atlas.db", ingest_token="secret")) as client:
        assert client.post("/api/v1/events", json=heartbeat, headers={"X-Atlas-Ingest-Token": "secret"}).status_code == 202
        health = client.get("/api/v1/observer-health").json()[0]
        assert health["status"] == "rf_quiet"
        assert health["heartbeat_age_seconds"] < 5
        assert health["radio_status"] == "quiet"


def test_measured_coverage_api_includes_distance_and_age(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(
        "ATLAS_OBSERVER_CONFIG",
        json.dumps(
            {
                "LZG2": {"latitude": 30.20, "longitude": -93.75},
            }
        ),
    )
    event = {**observation(), "hop_limit": 3}
    app = create_app(tmp_path / "atlas.db", ingest_token="secret")
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/events", json=event, headers={"X-Atlas-Ingest-Token": "secret"}
            ).status_code
            == 202
        )
        samples = client.get("/api/v1/coverage/measurements?include_neighbors=false").json()
        assert len(samples) == 1
        assert samples[0]["evidence"] == "DIRECT_RF_OBSERVATION"
        assert samples[0]["confidence"] == "measured"
        assert samples[0]["rssi"] == -80
        assert samples[0]["distance_km"] > 1
        assert samples[0]["position_age_seconds"] == 0
        surface = client.get("/api/v1/coverage/surface?days=30&cell_km=3").json()
        assert surface["metadata"]["sample_count"] == 1
        assert surface["metadata"]["cell_count"] == 1
        cell = surface["features"][0]["properties"]
        assert cell["median_rssi"] == -80
        assert cell["observer_count"] == 1
        assert cell["node_count"] == 1
        reachability = client.get("/api/v1/coverage/reachability-surface").json()
        assert reachability["metadata"]["node_count"] == 1
        assert reachability["features"][0]["properties"]["hops"] == 0
        assert reachability["features"][0]["properties"]["evidence"] == "DIRECT"


def test_reachability_serialized_cache_survives_api_restart(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(
        "ATLAS_OBSERVER_CONFIG",
        json.dumps({"LZG2": {"latitude": 30.20, "longitude": -93.75}}),
    )
    database = tmp_path / "atlas.db"
    app = create_app(database, ingest_token="secret")
    with TestClient(app) as client:
        assert client.post(
            "/api/v1/events",
            json=observation(),
            headers={"X-Atlas-Ingest-Token": "secret"},
        ).status_code == 202
        first = client.get("/api/v1/coverage/reachability-surface")
        assert first.status_code == 200
        assert first.headers["x-atlas-cache-freshness"] == "300s"
        expected = first.json()

    restarted = create_app(database)

    def unexpected_read(limit):
        raise AssertionError("fresh disk cache should avoid a database read")

    monkeypatch.setattr(restarted.state.store, "list_reachability_evidence", unexpected_read)
    with TestClient(restarted) as client:
        cached = client.get("/api/v1/coverage/reachability-surface")
        assert cached.status_code == 200
        assert cached.json() == expected


def test_remote_gateway_rf_is_distinct_from_direct_collector_rf(tmp_path) -> None:
    event = {
        **observation(),
        "observer_id": "MQTT:!40974814",
        "observer_node_num": 1083656212,
        "observer_node_id": "!40974814",
        "transport_source": "LZ_MQTT",
        "mqtt_classification": "MQTT_GATEWAY_DIRECT_RF",
    }
    app = create_app(tmp_path / "atlas.db", ingest_token="secret")
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/events", json=event, headers={"X-Atlas-Ingest-Token": "secret"}
            ).status_code
            == 202
        )
        node = client.get("/api/v1/nodes").json()[0]
        assert node["source"] == "RF_OBSERVED"
        assert node["map_source"] == "REMOTE_GATEWAY_RF"
        summary = client.get("/api/v1/node-summaries").json()[0]
        assert summary["rf_observations"] == 0
        assert summary["remote_rf_observations"] == 1
        assert client.get("/api/v1/coverage/surface").json()["features"] == []
        assert summary["display_provenance"] == "REMOTE_GATEWAY_RF"


def test_browser_api_cors_for_configured_origin(tmp_path) -> None:
    app = create_app(
        tmp_path / "atlas.db",
        allowed_origins=["http://127.0.0.1:4175"],
    )
    with TestClient(app) as client:
        response = client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://127.0.0.1:4175",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:4175"


def test_simulation_is_broadcast_only(tmp_path) -> None:
    app = create_app(tmp_path / "atlas.db", ingest_token="secret", allow_simulation=True)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/simulate",
            json=observation(),
            headers={"X-Atlas-Ingest-Token": "secret"},
        )
        assert response.json() == {"broadcast": True, "persisted": False}
        assert client.get("/api/v1/health").json()["observations"] == 0
        persisted_simulation = {**observation(), "simulated": True}
        assert (
            client.post(
                "/api/v1/events",
                json=persisted_simulation,
                headers={"X-Atlas-Ingest-Token": "secret"},
            ).status_code
            == 422
        )


def test_live_broker_fanout() -> None:
    async def exercise() -> None:
        broker = LiveBroker(queue_size=2)
        async with broker.subscribe() as first, broker.subscribe() as second:
            event = observation()
            await broker.publish(event)
            assert await first.get() == event
            assert await second.get() == event

    asyncio.run(exercise())


def test_cold_quality_cache_uses_one_loader_for_concurrent_requests(tmp_path, monkeypatch):
    app = create_app(tmp_path / "atlas.db")
    calls = 0
    calls_lock = threading.Lock()
    barrier = threading.Barrier(6)

    def load(hours):
        nonlocal calls
        with calls_lock:
            calls += 1
        time.sleep(0.1)
        return []

    monkeypatch.setattr(app.state.store, "list_gateway_quality", load)
    with TestClient(app) as client:
        def request():
            barrier.wait()
            return client.get("/api/v1/quality/gateways").status_code

        with ThreadPoolExecutor(max_workers=6) as pool:
            statuses = list(pool.map(lambda _: request(), range(6)))
    assert statuses == [200] * 6
    assert calls == 1
