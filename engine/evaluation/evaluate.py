"""Evaluate the release CLI or deterministic proposals in a new disposable Finder archive."""

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from xml.sax.saxutils import escape
import zipfile

from corpus import cases, FOLDERS, MAPPING

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))
from loqsort import workflow  # noqa: E402
from loqsort.storage import Store  # noqa: E402


def office(path, lines, created):
    base = "http://schemas.openxmlformats.org/"
    rels = base + "package/2006/relationships"
    docs = base + "officeDocument/2006/relationships"
    sheet = base + "spreadsheetml/2006/main"
    word = base + "wordprocessingml/2006/main"
    types = "application/vnd.openxmlformats-officedocument."
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        if path.suffix == ".docx":
            part = "word/document.xml"
            parts = {part: types + "wordprocessingml.document.main+xml"}
            body = "".join(f"<w:p><w:r><w:t>{escape(v)}</w:t></w:r></w:p>" for v in lines)
            z.writestr(part, f'<w:document xmlns:w="{word}"><w:body>{body}</w:body></w:document>')
        else:
            part = "xl/workbook.xml"
            parts = {
                part: types + "spreadsheetml.sheet.main+xml",
                "xl/worksheets/sheet1.xml": types + "spreadsheetml.worksheet+xml",
            }
            z.writestr(
                part,
                f'<workbook xmlns="{sheet}" xmlns:r="{docs}"><sheets><sheet name="Beleg" sheetId="1" r:id="r1"/></sheets></workbook>',
            )
            z.writestr(
                "xl/_rels/workbook.xml.rels",
                f'<Relationships xmlns="{rels}"><Relationship Id="r1" Target="worksheets/sheet1.xml" Type="{docs}/worksheet"/></Relationships>',
            )
            body = "".join(
                f'<row r="{n}"><c r="A{n}" t="inlineStr"><is><t>{escape(v)}</t></is></c></row>'
                for n, v in enumerate(lines, 1)
            )
            z.writestr(
                "xl/worksheets/sheet1.xml",
                f'<worksheet xmlns="{sheet}"><sheetData>{body}</sheetData></worksheet>',
            )
        parts["docProps/core.xml"] = "application/vnd.openxmlformats-package.core-properties+xml"
        z.writestr(
            "docProps/core.xml",
            f'<cp:coreProperties xmlns:cp="{base}package/2006/metadata/core-properties" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dcterms:created xsi:type="dcterms:W3CDTF">{created}T12:00:00Z</dcterms:created></cp:coreProperties>',
        )
        z.writestr(
            "_rels/.rels",
            f'<Relationships xmlns="{rels}"><Relationship Id="r1" Type="{docs}/officeDocument" Target="{part}"/><Relationship Id="r2" Type="{rels}/metadata/core-properties" Target="docProps/core.xml"/></Relationships>',
        )
        overrides = "".join(
            f'<Override PartName="/{name}" ContentType="{kind}"/>' for name, kind in parts.items()
        )
        z.writestr(
            "[Content_Types].xml",
            f'<Types xmlns="{base}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>{overrides}</Types>',
        )


def populate(root, rows):
    inbox = root / "Archive" / "Inbox"
    inbox.mkdir(parents=True)
    for folder in FOLDERS:
        (inbox.parent / folder).mkdir()
    pdfs = []
    for r in rows:
        if r.fmt in ("text", "scan"):
            pdfs.append(dict(name=r.name, lines=r.lines, scanned=r.fmt == "scan"))
        else:
            office(
                inbox / r.name,
                r.lines,
                "2025-01-31" if r.source == "office_created" else "2025-03-02",
            )
    manifest = root / "synthetic.json"
    manifest.write_text(json.dumps(pdfs))
    subprocess.run(
        [
            "swift",
            "-module-cache-path",
            ROOT / ".build/modules",
            ROOT / "engine/tests/make_pdf.swift",
            inbox,
            manifest,
        ],
        check=True,
    )
    shutil.copyfile(inbox / rows[-2].name, inbox / rows[-1].name)
    when = datetime(2025, 3, 1, 12).timestamp()
    for path in inbox.iterdir():
        os.utime(path, (when, when))
    return inbox


def report(rows, queue, mode):
    by_name = {q["name"]: q for q in queue}
    assert len(by_name) == len(rows)
    auto = correct = clear_auto = clear = 0
    sources = Counter()
    reasons = Counter()
    formats = Counter()
    date_ok = source_ok = 0
    errors = []
    for r in rows:
        item = by_name[r.name]
        predicted = item["state"] == "preview"
        clear += r.clear
        auto += predicted
        clear_auto += int(r.clear and predicted)
        different = [k for k in ("sender", "kind", "folder", "date") if item[k] != getattr(r, k)]
        safe = r.clear and not different and bool(item["description"])
        correct += int(predicted and safe)
        date_ok += item["date"] == r.date
        source_ok += item["dateSource"] == r.source
        sources[item["dateSource"]] += 1
        if predicted:
            formats[r.fmt] += 1
        else:
            reasons[item["reason"]] += 1
        if (
            (predicted and not safe)
            or (r.clear and not predicted)
            or item["date"] != r.date
            or item["dateSource"] != r.source
        ):
            errors.append(
                dict(id=r.key, state=item["state"], fields=different, reason=item["reason"])
            )
    return dict(
        mode=mode,
        total=len(rows),
        automatic=auto,
        correctAutomatic=correct,
        wrongAutomatic=auto - correct,
        precision=correct / auto if auto else None,
        coverage=auto / len(rows),
        clearCoverage=clear_auto / clear,
        reviewRate=(len(rows) - auto) / len(rows),
        dateAccuracy=date_ok / len(rows),
        dateSourceAccuracy=source_ok / len(rows),
        reviewed=len(rows) - auto,
        clear=clear,
        clearAutomatic=clear_auto,
        ambiguous=len(rows) - clear,
        ambiguousAutomatic=auto - clear_auto,
        dateCorrect=date_ok,
        dateSourceCorrect=source_ok,
        dateSources=dict(sources),
        automaticByFormat=dict(formats),
        reviewReasons=dict(reasons),
        errors=errors,
    )


def hashes(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).digest() for p in folder.iterdir()}


def wait_for_refresh(app_process):
    # The watcher schedules a state refresh and may have a pending periodic sweep.
    # Let its children exit before the temporary archive and journal go away.
    idle_since = None
    deadline = time.monotonic() + 90
    while app_process.poll() is None and time.monotonic() < deadline:
        children = subprocess.run(
            ["/usr/bin/pgrep", "-P", str(app_process.pid)], stdout=subprocess.DEVNULL, check=False
        )
        if children.returncode == 1:
            idle_since = idle_since or time.monotonic()
            if time.monotonic() - idle_since >= 1:
                return
        else:
            idle_since = None
        time.sleep(0.25)
    raise RuntimeError("The menu app did not finish its local refresh.")


def evaluate(mode, app):
    rows = cases()
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="loqsort-evaluation-") as name:
        root = Path(name).resolve()
        inbox = populate(root, rows)
        original = hashes(inbox)
        config = dict(
            archive=str(inbox.parent),
            inbox=str(inbox),
            enabled=True,
            dryRun=True,
            reviewOnly=False,
            senderFolders=MAPPING,
            model=os.environ.get("LOQSORT_TEST_MODEL", "gemma4:12b-it-q4_K_M"),
        )
        binaries = app / "Contents/MacOS"
        if mode == "stub":
            store = Store(root / "state")
            try:
                store.configure(config)
                workflow.pdf_reader = lambda: binaries / "LoqSortReader"
                by_name = {r.name: r for r in rows}
                active = None

                def progress(event):
                    nonlocal active
                    if event.get("event") == "processing":
                        active = by_name[event["name"]]

                def proposal(text, folders):
                    row = active
                    return dict(
                        dict(
                            sender=row.sender,
                            kind=row.kind,
                            description="Kursbeitrag",
                            folder=row.folder,
                            date="1900-11-17",
                            confidence=1,
                        ),
                        **row.suggested,
                    )

                workflow.scan(store, False, progress, proposal)
                queue = store.state()["queue"]
            finally:
                store.close()
        else:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                config["endpoint"] = f"http://127.0.0.1:{sock.getsockname()[1]}"

            def cli(command, request):
                proc = subprocess.run(
                    [binaries / "loqsort-engine", command],
                    input=json.dumps(request),
                    text=True,
                    capture_output=True,
                    env={**os.environ, "LOQSORT_HOME": str(root / "state")},
                    timeout=1800,
                )
                final = json.loads(proc.stdout.splitlines()[-1])
                if not final["ok"]:
                    raise RuntimeError(final["error"])
                return final["data"]

            cli("configure", config)
            checks = cli("health", {})
            assert all(c["ok"] for c in checks), checks
            # Drive the actual menu app, watcher, process transport and production reader/engine.
            # Isolate native preferences as well as engine state. Model weights stay read-only.
            native_home = root / "native-home"
            (native_home / ".ollama").mkdir(parents=True)
            (native_home / ".ollama/models").symlink_to(
                Path.home() / ".ollama/models", target_is_directory=True
            )
            env = {
                **os.environ,
                "LOQSORT_HOME": str(root / "state"),
                "CFFIXED_USER_HOME": str(native_home),
            }
            env.pop("APP_SNAPSHOT", None)
            app_process = subprocess.Popen(
                [binaries / "LoqSort", "-ApplePersistenceIgnoreState", "YES"],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                deadline = time.monotonic() + 1800
                while time.monotonic() < deadline and app_process.poll() is None:
                    state = cli("state", {})
                    if any(e["action"] == "Inbox checked" for e in state["history"]):
                        queue = state["queue"]
                        wait_for_refresh(app_process)
                        break
                    time.sleep(1)
                else:
                    raise RuntimeError("The isolated menu-bar watcher did not complete its scan.")
            finally:
                if app_process.poll() is None:
                    app_process.terminate()
                app_process.wait(timeout=15)
        assert hashes(inbox) == original and all(
            not list((inbox.parent / f).iterdir()) for f in FOLDERS
        )
        result = report(rows, queue, mode)
        result["seconds"] = round(time.monotonic() - start, 1)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["stub", "model"])
    parser.add_argument("--app", type=Path, default=ROOT / "dist/LoqSort.app")
    args = parser.parse_args()
    results = evaluate(args.mode, args.app.resolve())
    print(json.dumps(results, indent=2, ensure_ascii=False))
    if results["wrongAutomatic"] or not results["automatic"]:
        sys.exit(1)
