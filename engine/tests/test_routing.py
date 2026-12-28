import os
from pathlib import Path
import pytest
from conftest import PROPOSAL, TEXT, office_bytes
from loqsort.privacy import Problem
from loqsort.workflow import approve
from test_filing import run


def test_new_duplicates_remain_until_explicit_confirmation(store, add_doc):
    a = add_doc()
    b = add_doc("copy.docx", a.read_bytes())
    assert run(store)["review"] == 2
    rows = store.state()["queue"]
    assert all(r["duplicate"] for r in rows) and a.exists() and b.exists()
    with pytest.raises(Problem):
        approve(store, rows[0])
    approve(store, dict(rows[0], confirmDuplicate=True))
    assert a.exists() != b.exists()


def test_existing_archive_copy_or_hardlink(store, add_doc):
    a = add_doc()
    peer = a.parent.parent / "AOK" / "existing.xlsx"
    os.link(a, peer)
    assert run(store)["review"] == 1
    assert "same file" in store.state()["queue"][0]["reason"]
    assert a.exists() and peer.exists()


def test_new_peer_invalidates_prior_preview(store, add_doc):
    store.configure({"dryRun": True})
    a = add_doc()
    assert run(store)["preview"] == 1
    add_doc("copy.docx", a.read_bytes())
    assert run(store)["review"] == 2
    assert all(r["duplicate"] for r in store.state()["queue"])


def test_user_approved_synonym_and_orphans(store, add_doc):
    proposal = dict(PROPOSAL, sender="Magenta Mobil")
    add_doc(data=office_bytes(lines=["Magenta Mobil", *TEXT[1:]]))
    assert run(store, proposal)["review"] == 1
    store.configure({"senderFolders": {"Magenta Mobil": "Telekom"}, "dryRun": True})
    assert run(store, proposal, retry=True)["preview"] == 1
    (Path(store.config["archive"]) / "Telekom").rename(Path(store.config["archive"]) / "old")
    assert run(store, proposal, retry=True)["review"] == 1
    assert store.state()["queue"][0]["folder"] == ""


def test_reject_ambiguous_mappings_and_nonfiling_targets(store):
    root = Path(store.config["archive"])
    for name in ["Library.photoslibrary", "Example.app", "Source/.git"]:
        (root / name).mkdir(parents=True)
    assert store.folders() == ["AOK", "Telekom"]
    for mappings in [{"New": "Source"}, {"Kurz": "AOK", "KURZ": "Telekom"}]:
        with pytest.raises(Problem):
            store.configure({"senderFolders": mappings})


def test_conflicting_mapping_fails_closed(store, add_doc):
    add_doc()
    store.configure({"senderFolders": {"Deutsche Telekom": "AOK"}})
    assert run(store)["review"] == 1


def test_same_named_replacement_needs_new_mapping_approval(store, add_doc):
    add_doc(data=office_bytes(lines=["Magenta Mobil", *TEXT[1:]]))
    mapping = {"Magenta Mobil": "Telekom"}
    store.configure({"senderFolders": mapping})
    folder = Path(store.config["archive"]) / "Telekom"
    folder.rename(folder.with_name("before"))
    folder.mkdir()
    proposal = dict(PROPOSAL, sender="Magenta Mobil")
    assert run(store, proposal)["review"] == 1
    store.configure({"senderFolders": {}})
    store.configure({"senderFolders": mapping})
    assert run(store, proposal, retry=True)["filed"] == 1


def test_preexisting_finder_copy_without_journal_is_held_even_with_prefix(store, add_doc):
    source = add_doc("Telekom__scan.docx")
    peer = source.parent.parent / "AOK" / "existing.docx"
    peer.write_bytes(source.read_bytes())
    store.configure({"threshold": 0})
    assert run(store)["review"] == 1 and store.state()["queue"][0]["duplicate"]
    assert source.read_bytes() == peer.read_bytes()
