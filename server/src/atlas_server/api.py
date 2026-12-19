"""Central ATLAS REST and live SSE API."""

from __future__ import annotations

import asyncio
import html
import hmac
import ipaddress
import json
import logging
import math
import os
import sqlite3
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent

from .diagnostics import RateLimitedWarning
from .live import LiveBroker
from .store import AtlasStore, EventValidationError

LOGGER = logging.getLogger(__name__)

_LINK_PREVIEW_MAX_BYTES = 512 * 1024
_LINK_PREVIEW_TIMEOUT_SECONDS = 5
_LINK_PREVIEW_MAX_REDIRECTS = 3


class _LinkPreviewParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.metadata: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "meta":
            return
        values = {key.lower(): value for key, value in attrs if value is not None}
        key = (values.get("property") or values.get("name") or "").lower()
        content = html.unescape((values.get("content") or "").strip())
        if key in {"og:title", "og:description", "og:image", "twitter:title", "twitter:description", "twitter:image"} and content:
            self.metadata.setdefault(key, content)


def _validate_preview_url(value: str) -> str:
    parsed = urllib.parse.urlsplit(value.strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("only public http(s) URLs are allowed")
    if parsed.username or parsed.password:
        raise ValueError("URLs with credentials are not allowed")
    try:
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except (OSError, ValueError) as exc:
        raise ValueError("URL host could not be resolved") from exc
    if not addresses:
        raise ValueError("URL host could not be resolved")
    for address in addresses:
        host = address[4][0]
        ip = ipaddress.ip_address(host)
        if any((ip.is_private, ip.is_loopback, ip.is_link_local, ip.is_reserved, ip.is_multicast, ip.is_unspecified)):
            raise ValueError("private or reserved network targets are not allowed")
    return urllib.parse.urlunsplit((parsed.scheme.lower(), parsed.netloc, parsed.path or "/", parsed.query, ""))


class _SafePreviewRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self) -> None:
        super().__init__()
        self.redirects = 0

    def redirect_request(self, request: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> urllib.request.Request | None:
        self.redirects += 1
        if self.redirects > _LINK_PREVIEW_MAX_REDIRECTS:
            raise urllib.error.HTTPError(newurl, code, "too many redirects", headers, fp)
        safe_url = _validate_preview_url(newurl)
        return super().redirect_request(request, fp, code, msg, headers, safe_url)


def _fetch_link_preview(value: str) -> dict[str, str | bool | None]:
    url = _validate_preview_url(value)
    result: dict[str, str | bool | None] = {"url": url, "title": None, "description": None, "image": None, "unavailable": False}
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1",
            "User-Agent": "ATLAS link preview/1.0",
        },
    )
    opener = urllib.request.build_opener(_SafePreviewRedirectHandler())
    try:
        with opener.open(request, timeout=_LINK_PREVIEW_TIMEOUT_SECONDS) as response:
            content_type = response.headers.get_content_type().lower()
            if content_type not in {"text/html", "application/xhtml+xml"}:
                result["unavailable"] = True
                return result
            body = response.read(_LINK_PREVIEW_MAX_BYTES + 1)
            if len(body) > _LINK_PREVIEW_MAX_BYTES:
                result["unavailable"] = True
                return result
            charset = response.headers.get_content_charset() or "utf-8"
            parser = _LinkPreviewParser()
            parser.feed(body.decode(charset, errors="replace"))
            metadata = parser.metadata
            result["title"] = metadata.get("og:title") or metadata.get("twitter:title")
            result["description"] = metadata.get("og:description") or metadata.get("twitter:description")
            image = metadata.get("og:image") or metadata.get("twitter:image")
            if image:
                image_url = urllib.parse.urljoin(response.url, image)
                image_parts = urllib.parse.urlsplit(image_url)
                if image_parts.scheme.lower() in {"http", "https"} and image_parts.hostname and not image_parts.username and not image_parts.password:
                    result["image"] = urllib.parse.urlunsplit((image_parts.scheme.lower(), image_parts.netloc, image_parts.path or "/", image_parts.query, ""))
    except (OSError, UnicodeError, ValueError, urllib.error.URLError):
        # Link previews are best-effort; the client keeps its hostname/path fallback.
        result["unavailable"] = True
        return result
    return result


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radians = math.pi / 180
    dlat = (lat2 - lat1) * radians
    dlon = (lon2 - lon1) * radians
    value = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1 * radians) * math.cos(lat2 * radians) * math.sin(dlon / 2) ** 2
    )
    return 6371.0088 * 2 * math.atan2(math.sqrt(value), math.sqrt(1 - value))


def create_app(
    database: Path | str | None = None,
    ingest_token: str | None = None,
    allow_simulation: bool = False,
    allowed_origins: list[str] | None = None,
    observer_tokens: dict[str, str] | None = None,
    prediction_dir: Path | str | None = None,
) -> FastAPI:
    database = database or os.environ.get("ATLAS_DATABASE", "data/atlas.db")
    if ingest_token is None:
        ingest_token = os.environ.get("ATLAS_INGEST_TOKEN")
    prediction_dir = Path(
        prediction_dir or os.environ.get("ATLAS_COVERAGE_DIR", "/var/lib/atlas/coverage/current")
    )
    if allowed_origins is None:
        configured_origins = os.environ.get(
            "ATLAS_ALLOWED_ORIGINS",
            "http://127.0.0.1:4175,http://localhost:4175",
        )
        allowed_origins = [
            origin.strip() for origin in configured_origins.split(",") if origin.strip()
        ]
    store = AtlasStore(database)
    broker = LiveBroker()
    observer_config = json.loads(os.environ.get("ATLAS_OBSERVER_CONFIG", "{}"))
    observer_config_file = os.environ.get("ATLAS_OBSERVER_CONFIG_FILE")
    if observer_config_file:
        with Path(observer_config_file).open(encoding="utf-8") as stream:
            file_config = json.load(stream)
        if not isinstance(file_config, dict):
            raise RuntimeError("observer config file must contain a JSON object")
        observer_config.update(file_config)
    if observer_tokens is None:
        tokens_file = os.environ.get("ATLAS_OBSERVER_TOKENS_FILE")
        if tokens_file:
            with Path(tokens_file).open(encoding="utf-8") as stream:
                observer_tokens = json.load(stream)
        else:
            observer_tokens = json.loads(os.environ.get("ATLAS_OBSERVER_TOKENS", "{}"))
    if not isinstance(observer_tokens, dict) or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in observer_tokens.items()
    ):
        raise RuntimeError("observer tokens must be a string-to-string JSON object")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        yield
        store.close()

    app = FastAPI(title="ATLAS API", version="0.3.55", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Atlas-Ingest-Token"],
    )
    app.state.store = store
    app.state.broker = broker
    request_warnings = RateLimitedWarning(
        LOGGER,
        float(os.environ.get("ATLAS_DIAGNOSTIC_LOG_INTERVAL_SECONDS", "60")),
    )
    slow_request_seconds = float(os.environ.get("ATLAS_SLOW_REQUEST_SECONDS", "1"))

    @app.middleware("http")
    async def log_slow_requests(request: Request, call_next: Any) -> Any:
        started = time.monotonic()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = time.monotonic() - started
            if duration >= slow_request_seconds:
                # Deliberately omit query strings, headers, bodies, and client addresses.
                request_warnings.emit(
                    f"{request.method}:{request.url.path}",
                    "slow API request method=%s path=%s status_code=%d duration_seconds=%.3f",
                    request.method,
                    request.url.path,
                    status_code,
                    duration,
                )
    response_cache: dict[str, tuple[float, Any]] = {}
    response_cache_refreshing: set[str] = set()
    response_cache_lock = threading.Lock()
    response_cache_load_locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
    serialized_cache_dir = Path(database).resolve().parent / "response-cache"

    def cached_response(key: str, ttl: float, loader: Any) -> Any:
        """Return stale data immediately while one background thread refreshes it."""
        now = time.monotonic()
        with response_cache_lock:
            cached = response_cache.get(key)
            if cached and now - cached[0] < ttl:
                return cached[1]
            if cached:
                if key not in response_cache_refreshing:
                    response_cache_refreshing.add(key)

                    def refresh() -> None:
                        try:
                            value = loader()
                            with response_cache_lock:
                                response_cache[key] = (time.monotonic(), value)
                        finally:
                            with response_cache_lock:
                                response_cache_refreshing.discard(key)

                    threading.Thread(target=refresh, daemon=True, name=f"cache-{key}").start()
                return cached[1]
        # One cold loader per key prevents identical expensive dashboard requests from
        # stampeding SQLite before the first result has populated the cache.
        with response_cache_load_locks[key]:
            with response_cache_lock:
                cached = response_cache.get(key)
                if cached and time.monotonic() - cached[0] < ttl:
                    return cached[1]
            value = loader()
            with response_cache_lock:
                response_cache[key] = (time.monotonic(), value)
            return value

    def cached_serialized_response(
        key: str,
        ttl: float,
        loader: Any,
    ) -> Response:
        """Cache public JSON bytes in memory and on disk with stale-while-refresh behavior."""
        cache_path = serialized_cache_dir / f"{key}.json"
        with response_cache_lock:
            cached = response_cache.get(key)
            if cached is None and cache_path.is_file():
                try:
                    age = max(0.0, time.time() - cache_path.stat().st_mtime)
                    response_cache[key] = (time.monotonic() - age, cache_path.read_bytes())
                except OSError:
                    pass

        def load_bytes() -> bytes:
            started = time.monotonic()
            value = loader()
            built = time.monotonic()
            encoded = json.dumps(value, separators=(",", ":"), allow_nan=False).encode()
            serialized = time.monotonic()
            if serialized - started >= slow_request_seconds:
                request_warnings.emit(
                    f"serialized-response:{key}",
                    "slow serialized response cache_key=%s build_seconds=%.3f serialization_seconds=%.3f byte_count=%d total_seconds=%.3f",
                    key,
                    built - started,
                    serialized - built,
                    len(encoded),
                    serialized - started,
                )
            try:
                serialized_cache_dir.mkdir(parents=True, exist_ok=True)
                temporary = cache_path.with_suffix(".tmp")
                temporary.write_bytes(encoded)
                temporary.replace(cache_path)
            except OSError:
                LOGGER.exception("failed to persist serialized response cache key=%s", key)
            return encoded

        content = cached_response(key, ttl, load_bytes)
        return Response(
            content=content,
            media_type="application/json",
            headers={
                "Cache-Control": f"public, max-age=60, stale-while-revalidate={max(0, int(ttl) - 60)}",
                "X-Atlas-Cache-Freshness": f"{int(ttl)}s",
            },
        )

    def cached_node_summaries(limit: int) -> list[dict[str, Any]]:
        rows = cached_response("node-summaries", 60, lambda: store.list_node_summaries(10000))
        return rows[:limit]

    def apply_configured_observer_position(row: dict[str, Any]) -> dict[str, Any]:
        """Use trusted site coordinates when an observer has not sent a position packet."""
        if row.get("latitude") is not None and row.get("longitude") is not None:
            return row
        configured = next(
            (
                value
                for value in observer_config.values()
                if value.get("observer_node_num") == row.get("node_num")
            ),
            None,
        )
        if configured is None:
            return row
        latitude = configured.get("latitude")
        longitude = configured.get("longitude")
        if not isinstance(latitude, (int, float)) or not isinstance(longitude, (int, float)):
            return row
        return {
            **row,
            "latitude": latitude,
            "longitude": longitude,
            "positioned": 1,
            "position_source": "CONFIGURED_OBSERVER",
        }

    @app.get("/api/v1/healthz")
    async def healthz() -> JSONResponse:
        """Process liveness only: deliberately performs no database or feed work."""
        return JSONResponse({"status": "ok", "check": "liveness", "dependencies_checked": False},
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/v1/readyz")
    def readyz() -> JSONResponse:
        """Cheap database metadata read; does not assert collector/feed health."""
        try:
            uri = Path(database).resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=0.05)) as connection:
                connection.execute("SELECT name FROM sqlite_schema LIMIT 1").fetchone()
        except (sqlite3.Error, OSError, ValueError):
            return JSONResponse({"status": "error", "check": "readiness", "database": "unavailable"},
                                status_code=503, headers={"Cache-Control": "no-store"})
        return JSONResponse({"status": "ok", "check": "readiness", "database": "readable",
                             "scope": "Database metadata read only; collectors and full queries are not checked"},
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        stats = store.stats()
        return {
            "status": "ok",
            "schema_version": 1,
            "single_observer_mode": stats["observers"] < 2,
            "multi_observer_field_validated": False,
            **stats,
        }

    @app.get("/api/v1/observers")
    def observers() -> list[dict[str, Any]]:
        def load() -> list[dict[str, Any]]:
            rows = store.list_observers()
            for row in rows:
                row.update(observer_config.get(row["observer_id"], {}))
            return rows

        return cached_response("observers", 60, load)

    @app.get("/api/v1/observer-health")
    def observer_health() -> list[dict[str, Any]]:
        rows = {row["observer_id"]: row for row in store.list_observer_health()}
        now = datetime.now(timezone.utc)
        for observer_id, configured in observer_config.items():
            row = rows.setdefault(observer_id, {"observer_id": observer_id, "last_heartbeat": None})
            row.update({key: value for key, value in configured.items() if key not in row})
        for row in rows.values():
            timestamp = row.get("last_heartbeat_received_at")
            age = None
            if timestamp:
                parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                age = (now - parsed).total_seconds()
                # Historical rows predate server receipt timestamps. A future
                # client timestamp must fail closed instead of looking live.
                age = 181.0 if age < 0 else age
            row["heartbeat_age_seconds"] = age
            rf_timestamp = row.get("last_rf_observation")
            rf_age = None
            if rf_timestamp:
                rf_age = max(
                    0.0,
                    (now - datetime.fromisoformat(rf_timestamp.replace("Z", "+00:00"))).total_seconds(),
                )
            row["rf_activity_age_seconds"] = rf_age
            row["radio_status"] = (
                "mux_disconnected"
                if not row.get("mux_connected")
                else "active"
                if rf_age is not None and rf_age <= 3600
                else "quiet"
            )
            row["status"] = (
                "offline"
                if age is None or age > 180
                else "degraded"
                if not row.get("mux_connected") or row.get("delivery_queue_depth", 0) > 0
                else "rf_quiet"
                if rf_age is None or rf_age > 3600
                else "online"
            )
        return sorted(rows.values(), key=lambda row: row["observer_id"])

    @app.get("/api/v1/transmissions")
    def transmissions(
        limit: int = Query(100, ge=1, le=1000), before: str | None = None
    ) -> list[dict[str, Any]]:
        return store.list_transmissions(limit, before)

    @app.get("/api/v1/transmissions/{transmission_id}")
    def transmission(transmission_id: int) -> dict[str, Any]:
        result = store.get_transmission(transmission_id)
        if result is None:
            raise HTTPException(404, "transmission not found")
        return result

    @app.get("/api/v1/observations")
    def observations(
        limit: int = Query(100, ge=1, le=1000),
        observer_id: str | None = None,
        before: str | None = None,
    ) -> list[dict[str, Any]]:
        return store.list_observations(limit, observer_id, before)

    @app.get("/api/v1/positions")
    def positions(
        limit: int = Query(500, ge=1, le=5000),
        node_num: int | None = None,
        before: str | None = None,
    ) -> list[dict[str, Any]]:
        return store.list_positions(limit, node_num, before)

    @app.get("/api/v1/activity/timeline")
    def activity_timeline(minutes: int = Query(15, ge=5, le=120)) -> dict[str, Any]:
        return cached_response(
            f"activity-timeline-{minutes}", 15, lambda: store.activity_timeline(minutes)
        )

    @app.get("/api/v1/nodes")
    def nodes(limit: int = Query(500, ge=1, le=5000)) -> list[dict[str, Any]]:
        return store.list_nodes(limit)

    @app.get("/api/v1/node-summaries")
    def node_summaries(limit: int = Query(5000, ge=1, le=10000)) -> list[dict[str, Any]]:
        return [apply_configured_observer_position(row) for row in cached_node_summaries(limit)]

    @app.get("/api/v1/map-feed")
    def map_feed() -> dict[str, dict[str, Any]]:
        """Compatibility feed for the legacy LZMesh map without replacing old feeders."""
        now = datetime.now(timezone.utc)
        result: dict[str, dict[str, Any]] = {}
        latest_telemetry = store.latest_telemetry_by_node()
        for raw_row in cached_node_summaries(10000):
            row = apply_configured_observer_position(raw_row)
            activity_at = row.get("last_packet_seen") or row.get("last_heard")
            age_minutes = 999_999
            if activity_at:
                parsed = datetime.fromisoformat(str(activity_at).replace("Z", "+00:00"))
                age_minutes = max(0, int((now - parsed).total_seconds() // 60))
            node_num = int(row["node_num"])
            telemetry = latest_telemetry.get(node_num)
            legacy_telemetry = None
            if telemetry:
                metrics = telemetry["metrics"]
                legacy_telemetry = {
                    "ts": telemetry["observed_at"],
                    "variant": telemetry["variant"],
                    "battery": metrics.get("battery_level"),
                    "voltage": metrics.get("voltage"),
                    "ch_util": metrics.get("channel_utilization"),
                    "temp_c": metrics.get("temperature"),
                    "rh": metrics.get("relative_humidity"),
                    "pressure_hpa": metrics.get("barometric_pressure"),
                    "gas_kohm": metrics.get("gas_resistance"),
                    "metrics": metrics,
                    "source": telemetry["source"],
                }
            result[str(node_num)] = {
                "id": f"0x{node_num & 0xFFFFFFFF:x}",
                "node_num": node_num,
                "short_name": row.get("short_name"),
                "name": row.get("long_name"),
                "firmware_version": row.get("firmware_version"),
                "hardware_model": row.get("hardware_model"),
                "role": row.get("role"),
                "lat": row.get("latitude"),
                "lng": row.get("longitude"),
                "alt": row.get("altitude"),
                "ageMin": age_minutes,
                "activity_at": activity_at,
                "position_at": row.get("position_observed_at"),
                "identity_at": row.get("identity_updated_at"),
                "position_source": row.get("position_source", "PACKET"),
                "src_rf": bool(row.get("rf_observations")),
                "src_mqtt": bool(row.get("mqtt_observations")),
                "last_source": row.get("display_provenance"),
                "observer_id": row.get("latest_rf_observer_id"),
                "rf_observed_at": row.get("latest_rf_observed_at"),
                "telemetry": legacy_telemetry,
            }
        return result

    @app.get("/api/v1/telemetry")
    def telemetry(
        limit: int = Query(500, ge=1, le=5000), node_num: int | None = None
    ) -> list[dict[str, Any]]:
        return store.list_telemetry(limit, node_num)

    def csv_values(value: str | None) -> list[str]:
        return [item.strip() for item in (value or "").split(",") if item.strip()]

    @app.get("/api/v1/telemetry/collectors")
    def telemetry_collectors() -> list[dict[str, Any]]:
        """Managed collector registry plus the metrics actually present in telemetry."""
        health = {row["observer_id"]: row for row in store.list_observer_health()}
        for observer_id, configured in observer_config.items():
            row = health.setdefault(observer_id, {"observer_id": observer_id})
            row.update({key: value for key, value in configured.items() if key not in row})
        available = store.telemetry_latest_for_observers(list(health))
        metrics: dict[str, set[str]] = defaultdict(set)
        for row in available:
            metrics[row["observer_id"]].add(row["metric"])
        now = datetime.now(timezone.utc)
        result = []
        for observer_id, row in sorted(health.items()):
            heartbeat = row.get("last_heartbeat")
            age = None
            if heartbeat:
                age = max(0.0, (now - datetime.fromisoformat(heartbeat.replace("Z", "+00:00"))).total_seconds())
            result.append({
                **row,
                "heartbeat_age_seconds": age,
                "status": (
                    "offline" if age is None or age > 180 else
                    "degraded" if not row.get("mux_connected") or row.get("delivery_queue_depth", 0) > 0 else
                    "online"
                ),
                "available_metrics": sorted(metrics.get(observer_id, set())),
            })
        return result

    @app.get("/api/v1/telemetry/latest")
    def telemetry_latest(
        collector_ids: str | None = Query(None, alias="collectorIds"),
        node_nums: str | None = Query(None, alias="nodeNums"),
    ) -> list[dict[str, Any]]:
        nodes = [int(value) for value in csv_values(node_nums) if value.isdigit()]
        return store.telemetry_latest_for_observers(csv_values(collector_ids) or None, nodes or None)

    @app.get("/api/v1/telemetry/series")
    def telemetry_series(
        start: str,
        end: str,
        collector_ids: str | None = Query(None, alias="collectorIds"),
        node_nums: str | None = Query(None, alias="nodeNums"),
        metric_names: str | None = Query(None, alias="metrics"),
    ) -> dict[str, Any]:
        try:
            start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
            end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(422, "start and end must be ISO timestamps") from exc
        if end_dt <= start_dt or (end_dt - start_dt).total_seconds() > 3 * 365 * 86400:
            raise HTTPException(422, "invalid or oversized telemetry range")
        span = (end_dt - start_dt).total_seconds()
        bucket_seconds = max(60, math.ceil(span / 240))
        nodes = [int(value) for value in csv_values(node_nums) if value.isdigit()]
        points = store.telemetry_series(
            start_dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            end_dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            csv_values(collector_ids) or None,
            nodes or None,
            csv_values(metric_names) or None,
            bucket_seconds,
        )
        return {"bucketSeconds": bucket_seconds, "points": points, "partial": False}

    @app.get("/api/v1/messages")
    def messages(channel: str | None = None, source: str = Query("both", pattern="^(rf|mqtt|both)$"), limit: int = Query(100, ge=1, le=200), before: str | None = None) -> JSONResponse:
        return JSONResponse({"enabled": True, "channels": store.list_message_channels(), "messages": store.list_messages(limit, channel, source, before)}, headers={"Cache-Control": "no-store"})

    @app.get("/api/v1/messages/channels")
    def message_channels() -> JSONResponse:
        return JSONResponse({"enabled": True, "channels": store.list_message_channels()}, headers={"Cache-Control": "no-store"})

    @app.get("/api/v1/link-preview")
    async def link_preview(url: str = Query(..., min_length=1, max_length=2048)) -> JSONResponse:
        try:
            preview = await run_in_threadpool(_fetch_link_preview, url)
        except ValueError:
            preview = {"url": url.strip(), "title": None, "description": None, "image": None, "unavailable": True}
        return JSONResponse(preview, headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/api/v1/messages/{message_id}/receptions")
    def message_receptions(message_id: str) -> JSONResponse:
        return JSONResponse(store.message_receptions(message_id), headers={"Cache-Control": "no-store"})

    @app.post("/api/v1/messages/events", status_code=202)
    async def ingest_private_message(event: dict[str, Any], x_atlas_ingest_token: str | None = Header(default=None)) -> dict[str, Any]:
        authorize(x_atlas_ingest_token, event.get("observer_id"))
        event = normalize_private_message_event(event)
        if event.get("event") != "private_message":
            raise HTTPException(422, "private companion event required")
        try:
            accepted = await run_in_threadpool(store.ingest, event)
        except EventValidationError as exc:
            LOGGER.warning(
                "private message companion rejected observer_id=%s channel_name=%s "
                "channel_index=%s packet_id=%s from_node=%s reason=%s",
                event.get("observer_id"),
                event.get("channel_name"),
                event.get("channel_index"),
                event.get("packet_id"),
                event.get("from_node"),
                str(exc),
            )
            raise HTTPException(422, str(exc)) from exc
        if accepted:
            await broker.publish(event)
        return {"accepted": accepted, "duplicate": not accepted}

    @app.get("/api/v1/quality")
    def quality() -> dict[str, Any]:
        return cached_response("quality", 60, lambda: store.quality_metrics(24))

    @app.get("/api/v1/quality/gateways")
    def quality_gateways(hours: float = Query(24, gt=0, le=24 * 30)) -> list[dict[str, Any]]:
        return cached_response(
            f"quality-gateways:{hours}", 60, lambda: store.list_gateway_quality(hours)
        )

    @app.get("/api/v1/quality/gateways/{node_num}")
    def quality_gateway(
        node_num: int,
        hours: float = Query(24, gt=0, le=24 * 30),
    ) -> dict[str, Any]:
        result = store.get_gateway_quality(node_num, hours)
        if result is None:
            raise HTTPException(404, "gateway not found")
        return result

    @app.get("/api/v1/quality/packets")
    def quality_packets(
        limit: int = Query(100, ge=1, le=2000),
        hours: float = Query(24, gt=0, le=24 * 30),
    ) -> list[dict[str, Any]]:
        return store.list_logical_packets(limit, hours)

    @app.get("/api/v1/quality/packets/{sender}/{packet_id}")
    def quality_packet(sender: int, packet_id: int) -> dict[str, Any]:
        result = store.get_logical_packet(sender, packet_id)
        if result is None:
            raise HTTPException(404, "logical packet not found")
        return result

    @app.get("/api/v1/quality/warnings")
    def quality_warnings(
        limit: int = Query(200, ge=1, le=2000),
        hours: float = Query(24, gt=0, le=24 * 30),
    ) -> list[dict[str, Any]]:
        return cached_response(
            f"quality-warnings:{limit}:{hours}",
            60,
            lambda: store.list_quality_warnings(limit, hours),
        )

    @app.get("/api/v1/nodes/{node_num}")
    def node_summary(node_num: int) -> dict[str, Any]:
        result = store.get_node_detail(node_num)
        if result is None:
            raise HTTPException(404, "node not found")
        return apply_configured_observer_position(result)

    @app.get("/api/v1/nodes/{node_num}/activity")
    def node_activity(
        node_num: int,
        limit: int = Query(250, ge=1, le=2000),
    ) -> list[dict[str, Any]]:
        if store.get_node_summary(node_num) is None:
            raise HTTPException(404, "node not found")
        return store.list_node_activity(node_num, limit)

    @app.get("/api/v1/coverage/measurements")
    def coverage_measurements(
        limit: int = Query(5000, ge=1, le=20000),
        include_neighbors: bool = True,
    ) -> list[dict[str, Any]]:
        now = datetime.now(timezone.utc)

        def age_seconds(value: str) -> float:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return max(0.0, (now - parsed).total_seconds())

        result: list[dict[str, Any]] = []
        for row in store.list_rf_measurements(limit):
            configured = observer_config.get(row["observer_id"], {})
            receiver_lat = configured.get("latitude", row.get("receiver_latitude"))
            receiver_lon = configured.get("longitude", row.get("receiver_longitude"))
            distance = None
            if isinstance(receiver_lat, (int, float)) and isinstance(receiver_lon, (int, float)):
                distance = _haversine_km(
                    row["latitude"], row["longitude"], receiver_lat, receiver_lon
                )
            result.append(
                {
                    **row,
                    "receiver_node": configured.get("observer_node_num", row["receiver_node"]),
                    "receiver_latitude": receiver_lat,
                    "receiver_longitude": receiver_lon,
                    "distance_km": distance,
                    "age_seconds": age_seconds(row["observed_at"]),
                    "position_age_seconds": max(
                        0.0,
                        age_seconds(row["position_observed_at"]) - age_seconds(row["observed_at"]),
                    ),
                    "confidence": "measured",
                }
            )
        if include_neighbors:
            for row in store.list_neighbor_measurements(min(limit, 5000)):
                result.append(
                    {
                        **row,
                        "transmitter_node": row["neighbor_node"],
                        "receiver_node": row["reporter_node"],
                        "rssi": None,
                        "hops": 0,
                        "evidence": "NEIGHBORINFO_SNR",
                        "distance_km": _haversine_km(
                            row["latitude"],
                            row["longitude"],
                            row["receiver_latitude"],
                            row["receiver_longitude"],
                        ),
                        "age_seconds": age_seconds(row["observed_at"]),
                        "position_age_seconds": max(
                            0.0,
                            age_seconds(row["position_observed_at"])
                            - age_seconds(row["observed_at"]),
                        ),
                        "confidence": "neighbor_report",
                    }
                )
        result.sort(key=lambda item: item["observed_at"], reverse=True)
        return result[:limit]

    @app.get("/api/v1/coverage/surface")
    def coverage_surface(
        days: float = Query(30, gt=0, le=90),
        cell_km: float = Query(3, ge=1, le=20),
    ) -> dict[str, Any]:
        """Aggregate direct, registered collector evidence into map cells."""
        now = datetime.now(timezone.utc)
        lat_step = cell_km / 111.32
        buckets: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
        seen: set[tuple[str, int, Any]] = set()
        for row in store.list_rf_measurements(20000):
            observer_id = row["observer_id"]
            if observer_id not in observer_config or observer_id.startswith("MQTT:"):
                continue
            observed = datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00"))
            positioned = datetime.fromisoformat(row["position_observed_at"].replace("Z", "+00:00"))
            age = max(0.0, (now - observed).total_seconds())
            if age > days * 86400 or max(0.0, (observed - positioned).total_seconds()) > 86400:
                continue
            raw_rssi, raw_snr = row.get("rssi"), row.get("snr")
            rssi = float(raw_rssi) if isinstance(raw_rssi, (int, float)) and -140 <= raw_rssi <= -20 else None
            snr = float(raw_snr) if isinstance(raw_snr, (int, float)) and -30 <= raw_snr <= 20 else None
            if rssi is None and snr is None:
                continue
            unique = (observer_id, row["transmitter_node"], row.get("packet_id") or row["event_id"])
            if unique in seen:
                continue
            seen.add(unique)
            latitude, longitude = float(row["latitude"]), float(row["longitude"])
            lon_step = cell_km / (111.32 * max(0.2, math.cos(latitude * math.pi / 180)))
            key = (math.floor(latitude / lat_step), math.floor(longitude / lon_step))
            buckets[key].append({**row, "rssi": rssi, "snr": snr, "age": age,
                                 "lat_step": lat_step, "lon_step": lon_step})

        features: list[dict[str, Any]] = []
        for (lat_index, lon_index), rows in buckets.items():
            support: dict[tuple[str, int, int], dict[str, Any]] = {}
            for row in rows:
                hour = int(datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00")).timestamp() // 3600)
                key = (row["observer_id"], row["transmitter_node"], hour)
                if key not in support or row["observed_at"] > support[key]["observed_at"]:
                    support[key] = row
            evidence = list(support.values())
            rssis = sorted(row["rssi"] for row in evidence if row["rssi"] is not None)
            snrs = sorted(row["snr"] for row in evidence if row["snr"] is not None)
            median_rssi = rssis[len(rssis) // 2] if rssis else None
            median_snr = snrs[len(snrs) // 2] if snrs else None
            signal = ((median_rssi + 120) / 75 if median_rssi is not None else ((median_snr or -20) + 20) / 30)
            signal = max(0.0, min(1.0, signal))
            observer_count = len({row["observer_id"] for row in evidence})
            node_count = len({row["transmitter_node"] for row in evidence})
            day_count = len({row["observed_at"][:10] for row in evidence})
            confidence = min(1.0, 0.12 + .12 * min(4, observer_count) + .05 * min(6, node_count)
                             + .03 * min(5, day_count) + .01 * min(15, len(evidence)))
            recency = max(.18, 2 ** (-min(row["age"] for row in evidence) / (7 * 86400)))
            template = evidence[0]
            south, north = lat_index * template["lat_step"], (lat_index + 1) * template["lat_step"]
            west, east = lon_index * template["lon_step"], (lon_index + 1) * template["lon_step"]
            features.append({"type": "Feature", "properties": {
                "sample_count": len(rows), "support_count": len(evidence),
                "observer_count": observer_count, "node_count": node_count,
                "median_rssi": median_rssi, "median_snr": median_snr,
                "signal_score": round(signal, 3), "confidence": round(confidence, 3),
                "display_opacity": round(confidence * recency, 3),
                "latest_observed_at": max(row["observed_at"] for row in evidence),
            }, "geometry": {"type": "Polygon", "coordinates": [[
                [west, south], [east, south], [east, north], [west, north], [west, south]
            ]]}})
        return {"type": "FeatureCollection", "features": features, "metadata": {
            "sample_count": sum(len(rows) for rows in buckets.values()), "cell_count": len(features),
            "cell_km": cell_km, "window_days": days,
        }}

    @app.get("/api/v1/coverage/reachability-surface")
    def reachability_surface(
        days: float = Query(30, gt=0, le=90),
        limit: int = Query(20000, ge=1000, le=500000),
    ) -> Response:
        """Positioned endpoints known to have reached registered collectors over RF."""
        def build_surface() -> dict[str, Any]:
            started = time.monotonic()
            now = datetime.now(timezone.utc)
            latest: dict[tuple[str, int, int], dict[str, Any]] = {}
            for row in store.list_reachability_evidence(limit):
                if row["observer_id"] not in observer_config or row["observer_id"].startswith("MQTT:"):
                    continue
                observed = datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00"))
                positioned = datetime.fromisoformat(row["position_observed_at"].replace("Z", "+00:00"))
                age = max(0.0, (now - observed).total_seconds())
                position_age = max(0.0, (observed - positioned).total_seconds())
                hops = max(0, int(row.get("hop_start") or 0) - int(row.get("hop_limit") or 0))
                if age > days * 86400 or position_age > 7 * 86400 or hops > 7:
                    continue
                hour = int(observed.timestamp() // 3600)
                key = (row["observer_id"], row["transmitter_node"], hour)
                if key not in latest:
                    latest[key] = {**row, "age_seconds": age, "hops": hops}

            features = []
            for row in latest.values():
                hop_weight = 1 / (1 + 0.45 * row["hops"])
                recency = max(.08, 2 ** (-row["age_seconds"] / (7 * 86400)))
                features.append({"type": "Feature", "properties": {
                    "observer_id": row["observer_id"], "transmitter_node": row["transmitter_node"],
                    "hops": row["hops"], "weight": round(hop_weight * recency, 4),
                    "hop_weight": round(hop_weight, 4), "age_seconds": round(row["age_seconds"]),
                    "evidence": "DIRECT" if row["hops"] == 0 else "MULTIHOP_REACHABILITY",
                }, "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]}})
            result = {"type": "FeatureCollection", "features": features, "metadata": {
                "sample_count": len(features),
                "node_count": len({row["transmitter_node"] for row in latest.values()}),
                "observer_count": len({row["observer_id"] for row in latest.values()}),
                "window_days": days,
                "raw_observation_limit": limit,
            }}
            duration = time.monotonic() - started
            if duration >= slow_request_seconds:
                request_warnings.emit(
                    "reachability-build",
                    "slow response build operation=reachability_surface duration_seconds=%.3f feature_count=%d",
                    duration,
                    len(features),
                )
            return result

        ttl = float(os.environ.get("ATLAS_REACHABILITY_CACHE_SECONDS", "300"))
        cache_days = format(days, "g").replace(".", "_")
        return cached_serialized_response(
            f"reachability-{cache_days}-{limit}",
            ttl,
            build_surface,
        )

    @app.get("/api/v1/coverage/predicted", response_class=FileResponse)
    def predicted_coverage() -> FileResponse:
        """Serve the last successfully generated terrain-model artifact."""
        path = prediction_dir / "predicted.geojson"
        if not path.is_file():
            raise HTTPException(503, "predicted coverage has not been generated")
        return FileResponse(
            path,
            media_type="application/geo+json",
            headers={"Cache-Control": "public, max-age=3600, stale-while-revalidate=86400"},
        )

    @app.get("/api/v1/coverage/predicted/metadata", response_class=FileResponse)
    def predicted_coverage_metadata() -> FileResponse:
        path = prediction_dir / "metadata.json"
        if not path.is_file():
            raise HTTPException(503, "predicted coverage has not been generated")
        return FileResponse(
            path,
            media_type="application/json",
            headers={"Cache-Control": "public, max-age=3600, stale-while-revalidate=86400"},
        )

    @app.get("/api/v1/coverage/predicted.png", response_class=FileResponse)
    def predicted_coverage_raster() -> FileResponse:
        """Serve the pre-rendered nightly prediction for fast map display."""
        path = prediction_dir / "predicted.png"
        if not path.is_file():
            raise HTTPException(503, "predicted coverage raster has not been generated")
        return FileResponse(
            path,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400, stale-while-revalidate=604800"},
        )

    @app.get("/api/v1/activity")
    def activity(limit: int = Query(100, ge=1, le=1000)) -> list[dict[str, Any]]:
        return store.list_activity(limit)

    @app.get("/api/v1/packet-lifecycles")
    def packet_lifecycles(limit: int = Query(100, ge=1, le=1000)) -> list[dict[str, Any]]:
        return store.list_packet_lifecycles(limit)

    def authorize(token: str | None, observer_id: str | None = None) -> None:
        if not observer_tokens and not ingest_token:
            raise HTTPException(503, "live ingestion is disabled")
        expected = observer_tokens.get(observer_id) if observer_id else None
        expected = expected or ingest_token
        if not expected:
            raise HTTPException(401, "observer is not authorized")
        if token is None or not hmac.compare_digest(token, expected):
            raise HTTPException(401, "invalid ingestion token")

    def normalize_private_message_event(event: dict[str, Any]) -> dict[str, Any]:
        """Backfill the derived observer node ID used by older collectors."""
        if event.get("observer_node_id") is not None:
            return event
        node_num = event.get("observer_node_num")
        if isinstance(node_num, int) and 0 <= node_num <= 0xFFFFFFFF:
            return {**event, "observer_node_id": f"!{node_num:08x}"}
        return event

    @app.post("/api/v1/events", status_code=202)
    async def ingest_event(
        event: dict[str, Any], x_atlas_ingest_token: str | None = Header(default=None)
    ) -> dict[str, Any]:
        authorize(x_atlas_ingest_token, event.get("observer_id"))
        if event.get("simulated"):
            raise HTTPException(422, "simulated events cannot be persisted")
        try:
            # SQLite work is serialized by the store writer lock, but must not block the
            # asyncio loop while a burst of collectors waits its turn.
            accepted = await run_in_threadpool(store.ingest, event)
        except EventValidationError as exc:
            raise HTTPException(422, str(exc)) from exc
        if accepted:
            await broker.publish(event)
        return {"accepted": accepted, "duplicate": not accepted}

    @app.post("/api/v1/simulate", status_code=202)
    async def simulate(
        event: dict[str, Any], x_atlas_ingest_token: str | None = Header(default=None)
    ) -> dict[str, Any]:
        authorize(x_atlas_ingest_token)
        if not allow_simulation:
            raise HTTPException(403, "simulation is disabled")
        simulated = {**event, "simulated": True, "persistence": "broadcast_only"}
        await broker.publish(simulated)
        return {"broadcast": True, "persisted": False}

    @app.get("/api/v1/live", response_class=EventSourceResponse)
    async def live() -> AsyncIterator[ServerSentEvent]:
        async with broker.subscribe() as queue:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield ServerSentEvent(
                        data=json.dumps(event, separators=(",", ":"), sort_keys=True),
                        event=event.get("event", "atlas_event"),
                        id=event.get("event_id"),
                    )
                except TimeoutError:
                    yield ServerSentEvent(comment="keepalive")

    return app
