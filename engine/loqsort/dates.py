"""Resolve a filing date from labelled text and independently obtained timestamps."""

from datetime import date, datetime, timedelta
import re

MONTHS = (
    "januar",
    "februar",
    "märz",
    "april",
    "mai",
    "juni",
    "juli",
    "august",
    "september",
    "oktober",
    "november",
    "dezember",
)
TOKEN = re.compile(
    r"(?<!\d)(\d{4}-\d{2}-\d{2}|\d{1,2}[./]\d{1,2}[./]\d{4}|\d{1,2}\.\s*(?:"
    + "|".join(MONTHS)
    + r")\s+\d{4})(?!\d)",
    re.I,
)
LABELS = (
    (
        "issue",
        r"rechnungsdatum|ausstellungsdatum|ausfertigungsdatum|bescheiddatum|briefdatum|vertragsdatum|abrechnungsdatum|belegdatum|datum des schreibens|invoice date|issue date|statement date|letter date|contract date|datum|date",
    ),
    (
        "service",
        r"leistungsdatum|lieferdatum|leistungsende|leistungszeitraum bis|service date|delivery date",
    ),
    ("due", r"fällig(?:keitsdatum| am)?|zahlbar bis|zahlungsziel|due date"),
)
PATTERNS = [
    (source, re.compile(r"^(?:" + labels + r")\s*[:\-]?\s*$", re.I)) for source, labels in LABELS
]
PLACEHOLDERS = {
    date(1900, 1, 1),
    date(1904, 1, 1),
    date(1970, 1, 1),
    date(1980, 1, 1),
    date(2000, 1, 1),
}


def parse(value):
    try:
        if "-" in value:
            return date.fromisoformat(value)
        if re.search(r"[a-zä]", value, re.I):
            d, m, y = re.fullmatch(r"(\d+)\.\s*(\w+)\s+(\d+)", value).groups()
            return date(int(y), MONTHS.index(m.lower()) + 1, int(d))
        d, m, y = map(int, re.split("[./]", value))
        return date(y, m, d)
    except (ValueError, AttributeError, TypeError):
        return None


def plausible(day, minimum, today, source):
    latest = today + timedelta(days=120 if source == "due" else 0)
    return day is not None and minimum <= day.year and day <= latest and day not in PLACEHOLDERS


def choose(lines, metadata, minimum=1990, today=None):
    today = today or date.today()
    matches = {source: set() for source, _ in PATTERNS}
    for i, line in enumerate(lines[:60]):
        tokens = list(TOKEN.finditer(line))
        if len(tokens) != 1:
            continue
        token = tokens[0]
        if line[token.end() :].strip(" ."):
            continue
        label = line[: token.start()].strip() or (lines[i - 1] if i else "")
        source = next((name for name, rx in PATTERNS if rx.fullmatch(label)), None)
        if not source and re.fullmatch(r"[A-ZÄÖÜ][a-zäöüß -]{1,34},\s*(?:den)?", label):
            source = "issue"
        day = parse(token[0])
        if source and plausible(day, minimum, today, source):
            matches[source].add(day)
    for source, days in matches.items():
        if len(days) == 1:
            return next(iter(days)).isoformat(), source, source != "issue"
        if len(days) > 1:
            break
    choices = []
    for source, timestamp in metadata.items():
        try:
            day = datetime.fromtimestamp(timestamp).date()
        except (TypeError, OverflowError, OSError, ValueError):
            continue
        if plausible(day, minimum, today, source):
            choices.append((timestamp, source != "file_modified", source, day))
    if choices:
        _, _, source, day = min(choices)
    else:
        day, source = today, "today"
    return day.isoformat(), source, True
