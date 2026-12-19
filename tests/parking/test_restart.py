import asyncio
import hashlib
from pathlib import Path
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from test_capture import arm


def test_encoder_finalizes_after_parent_control_pipe_closes(tmp_path):
    from autoeye.parking import capture

    source = Path("fixtures/parking/west-session.mp4").resolve()
    helper = Path("autoeye/parking/encoder.py").resolve()
    process = subprocess.Popen(
        [sys.executable, str(helper), *capture.command(source, 4)],
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        time.sleep(2)
        process.stdin.close()
        assert process.wait(timeout=10) == 0, process.stderr.read().decode()
        parts = list(capture.completed(tmp_path))
        assert (
            parts
            and 1000
            <= sum(capture.probe(part[1], decode=True) for part in parts)
            <= 3500
        )
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stderr.close()


def test_worker_restart_retains_completed_parts_and_original_clock(platform):
    from autoeye.parking import capture

    job, path = arm(platform)
    try:
        with ThreadPoolExecutor(max_workers=1) as runner:
            task = runner.submit(capture.record, job)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if platform.client.get(path + "/timeline").json()["through_ms"] >= 4000:
                    break
                time.sleep(0.1)
            capture.STOP.set()
            assert task.result(timeout=10)["state"] == "degraded"
        before = platform.client.get(path + "/timeline").json()
        assert before["segments"]
        first = before["segments"][0]
        digest = hashlib.sha256(
            platform.path("me", first["media_id"]).read_bytes()
        ).hexdigest()
        capture.STOP.clear()
        assert capture.record(job, paced=False)["through_ms"] == 40000
        after = platform.client.get(path + "/timeline").json()
        assert after["segments"][0] == first
        assert (
            hashlib.sha256(
                platform.path("me", first["media_id"]).read_bytes()
            ).hexdigest()
            == digest
        )
        assert after["segments"][-1]["end_ms"] == 40000
        assert all(
            a["end_ms"] <= b["start_ms"]
            for a, b in zip(after["segments"], after["segments"][1:])
        )
    finally:
        capture.STOP.clear()


def test_purge_revokes_and_is_retryable(platform):
    from autoeye.parking import capture, handlers

    job, path = arm(platform)
    capture.record(job, paced=False)
    assert platform.client.delete(path).status_code == 202
    purge = platform.jobs("watch.purge")[0]
    result = asyncio.run(handlers.watch_purge(purge, None))
    assert result["deleted"]
    assert asyncio.run(handlers.watch_purge(purge, None)) == result
    assert platform.client.get(path).status_code == 404
