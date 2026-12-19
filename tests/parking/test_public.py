import asyncio
import json

import pytest

from autoeye.parking.public import evaluate, public_demo
from autoeye.parking.metrics import percentage, rank_comparisons
from autoeye.parking.guard import GuardRules, Observation


def test_union_half_up_and_comparison_arithmetic():
    data = evaluate(
        "coverage", "Eight spaces, camera one sees 1-4 and camera two sees 3-6"
    )
    assert data["coverage_pct"] == 75 and data["visible"] == 6
    assert percentage([1], 8) == 13
    items = evaluate(
        "coverage", "Which demo lot has better coverage and fewer theft reports?"
    )["items"]
    assert [x["lot"]["rank_score"] for x in items] == [78.55, 25.5]
    assert items[0]["history"]["combined"] == 3
    assert all(x["history_used"] for x in items)


def test_missing_or_equal_history_removes_term_for_comparable_group():
    items = evaluate("coverage", "compare")["items"]
    items[1]["history"]["status"] = "unknown"
    items[1]["history"]["combined"] = None
    result = rank_comparisons(items, 1000)
    assert not any(x["history_used"] for x in result)
    assert result[0]["lot"]["rank_score"] == pytest.approx(71.4)
    for item in items:
        item["history"].update(status="fixture", combined=3)
    assert not any(x["history_used"] for x in rank_comparisons(items, 1000))


def test_camera_no_retroactive_archive_and_alternate_interval():
    result = evaluate("camera", "What can a snapshot feed provide?")
    assert not result["prior_history_possible"]
    assert result["actual_available_from"] is None and not result["continuous_video"]
    result = evaluate(
        "camera", '{"snapshot_seconds":30,"requested_at":"2026-12-18T13:00:00-08:00"}'
    )
    assert result["snapshot_seconds"] == 30 and result["prior_history_possible"]


def test_guard_blocked_view_is_not_departure():
    result = evaluate("guard", "Compare blocked and leaving")["results"]
    assert [x["kind"] for x in result["blocked"]] == ["obstruction"]
    assert [x["kind"] for x in result["departure"]] == ["movement", "departure"]
    assert result["departure"][-1]["start_ms"] == 3000


def test_guard_state_survives_chunk_restart_and_dedupes():
    rules = GuardRules()
    for o in [
        Observation(0, True),
        Observation(1000, True, movement=True),
        Observation(2000, False),
    ]:
        rules.inspect(o)
    rules = GuardRules.restore(json.loads(json.dumps(rules.snapshot())))
    assert rules.inspect(Observation(4000, False))[0]["kind"] == "departure"
    assert rules.inspect(Observation(4000, False)) == []
    assert rules.inspect(Observation(5000, False)) == []


def test_guard_no_departure_from_occlusion_or_initial_empty_space():
    r = GuardRules()
    for o in [
        Observation(0, True),
        Observation(1000, True, movement=True),
        Observation(2000, None, observable=False),
        Observation(5000, False),
        Observation(8000, False),
    ]:
        assert not any(x["kind"] == "departure" for x in r.inspect(o))
    r = GuardRules()
    assert r.inspect(Observation(0, False)) == r.inspect(Observation(3000, False)) == []


@pytest.mark.parametrize(
    "role,text",
    [
        ("coverage", ""),
        ("coverage", '{"total":0,"views":[]}'),
        ("coverage", '{"days":31}'),
        ("coverage", '{"total":8,"views":[[9]]}'),
        ("camera", '{"snapshot_seconds":true}'),
        ("camera", '{"connected_at":"2026-12-18T12:00:00"}'),
        (
            "guard",
            '{"observations":[{"at_ms":0,"occupied":true},{"at_ms":0,"occupied":false}]}',
        ),
        ("guard", '{"observations":[{"at_ms":0,"occupied":"false"}]}'),
        ("coverage", '{"owner_id":"someone"}'),
        ("camera", '{"url":"http://127.0.0.1"}'),
    ],
)
def test_invalid_public_inputs_are_structured_errors(role, text):
    result = json.loads(asyncio.run(public_demo(role, text)))
    assert result["error"] == "invalid_sample"


def test_agent_seed_and_inbox_survive_restart(tmp_path, monkeypatch):
    from autoeye.parking.agents import Inbox, seed_for

    monkeypatch.setenv("AE_ROOT", str(tmp_path))
    seed = seed_for("coverage")
    assert len(seed) >= 32 and seed_for("coverage") == seed
    inbox = Inbox(tmp_path / "inbox.sqlite3")
    assert not inbox.contains("sender", "id")
    inbox.complete("sender", "id")
    assert Inbox(tmp_path / "inbox.sqlite3").contains("sender", "id")
    assert not inbox.contains("other", "id")
