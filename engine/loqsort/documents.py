"""Read bounded Office XML without following relationships or loading external resources."""

import datetime
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from .privacy import Problem

LIMIT = 16000
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def office(data, ext):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as book:
            if len(book.infolist()) > 8192:
                raise ValueError()
            budget = 40_000_000

            def xml(name):
                nonlocal budget
                size = book.getinfo(name).file_size
                budget -= size
                if size > 12_000_000 or budget < 0:
                    raise ValueError()
                raw = book.read(name)
                if b"<!" in raw.replace(b"\x00", b""):
                    raise ValueError()
                return ET.fromstring(raw)

            if ext == ".docx":
                parts = sorted(
                    n for n in book.namelist() if re.fullmatch(r"word/header\d+\.xml", n)
                )
                parts.append("word/document.xml")
                lines = (
                    "".join(t.text or "" for t in p.iter(W + "t"))
                    for part in parts
                    for p in xml(part).iter(W + "p")
                )
            else:
                shared = []
                if "xl/sharedStrings.xml" in book.namelist():
                    shared = [
                        "".join(t.text or "" for t in s.iter(X + "t"))
                        for s in xml("xl/sharedStrings.xml").iter(X + "si")
                    ]
                sheets = sorted(
                    n for n in book.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)
                )
                dates = set()
                if "xl/styles.xml" in book.namelist():
                    styles = xml("xl/styles.xml")
                    formats = {
                        int(n.get("numFmtId"))
                        for n in styles.iter(X + "numFmt")
                        if re.search(r"[dy]", n.get("formatCode", "").lower())
                    }
                    xfs = styles.find(X + "cellXfs")
                    dates = {
                        i
                        for i, style in enumerate(xfs if xfs is not None else [])
                        if int(style.get("numFmtId", 0)) in formats | set(range(14, 18))
                    }
                props = xml("xl/workbook.xml").find(X + "workbookPr")
                epoch = (
                    datetime.date(1904, 1, 1)
                    if props is not None and props.get("date1904") in ("1", "true")
                    else datetime.date(1899, 12, 30)
                )

                def cell(c):
                    v = c.findtext(X + "v", "")
                    if c.get("t") == "s":
                        return shared[int(v)]
                    if c.get("t") == "inlineStr":
                        return "".join(t.text or "" for t in c.iter(X + "t"))
                    if v and int(c.get("s", -1)) in dates:
                        return (epoch + datetime.timedelta(days=int(float(v)))).isoformat()
                    return v

                lines = (
                    " ".join(cell(c) for c in row.iter(X + "c"))
                    for part in sheets
                    for row in xml(part).iter(X + "row")
                )
            output, length = [], 0
            for line in lines:
                if line.strip():
                    output.append(line.strip()[: LIMIT - length])
                    length += len(output[-1]) + 1
                if length >= LIMIT:
                    break
            return "\n".join(output)
    except (
        ValueError,
        KeyError,
        IndexError,
        OverflowError,
        RuntimeError,
        OSError,
        ET.ParseError,
        zipfile.BadZipFile,
    ):
        raise Problem("This Office file could not be read safely.")


def office_timestamps(data):
    """Only OOXML core create/modify dates may leave the in-memory metadata reader."""
    from datetime import timezone

    dates = {}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as book:
            name = "docProps/core.xml"
            if name not in book.namelist() or book.getinfo(name).file_size > 65536:
                return dates
            raw = book.read(name)
            if b"<!" in raw.replace(b"\x00", b""):
                return dates
            core = ET.fromstring(raw)
            for tag in ("created", "modified"):
                value = core.findtext("{http://purl.org/dc/terms/}" + tag)
                if value:
                    try:
                        dt = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
                        dates["office_" + tag] = (
                            dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
                        ).timestamp()
                    except (ValueError, OverflowError, OSError):
                        continue
    except (OSError, RuntimeError, ValueError, ET.ParseError, zipfile.BadZipFile):
        pass
    return dates
