import io
import os
import time
import zipfile
import pytest

from loqsort.storage import Store

TEXT = [
    "Deutsche Telekom",
    "Rechnung",
    "Rechnungsdatum: 2026-11-17",
    "Mobilfunk November",
    "Vertraulicher Freitext bleibt nur im Arbeitsspeicher.",
    "IBAN DE89 3704 0044 0532 0130 00",
]
PROPOSAL = dict(
    sender="Deutsche Telekom",
    kind="Rechnung",
    date="2026-11-17",
    description="Mobilfunk November",
    folder="Telekom",
    confidence=1,
)


def office_bytes(ext=".docx", lines=TEXT):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as book:
        if ext == ".docx":
            body = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in lines)
            book.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                + body
                + "</w:body></w:document>",
            )
        else:
            ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
            book.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}"/>')
            data = "".join(f'<row><c t="inlineStr"><is><t>{v}</t></is></c></row>' for v in lines)
            book.writestr(
                "xl/worksheets/sheet1.xml",
                f'<worksheet xmlns="{ns}"><sheetData>{data}</sheetData></worksheet>',
            )
    return raw.getvalue()


@pytest.fixture
def store(tmp_path):
    root = tmp_path / "Archive"
    (root / "Telekom").mkdir(parents=True)
    (root / "AOK").mkdir()
    s = Store(tmp_path / "private")
    s.configure(
        dict(
            archive=str(root),
            inbox=str(root / "Inbox"),
            enabled=True,
            dryRun=False,
            reviewOnly=False,
        )
    )
    yield s
    s.close()


@pytest.fixture
def add_doc(store):
    from pathlib import Path

    def add(name="Rechnung.docx", data=None):
        path = Path(store.config["inbox"]) / name
        path.write_bytes(office_bytes(path.suffix) if data is None else data)
        old = time.time() - 10
        os.utime(path, (old, old))
        return path

    return add
