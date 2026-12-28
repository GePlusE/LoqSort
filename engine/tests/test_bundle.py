"""Opt in using LOQSORT_TEST_APP and a model already installed on this Mac."""

import json
import os
from pathlib import Path
import socket
import subprocess
import time
import pytest
from conftest import office_bytes

APP = os.environ.get("LOQSORT_TEST_APP")
pytestmark = pytest.mark.skipif(
    not APP, reason="requires a built macOS app and installed local weights"
)


def test_real_reader_model_and_undo(tmp_path):
    binaries = Path(APP).resolve() / "Contents/MacOS"

    def cli(cmd, request):
        p = subprocess.run(
            [binaries / "loqsort-engine", cmd],
            input=json.dumps(request).encode(),
            capture_output=True,
            env={**os.environ, "LOQSORT_HOME": str(tmp_path / "state")},
            timeout=480,
        )
        records = [json.loads(line) for line in p.stdout.splitlines()]
        assert p.returncode == 0 and records[-1]["ok"], records[-1]
        return records[-1]["data"]

    archive = tmp_path / "Archive"
    inbox = archive / "Inbox"
    (archive / "Telekom").mkdir(parents=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        endpoint = f"http://127.0.0.1:{sock.getsockname()[1]}"
    cli(
        "configure",
        dict(
            endpoint=endpoint,
            archive=str(archive),
            inbox=str(inbox),
            enabled=True,
            dryRun=True,
            reviewOnly=False,
            model=os.environ.get("LOQSORT_TEST_MODEL", "gemma4:12b-it-q4_K_M"),
        ),
    )
    checks = cli("health", {})
    assert len(checks) == 6 and all(c["ok"] for c in checks), checks
    subprocess.run(["swift", Path(__file__).with_name("make_pdf.swift"), inbox], check=True)
    for pdf in inbox.glob("*.pdf"):
        result = subprocess.run(
            [binaries / "LoqSortReader"], input=pdf.read_bytes(), capture_output=True, check=True
        )
        text = json.loads(result.stdout)["text"]
        assert "Telekom" in text and "Rechnung" in text, pdf.name
    for ext in [".docx", ".xlsx"]:
        (inbox / ("Telekom__Mobilfunk" + ext)).write_bytes(office_bytes(ext))
    original = {p.name: p.read_bytes() for p in inbox.iterdir()}
    old = time.time() - 10
    for p in inbox.iterdir():
        os.utime(p, (old, old))
    result = cli("scan", {})
    assert result["review"] + result["preview"] == 4
    queue = cli("state", {})["queue"]
    assert len(queue) == 4 and any(i["state"] == "preview" for i in queue), [
        (i["name"], i["reason"], i["confidence"]) for i in queue
    ]
    assert all(i["sender"] and i["evidence"] for i in queue), [
        (i["name"], i["reason"]) for i in queue
    ]
    item = next(i for i in queue if i["state"] == "preview")
    cli("configure", {"dryRun": False})
    history = cli("approve", item)["history"]
    filed = next(e for e in history if e["canUndo"])
    assert len(list(inbox.iterdir())) == 3
    cli("undo", {"id": filed["id"]})
    assert original == {p.name: p.read_bytes() for p in inbox.iterdir()}


def test_assisted_review_frozen_engine(tmp_path):
    binaries = Path(APP).resolve() / "Contents/MacOS"

    def cli(cmd, req):
        p = subprocess.run(
            [binaries / "loqsort-engine", cmd],
            input=json.dumps(req).encode(),
            capture_output=True,
            env={**os.environ, "LOQSORT_HOME": str(tmp_path / "review-state")},
            timeout=480,
        )
        frames = [json.loads(line) for line in p.stdout.splitlines()]
        assert p.returncode == 0 and frames[-1]["ok"], frames[-1]
        return frames[-1]["data"]

    root = tmp_path / "curated"
    inbox = tmp_path / "Inbox"
    (root / "Telekom").mkdir(parents=True)
    (root / "AOK").mkdir()
    (root / "Telekom" / "Older.docx").write_bytes(
        office_bytes(
            lines=[
                "Deutsche Telekom",
                "Rechnung",
                "Rechnungsdatum: 2026-10-17",
                "Mobilfunk November",
                "Gegenstand: Mobilfunk November",
            ]
        )
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        endpoint = f"http://127.0.0.1:{sock.getsockname()[1]}"
    inbox.mkdir()
    choices = dict(
        endpoint=endpoint,
        archive=str(root),
        inbox=str(inbox),
        model=os.environ.get("LOQSORT_TEST_MODEL", "gemma4:12b-it-q4_K_M"),
    )
    initial = cli("state", {})["config"]
    assert not initial["enabled"]
    checks = cli("setup-check", choices)
    assert len(checks) == 6 and all(c["ok"] for c in checks), checks
    assert cli("state", {})["config"] == initial
    result = cli("complete-setup", {**initial, **choices, "enabled": True})
    assert result["config"]["dryRun"] and result["config"]["reviewOnly"]
    assert result["referenceCount"] == 0
    assert all(c["ok"] for c in cli("health", {}))
    assert cli("build-reference", {"confirmed": True})["indexed"] == 1
    src = inbox / "Test.docx"
    data = office_bytes(
        lines=[
            "Deutsche Telekom",
            "Rechnung",
            "Rechnungsdatum: 2026-11-17",
            "Gegenstand: Mobilfunk November",
            "Mobilfunk für Dezember",
        ]
    )
    src.write_bytes(data)
    old = time.time() - 10
    os.utime(src, (old, old))
    result = cli("scan", {"retry": True})
    assert result["review"] == 1 and src.exists()
    item = cli("state", {})["queue"][0]
    assert item["suggestions"][0]["folder"] == "Telekom"
    # Do not silently accept the model-unavailable metadata fallback in this
    # real-model integration check. Validate the first actual extraction.
    assert item["sender"] == "Deutsche Telekom" and item["kind"] == "Rechnung"
    assert item["date"] == "2026-11-17" and item["description"] == "Mobilfunk November"
    assert "Review the local suggestions and metadata." not in item["reason"]
    item.update(
        folder="Telekom",
        sender="Deutsche Telekom",
        kind="Rechnung",
        date="2026-11-17",
        description="Mobilfunk November",
        learn=True,
    )
    cli("approve", item)
    assert src.read_bytes() == data and cli("state", {})["referenceCount"] == 1
    cli("configure", {"dryRun": False})
    item["proposal"] = cli("state", {})["queue"][0]["proposal"]
    result = cli("approve", item)
    assert not src.exists() and result["referenceCount"] == 2
    event = next(e["id"] for e in result["history"] if e["canUndo"])
    result = cli("undo", {"id": event})
    assert src.read_bytes() == data and result["referenceCount"] == 1
    cli("clear-reference", {"confirmed": True})
    assert cli("state", {})["referenceCount"] == 0


def test_frozen_classifier_offline_review(tmp_path):
    """Use the real frozen engine and fictional archive, without any LLM."""
    binaries = Path(APP).resolve() / "Contents/MacOS"

    def cli(cmd, req):
        p = subprocess.run(
            [binaries / "loqsort-engine", cmd],
            input=json.dumps(req).encode(),
            capture_output=True,
            env={**os.environ, "LOQSORT_HOME": str(tmp_path / "classifier-state")},
            timeout=180,
        )
        frames = [json.loads(line) for line in p.stdout.splitlines()]
        assert p.returncode == 0 and frames[-1]["ok"], frames[-1]
        return frames[-1]["data"]

    root = tmp_path / "Archive"
    inbox = tmp_path / "Inbox"
    inbox.mkdir()
    texts = {
        "Telekom": "Deutsche Telekom Mobilfunk Tarif Datenvolumen Mobiltelefon Kundenservice SIM Karte",
        "AOK": "AOK Krankenkasse Mitgliedschaft Gesundheitskarte Versicherung Beitrag Versichertenservice",
    }
    for folder, text in texts.items():
        (root / folder).mkdir(parents=True)
        for extra in ("Januar Rechnung", "Februar Bescheid", "März Schreiben"):
            (root / folder / (extra + ".docx")).write_bytes(office_bytes(lines=[text, extra]))
    cli(
        "configure",
        dict(
            archive=str(root),
            inbox=str(inbox),
            enabled=True,
            reviewOnly=True,
            dryRun=True,
            model="loqsort-test-unavailable:fixture",
        ),
    )
    assert cli("build-reference", {"confirmed": True})["indexed"] == 6
    source = inbox / "AOK__Invoice.docx"
    data = office_bytes(lines=[texts["Telekom"], "April Rechnung"])
    source.write_bytes(data)
    old = time.time() - 10
    os.utime(source, (old, old))
    assert cli("scan", {"retry": True})["review"] == 1
    item = cli("state", {})["queue"][0]
    assert item["suggestions"][0]["method"] == "classifier"
    assert item["suggestions"][0]["folder"] == "Telekom"
    assert item["folder"] == "AOK" and source.read_bytes() == data
    assert "Review the local suggestions" in item["reason"]
    cli("clear-reference", {"confirmed": True})
    assert not cli("state", {})["queue"][0]["suggestions"]
    assert source.read_bytes() == data


def test_frozen_original_name_with_unavailable_model(tmp_path):
    """The actual packaged CLI must preserve the filename, then undo and forget learning."""
    binaries = Path(APP).resolve() / "Contents/MacOS"

    def cli(cmd, req):
        p = subprocess.run(
            [binaries / "loqsort-engine", cmd],
            input=json.dumps(req).encode(),
            capture_output=True,
            env={**os.environ, "LOQSORT_HOME": str(tmp_path / "original-name-state")},
            timeout=180,
        )
        frames = [json.loads(line) for line in p.stdout.splitlines()]
        assert p.returncode == 0 and frames[-1]["ok"], frames[-1]
        return frames[-1]["data"]

    root = tmp_path / "Archive"
    inbox = tmp_path / "Inbox"
    target = root / "Fiktiv"
    inbox.mkdir()
    target.mkdir(parents=True)
    file = inbox / "Fiktiv__Fixture.DOCX"
    content = office_bytes(lines=["Fiktive Organisation", "Unklarer Betreff"])
    file.write_bytes(content)
    old = time.time() - 10
    os.utime(file, (old, old))
    cli(
        "configure",
        dict(
            archive=str(root),
            inbox=str(inbox),
            enabled=True,
            reviewOnly=False,
            dryRun=True,
            keepOriginalOnPrefix=True,
            model="loqsort-test-unavailable:fixture",
        ),
    )
    initial = cli("archive-statistics", {"confirmed": True})
    assert initial["files"] == 0 and initial["folders"] == 1 and initial["documents"] == 0
    assert cli("scan", {"retry": True})["preview"] == 1
    item = cli("state", {})["queue"][0]
    assert item["keepOriginalName"] and file.read_bytes() == content and not list(target.iterdir())
    cli("configure", {"dryRun": False})
    item["proposal"] = cli("state", {})["queue"][0]["proposal"]
    result = cli("approve", dict(item, learn=True, keepOriginalName=True, date="2026-11-17"))
    assert (
        (target / "2026-11-17_Fixture.DOCX").read_bytes() == content
        and not file.exists()
        and result["referenceCount"] == 1
    )
    assert result["statistics"]["filed"] == 1 and result["statistics"]["name_kept"] == 1
    assert (
        result["statistics"]["folder_accepted"] == 0 and result["statistics"]["folder_unrated"] == 1
    )
    counted = cli("archive-statistics", {"confirmed": True})
    assert counted["files"] == counted["documents"] == 1 and counted["bytes"] == len(content)
    event = next(e["id"] for e in result["history"] if e["canUndo"])
    result = cli("undo", {"id": event})
    assert (
        file.read_bytes() == content
        and not list(target.iterdir())
        and result["referenceCount"] == 0
    )
    assert result["statistics"]["filed"] == result["statistics"]["undone"] == 1
    assert result["statistics"]["netFiled"] == result["statistics"]["name_kept"] == 0
    assert cli("archive-statistics", {"confirmed": True}) == initial


def test_frozen_icloud_preferences_start_safe_and_can_change(tmp_path):
    """Use a fake home and local simulated iCloud path, never a live sync provider."""
    binary = Path(APP).resolve() / "Contents/MacOS/loqsort-engine"
    home = tmp_path.resolve() / "fake-home"
    env = {**os.environ, "HOME": str(home), "LOQSORT_HOME": str(tmp_path / "icloud-fixture-state")}

    def cli(cmd, req, success=True):
        p = subprocess.run(
            [binary, cmd], input=json.dumps(req).encode(), capture_output=True, env=env, timeout=30
        )
        frames = [json.loads(line) for line in p.stdout.splitlines()]
        if success:
            assert p.returncode == 0 and frames[-1]["ok"], frames[-1]
            return frames[-1]["data"]
        assert p.returncode != 0 and not frames[-1]["ok"], frames[-1]
        return frames[-1]["error"]

    inbox = home / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "Inbox"
    archive = home / "Documents"
    inbox.mkdir(parents=True)
    archive.mkdir()
    before = cli("state", {})["config"]
    assert not before["allowSyncedInbox"] and not before["allowSyncedArchive"]
    request = {**before, "inbox": str(inbox), "archive": str(archive), "reviewOnly": False}
    assert "Allow this iCloud" in cli("complete-setup", request, success=False)
    assert not cli("state", {})["config"]["enabled"]
    result = cli("complete-setup", {**request, "allowSyncedInbox": True})["config"]
    assert result["allowSyncedInbox"] and not result["allowSyncedArchive"]
    assert result["reviewOnly"] and result["dryRun"]
    assert cli("state", {})["config"] == result
    changed = cli("configure", {"reviewOnly": False})["config"]
    assert changed["allowSyncedInbox"] and changed["dryRun"] and not changed["reviewOnly"]
    assert cli("state", {})["config"] == changed
    assert cli("configure", {"reviewOnly": True})["config"]["reviewOnly"]


def test_frozen_history_locate_and_refile(tmp_path):
    """Use a synthetic journal, then operate through the actual packaged CLI."""
    from conftest import PROPOSAL
    from loqsort.storage import Store
    from loqsort.workflow import scan

    root = tmp_path / "Archive"
    inbox = tmp_path / "Inbox"
    (root / "Telekom").mkdir(parents=True)
    (root / "AOK").mkdir()
    inbox.mkdir()
    source = inbox / "Telekom__Fixture.docx"
    content = office_bytes()
    source.write_bytes(content)
    old = time.time() - 10
    os.utime(source, (old, old))
    home = tmp_path / "history-state"
    store = Store(home)
    try:
        store.configure(
            dict(archive=str(root), inbox=str(inbox), enabled=True, dryRun=False, reviewOnly=False)
        )
        assert scan(store, False, lambda _: None, lambda *_: PROPOSAL)["filed"] == 1
    finally:
        store.close()

    binary = Path(APP).resolve() / "Contents/MacOS/loqsort-engine"

    def cli(cmd, req, success=True):
        p = subprocess.run(
            [binary, cmd],
            input=json.dumps(req).encode(),
            capture_output=True,
            env={**os.environ, "LOQSORT_HOME": str(home)},
            timeout=60,
        )
        frame = json.loads(p.stdout.splitlines()[-1])
        assert frame["ok"] is success and (p.returncode == 0) is success
        return frame.get("data") if success else frame["error"]

    event = next(e for e in cli("state", {})["history"] if e["canUndo"])
    dest = next((root / "Telekom").iterdir())
    assert event["searchKeys"] == [source.name, dest.name, "Telekom"]
    assert cli("history-location", {"id": event["id"]})["path"] == str(dest)
    restored = cli("undo", {"id": event["id"]})
    assert "not a verified" in cli("history-location", {"id": event["id"]}, False)
    item = next(i for i in restored["queue"] if i["state"] == "restored")
    refiling = cli(
        "approve", {**item, "folder": "AOK", "description": "", "keepOriginalName": False}
    )
    assert (root / "AOK" / "2026-11-17_Rechnung_Deutsche Telekom.docx").read_bytes() == content
    assert not list((root / "Telekom").iterdir())
    second = next(e for e in refiling["history"] if e["canUndo"])
    second_undo = cli("undo", {"id": second["id"]})
    second_item = next(i for i in second_undo["queue"] if i["state"] == "restored")
    cli("approve", {**second_item, "folder": "AOK", "keepOriginalName": True})
    assert (root / "AOK" / "2026-11-17_Fixture.docx").read_bytes() == content
