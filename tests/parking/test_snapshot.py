import asyncio
from types import SimpleNamespace


def test_saved_comparison_rechecks_health_and_scope(platform):
    from autoeye.parking import service

    first = platform.client.get("parking/compare?lat=37.789&lon=-122.398").json()
    sid = first["snapshot_id"]
    restored = platform.client.get("parking/snapshots/" + sid)
    assert restored.status_code == 200 and not restored.json()["figures_changed"]
    assert (
        platform.client.get(
            "parking/snapshots/" + sid, headers={"x-test-user": "other"}
        ).status_code
        == 404
    )
    with platform.tx() as tx:
        tx.execute(
            "UPDATE cameras SET status='offline',version=version+1 WHERE id='park-01'"
        )
    updated = platform.client.get("parking/snapshots/" + sid).json()
    assert updated["figures_changed"] and updated["snapshot_id"] != sid
    west = next(i for i in updated["items"] if i["lot"]["id"] == "lot-west")
    assert west["recordable"] == 0 and west["lot"]["visible"] == 4
    assert (
        west["history_circle"]["coordinates"][0][0]
        == west["history_circle"]["coordinates"][0][-1]
    )


def test_history_worker_returns_dataset_id_not_nested_import(platform):
    from autoeye.parking import handlers

    job = SimpleNamespace(owner_id="me", trace_id="history-test", payload={"days": 90})
    result = asyncio.run(handlers.history_refresh(job, None))
    assert isinstance(result["dataset_id"], str)
    event = platform.rows("SELECT data_json FROM events WHERE name='history.updated'")[
        0
    ]
    assert result["dataset_id"] in event["data_json"]
