import asyncio
import json
import subprocess
import sys

import pytest

from autoeye.parking.samples import EXAMPLES, public_demo


@pytest.mark.parametrize(
    ("role", "other", "value"),
    [
        ("coverage", "Compare coverage for 30 days", "4 reports"),
        ("camera", "Can a 90-second snapshot feed show history?", "12:01:30 PM"),
        ("guard", "How do you recognize an occluded view?", "obstruction"),
    ],
)
def test_samples(role, other, value):
    assert "Synthetic example" in asyncio.run(public_demo(role, EXAMPLES[role]))
    assert value in asyncio.run(public_demo(role, other))
    assert "Try this" in asyncio.run(public_demo(role, "show my private account"))
    assert "Try this" in asyncio.run(public_demo(role, "?" * 600))
    assert "Try this" in asyncio.run(public_demo("camera", "0-second snapshot feed"))


def test_real_sdk_local_chat_and_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("AE_ROOT", str(tmp_path))

    def run():
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-m", "autoeye.parking.local_agents"], timeout=35
            )
        )

    first = run()
    assert (
        set(first) == set(EXAMPLES)
        and len({item["address"] for item in first.values()}) == 3
    )
    assert first == run()
    assert "11 reports" in first["coverage"]["observed_result"]
    assert "no 11 AM" in first["camera"]["observed_result"]
    assert "possible departure" in first["guard"]["observed_result"]
