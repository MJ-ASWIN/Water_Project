import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

from esp32_interface import Esp32Link, encode_command


@pytest.mark.parametrize("s", ["LOW", "MEDIUM", "HIGH", "UNKNOWN"])
def test_valid_commands(s):
    assert encode_command(s) == (s + "\n").encode()


def test_case_and_whitespace_normalised():
    assert encode_command("  high ") == b"HIGH\n"


@pytest.mark.parametrize("bad", ["", "SAFE", "low risk", None])
def test_invalid_commands_rejected(bad):
    with pytest.raises(ValueError):
        encode_command(bad)


def test_simulated_link_sends_latest_state():
    link = Esp32Link(None, simulate=True, heartbeat_s=0.1)
    link.start()
    try:
        link.send("HIGH")
        for _ in range(40):
            if link.last_sent == "HIGH":
                break
            time.sleep(0.05)
        assert link.connected and link.last_sent == "HIGH"
    finally:
        link.stop()
