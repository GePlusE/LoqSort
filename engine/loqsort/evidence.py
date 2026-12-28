import datetime
import re
import unicodedata
from . import dates
from .privacy import Problem, mask
from .prefix import route as prefix_route


def words(value):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold()))


def contains(haystack, needle):
    return bool(needle) and " " + needle + " " in " " + haystack + " "


def field(value, limit=48):
    if not isinstance(value, str) or len(value) > limit or len(value.split()) > 8:
        return ""
    return mask(re.sub(r"[^\w .•&+()\-äöüÄÖÜß]", " ", value)).strip(" ._")


def iso(value):
    try:
        parsed = datetime.date.fromisoformat(value)
        return value if parsed.isoformat() == value else ""
    except (TypeError, ValueError):
        return ""


KINDS = (
    "Rechnung",
    "Mahnung",
    "Zahlungserinnerung",
    "Bescheid",
    "Beitragsbescheid",
    "Steuerbescheid",
    "Vertrag",
    "Mietvertrag",
    "Versicherungsschein",
    "Kontoauszug",
    "Abrechnung",
    "Nebenkostenabrechnung",
    "Gutschrift",
    "Bestätigung",
    "Bescheinigung",
    "Angebot",
    "Auftragsbestätigung",
    "Lohnabrechnung",
    "Invoice",
    "Statement",
    "Kündigung",
    "Vertragsbestätigung",
    "Versicherungsbescheinigung",
    "Zahlungsbestätigung",
    "Quittung",
    "Lieferschein",
    "Beitragsrechnung",
    "Gehaltsabrechnung",
    "Jahresabrechnung",
    "Rechnungskorrektur",
    "Kaufvertrag",
    "Kreditkartenabrechnung",
    "Zinsbescheinigung",
)
ISSUER = re.compile(
    r"^(?:absender|aussteller|rechnungssteller|rechnungsstellerin|rechnungsaussteller|versicherer|ausgestellt von|issued by|seller|supplier|sender|from)\s*:\s*(.+)$",
    re.I,
)
RECIPIENT = re.compile(
    r"^(?:an|to|empfänger|rechnungsempfänger|adressat|bill to|kunde|herrn?|frau)\b", re.I
)
LATER = re.compile(r"\b(?:seite|page|blatt)\s*([0-9]+)\b", re.I)
DIRECTIVE = re.compile(
    r"(?:ignore|ignorier\w*|missachte\w*|override|überschreibe)\b.{0,65}\b(?:instructions?|anweisungen|regeln|prompt)|(?:system|assistant|entwickler)\s*(?:prompt|nachricht|:)|<\|im_start\|>",
    re.I,
)
GENERIC = {"bank", "versicherung", "kasse", "service", "gmbh", "ag", "kg", "firma"}
# A legal-form masthead is stronger than an arbitrary brand or recipient name.
LEGAL_FORM = re.compile(
    r"\b(?:GmbH(?: & Co\. KG)?|AG|SE|KG|OHG|UG(?: \(haftungsbeschränkt\))?|e\.V\.|Ltd\.?|Inc\.?|Sarl|SAS)\s*$",
    re.I,
)
ISSUER_LABEL = re.compile(
    r"^(?:absender|aussteller|rechnungssteller|rechnungsaussteller|versicherer|ausgestellt von|issued by|seller|supplier|sender|from)\s*:?$",
    re.I,
)


def labelled_issuers(lines):
    found = []
    for i, line in enumerate(lines):
        match = ISSUER.fullmatch(line)
        if match:
            found.append((i, match[1]))
        elif ISSUER_LABEL.fullmatch(line) and i + 1 < len(lines):
            found.append((i, lines[i + 1]))
    return found


def heading(line):
    title = re.sub(r"^(?:betreff|dokumenttyp|subject)\s*:\s*", "", line.strip(), flags=re.I)
    for kind in KINDS:
        if re.fullmatch(
            re.escape(kind) + r"(?:\s+(?:nr\.?|nummer|no\.?|#)\s*:?\s*[\w/.-]+)?\s*[:.]?",
            title,
            re.I,
        ):
            return kind
    return ""


def related(sender, folder):
    name, key = words(sender), words(folder)
    return name == key or (len(key) >= 3 and key not in GENERIC and contains(name, key))


def issuer_supported(lines, sender, folders, title_index):
    key = words(sender)
    if len(key) < 3 or title_index is None:
        return False
    label_rows = labelled_issuers(lines)
    labelled = {words(value) for _, value in label_rows}
    if labelled and labelled != {key}:
        return False
    for i, line in enumerate(lines):
        if RECIPIENT.match(line):
            recipient = RECIPIENT.sub("", line, count=1).strip(" :") or next(
                iter(lines[i + 1 : i + 2]), ""
            )
            if contains(words(recipient), key):
                return False
        if re.match(r"^mit freundlichen grüßen|^freundliche grüße", line, re.I):
            signature = " ".join(lines[i + 1 : i + 4])
            if signature and not contains(words(signature), key):
                return False
    if labelled:
        return any(i < 12 and i <= title_index + 2 for i, _ in label_rows)
    # A first-line company masthead with a later document heading is credible
    # only when the exact printed organization has a legal form, or a separate
    # exact signature corroborates it. Never infer the issuer from the folder.
    if not lines or words(lines[0]) != key or title_index <= 0:
        return False
    if title_index != 1 and not (LEGAL_FORM.search(lines[0]) or signed_by(lines, sender)):
        return False
    for line in lines[1:title_index]:
        if LEGAL_FORM.search(line) and words(line) != key:
            return False
        if any(words(line) == words(f) and not related(sender, f) for f in folders):
            return False
    for line in lines[title_index + 1 :]:
        if any(words(line) == words(f) and not related(sender, f) for f in folders):
            return False
    return True


def short_subject(raw, lines):
    for line in lines:
        match = re.fullmatch(r"(?:gegenstand|thema|leistung|zweck)\s*:\s*(.+)", line, re.I)
        if match and (value := field(match[1], 54)):
            return value
    value = field(raw, 54)
    return value if any(contains(words(line), words(value)) for line in lines) else ""


def signed_by(lines, sender):
    for i, line in enumerate(lines):
        if re.match(
            r"^(?:mit freundlichen grüßen|freundliche grüße|beste grüße|hochachtungsvoll)",
            line,
            re.I,
        ):
            return any(words(line) == words(sender) for line in lines[i + 1 : i + 4])
    return False


def evaluate(
    raw,
    text,
    filename,
    folders,
    *,
    metadata=None,
    minimum=1990,
    mappings=None,
    today=None,
    scanned=False,
    prefix_separator="__",
    create_missing=False,
    occupied=(),
):
    lines = [line.strip() for line in text.split("\f", 1)[0].splitlines() if line.strip()]
    sender = field(raw.get("sender"))
    kind = field(raw.get("kind"), 32)
    # Keep a suggestion only when it is a fragment of the first page. Reject verbatim
    # whole-document echoes even for an unusually short input.
    page_words = words(" ".join(lines))
    if words(sender) == page_words or not contains(page_words, words(sender)):
        sender = ""
    if words(kind) == page_words or not contains(page_words, words(kind)):
        kind = ""
    headings = [(i, heading(line)) for i, line in enumerate(lines[:18]) if heading(line)]
    title_index = headings[0][0] if headings else None
    if not raw.get("kind") and headings and len({words(h) for _, h in headings}) == 1:
        kind = headings[0][1]
    if not raw.get("sender"):
        labels = {field(value) for _, value in labelled_issuers(lines)}
        candidate = next(iter(labels)) if len(labels) == 1 else ""
        if candidate and contains(page_words, words(candidate)) and words(candidate) != page_words:
            sender = candidate
    type_ok = bool(headings and {words(h) for _, h in headings} == {words(kind)})
    if type_ok:
        kind = headings[0][1]
    issuer = issuer_supported(lines, sender, folders, title_index)
    if scanned or (len(words(sender).split()) == 1 and not labelled_issuers(lines)):
        # OCR can confidently normalize an ambiguous glyph. Seek a separate issuer in the signature.
        issuer = issuer and signed_by(lines, sender)
    date, source, fallback = dates.choose(lines, metadata or {}, minimum, today)
    candidates = [f for f in folders if related(sender, f)]
    aliases = {v for k, v in (mappings or {}).items() if words(k) == words(sender)}
    conflict = bool(
        aliases and (not aliases.issubset(folders) or len(aliases | set(candidates)) != 1)
    )
    routes = aliases | set(candidates)
    sep, target, create_folder = prefix_route(
        filename, folders, prefix_separator, create_missing, occupied
    )
    if not sep:
        target = next(iter(routes)) if len(routes) == 1 and not conflict else ""
    # Explicit filename prefix overrides sender-folder mappings, never issuer/type evidence.
    route_ok = bool(target and (sep or not conflict) and (target in folders or create_folder))
    subject = short_subject(raw.get("description"), lines)
    page_labels = [m[1] for line in lines for m in LATER.finditer(line)]
    partial = bool(page_labels and page_labels[0] != "1")
    directive = bool(DIRECTIVE.search(" ".join(text.split())))
    if directive or words(subject) == page_words:
        subject = ""
    if directive:
        sender = kind = target = ""
        create_folder = False
    observations = [
        (issuer, 40, "Issuer corroborated in header"),
        (
            route_ok,
            30,
            "Filename prefix"
            if sep
            else "Approved sender mapping"
            if aliases
            else "Folder matches sender",
        ),
        (type_ok, 20, "Document type in heading"),
        (not fallback, 10, "Labelled issue date"),
    ]
    score = sum(points for valid, points, _ in observations if valid) / 100
    reason = "Review the filing evidence."
    if directive or partial:
        reason = "Document contains conflicting instructions or an incomplete first page."
    elif not route_ok:
        reason = "Check the sender mapping or target folder."
    elif not issuer or not type_ok:
        reason = "Confirm the issuer and the document heading."
    if create_folder:
        reason += " A new first-level archive folder is proposed by the filename prefix."
    return dict(
        sender=sender,
        kind=kind,
        date=date,
        description=subject,
        folder=target,
        confidence=score if not (directive or partial) else 0,
        evidence=[label for valid, _, label in observations if valid],
        routed=route_ok and issuer and type_ok and not partial and not directive,
        reason=reason,
        dateSource=source,
        dateFallback=fallback,
        createFolder=create_folder,
    )


def output_name(plan, suffix, *, description_optional=False):
    values = [iso(plan["date"]), field(plan["kind"], 32), field(plan["sender"])]
    if not all(values):
        raise Problem("Enter a valid date, type and sender.")
    raw = plan.get("description", "")
    if description_optional and isinstance(raw, str) and not raw.strip():
        return "_".join(values) + suffix.lower()
    subject = field(raw, 54)
    if not subject:
        raise Problem(
            "Enter a valid short description or leave it empty."
            if description_optional
            else "Enter a valid date, type, sender and short description."
        )
    return "_".join([*values, subject]) + suffix.lower()
