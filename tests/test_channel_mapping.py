from atlas_muxdiag.channel_map import parse_message_channels


def test_parse_message_channels_accepts_json() -> None:
    assert parse_message_channels('{"0":"Default","3":"LZMesh"}') == {
        0: "Default",
        3: "LZMesh",
    }


def test_parse_message_channels_accepts_systemd_safe_pairs() -> None:
    assert parse_message_channels("0=Default,3=LZMesh") == {0: "Default", 3: "LZMesh"}


def test_parse_message_channels_accepts_previous_colon_repair_format() -> None:
    assert parse_message_channels("0:Default,3:LZMesh") == {0: "Default", 3: "LZMesh"}
