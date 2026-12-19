import asyncio
import sys
from types import ModuleType
from test_capture import arm


def test_model_review_requires_scoped_crops_corroboration_and_valid_shape(
    platform, monkeypatch
):
    from autoeye.parking import capture, inspection, activity_review

    job, path = arm(platform)
    capture.record(job, paced=False)
    part = platform.jobs("guard.inspect")[0]
    inspection.inspect(part)
    module = ModuleType("autoeye.recovery.providers")
    answer = {
        "kind": "impact",
        "confidence": 0.9,
        "cue_visible": True,
        "corroborating_frames": [0, 2],
    }

    async def classify(frames, zone):
        assert len(frames) == 3 and all(f.startswith(b"\xff\xd8") for f in frames)
        assert zone["roi"] == [0.0, 0.0, 1.0, 1.0]
        return answer

    module.classify_activity = classify
    monkeypatch.setitem(sys.modules, "autoeye.recovery.providers", module)
    monkeypatch.setattr(
        sys.modules["autoeye.recovery"], "providers", module, raising=False
    )
    assert asyncio.run(activity_review.review(part)) == "disabled"
    monkeypatch.setenv("AE_CLASSIFY_ACTIVITY", "true")
    answer["cue_visible"] = False
    assert asyncio.run(activity_review.review(part)) == "withheld_uncertain_review"
    answer["cue_visible"] = True
    answer["recipient"] = "untrusted-route"
    assert asyncio.run(activity_review.review(part)) == "withheld_invalid_review"
    answer.pop("recipient")
    assert asyncio.run(activity_review.review(part)) == "corroborated_model_review"
    assert asyncio.run(activity_review.review(part)) == "merged_existing_review"
    events = platform.client.get(path + "/timeline").json()["incidents"]
    assert len([e for e in events if e["kind"] == "impact"]) == 1
    assert (
        len(
            [
                j
                for j in platform.jobs("alert.deliver")
                if j.payload.get("kind") == "impact"
            ]
        )
        == 1
    )
