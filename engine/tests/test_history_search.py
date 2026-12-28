import os
from pathlib import Path

import pytest

from conftest import PROPOSAL
from loqsort.privacy import Problem
from loqsort.workflow import approve, scan
from cli import dispatch


def file_fixture(store, add_doc, name="Telekom__Ref123456789.docx"):
    source = add_doc(name)
    assert scan(store, False, lambda _: None, lambda *_: PROPOSAL)["filed"] == 1
    entry = next(row for row in store.state()["history"] if row["action"] == "Filed")
    destination = next((Path(store.config["archive"]) / "Telekom").iterdir())
    return source, destination, entry


def test_history_search_uses_local_encrypted_locators(store, add_doc):
    source, destination, entry = file_fixture(store, add_doc)
    assert entry["destinationFolder"] == "Telekom"
    assert entry["searchKeys"] == [source.name, destination.name, "Telekom"]
    assert "123456789" not in entry["name"]
    assert all(str(source.parent) not in value for value in entry["searchKeys"])
    # The search fields are not written into the journal.
    disk = b"".join(p.read_bytes() for p in store.home.iterdir() if p.is_file())
    assert b"123456789" not in disk
    assert dispatch(store, "history-location", {"id": entry["id"]}) == {"path": str(destination)}
    assert destination.exists() and not source.exists()


def test_locate_missing_or_changed_file_is_blocked(store, add_doc):
    _, destination, entry = file_fixture(store, add_doc)
    info = destination.stat()
    with destination.open("r+b") as output:
        output.write(b"X")
    os.utime(destination, ns=(info.st_atime_ns, info.st_mtime_ns))
    with pytest.raises(Problem, match="missing, changed"):
        store.history_location(entry["id"])
    destination.unlink()
    with pytest.raises(Problem, match="missing, changed"):
        store.history_location(entry["id"])


def test_locate_refuses_replaced_folder_or_symlink(store, add_doc):
    _, destination, entry = file_fixture(store, add_doc)
    moved = destination.parent.with_name("Moved")
    destination.parent.rename(moved)
    destination.parent.symlink_to(moved)
    with pytest.raises(Problem, match="missing, changed"):
        store.history_location(entry["id"])


def test_locate_rejects_nonfiling_events_and_undone_records(store, add_doc):
    source, destination, entry = file_fixture(store, add_doc)
    other = store.event("", "Health Check", "", "All checks passed.")
    for event in (other, True, None, "1"):
        with pytest.raises(Problem):
            store.history_location(event)
    store.undo(entry["id"])
    with pytest.raises(Problem):
        store.history_location(entry["id"])
    restored = next(event for event in store.state()["history"] if event["id"] == entry["id"])
    assert restored["phase"] == "undone" and restored["searchKeys"][0] == source.name
    assert source.exists() and not destination.exists()
    # Existing verified review flow can now choose a new destination.
    item = next(item for item in store.state()["queue"] if item["state"] == "restored")
    approve(store, {**item, "folder": "AOK", "keepOriginalName": True})
    assert (source.parent.parent / "AOK" / "2026-11-17_Ref123456789.docx").is_file()
    assert not source.exists()
