import asyncio
import json
import subprocess
import sys

import pytest

from autoeye.recovery.agents import public_demo
from autoeye.recovery.samples import EXAMPLES
from autoeye.recovery.vision import score


@pytest.mark.parametrize(
    "role,other,expected,alt",
    [
        ("vision", "SUV with rack", "40/60", "60/60"),
        ("privacy", "uncertain mask", "verified", "withheld"),
        ("evidence", "report", "Lot 22:34 UTC", "time unknown"),
    ],
)
def test_chat(role, other, expected, alt):
    assert expected in asyncio.run(public_demo(role, EXAMPLES[role]))
    assert alt in asyncio.run(public_demo(role, other))
    assert "Try this" in asyncio.run(public_demo(role, "open my case"))


def test_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("AE_ROOT", str(tmp_path))

    def run():
        return json.loads(
            subprocess.check_output([sys.executable, "-m", "autoeye.recovery.local_agents"], timeout=30)
        )

    result = run()
    assert result == run() and len({v["address"] for v in result.values()}) == 3


def test_weights():
    assert score([], {})["score"] is None
    assert not score(["rack", "sticker"], {"rack": "match", "body": "match", "color": "match"})["strong"]
    with pytest.raises(ValueError):
        score([], {"claim": "match"})
