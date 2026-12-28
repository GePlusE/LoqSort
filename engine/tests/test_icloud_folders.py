"""Simulate iCloud paths on a disposable local disk, never touch a real sync provider."""

import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from cli import dispatch
from conftest import PROPOSAL, office_bytes
from loqsort import files, volumes, workflow
from loqsort.privacy import Problem
from loqsort.storage import Store


@pytest.fixture
def folders(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    mobile = root / "Mobile Documents"
    icloud = mobile / "com~apple~CloudDocs"
    third_party = root / "CloudStorage"
    inbox = icloud / "Inbox"
    archive = root / "Documents"
    other = icloud / "Other"
    for folder in (inbox, archive / "Telekom", other, third_party / "Box"):
        folder.mkdir(parents=True)
    monkeypatch.setattr(volumes, "cloud_locations", lambda: (icloud, (mobile, third_party)))
    store = Store(root / "state")
    config = dict(inbox=str(inbox), archive=str(archive), enabled=True)
    yield store, config, other, third_party / "Box"
    store.close()


def test_icloud_default_denied_and_opt_in_scoped(folders):
    store, config, other, third_party = folders
    inbox = Path(config["inbox"])
    with pytest.raises(Problem, match="Allow this iCloud"):
        store.configure(config)
    assert not store.config["enabled"] and not store.configfile.exists()
    store.configure({**config, "allowSyncedInbox": True, "reviewOnly": False})
    assert store.config["allowSyncedInbox"] and not store.config["reviewOnly"]
    with volumes.filing_scope(store.config):
        with files.directory(inbox):
            pass
        with pytest.raises(Problem):
            with files.directory(other):
                pass
        with pytest.raises(Problem):
            with files.directory(third_party):
                pass
    # Consent is not inherited by model paths or another command/store.
    with pytest.raises(Problem):
        with files.directory(inbox):
            pass
    fake_model = inbox / "model.bin"
    fake_model.write_bytes(b"not a model")
    with volumes.filing_scope(store.config), pytest.raises(Problem):
        with volumes.local_blob(fake_model):
            pass


def test_scope_reset_path_change_and_revoke(folders):
    store, config, other, _ = folders
    store.configure({**config, "allowSyncedInbox": True})
    before = dict(store.config)
    # Changing the location alone cannot extend the prior explicit approval.
    with pytest.raises(Problem):
        store.configure({"inbox": str(other)})
    assert store.config == before
    with pytest.raises(Problem):
        store.configure({"allowSyncedInbox": False})
    assert store.config == before
    store.configure({"inbox": str(other), "allowSyncedInbox": True})
    assert store.config["inbox"] == str(other)


def test_third_party_never_allowed(folders):
    store, config, _, other = folders
    with pytest.raises(Problem, match="outside cloud storage"):
        store.configure({**config, "inbox": str(other), "allowSyncedInbox": True})
    assert not store.configfile.exists()


def test_archive_requires_its_own_consent(folders):
    store, config, other, _ = folders
    target = {**config, "archive": str(other), "allowSyncedInbox": True}
    with pytest.raises(Problem):
        store.configure(target)
    store.configure({**target, "allowSyncedArchive": True})
    assert store.config["allowSyncedInbox"] and store.config["allowSyncedArchive"]


def test_setup_check_and_complete_setup_do_not_touch_documents(folders):
    store, config, _, _ = folders
    body = {k: config[k] for k in ("inbox", "archive")}
    body.update(model=store.config["model"], endpoint=store.config["endpoint"])
    source = Path(body["inbox"]) / "sample.docx"
    source.write_bytes(b"fake document")
    with pytest.raises(Problem):
        workflow.check_filing_folders(workflow.setup_draft(store, body))
    draft = workflow.setup_draft(store, {**body, "allowSyncedInbox": True})
    workflow.check_filing_folders(draft)
    assert not store.configfile.exists()
    result = dispatch(store, "complete-setup", {**store.config, **draft, "reviewOnly": False})
    assert result["config"]["enabled"] and result["config"]["dryRun"]
    assert result["config"]["reviewOnly"] and source.read_bytes() == b"fake document"


def test_icloud_manual_review_and_undo(folders):
    store, config, _, _ = folders
    store.configure({**config, "allowSyncedInbox": True, "dryRun": False, "reviewOnly": True})
    src = Path(config["inbox"]) / "Telekom__Fixture.docx"
    data = office_bytes()
    src.write_bytes(data)
    old = time.time() - 3
    os.utime(src, (old, old))
    with volumes.filing_scope(store.config):
        result = workflow.scan(store, False, lambda _: None, lambda *_: PROPOSAL)
        assert result["review"] == 1 and result["filed"] == 0 and src.read_bytes() == data
        proposal = store.state()["queue"][0]
    dispatch(store, "approve", proposal)
    assert not src.exists()
    history = dispatch(store, "state", {})["history"]
    move = next(r for r in history if r["canUndo"])
    dispatch(store, "undo", {"id": move["id"]})
    assert src.read_bytes() == data


def test_placeholder_not_opened(monkeypatch):
    monkeypatch.setattr(
        files.os, "stat", lambda *_a, **_kw: SimpleNamespace(st_flags=volumes.SF_DATALESS)
    )
    monkeypatch.setattr(files.os, "open", lambda *_a, **_kw: pytest.fail("placeholder opened"))
    with pytest.raises(Problem, match="Download this document"):
        with files.opened(1, "fixture.docx", "stamp"):
            pytest.fail("placeholder read")


def test_missing_io_policy_blocks_before_directory_open(folders, monkeypatch):
    store, config, _, _ = folders
    store.configure({**config, "allowSyncedInbox": True})

    def unavailable():
        raise Problem("This Mac cannot prevent automatic cloud downloads.")

    monkeypatch.setattr(files, "prevent_materialization", unavailable)
    monkeypatch.setattr(
        files.os, "open", lambda *_a, **_kw: pytest.fail("opened without protection")
    )
    with (
        volumes.filing_scope(store.config),
        pytest.raises(Problem, match="automatic cloud downloads"),
    ):
        with files.directory(Path(config["inbox"])):
            pytest.fail("opened without protection")


def test_nested_cloud_inbox_needs_separate_consent(folders):
    store, config, _, _ = folders
    archive = Path(config["inbox"]).parent
    draft = {**config, "archive": str(archive), "allowSyncedArchive": True}
    with pytest.raises(Problem, match="Allow this iCloud"):
        store.configure(draft)
    assert not store.configfile.exists()
    store.configure({**draft, "allowSyncedInbox": True})
    assert store.config["allowSyncedInbox"] and store.config["allowSyncedArchive"]


def test_icloud_can_explicitly_choose_automatic_filing_with_safety_checks(folders):
    store, config, _, _ = folders
    store.configure({**config, "allowSyncedInbox": True})
    assert store.config["reviewOnly"]
    store.configure({"reviewOnly": False, "dryRun": False})
    src = Path(config["inbox"]) / "Telekom__Fixture.docx"
    original = office_bytes()
    src.write_bytes(original)
    old = time.time() - 3
    os.utime(src, (old, old))
    with volumes.filing_scope(store.config):
        assert workflow.scan(store, False, lambda _: None, lambda *_: PROPOSAL)["filed"] == 1
        assert not src.exists()
        event = next(e for e in store.state()["history"] if e["canUndo"])
    dispatch(store, "undo", {"id": event["id"]})
    assert src.read_bytes() == original
    weak = src.with_name("Unknown.docx")
    weak.write_bytes(office_bytes(lines=["Synthetic document with no filing evidence"]))
    os.utime(weak, (old, old))
    with volumes.filing_scope(store.config):
        assert workflow.scan(store, False, lambda _: None, lambda *_: {})["review"] == 1
    assert weak.exists()


def test_icloud_automatic_choice_does_not_disable_dry_run(folders):
    store, config, _, _ = folders
    store.configure({**config, "allowSyncedInbox": True, "reviewOnly": False, "dryRun": True})
    src = Path(config["inbox"]) / "Telekom__Fixture.docx"
    src.write_bytes(office_bytes())
    old = time.time() - 3
    os.utime(src, (old, old))
    with volumes.filing_scope(store.config):
        assert workflow.scan(store, False, lambda _: None, lambda *_: PROPOSAL)["preview"] == 1
    assert src.exists() and not list((Path(config["archive"]) / "Telekom").iterdir())
