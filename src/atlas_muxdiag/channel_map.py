"""Parsing for approved Meshtastic public-message channel mappings."""

from __future__ import annotations

import json
import re


def parse_message_channels(value: str) -> dict[int, str]:
    """Parse JSON or a systemd-safe ``index=name`` channel specification.

    JSON is retained for the CLI/API contract. The compact form avoids losing
    JSON quotes when a channel map is passed through a systemd Environment= line.
    A colon is accepted as a compatibility form for the earlier one-shot repair
    command, which wrote values such as ``0:Default,3:LZMesh``.
    """
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError):
        parsed = None
    if isinstance(parsed, dict):
        try:
            return {int(key): str(name) for key, name in parsed.items()}
        except (TypeError, ValueError):
            pass

    compact = str(value).strip().strip("{}").strip()
    channels: dict[int, str] = {}
    for item in re.split(r"\s*,\s*", compact):
        item = item.strip()
        if not item:
            continue
        match = re.match(r"^[\"']?(-?\d+)[\"']?\s*(?:=|:)\s*(.*?)\s*$", item)
        if match is None:
            raise ValueError("message channels must be a JSON object or index=name pairs")
        name = match.group(2).strip().strip("\"'")
        if not name:
            raise ValueError("message channel names cannot be empty")
        channels[int(match.group(1))] = name
    if not channels:
        raise ValueError("message channel map cannot be empty")
    return channels
