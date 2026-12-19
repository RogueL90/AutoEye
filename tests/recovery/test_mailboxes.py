"""No network or host credentials used in the publisher tests."""

import os
from unittest.mock import patch

import pytest

from autoeye.agent import address_for_seed
from autoeye.contracts import Role
from scripts import recovery_mailboxes as mailboxes


@pytest.fixture
def record(tmp_path, monkeypatch):
    monkeypatch.setenv("AE_ROOT", str(tmp_path))
    monkeypatch.delenv("AE_SEED_VISION", raising=False)
    monkeypatch.delenv("AE_HANDLE_VISION", raising=False)
    monkeypatch.delenv("AE_AGENT_MODE_VISION", raising=False)
    folder = tmp_path / "recovery-seeds"
    folder.mkdir()
    seed = "this is a synthetic test-only seed for the mailbox publisher"
    (folder / "vision").write_text(seed)
    return {
        "address": address_for_seed(seed),
        "handle": None,
        "requested_handle": "autoeye-vision",
        "status": "registration_pending",
        "checks": {"local_chat_protocol": "pass", "mailbox_round_trip": "pending"},
    }


def test_preparation_requires_existing_identity(record, monkeypatch):
    monkeypatch.setenv("AE_SEED_VISION", "unrelated-test-seed")
    with pytest.raises(ValueError, match="does not match"):
        mailboxes.configure(Role.VISION, record)


def test_publish_verifies_record_before_updating(record):
    mailboxes.configure(Role.VISION, record)
    assert os.environ["AE_AGENT_MODE_VISION"] == "mailbox"
    profile = {"address": record["address"], "handle": "autoeye-vision", "agent_type": "mailbox"}
    with (
        patch.object(mailboxes.av, "fetch_record", side_effect=[None, profile]),
        patch.object(mailboxes.av, "publish", return_value=profile) as publish,
    ):
        for _ in range(2):
            link = mailboxes.register(Role.VISION, record, "test-only")
            assert record["address"] in link and record["handle"] == "autoeye-vision"
            assert record["status"] == "registered"
            assert record["checks"]["mailbox_round_trip"] == "pending"
        publish.assert_called_once_with(Role.VISION, "test-only")


@pytest.mark.parametrize("change", [{"address": "other"}, {"handle": None}, {"agent_type": "proxy"}])
def test_reject_mismatched_profiles(record, change):
    mailboxes.configure(Role.VISION, record)
    profile = {
        "address": record["address"],
        "handle": "autoeye-vision",
        "agent_type": "mailbox",
        **change,
    }
    with patch.object(mailboxes.av, "fetch_record", return_value=profile), pytest.raises(ValueError):
        mailboxes.register(Role.VISION, record, "test-only")
    assert record["status"] == "registration_pending"
    assert record["handle"] is None
