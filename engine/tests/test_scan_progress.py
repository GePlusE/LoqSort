from conftest import PROPOSAL, office_bytes, TEXT
from loqsort import workflow


def progress(frames):
    return [(v["checked"], v["total"]) for v in frames if v.get("event") == "scan_progress"]


def test_progress_accounts_for_skips_and_retry(store, add_doc):
    store.configure({"dryRun": True})
    add_doc("a.docx")
    add_doc("b.docx", office_bytes(lines=TEXT + ["Second example"]))
    events = []
    totals = workflow.scan(store, True, events.append, lambda *_: PROPOSAL)
    assert sum(totals.values()) == 2 and progress(events) == [(0, 2), (1, 2), (2, 2)]
    assert all(
        set(v) == {"event", "checked", "total"} for v in events if v["event"] == "scan_progress"
    )
    events.clear()
    totals = workflow.scan(store, False, events.append, lambda *_: PROPOSAL)
    assert totals["skipped"] == 2 and progress(events) == [(0, 2), (1, 2), (2, 2)]
    events.clear()
    totals = workflow.scan(store, True, events.append, lambda *_: {})
    assert totals["review"] == 2 and progress(events) == [(0, 2), (1, 2), (2, 2)]


def test_progress_includes_disappeared_file_but_not_unsupported(store, add_doc, monkeypatch):
    path = add_doc("a.docx")
    original = workflow.stable_candidates

    def disappear(inbox):
        rows = original(inbox)
        path.unlink()
        return rows

    (path.parent / "unsupported.txt").write_text("fictional")
    monkeypatch.setattr(workflow, "stable_candidates", disappear)
    events = []
    totals = workflow.scan(store, False, events.append, lambda *_: PROPOSAL)
    assert progress(events) == [(0, 1), (1, 1)] and totals["skipped"] == 1


def test_empty_scan_reports_zero(store):
    events = []
    totals = workflow.scan(store, False, events.append, lambda *_: PROPOSAL)
    assert progress(events) == [(0, 0)] and sum(totals.values()) == 0


def test_fatal_error_never_emits_completion(store, add_doc, monkeypatch):
    import pytest

    add_doc("a.docx")

    def fail(_):
        raise RuntimeError("synthetic internal failure")

    monkeypatch.setattr(store, "source_id", fail)
    frames = []
    with pytest.raises(RuntimeError):
        workflow.scan(store, True, frames.append, lambda *_: PROPOSAL)
    assert progress(frames) == [(0, 1)]
