import os
from pathlib import Path

import pytest

from conftest import PROPOSAL
from loqsort import files
from loqsort.privacy import Problem
from loqsort.workflow import approve, scan


def change_contents(path):
    before = path.stat()
    with path.open("r+b") as stream:
        stream.write(b"Q")
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))


def run(store, classify=lambda *_: PROPOSAL):
    return scan(store, True, lambda _: None, classify)


def test_classified_bytes_bound_to_auto_filing(store, add_doc):
    path = add_doc()

    def classify(*_):
        change_contents(path)
        return PROPOSAL

    assert run(store, classify)["review"] == 1
    assert path.is_file()
    assert not list((path.parent.parent / "Telekom").iterdir())


def test_approval_checks_bytes_and_visible_revision(store, add_doc):
    path = add_doc()
    store.configure({"dryRun": True})
    run(store)
    old = store.state()["queue"][0]
    change_contents(path)
    with pytest.raises(Problem):
        approve(store, old)
    run(store)
    with pytest.raises(Problem):
        approve(store, old)
    assert path.is_file()


def test_folder_replaced_during_classification(store, add_doc):
    path = add_doc()
    target = path.parent.parent / "Telekom"

    def classify(*_):
        target.rename(target.with_name("old-folder"))
        target.mkdir()
        return PROPOSAL

    assert run(store, classify)["review"] == 1
    assert path.is_file() and not list(target.iterdir())


def test_pending_recovery_requires_digest(store, add_doc):
    src = add_doc()
    run(store, lambda *_: {})
    stamp = files.fingerprint(src)
    dst = src.parent.parent / "Telekom" / src.name
    store.event(
        store.source_id(src),
        "Filed",
        src.name,
        dst.name,
        src,
        dst,
        stamp,
        "pending",
        digest=files.content_digest(src, stamp),
    )
    src.rename(dst)
    change_contents(dst)
    store.recover()
    event = store.state()["history"][0]
    assert event["phase"] == "failed" and not event["canUndo"] and dst.is_file()


def test_final_verification_after_journal_intent(store, add_doc, monkeypatch):
    src = add_doc()
    original_event = store.event

    def prepare(*args, **kwargs):
        result = original_event(*args, **kwargs)
        if args[1] == "Filed":
            change_contents(src)
        return result

    monkeypatch.setattr(store, "event", prepare)
    assert run(store)["review"] == 1 and src.exists()
    assert not list((src.parent.parent / "Telekom").iterdir())
    assert not any(e["canUndo"] for e in store.state()["history"])


def test_late_collision_leaves_both_originals(store, add_doc, monkeypatch):
    src = add_doc()
    rename = files.exclusive_rename

    def occupied(s, name, d, target):
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=d)
        with os.fdopen(fd, "wb") as f:
            f.write(b"other synthetic file")
        rename(s, name, d, target)

    monkeypatch.setattr(files, "exclusive_rename", occupied)
    assert run(store)["review"] == 1 and src.is_file()
    assert next((src.parent.parent / "Telekom").iterdir()).read_bytes() == b"other synthetic file"


def test_cross_volume_guard_precedes_journal_and_move(store, add_doc, monkeypatch):
    src = add_doc()
    dst = src.parent.parent / "AOK" / src.name
    stamp = files.fingerprint(src)
    digest = files.content_digest(src, stamp)
    real = os.fstat
    dest_inode = dst.parent.stat().st_ino

    class OtherVolume:
        def __init__(self, st):
            self.st_dev = st.st_dev + 1
            self.st = st

        def __getattr__(self, key):
            return getattr(self.st, key)

    def fstat(fd):
        st = real(fd)
        return OtherVolume(st) if st.st_ino == dest_inode else st

    monkeypatch.setattr(files.os, "fstat", fstat)
    with pytest.raises(Problem, match="same local volume"):
        files.verified_move(
            src,
            dst,
            stamp,
            digest,
            (files.folder_id(src.parent), files.folder_id(dst.parent)),
            dry_run=False,
            prepare=lambda: pytest.fail("Unexpected journal entry"),
        )
    assert src.exists() and not dst.exists()


def test_reused_inbox_name_and_new_settings_do_not_refile_undo(store, add_doc):
    from conftest import TEXT, office_bytes

    original = add_doc()
    data = original.read_bytes()
    assert run(store)["filed"] == 1
    event = store.state()["history"][0]["id"]
    add_doc(data=office_bytes(lines=[*TEXT, "Anderer Inhalt"]))
    assert run(store)["filed"] == 1
    store.undo(event)
    store.configure({"minYear": 1995})
    assert run(store)["skipped"] == 1
    restored = store.state()["queue"][0]
    assert restored["state"] == "restored" and not restored["sender"]
    assert original.read_bytes() == data


def test_stale_review_key_invalid_after_filing_and_undo(store, add_doc):
    add_doc()
    run(store, lambda *_: {})
    old = dict(store.state()["queue"][0], **PROPOSAL)
    approve(store, old)
    store.undo(store.state()["history"][0]["id"])
    with pytest.raises(Problem):
        approve(store, old)
    assert store.state()["queue"][0]["state"] == "restored"


def test_symlink_swap_after_snapshot_cannot_redirect_rename(store, add_doc):
    path = add_doc()
    saved = path.with_suffix(".saved")

    def substitute(*_):
        path.rename(saved)
        path.symlink_to(saved)
        return PROPOSAL

    assert run(store, substitute)["review"] == 1
    assert saved.exists() and path.is_symlink()
    assert not list((path.parent.parent / "Telekom").iterdir())


def test_same_bytes_different_inode_still_requires_rescan(store, add_doc):
    path = add_doc()

    def replace(*_):
        old = path.with_suffix(".saved")
        path.rename(old)
        path.write_bytes(old.read_bytes())
        os.utime(path, ns=(old.stat().st_atime_ns, old.stat().st_mtime_ns))
        return PROPOSAL

    assert run(store, replace)["review"] == 1
    assert path.is_file()


def test_missing_destination_root_leaves_source_in_inbox(store, add_doc):
    root = Path(store.config["archive"]).parent / "SecondArchive"
    (root / "Telekom").mkdir(parents=True)
    store.configure({"archive": str(root)})
    path = add_doc()
    root.rename(root.with_name("offline"))
    assert run(store)["review"] == 1
    assert path.is_file() and store.state()["queue"][0]["state"] == "review"
