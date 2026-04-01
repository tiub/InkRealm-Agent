from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from examples.official_sdk_demo import run_demo


def test_official_demo_runs_and_shows_packet_trace():
    result = run_demo()

    assert "InfoPacket" in result["first_reply"]
    assert "create_agent" in result["first_reply"]
    assert "3 点" in result["second_reply"] or "1." in result["second_reply"]
    assert "call" in result["trace"]
    assert "project_assistant" in result["trace"]
