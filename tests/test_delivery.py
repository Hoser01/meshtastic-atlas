import io
import json
import urllib.error
from pathlib import Path

from atlas_muxdiag.delivery import DeliveryQueue, RotatingNdjson


class Response:
    status = 202

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None


def test_rotating_ndjson_is_bounded(tmp_path: Path) -> None:
    path = tmp_path / "events.ndjson"
    writer = RotatingNdjson(path, max_bytes=60, backups=2)
    for index in range(10):
        writer.write(json.dumps({"index": index, "padding": "x" * 20}))
    writer.close()
    files = sorted(tmp_path.glob("events.ndjson*"))
    assert len(files) == 3
    assert all(file.stat().st_size <= 60 for file in files)


def test_delivery_queue_survives_outage_and_recovers(tmp_path: Path, monkeypatch) -> None:
    attempts = 0

    def failing(*_args, **_kwargs):
        nonlocal attempts
        attempts += 1
        raise OSError("offline")

    monkeypatch.setattr("urllib.request.urlopen", failing)
    queue = DeliveryQueue(tmp_path / "queue.db", "https://atlas.test/events", "token")
    queue.enqueue('{"event_id":"one"}')
    assert queue.depth() == 1
    assert attempts == 1

    monkeypatch.setattr("urllib.request.urlopen", lambda *_args, **_kwargs: Response())
    queue.next_attempt = 0
    assert queue.flush() == 1
    assert queue.depth() == 0
    queue.close()


def test_delivery_queue_discards_oldest_at_limit(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("offline")),
    )
    queue = DeliveryQueue(tmp_path / "queue.db", "https://atlas.test/events", "token", max_events=2)
    queue.enqueue('{"sequence":1}')
    queue.enqueue('{"sequence":2}')
    queue.enqueue('{"sequence":3}')
    rows = queue.database.execute("SELECT payload FROM outbox ORDER BY id").fetchall()
    assert [json.loads(row[0])["sequence"] for row in rows] == [2, 3]
    queue.close()


def test_delivery_queue_identifies_atlas_to_edge_security(tmp_path: Path, monkeypatch) -> None:
    requests = []

    def capture(request, **_kwargs):
        requests.append(request)
        return Response()

    monkeypatch.setattr("urllib.request.urlopen", capture)
    queue = DeliveryQueue(tmp_path / "queue.db", "https://atlas.test/events", "token")
    queue.enqueue('{"event_id":"one"}')

    assert requests[0].get_header("User-agent").startswith("ATLAS-Observer/")
    queue.close()


def test_delivery_queue_dead_letters_permanent_422_and_continues(tmp_path: Path, monkeypatch) -> None:
    responses = [
        urllib.error.HTTPError(
            "https://atlas.test/messages/events",
            422,
            "Unprocessable Entity",
            {},
            io.BytesIO(b'{"detail":"message channel is not approved"}'),
        ),
        Response(),
    ]

    def send(*_args, **_kwargs):
        response = responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr("urllib.request.urlopen", send)
    queue = DeliveryQueue(tmp_path / "queue.db", "https://atlas.test/messages/events", "token")
    queue.enqueue('{"event_id":"rejected","channel_name":"PezMesh"}')
    queue.enqueue('{"event_id":"valid","channel_name":"Default"}')

    assert queue.depth() == 0
    dead_letter = queue.database.execute(
        "SELECT status, reason, payload FROM dead_letters"
    ).fetchone()
    assert dead_letter == (422, "HTTP 422", '{"event_id":"rejected","channel_name":"PezMesh"}')
    queue.close()


def test_delivery_queue_retries_rate_limit_responses(tmp_path: Path, monkeypatch) -> None:
    response = urllib.error.HTTPError(
        "https://atlas.test/events", 429, "Too Many Requests", {}, io.BytesIO()
    )
    monkeypatch.setattr("urllib.request.urlopen", lambda *_args, **_kwargs: (_ for _ in ()).throw(response))
    queue = DeliveryQueue(tmp_path / "queue.db", "https://atlas.test/events", "token")
    queue.enqueue('{"event_id":"rate-limited"}')

    assert queue.depth() == 1
    assert queue.database.execute("SELECT count(*) FROM dead_letters").fetchone()[0] == 0
    queue.close()
