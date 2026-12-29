import os
from pathlib import Path

import pytest
from conftest import PROPOSAL, office_bytes
from loqsort import statistics
from loqsort.files import content_digest, fingerprint, folder_id
from loqsort.privacy import Problem
from loqsort.workflow import approve
from test_filing import run


def summarize(store):
    return store.state()["statistics"]


def review(store, add_doc, name="Fixture.docx", raw=PROPOSAL, data=None):
    store.configure({"reviewOnly": True})
    source = add_doc(name, data)
    assert run(store, raw)["review"] == 1
    return source, store.state()["queue"][0]


def test_confirmed_and_corrected_filing_feedback(store, add_doc):
    source, item = review(store, add_doc)
    assert item["folder"] == "Telekom"
    assert summarize(store)["pending"] == 1
    approve(store, dict(item, folder="AOK", description="Korrigiert"))
    s = summarize(store)
    assert s["filed"] == s["netFiled"] == s["tracked"] == s["manual"] == s["renamed"] == 1
    assert s["folder_corrected"] == s["suggested_corrected"] == s["name_corrected"] == 1
    assert s["folder_accepted"] == s["name_accepted"] == s["pending"] == s["legacy"] == 0
    assert not source.exists()
    row = store.db.execute("SELECT * FROM filing_feedback").fetchone()
    assert tuple(row)[1:] == ("suggested", "corrected", "corrected", 1, 1)


def test_prefix_confirmation_and_name_kept_are_separate(store, add_doc):
    source, item = review(
        store, add_doc, "Telekom__Fixture.docx", {}, office_bytes(lines=["Fiktiver Beleg"])
    )
    approve(store, dict(item, keepOriginalName=True, date="2026-11-17"))
    s = summarize(store)
    assert s["prefix"] == s["prefix_accepted"] == s["folder_accepted"] == s["name_kept"] == 1
    assert s["name_accepted"] == s["name_corrected"] == 0
    assert s["renamed"] == 1
    assert (Path(store.config["archive"]) / "Telekom" / "2026-11-17_Fixture.docx").exists()


def test_confirmed_metadata_and_undo_reverse_quality(store, add_doc):
    source, item = review(store, add_doc)
    approve(store, item)
    s = summarize(store)
    assert s["folder_accepted"] == s["name_accepted"] == 1
    e = next(e["id"] for e in store.state()["history"] if e["canUndo"])
    store.undo(e)
    s = summarize(store)
    assert s["filed"] == s["undone"] == s["pending"] == 1
    assert s["netFiled"] == s["tracked"] == s["folder_accepted"] == s["name_accepted"] == 0
    assert source.exists()
    restored = store.state()["queue"][0]
    approve(store, dict(restored, keepOriginalName=True))
    s = summarize(store)
    assert s["filed"] == 2 and s["undone"] == s["netFiled"] == s["tracked"] == 1
    assert s["folder_unrated"] == s["name_kept"] == 1 and s["folder_accepted"] == 0


def test_dry_runs_are_not_measured_confirmations(store, add_doc):
    store.configure({"dryRun": True})
    source, item = review(store, add_doc)
    approve(store, dict(item, folder="AOK", keepOriginalName=True))
    s = summarize(store)
    assert s["filed"] == s["tracked"] == s["manual"] == 0 and s["pending"] == 1
    store.configure({"dryRun": False})
    preview = store.state()["queue"][0]
    approve(store, dict(preview, keepOriginalName=True))
    s = summarize(store)
    assert s["folder_unrated"] == 1 and s["folder_accepted"] == s["folder_corrected"] == 0


def test_automatic_move_not_rated_as_correct(store, add_doc):
    add_doc()
    assert run(store, PROPOSAL)["filed"] == 1
    s = summarize(store)
    assert s["automatic"] == s["filed"] == 1
    assert s["folder_accepted"] == s["name_accepted"] == s["manual"] == 0


def test_unproposed_and_learned_destination_feedback(store, add_doc):
    _, item = review(store, add_doc, "Fixture.docx", {}, office_bytes(lines=["Fiktiver Beleg"]))
    approve(store, dict(item, folder="AOK", keepOriginalName=True))
    s = summarize(store)
    assert s["folder_none"] == 1 and s["name_kept"] == 1
    p = dict(item, folder="", suggestions=[dict(folder="AOK"), dict(folder="Telekom")])
    assert statistics.decision(p, dict(p, folder="Telekom", keepOriginalName=True), ".docx") == (
        "suggested",
        "corrected",
        "kept",
    )


def test_failed_and_pending_moves_excluded_but_recovery_included(store, add_doc):
    source = add_doc()
    dest = Path(store.config["archive"]) / "Telekom" / "Fixture.docx"
    stamp = fingerprint(source)
    digest = content_digest(source, stamp)
    kwargs = dict(digest=digest, feedback=("suggested", "accepted", "kept", 0, 1))
    event = store.event(
        store.source_id(source),
        "Filed",
        source.name,
        dest.name,
        source,
        dest,
        stamp,
        "pending",
        **kwargs,
    )
    assert summarize(store)["tracked"] == 0
    store.recover()
    assert summarize(store)["tracked"] == 0
    assert (
        store.db.execute("SELECT phase FROM events WHERE id=?", (event,)).fetchone()[0] == "failed"
    )
    event = store.event(
        store.source_id(source),
        "Filed",
        source.name,
        dest.name,
        source,
        dest,
        stamp,
        "pending",
        **kwargs,
    )
    os.rename(source, dest)
    store.recover()
    store.recover()
    s = summarize(store)
    assert s["filed"] == s["tracked"] == s["folder_accepted"] == 1
    assert (
        store.db.execute("SELECT phase FROM events WHERE id=?", (event,)).fetchone()[0]
        == "complete"
    )


def test_legacy_history_is_unmeasured(store, add_doc):
    source = add_doc()
    dest = Path(store.config["archive"]) / "Telekom" / "Fixture.docx"
    stamp = fingerprint(source)
    digest = content_digest(source, stamp)
    store.move(
        store.source_id(source),
        source,
        dest,
        stamp,
        digest,
        (folder_id(source.parent), folder_id(dest.parent)),
    )
    s = summarize(store)
    assert s["filed"] == s["legacy"] == 1 and s["tracked"] == 0


def test_archive_metadata_count_excludes_inbox_hidden_packages_links(store, add_doc):
    root = Path(store.config["archive"])
    (root / "Telekom" / "nested").mkdir()
    (root / "Telekom" / "nested" / "a.pdf").write_bytes(b"123")
    (root / "AOK" / "b.xlsx").write_bytes(b"12345")
    (root / "notes.txt").write_bytes(b"xx")
    (root / ".hidden").write_bytes(b"hidden")
    (root / "Example.pages").mkdir()
    (root / "Example.pages" / "internal.pdf").write_bytes(b"not counted")
    (root / "link").symlink_to(root / "AOK", target_is_directory=True)
    (root / "external.pdf").symlink_to(root / "notes.txt")
    add_doc()
    before = {str(p.relative_to(root)): p.lstat().st_mtime_ns for p in root.rglob("*")}
    s = statistics.archive_summary(store.config)
    assert s == dict(files=3, folders=3, documents=2, bytes=10, skipped=3, partial=False)
    after = {str(p.relative_to(root)): p.lstat().st_mtime_ns for p in root.rglob("*")}
    assert before == after


def test_archive_count_explicit_limit_and_disabled(store, monkeypatch):
    monkeypatch.setattr(statistics, "MAX_ENTRIES", 1)
    assert statistics.archive_summary(store.config)["partial"]
    with pytest.raises(Problem):
        statistics.archive_summary(dict(store.config, enabled=False))


def test_filing_breakdown_partitions_net_moves(store, add_doc):
    add_doc("Automatic.docx")
    assert run(store, PROPOSAL)["filed"] == 1
    automatic_event = next(e["id"] for e in store.state()["history"] if e["canUndo"])
    _, item = review(store, add_doc, "Manual.docx", data=office_bytes(lines=["Other fixture"]))
    approve(store, dict(item, folder="AOK", keepOriginalName=True))

    source = add_doc("Legacy.docx", office_bytes(lines=["Legacy fixture"]))
    dest = Path(store.config["archive"]) / "Telekom" / source.name
    stamp = fingerprint(source)
    store.move(
        store.source_id(source),
        source,
        dest,
        stamp,
        content_digest(source, stamp),
        (folder_id(source.parent), folder_id(dest.parent)),
    )

    s = summarize(store)
    assert (s["automatic"], s["manual"], s["legacy"], s["netFiled"]) == (1, 1, 1, 3)
    store.undo(automatic_event)
    s = summarize(store)
    assert (s["automatic"], s["manual"], s["legacy"], s["netFiled"]) == (0, 1, 1, 2)
    assert s["filed"] == 3 and s["undone"] == 1
