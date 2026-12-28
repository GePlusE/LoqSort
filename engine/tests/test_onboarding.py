"""Synthetic setup: validate drafts without reading documents, writing preferences or enabling a watcher."""

from contextlib import contextmanager
from pathlib import Path
import pytest

from cli import dispatch
from loqsort import local_model, workflow, releases
from loqsort.privacy import Problem
from loqsort.storage import Store


@pytest.fixture
def setup(tmp_path, monkeypatch):
    s = Store(tmp_path / "state")
    archive = tmp_path / "Archive"
    inbox = tmp_path / "Inbox"
    archive.mkdir()
    inbox.mkdir()
    (archive / "Telekom").mkdir()
    (inbox / "unused.pdf").write_bytes(b"synthetic - do not read")
    choices = dict(
        archive=str(archive),
        inbox=str(inbox),
        model="gemma4:12b-it-q4_K_M",
        endpoint="http://127.0.0.1:11459",
    )
    monkeypatch.setattr(workflow, "pdf_reader", lambda: "/fake/reader")
    monkeypatch.setattr(workflow.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(local_model, "installed_version", lambda: "0.40.26")
    monkeypatch.setattr(local_model, "validate_weights", lambda model: None)

    @contextmanager
    def server(config, **kwargs):
        assert config["endpoint"] == choices["endpoint"]
        yield 11459

    monkeypatch.setattr(local_model, "server", server)
    monkeypatch.setattr(local_model, "verify", lambda port, model: None)
    monkeypatch.setattr(releases, "latest_stable", lambda: pytest.fail("unexpected online request"))
    yield s, choices
    s.close()


def test_draft_check_uses_selected_folders_and_never_saves(setup, monkeypatch):
    store, choices = setup
    before = dict(store.config)
    monkeypatch.setattr(
        store, "configure", lambda *args: pytest.fail("setup check wrote preferences")
    )
    monkeypatch.setattr(
        store, "folders", lambda *args: pytest.fail("setup check enumerated archive")
    )
    monkeypatch.setattr(workflow, "extract", lambda *args: pytest.fail("setup check read document"))
    checks = dispatch(store, "setup-check", choices)
    assert len(checks) == 6 and all(item["ok"] for item in checks)
    assert store.config == before and not store.configfile.exists()
    assert store.db.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0


def test_setup_check_missing_folder_does_not_create_it(setup):
    store, choices = setup
    missing = Path(choices["inbox"]) / "missing"
    checks = dispatch(store, "setup-check", {**choices, "inbox": str(missing)})
    assert not next(item for item in checks if item["name"] == "Filing folders")["ok"]
    assert not missing.exists() and not store.configfile.exists()


@pytest.mark.parametrize(
    "bad",
    [
        {"endpoint": "https://example.com"},
        {"model": "gemma:cloud"},
        {"inbox": ""},
        {"archive": "relative"},
        {"extra": True},
    ],
)
def test_bad_setup_draft_never_persists(setup, bad):
    store, choices = setup
    if bad == {"archive": "relative"}:
        report = dispatch(store, "setup-check", {**choices, **bad})
        assert not next(item for item in report if item["name"] == "Filing folders")["ok"]
    else:
        with pytest.raises(Problem):
            dispatch(store, "setup-check", {**choices, **bad})
    assert not store.config["enabled"] and not store.configfile.exists()


def test_complete_setup_explicitly_saves_safe_defaults(setup):
    store, choices = setup
    before = Path(choices["inbox"]) / "unused.pdf"
    req = {**store.config, **choices, "enabled": True, "dryRun": False, "reviewOnly": False}
    result = dispatch(store, "complete-setup", req)
    assert (
        result["config"]["enabled"]
        and result["config"]["dryRun"]
        and result["config"]["reviewOnly"]
    )
    assert before.read_bytes() == b"synthetic - do not read"
    assert not list(Path(choices["archive"]).rglob("*.pdf")) and result["referenceCount"] == 0
    with pytest.raises(Problem):
        dispatch(store, "complete-setup", req)


def test_complete_setup_refuses_same_folder_without_writes(setup):
    store, choices = setup
    with pytest.raises(Problem):
        dispatch(store, "complete-setup", {**store.config, **choices, "archive": choices["inbox"]})
    assert not store.configfile.exists() and not store.config["enabled"]
