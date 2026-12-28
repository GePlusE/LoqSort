from pathlib import Path
import pytest
from conftest import PROPOSAL, TEXT, office_bytes
from loqsort import files
from loqsort.privacy import Problem
from loqsort.prefix import route
from loqsort.workflow import approve
from test_filing import run


def test_default_disabled_and_explicit_prefix_beats_sender_mapping(store, add_doc):
    assert store.config["prefixSeparator"] == "__" and store.config["createPrefixFolders"] is False
    store.configure({"senderFolders": {"Deutsche Telekom": "AOK"}, "prefixSeparator": "--"})
    # Sender mapping disagrees with semantic sender and model: explicit destination wins.
    src = add_doc("Telekom--test.docx")
    assert run(store, dict(PROPOSAL, folder="AOK"))["filed"] == 1
    assert not src.exists() and len(list((src.parent.parent / "Telekom").iterdir())) == 1


@pytest.mark.parametrize("separator", ["", "a", " ", "/", "\\", ":", "\n", "_" * 9, None])
def test_invalid_separator_is_rejected(store, separator):
    with pytest.raises(Problem):
        store.configure({"prefixSeparator": separator})


def test_default_missing_folder_stays_in_review(store, add_doc):
    source = add_doc("NewFolder__test.docx")
    assert run(store)["review"] == 1 and source.exists()
    assert not (source.parent.parent / "NewFolder").exists()


def test_creation_dry_run_manual_approval_undo(store, add_doc):
    store.configure({"createPrefixFolders": True, "dryRun": True})
    source = add_doc("NewFolder__test.docx")
    archive = source.parent.parent
    before = set(archive.iterdir())
    assert run(store)["preview"] == 1
    item = store.state()["queue"][0]
    assert (
        item["folder"] == "NewFolder"
        and item["createFolder"]
        and "would be created" in item["reason"]
    )
    approve(store, item)
    assert set(archive.iterdir()) == before and source.exists()
    store.configure({"dryRun": False})
    approve(store, store.state()["queue"][0])
    assert not source.exists() and len(list((archive / "NewFolder").iterdir())) == 1
    item = next(e for e in store.state()["history"] if e["canUndo"])
    peer = archive / "NewFolder" / "unrelated.txt"
    peer.write_bytes(b"keep")
    store.undo(item["id"])
    assert source.exists() and peer.read_bytes() == b"keep"


def test_second_document_uses_created_target_and_weak_metadata_does_not_create(store, add_doc):
    store.configure({"createPrefixFolders": True})
    first = add_doc("NewFolder__a.docx")
    second = add_doc("NewFolder__b.docx", office_bytes(lines=[*TEXT, "extra fictional content"]))
    assert run(store)["filed"] == 2
    assert not first.exists() and not second.exists()
    weak = add_doc(
        "OtherFolder__a.docx",
        office_bytes(lines=["An: Deutsche Telekom", "Rechnung", "Mobilfunk November"]),
    )
    assert run(store)["review"] == 1
    assert not (weak.parent.parent / "OtherFolder").exists()
    assert store.state()["queue"][0]["folder"] == "OtherFolder"


@pytest.mark.parametrize(
    "prefix",
    [
        ".",
        "..",
        ".hidden",
        "a/b",
        "a\\b",
        "a:b",
        "System",
        "Library",
        "Thing.app",
        "Thing.pkg",
        "  a",
        "!!!",
    ],
)
def test_invalid_direct_prefix_never_creates(prefix):
    explicit, target, create = route(prefix + "__test.docx", [], create_missing=True)
    assert explicit and target == "" and not create


def test_prefix_with_empty_remainder_or_occupied_target_is_not_created(store, add_doc):
    store.configure({"createPrefixFolders": True})
    assert route("New___.docx", [], separator="___", create_missing=True) == (True, "", False)
    target = Path(store.config["archive"]) / "Existing"
    target.symlink_to(Path(store.config["archive"]) / "Telekom")
    source = add_doc("Existing__test.docx")
    assert run(store)["review"] == 1
    assert source.exists() and target.is_symlink()


def test_missing_folder_collision_while_classifying_fails_closed(store, add_doc):
    from loqsort.workflow import scan

    store.configure({"createPrefixFolders": True})
    source = add_doc("NewFolder__test.docx")
    target = source.parent.parent / "NewFolder"

    def classifier(*_):
        target.mkdir()
        (target / "unrelated.txt").write_bytes(b"keep")
        return PROPOSAL

    assert scan(store, True, lambda _: None, classifier)["review"] == 1
    assert source.exists() and list(target.iterdir()) == [target / "unrelated.txt"]
    assert (target / "unrelated.txt").read_bytes() == b"keep"


def test_archive_replacement_blocks_new_folder(store, add_doc, tmp_path):
    from loqsort.workflow import scan

    store.configure({"createPrefixFolders": True})
    # Keep Inbox outside of archive to isolate archive identity replacement.
    store.configure({"inbox": str(tmp_path / "OutsideInbox")})
    source = add_doc("NewFolder__test.docx")
    root = Path(store.config["archive"])

    def replace(*_):
        root.rename(root.with_name("before"))
        root.mkdir()
        return PROPOSAL

    assert scan(store, True, lambda _: None, replace)["review"] == 1
    assert source.exists() and not (root / "NewFolder").exists()


def test_duplicate_never_creates_new_folder(store, add_doc):
    store.configure({"createPrefixFolders": True})
    source = add_doc("NewFolder__test.docx")
    copy = source.parent.parent / "AOK" / "copy.docx"
    copy.write_bytes(source.read_bytes())
    assert (
        run(store)["review"] == 1
        and source.exists()
        and not (source.parent.parent / "NewFolder").exists()
    )
    item = store.state()["queue"][0]
    assert item["duplicate"] and item["createFolder"]
    with pytest.raises(Problem):
        approve(store, item)
    assert not (source.parent.parent / "NewFolder").exists()


def test_setting_change_invalidates_old_prefix_proposal(store, add_doc):
    store.configure({"createPrefixFolders": True, "dryRun": True})
    source = add_doc("NewFolder__test.docx")
    assert run(store)["preview"] == 1
    item = store.state()["queue"][0]
    store.configure({"prefixSeparator": "--", "dryRun": False})
    with pytest.raises(Problem):
        approve(store, item)
    assert source.exists() and not (source.parent.parent / "NewFolder").exists()


def test_model_error_retains_prefix_for_explicit_metadata_review(store, add_doc):
    from loqsort.workflow import scan

    store.configure({"createPrefixFolders": True})
    source = add_doc("NewFolder__test.docx")

    def classifier(*_):
        raise Problem("The local model is unavailable.")

    assert scan(store, True, lambda _: None, classifier)["review"] == 1
    item = store.state()["queue"][0]
    assert item["folder"] == "NewFolder" and item["createFolder"] and not item["sender"]
    assert not (source.parent.parent / "NewFolder").exists()
    approve(
        store, dict(item, **{k: PROPOSAL[k] for k in ("sender", "kind", "date", "description")})
    )
    assert not source.exists() and (source.parent.parent / "NewFolder").is_dir()


def test_forged_review_destination_cannot_create_a_folder(store, add_doc):
    store.configure({"createPrefixFolders": True, "dryRun": True})
    source = add_doc("ValidPrefix__test.docx")
    assert run(store)["preview"] == 1
    review = store.state()["queue"][0]
    store.configure({"dryRun": False})
    with pytest.raises(Problem):
        approve(store, dict(review, folder="UnrelatedNewFolder", createFolder=True))
    assert source.exists() and not (source.parent.parent / "UnrelatedNewFolder").exists()


def test_collision_at_exclusive_folder_rename_does_not_replace_other_folder(
    store, add_doc, monkeypatch
):
    store.configure({"createPrefixFolders": True})
    source = add_doc("NewFolder__test.docx")
    rename = files.exclusive_rename

    def race(s, name, d, target):
        if name.startswith(".loqsort-new-"):
            (source.parent.parent / target).mkdir()
            (source.parent.parent / target / "unrelated.txt").write_bytes(b"other")
        rename(s, name, d, target)

    monkeypatch.setattr(files, "exclusive_rename", race)
    assert run(store)["review"] == 1 and source.exists()
    assert (source.parent.parent / "NewFolder" / "unrelated.txt").read_bytes() == b"other"
