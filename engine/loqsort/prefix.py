"""Literal filename prefix routing, independent from document instructions."""

import unicodedata
from pathlib import Path
from .privacy import Problem

PACKAGE_SUFFIXES = {
    ".app",
    ".bundle",
    ".framework",
    ".photoslibrary",
    ".pages",
    ".numbers",
    ".key",
    ".pkg",
}
RESERVED_NAMES = {
    "system",
    "library",
    "applications",
    "users",
    "volumes",
    "private",
    "bin",
    "sbin",
    "usr",
    "etc",
    "var",
    "tmp",
    "dev",
    "cores",
    "opt",
    "network",
    "home",
    "nix",
    "lost+found",
    "trash",
    "inbox",
}


def name_key(name):
    return unicodedata.normalize("NFC", name).casefold()


def validate_separator(separator):
    # Literal punctuation/symbols only, no ambiguous letters, spaces or path delimiters.
    if (
        not isinstance(separator, str)
        or not 1 <= len(separator) <= 8
        or any(c in "/\\:" or unicodedata.category(c)[0] not in "PS" for c in separator)
    ):
        raise Problem(
            "Choose one to eight punctuation or symbol characters as the prefix separator (no slash or colon)."
        )
    return separator


def valid_name(name):
    canonical = unicodedata.normalize("NFKC", name) if isinstance(name, str) else ""
    return (
        isinstance(name, str)
        and bool(name)
        and name == name.strip()
        and any(c.isalnum() for c in name)
        and name not in {".", ".."}
        and not name.startswith(".")
        and not name.endswith(".")
        and all(c not in "/\\:" and unicodedata.category(c)[0] not in "C" for c in name)
        and len(name.encode("utf-8")) <= 200
        and name_key(canonical) not in RESERVED_NAMES
        and not canonical.startswith(".")
        and not any(c in "/\\:" for c in canonical)
        and Path(canonical).suffix.lower() not in PACKAGE_SUFFIXES
    )


def filename_remainder(filename, separator="__"):
    """Return the exact basename suffix after a valid literal prefix, including extension."""
    validate_separator(separator)
    if "/" in filename:
        return None
    path = Path(filename)
    prefix, sep, remainder = path.stem.partition(separator)
    if not sep or not valid_name(prefix) or not remainder.strip():
        return None
    return remainder + path.suffix


def route(filename, folders, separator="__", create_missing=False, occupied=()):
    """Return (explicit prefix supplied, direct target or empty, requires creation)."""
    validate_separator(separator)
    if "/" in filename:
        return separator in filename, "", False
    prefix, sep, remainder = Path(filename).stem.partition(separator)
    if not sep:
        return False, "", False
    if not valid_name(prefix) or not remainder.strip():
        return True, "", False
    matches = [f for f in folders if valid_name(f) and name_key(f) == name_key(prefix)]
    if prefix in matches:
        matches = [prefix]
    if matches:
        return True, matches[0] if len(matches) == 1 else "", False
    if create_missing and not any(name_key(x) == name_key(prefix) for x in (*folders, *occupied)):
        return True, prefix, True
    return True, "", False
