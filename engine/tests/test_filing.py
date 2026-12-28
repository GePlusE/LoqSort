import io
import os
import zipfile
from pathlib import Path
import pytest
from conftest import PROPOSAL, TEXT, office_bytes
from loqsort.documents import office
from loqsort.evidence import evaluate
from loqsort.privacy import Problem
from loqsort.storage import fingerprint
from loqsort.files import content_digest
from loqsort.workflow import approve, scan


def run(store, proposal=PROPOSAL, retry=False):
    return scan(store, retry, lambda _: None, lambda text, folders: proposal)


@pytest.mark.parametrize("ext", [".docx", ".xlsx"])
def test_extract_office(ext):
    assert TEXT == office(office_bytes(ext), ext).splitlines()


def test_reject_malformed_office():
    with pytest.raises(Problem):
        office(b"not an archive", ".docx")
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("word/document.xml", '<!DOCTYPE e [<!ENTITY x "unsafe">]><e/>')
    with pytest.raises(Problem):
        office(raw.getvalue(), ".docx")


def test_evidence_never_uses_model_score():
    folders = ["Telekom", "AOK"]
    text = "\n".join(TEXT)
    full = evaluate(PROPOSAL, text, "in.docx", folders)
    assert full["confidence"] == 1 and full["folder"] == "Telekom"
    weak = evaluate(
        PROPOSAL, "Hello\nTo: Deutsche Telekom\nRechnung\nDue: 2026-11-17", "in.docx", folders
    )
    assert weak["confidence"] < 0.9
    override = evaluate(PROPOSAL, text, "AOK__doc.xlsx", folders)
    assert override["folder"] == "AOK" and "Filename prefix" in override["evidence"]
    assert not evaluate(PROPOSAL, text, "Missing__doc.docx", folders)["routed"]
    assert (
        evaluate({**PROPOSAL, "description": "Invented subject"}, text, "in.docx", folders)[
            "description"
        ]
        == ""
    )


def test_file_collision_undo_and_retry(store, add_doc):
    src = add_doc("Telekom__Ref123456789.docx")
    original = src.read_bytes()
    dst = (
        Path(store.config["archive"])
        / "Telekom"
        / "2026-11-17_Rechnung_Deutsche Telekom_Mobilfunk November.docx"
    )
    dst.write_bytes(b"previous")
    assert run(store)["filed"] == 1
    duplicate = dst.with_stem(dst.stem + " (2)")
    assert duplicate.read_bytes() == original and dst.read_bytes() == b"previous"
    move = store.state()["history"][0]
    assert move["canUndo"] and "123456789" not in move["name"]
    src.write_bytes(b"new file")
    with pytest.raises(Problem):
        store.undo(move["id"])
    assert src.read_bytes() == b"new file" and duplicate.read_bytes() == original
    src.rename(src.with_name("saved.txt"))
    store.undo(move["id"])
    assert src.read_bytes() == original and not duplicate.exists()
    assert run(store, retry=True)["filed"] == 0
    assert store.state()["queue"][0]["state"] == "restored"
    disk = b"".join(p.read_bytes() for p in store.home.iterdir() if p.is_file())
    for forbidden in [b"123456789", b"Vertraulicher", b"3704 0044"]:
        assert forbidden not in disk


def test_edited_archive_guard(store, add_doc):
    add_doc()
    assert run(store)["filed"] == 1
    archived = next((Path(store.config["archive"]) / "Telekom").iterdir())
    archived.write_bytes(b"edited")
    with pytest.raises(Problem):
        store.undo(store.state()["history"][0]["id"])
    assert archived.read_bytes() == b"edited"


def test_dry_run_and_manual_approval(store, add_doc):
    src = add_doc("Telekom__test.xlsx")
    store.configure({"dryRun": True})
    assert run(store)["preview"] == 1 and src.exists()
    item = store.state()["queue"][0]
    approve(store, item)
    assert src.exists() and store.state()["history"][0]["action"] == "Dry run"
    store.configure({"dryRun": False})
    approve(store, store.state()["queue"][0])
    assert not src.exists()
    with pytest.raises(Problem):
        approve(store, item)


def test_low_confidence_and_changed_source(store, add_doc):
    src = add_doc()
    assert run(store, {**PROPOSAL, "sender": "Other"})["review"] == 1
    item = store.state()["queue"][0]
    src.write_bytes(b"changed")
    with pytest.raises(Problem):
        approve(store, item)
    assert src.read_bytes() == b"changed"


def test_reject_symlink_and_traversal(store, add_doc, tmp_path):
    src = add_doc()
    inbox = src.parent
    (inbox / "link.pdf").symlink_to(src)
    (Path(store.config["archive"]) / "alias").symlink_to(tmp_path)
    assert "alias" not in store.folders()
    assert run(store, {})["review"] == 1
    item = {**store.state()["queue"][0], **PROPOSAL, "folder": "../outside"}
    with pytest.raises(Problem):
        approve(store, item)
    assert src.exists()


def test_recovery_after_successful_rename(store, add_doc):
    src = add_doc()
    run(store, {})
    stamp = fingerprint(src)
    dst = Path(store.config["archive"]) / "AOK" / src.name
    event = store.event(
        store.source_id(src),
        "Filed",
        src.name,
        dst.name,
        src,
        dst,
        stamp,
        "pending",
        digest=content_digest(src, stamp),
    )
    src.rename(dst)
    store.recover()
    assert store.state()["history"][0]["canUndo"]
    store.undo(event)
    assert src.is_file()


def test_unreadable_document_stays_in_queue(store, add_doc):
    src = add_doc(data=b"Office parser failure secret 123456789")
    assert run(store)["review"] == 1 and src.exists()
    assert "secret" not in str(store.state()["history"])
    assert run(store)["skipped"] == 1


def test_changed_bytes_with_preserved_timestamp_block_undo(store, add_doc):
    add_doc()
    run(store)
    dst = next((Path(store.config["archive"]) / "Telekom").iterdir())
    metadata = dst.stat()
    with dst.open("r+b") as f:
        f.write(b"X")
    os.utime(dst, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
    with pytest.raises(Problem):
        store.undo(store.state()["history"][0]["id"])
    assert dst.is_file()


def test_failed_undo_into_existing_hardlink_is_not_logged_as_success(store, add_doc):
    original = add_doc()
    run(store)
    event = store.state()["history"][0]["id"]
    dst = next((Path(store.config["archive"]) / "Telekom").iterdir())
    os.link(dst, original)
    with pytest.raises(Problem):
        store.undo(event)
    assert any(e["id"] == event and e["canUndo"] for e in store.state()["history"])
    assert dst.exists() and original.exists()


def test_invalid_printed_date_does_not_interrupt_batch():
    plan = evaluate(PROPOSAL, "\n".join([*TEXT, "2026-99-99"]), "doc.pdf", ["Telekom"])
    assert plan["confidence"] == 1


def test_ambiguous_prefix_requires_review_on_case_sensitive_disks():
    plan = evaluate(PROPOSAL, "\n".join(TEXT), "TELEKOM__doc.pdf", ["Telekom", "telekom"])
    assert not plan["routed"]


def test_undo_in_dry_run_only_records_the_proposal(store, add_doc):
    source = add_doc()
    run(store)
    event = store.state()["history"][0]["id"]
    archive = next((Path(store.config["archive"]) / "Telekom").iterdir())
    store.configure({"dryRun": True})
    store.undo(event)
    assert archive.is_file() and not source.exists()
    assert store.state()["history"][0]["action"] == "Dry-run undo"
    assert any(e["canUndo"] for e in store.state()["history"])
