from pathlib import Path
from conftest import office_bytes, TEXT, PROPOSAL
from loqsort.review_index import build_reference
from loqsort.workflow import extract, scan, approve
from loqsort.files import folder_id
from loqsort.privacy import Problem
import pytest


def test_local_reference_suggestions_never_automove(store, add_doc):
    archive = Path(store.config["archive"])
    (archive / "AOK" / "curated.docx").write_bytes(
        office_bytes(lines=TEXT + ["Example historical account"])
    )
    assert build_reference(store, extract, lambda _: None)["indexed"] == 1
    store.configure({"reviewOnly": True})
    source = add_doc()
    assert scan(store, True, lambda _: None, lambda *_: PROPOSAL)["review"] == 1
    row = store.state()["queue"][0]
    assert row["suggestions"][0]["folder"] == "AOK"
    assert row["folder"] == "Telekom" and source.exists()
    disk = (store.home / "journal.sqlite3").read_bytes()
    assert b"Example historical account" not in disk
    assert b"curated.docx" not in disk


def test_confirm_learn_and_undo(store, add_doc):
    root = Path(store.config["archive"])
    archive = folder_id(root)
    src = add_doc()
    store.configure({"reviewOnly": True})
    scan(store, True, lambda _: None, lambda *_: PROPOSAL)
    row = store.state()["queue"][0]
    approve(store, {**row, "folder": "AOK", "learn": True})
    assert not src.exists()
    assert store.review_index.count(archive) == 1
    rank = store.review_index.ranker(archive, {folder_id(root / "AOK"): "AOK"})
    assert rank("\n".join(TEXT))[0]["folder"] == "AOK"
    event = next(e["id"] for e in store.state()["history"] if e["canUndo"])
    store.undo(event)
    assert src.exists() and store.review_index.count(archive) == 0


def test_dry_run_does_not_learn(store, add_doc):
    root = Path(store.config["archive"])
    src = add_doc()
    store.configure({"reviewOnly": True, "dryRun": True})
    scan(store, True, lambda _: None, lambda *_: PROPOSAL)
    approve(store, {**store.state()["queue"][0], "learn": True})
    assert src.exists() and store.review_index.count(folder_id(root)) == 0


def test_automatic_move_excluded_from_baseline(store, add_doc):
    add_doc()
    scan(store, True, lambda _: None, lambda *_: PROPOSAL)
    with pytest.raises(Problem):
        build_reference(store, extract, lambda _: None)
    assert store.review_index.count(folder_id(Path(store.config["archive"]))) == 0


def test_no_model_still_returns_review_suggestions(store, add_doc, monkeypatch):
    from loqsort import local_model

    root = Path(store.config["archive"])
    (root / "AOK" / "curated.docx").write_bytes(
        office_bytes(lines=TEXT + ["Example historical account"])
    )
    build_reference(store, extract, lambda _: None)

    def unavailable(*_):
        raise Problem("Model unavailable.")

    monkeypatch.setattr(local_model, "validate_weights", unavailable)
    src = add_doc()
    assert scan(store, True, lambda _: None)["review"] == 1
    row = store.state()["queue"][0]
    assert src.exists() and row["suggestions"][0]["folder"] == "AOK"
    assert "Model unavailable" in row["reason"]


def test_reference_clear_and_folder_replacement(store):
    root = Path(store.config["archive"])
    (root / "AOK" / "curated.docx").write_bytes(office_bytes())
    build_reference(store, extract, lambda _: None)
    archive = folder_id(root)
    (root / "AOK").rename(root / "Moved")
    (root / "AOK").mkdir()
    rank = store.review_index.ranker(archive, {folder_id(root / "AOK"): "AOK"})
    assert not rank("\n".join(TEXT))
    with store.db:
        store.review_index.clear(archive)
    assert store.review_index.count(archive) == 0


def test_staged_confirmation_recovers_only_completed_move(store, add_doc):
    from loqsort.files import fingerprint, content_digest

    root = Path(store.config["archive"])
    src = add_doc()
    store.configure({"reviewOnly": True})
    scan(store, True, lambda _: None, lambda *_: PROPOSAL)
    stamp = fingerprint(src)
    digest = content_digest(src, stamp)
    dst = root / "AOK" / src.name
    archive = folder_id(root)
    folder = folder_id(dst.parent)
    payload = store.review_index.payload(archive, folder, digest, "\n".join(TEXT))
    # Crash after journal prepared but before actual move must not train.
    first = store.event(
        store.source_id(src),
        "Filed",
        src.name,
        dst.name,
        src,
        dst,
        stamp,
        "pending",
        digest=digest,
        learning=payload,
    )
    store.recover()
    assert store.review_index.count(archive) == 0
    assert not store.db.execute("SELECT 1 FROM review_pending WHERE event=?", (first,)).fetchone()
    # Crash after rename: journal recovery atomically trains exactly once.
    second = store.event(
        store.source_id(src),
        "Filed",
        src.name,
        dst.name,
        src,
        dst,
        stamp,
        "pending",
        digest=digest,
        learning=payload,
    )
    src.rename(dst)
    store.recover()
    store.recover()
    assert store.review_index.count(archive) == 1
    store.undo(second)
    assert src.exists() and store.review_index.count(archive) == 0


def test_clear_reference_removes_suggestions_and_requires_new_scan(store, add_doc):
    root = Path(store.config["archive"])
    (root / "AOK" / "curated.docx").write_bytes(office_bytes())
    build_reference(store, extract, lambda _: None)
    store.configure({"reviewOnly": True})
    add_doc(data=office_bytes(lines=TEXT + ["New account"]))
    scan(store, True, lambda _: None, lambda *_: PROPOSAL)
    old = store.state()["queue"][0]
    assert old["suggestions"]
    with store.db:
        store.review_index.clear(folder_id(root))
    row = store.state()["queue"][0]
    assert not row["suggestions"] and not row["proposal"]
    with pytest.raises(Problem):
        approve(store, old)
    assert scan(store, False, lambda _: None, lambda *_: PROPOSAL)["review"] == 1


def test_stale_or_failed_move_never_learns(store, add_doc):
    from loqsort.files import folder_id

    root = Path(store.config["archive"])
    src = add_doc()
    store.configure({"reviewOnly": True})
    scan(store, True, lambda _: None, lambda *_: PROPOSAL)
    row = store.state()["queue"][0]
    (root / "Telekom").rename(root / "Moved")
    (root / "Telekom").mkdir()
    with pytest.raises(Problem):
        approve(store, {**row, "learn": True})
    assert src.exists() and store.review_index.count(folder_id(root)) == 0


def test_review_preview_stamp_is_bound_to_scanned_file(store, add_doc):
    from loqsort.files import fingerprint

    src = add_doc()
    store.configure({"reviewOnly": True})
    scan(store, True, lambda _: None, lambda *_: PROPOSAL)
    assert store.state()["queue"][0]["previewStamp"] == fingerprint(src)
