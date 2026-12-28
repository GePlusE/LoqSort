"""Local aggregate filing feedback and metadata-only archive inventory."""

from collections import Counter
from pathlib import Path
import os
import stat
import time

from .evidence import output_name
from .files import directory
from .privacy import Problem


PACKAGES = {
    ".app",
    ".bundle",
    ".framework",
    ".photoslibrary",
    ".pages",
    ".numbers",
    ".key",
    ".rtfd",
}
MAX_ENTRIES = 500_000
MAX_SECONDS = 30


def decision(previous, plan, suffix):
    """Record the user's decision, not model confidence or document details."""
    # Restored and previewed plans may already contain the user's edits. They
    # cannot serve as new, independent predictions.
    comparable = previous["state"] == "review"
    prefix = "Filename prefix" in previous["evidence"]
    proposed = previous["folder"]
    suggestions = previous.get("suggestions") or []
    if not proposed and suggestions:
        proposed = suggestions[0]["folder"]
    route = "prefix" if prefix else "suggested" if proposed else "none"
    folder = (
        "unrated"
        if not comparable
        else "none"
        if not proposed
        else "accepted"
        if proposed == plan["folder"]
        else "corrected"
    )
    if plan.get("keepOriginalName"):
        name = "kept"
    elif not comparable:
        name = "unrated"
    elif previous.get("keepOriginalName"):
        name = "none"
    else:
        try:
            old = output_name(previous, suffix)
            new = output_name(plan, suffix, description_optional=True)
            name = "accepted" if old == new else "corrected"
        except Problem:
            name = "none"
    return route, folder, name


def automatic(plan):
    route = "prefix" if "Filename prefix" in plan["evidence"] else "suggested"
    return route, "unrated", "kept" if plan.get("keepOriginalName") else "unrated"


def filing_summary(db, pending):
    """Single query over journal phases; no locators, document data or names."""
    count = Counter()
    for row in db.execute("""SELECT phase, route, folder_verdict, name_verdict, renamed, manual
                            FROM events LEFT JOIN filing_feedback ON event=events.id
                            WHERE action='Filed' AND phase IN ('complete','undone')"""):
        count["filed"] += 1
        if row["phase"] == "undone":
            count["undone"] += 1
            continue
        count["netFiled"] += 1
        if row["route"] is None:
            count["legacy"] += 1
            continue
        count["renamed"] += int(row["renamed"])
        count["tracked"] += 1
        count["prefix"] += int(row["route"] == "prefix")
        count["manual"] += int(row["manual"])
        if not row["manual"]:
            count["automatic"] += 1
            continue
        count["folder_" + row["folder_verdict"]] += 1
        if row["folder_verdict"] in ("accepted", "corrected"):
            origin = "prefix" if row["route"] == "prefix" else "suggested"
            count[origin + "_" + row["folder_verdict"]] += 1
        count["name_" + row["name_verdict"]] += 1
    keys = (
        "filed",
        "undone",
        "netFiled",
        "legacy",
        "tracked",
        "renamed",
        "prefix",
        "manual",
        "automatic",
        "folder_accepted",
        "folder_corrected",
        "folder_none",
        "folder_unrated",
        "name_accepted",
        "name_corrected",
        "name_none",
        "name_unrated",
        "name_kept",
        "prefix_accepted",
        "prefix_corrected",
        "suggested_accepted",
        "suggested_corrected",
    )
    return {**{k: int(count[k]) for k in keys}, "pending": pending}


def archive_summary(config):
    """Count visible regular entries using attributes only. Never read a file.

    This is an explicit, time-bounded snapshot, not an ongoing disk monitor.
    Exclude Inbox, hidden entries, packages, aliases/symlinks and placeholders.
    """
    root, inbox = Path(config["archive"]), Path(config["inbox"])
    if not config["enabled"] or root == inbox or inbox in root.parents:
        raise Problem("Choose an active local archive first.")
    with directory(root):
        pass
    start = time.monotonic()
    pending = [root]
    result = dict(files=0, folders=0, documents=0, bytes=0, skipped=0, partial=False)
    checked = 0
    while pending:
        if time.monotonic() - start > MAX_SECONDS:
            result["partial"] = True
            return result
        path = pending.pop()
        try:
            with directory(path) as fd, os.scandir(fd) as entries:
                for entry in entries:
                    checked += 1
                    if checked > MAX_ENTRIES or time.monotonic() - start > MAX_SECONDS:
                        result["partial"] = True
                        return result
                    child = path / entry.name
                    if entry.name.startswith(".") or child == inbox:
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if info.st_flags & 0x40000000 or stat.S_ISLNK(info.st_mode):
                            result["skipped"] += 1
                        elif stat.S_ISDIR(info.st_mode):
                            if child.suffix.lower() in PACKAGES:
                                result["skipped"] += 1
                            else:
                                result["folders"] += 1
                                pending.append(child)
                        elif stat.S_ISREG(info.st_mode):
                            result["files"] += 1
                            result["bytes"] += info.st_size
                            result["documents"] += int(
                                child.suffix.lower() in {".pdf", ".docx", ".xlsx"}
                            )
                        else:
                            result["skipped"] += 1
                    except OSError:
                        result["skipped"] += 1
                        result["partial"] = True
        except (OSError, Problem):
            if path == root:
                raise Problem("The local archive is unavailable.") from None
            result["skipped"] += 1
            result["partial"] = True
    return result
