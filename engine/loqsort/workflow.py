import contextlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

from datetime import date
from . import dates, local_model, statistics
from .duplicates import duplicate_reason
from .documents import office, office_timestamps
from .evidence import evaluate, output_name, heading, ISSUER, DIRECTIVE, LATER, iso
from .volumes import filing_scope
from .privacy import Problem, identity, mask, endpoint, model_name
from .storage import EMPTY, EXTENSIONS
from .files import (
    CHANGED,
    directory,
    snapshot,
    folder_id,
    content_digest,
    node,
    verified_new_folder,
)
from .prefix import filename_remainder, route as prefix_route


def pdf_reader():
    return (
        Path(sys.executable).parent / "LoqSortReader"
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[2] / ".build/debug/LoqSortReader"
    )


def extract(data, suffix):
    if suffix != ".pdf":
        return office(data, suffix), office_timestamps(data), False
    try:
        result = subprocess.run(
            [
                "/usr/bin/sandbox-exec",
                "-p",
                "(version 1)(allow default)(deny network-outbound)",
                pdf_reader(),
            ],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=180,
            check=True,
        )
        reply = json.loads(result.stdout)
        if reply.get("ok") is True:
            return reply["text"], reply.get("timestamps", {}), reply.get("firstPageOCR", True)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError):
        pass
    raise Problem("PDFKit or Vision could not read this PDF.")


def filing_name(plan, path, *, manual=False, separator="__"):
    if plan.get("keepOriginalName") is True:
        # Retain exact source spelling. Only an explicit manual confirmation
        # may replace a valid routing prefix with the confirmed document date.
        name = path.name
        if not name or name.startswith(".") or path.suffix.lower() not in EXTENSIONS:
            raise Problem("The original filename is not eligible for filing.")
        remainder = filename_remainder(name, separator) if manual else None
        if remainder is not None:
            day = iso(plan.get("date"))
            if not day:
                raise Problem("Enter a document date to replace the filename prefix.")
            return remainder if remainder.startswith(day + "_") else day + "_" + remainder
        return name
    return output_name(plan, path.suffix, description_optional=manual)


def destination(store, plan, path, *, manual=False):
    target = plan["folder"]
    if target not in store.folders():
        raise Problem("Choose an existing first-level archive folder.")
    name = filing_name(plan, path, manual=manual, separator=store.config["prefixSeparator"])
    suffix = path.suffix
    folder = Path(store.config["archive"]) / target
    with directory(folder) as fd:
        for index in range(1, 10001):
            candidate = name if index == 1 else f"{name[: -len(suffix)]} ({index}){suffix.lower()}"
            try:
                os.stat(candidate, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                return folder / candidate
            if plan.get("keepOriginalName"):
                raise Problem(
                    "A file with this filename already exists. Review or choose a new name."
                )
    raise Problem("Choose another description to resolve the filename collision.")


def file_plan(store, path, stamp, plan, binding, learn_text=None, feedback=None):
    manual = feedback is not None
    if plan.get("createFolder"):
        # Only a proposal bound to an absent, valid filename prefix can create a folder.
        root = Path(store.config["archive"])
        if not store.config["createPrefixFolders"] or not (binding["target"] or "").startswith(
            "create:"
        ):
            raise Problem("The new folder proposal changed. Scan again.")
        prefix, target, create = prefix_route(path.name, [], store.config["prefixSeparator"], True)
        if not prefix or not create or target != plan["folder"]:
            raise Problem("The new folder must match the filename prefix exactly.")
        name = filing_name(plan, path, manual=manual, separator=store.config["prefixSeparator"])
        expected = binding["target"][len("create:") :]
        identity_new = verified_new_folder(
            path,
            root,
            target,
            stamp,
            binding["digest"],
            (binding["parent"], expected),
            dry_run=store.config["dryRun"],
        )
        if store.config["dryRun"]:
            store.event(
                store.source_id(path),
                "Dry run",
                path.name,
                "Would create a first-level prefix folder and file: " + mask(name),
            )
            store.put(
                path,
                stamp,
                "preview",
                dict(
                    plan,
                    reason="Dry run. A new archive folder would be created; nothing was moved.",
                ),
                **binding,
            )
            return "preview"
        binding["target"] = identity_new
        plan["createFolder"] = False
        store.put(path, stamp, "review", plan, **binding)
        store.event(
            store.source_id(path),
            "Folder created",
            "",
            "Created the first-level prefix folder for filing.",
        )
    dest = destination(store, plan, path, manual=manual)
    learning = None
    if learn_text is not None and not store.config["dryRun"]:
        learning = store.review_index.payload(
            folder_id(Path(store.config["archive"])),
            binding["target"],
            binding["digest"],
            learn_text,
        )
        if learning is None:
            raise Problem(
                "This document has no readable terms to learn. File without learning instead."
            )
    feedback = feedback if manual else statistics.automatic(plan)
    store.move(
        store.source_id(path),
        path,
        dest,
        stamp,
        binding["digest"],
        (binding["parent"], binding["target"]),
        learning=learning,
        feedback=(*feedback, int(dest.name != path.name), int(manual)),
    )
    if store.config["dryRun"]:
        store.put(
            path,
            stamp,
            "preview",
            dict(plan, reason="Dry run. The original is in the Inbox."),
            **binding,
        )
        return "preview"
    return "filed"


def approve(store, req):
    row = store.db.execute("SELECT * FROM items WHERE id=?", (req.get("id"),)).fetchone()
    if (
        not row
        or row["state"] == "filed"
        or not row["digest"]
        or not row["proposal"]
        or req.get("proposal") != row["proposal"]
    ):
        raise Problem("The proposal changed. Refresh the queue or scan the Inbox again.")
    path = Path(store.loc.open(row["source"]))
    if not store.config["enabled"] or path.parent != Path(store.config["inbox"]):
        raise Problem("This document is outside the current Inbox.")
    previous = store.record(row)
    plan = {
        **previous,
        **{k: req.get(k, "") for k in ("kind", "sender", "date", "description", "folder")},
    }
    keep = req.get("keepOriginalName", False)
    if type(keep) is not bool:
        raise Problem("Choose whether to keep the original filename.")
    plan["keepOriginalName"] = keep
    changed_date = plan["date"] != previous["date"]
    source = "manual" if changed_date else previous.get("dateSource")
    needs_date = (
        not keep or filename_remainder(path.name, store.config["prefixSeparator"]) is not None
    )
    if needs_date and not dates.plausible(
        dates.parse(plan["date"]), store.config["minYear"], date.today(), source
    ):
        raise Problem("Choose a plausible filing date.")
    if changed_date and needs_date:
        plan.update(dateSource="manual", dateFallback=False)
    binding = {key: row[key] for key in ("parent", "target", "digest", "observed")}
    plan["createFolder"] = bool(
        previous.get("createFolder") and previous["folder"] == plan["folder"]
    )
    if not plan["createFolder"]:
        dest = destination(store, plan, path, manual=True)
        if previous["folder"] != plan["folder"] or not binding["target"]:
            binding["target"] = folder_id(dest.parent)
    else:
        # Validate before creating a new folder or normalizing the optional subject.
        filing_name(plan, path, manual=True, separator=store.config["prefixSeparator"])
    if content_digest(path, row["stamp"]) != binding["digest"]:
        raise Problem(CHANGED)
    from .evidence import field

    for k, limit in [("sender", 48), ("kind", 32), ("description", 54)]:
        plan[k] = field(plan[k], limit)
    duplicate = duplicate_reason(store, path, row["stamp"], binding["digest"])
    if duplicate and not (previous.get("duplicate") and req.get("confirmDuplicate") is True):
        raise Problem("Duplicate detected. Rescan and confirm the separate copy in Review.")
    learn_text = None
    if req.get("learn") is True and not store.config["dryRun"]:
        data, digest, _, _ = snapshot(path, row["stamp"])
        if digest != binding["digest"]:
            raise Problem(CHANGED)
        learn_text, _, _ = extract(data, path.suffix.lower())
        if not store.review_index.vector(learn_text)[0]:
            raise Problem(
                "This document has no readable text to learn. File without learning instead."
            )
    store.event(
        row["id"],
        "Review approved",
        path.name,
        "Original-name choice and destination confirmed." if keep else "Filing metadata confirmed.",
    )
    file_plan(
        store,
        path,
        row["stamp"],
        plan,
        binding,
        learn_text=learn_text,
        feedback=statistics.decision(previous, plan, path.suffix),
    )
    if not store.config["dryRun"]:
        store.put(path, row["stamp"], "filed", plan, **binding)


def stable_candidates(inbox):
    # Observe the whole batch over one interval, including ctime (a writer can preserve mtime).
    found = {}
    with directory(inbox) as fd, os.scandir(fd) as entries:
        for entry in entries:
            if entry.name.startswith(".") or Path(entry.name).suffix.lower() not in EXTENSIONS:
                continue
            try:
                st = entry.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            if stat.S_ISREG(st.st_mode):
                found[entry.name] = st
    if found:
        time.sleep(0.35)
    return found


def scan(store, retry, emit, classifier=None):
    c = store.config
    if not c["enabled"]:
        raise Problem("Finish setup before scanning the Inbox.")
    inbox = Path(c["inbox"])
    root = Path(c["archive"])
    try:
        with directory(root) as archive:
            archive_id = node(os.fstat(archive))
            with os.scandir(archive) as entries:
                occupied = [e.name for e in entries]
            folders = store.folders()
            targets = {f: folder_id(root / f) for f in folders}
            if archive_id != folder_id(root):
                raise Problem(CHANGED)
    except (OSError, Problem):
        folders, targets, occupied, archive_id = [], {}, [], None
    # Do not decrypt and index the historical reference merely because the
    # watcher observed a removal or an unchanged Inbox. Build once, only
    # when a new readable document actually needs suggestions.
    rank = None
    mappings = {
        k: v if v in targets and targets[v] == store.mapping_ids.get(k) else ""
        for k, v in c["senderFolders"].items()
    }
    totals = dict(filed=0, review=0, preview=0, skipped=0)
    candidates = stable_candidates(inbox)
    total = len(candidates)

    def progress(checked):
        emit({"event": "scan_progress", "checked": checked, "total": total})

    progress(0)
    with contextlib.ExitStack() as stack:
        model_error = None
        for checked, (name, first) in enumerate(sorted(candidates.items())):
            # At the start of the next item, the previous candidate has been
            # checked (including skips). Never count a fatal, unfinished item.
            if checked:
                progress(checked)
            path = inbox / name
            stamp = identity(first)
            try:
                st = path.lstat()
            except FileNotFoundError:
                totals["skipped"] += 1
                continue
            observed = str(st.st_ctime_ns)
            if (
                identity(st) != stamp
                or first.st_ctime_ns != st.st_ctime_ns
                or time.time() - st.st_mtime < 2
            ):
                totals["skipped"] += 1
                continue
            item = store.source_id(path)
            old = store.db.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone()
            if old and old["state"] == "restored" and old["stamp"] == stamp and old["digest"]:
                totals["skipped"] += 1
                continue
            if (
                not retry
                and old
                and old["proposal"]
                and old["stamp"] == stamp
                and old["observed"] == observed
            ):
                if old["state"] == "preview" and old["digest"]:
                    try:
                        reason = duplicate_reason(store, path, stamp, old["digest"])
                    except (Problem, OSError):
                        reason = "Duplicate check unavailable. Scan again."
                    if reason:
                        binding = {
                            key: old[key] for key in ("parent", "target", "digest", "observed")
                        }
                        store.put(
                            path,
                            stamp,
                            "review",
                            dict(store.record(old), duplicate=True, reason=reason),
                            **binding,
                        )
                        store.event(item, "Needs review", name, reason)
                        totals["review"] += 1
                        continue
                totals["skipped"] += 1
                continue
            emit({"event": "processing", "name": mask(name)})
            plan = dict(EMPTY)
            binding = dict(digest=None, parent=None, target=None, observed=observed)
            try:
                data, binding["digest"], info, binding["parent"] = snapshot(path, stamp)
                if info.st_ctime_ns != first.st_ctime_ns:
                    raise Problem(CHANGED)
                explicit, prefixed_folder, create = prefix_route(
                    name,
                    folders,
                    c["prefixSeparator"],
                    c["createPrefixFolders"] and archive_id is not None,
                    occupied,
                )
                if explicit and prefixed_folder:
                    plan.update(
                        folder=prefixed_folder,
                        createFolder=create,
                        evidence=["Filename prefix"],
                        confidence=0.30,
                    )
                    binding["target"] = (
                        "create:" + archive_id if create else targets.get(prefixed_folder)
                    )
                text, timestamps, scanned = extract(data, path.suffix.lower())
                timestamps.update(file_created=info.st_birthtime, file_modified=info.st_mtime)
                del data
                if not text.strip():
                    raise Problem("No readable document text was found.")
                if archive_id and not DIRECTIVE.search(" ".join(text.split())):
                    if rank is None:
                        rank = store.review_index.ranker(
                            archive_id, {v: k for k, v in targets.items()}
                        )
                    suggestions = rank(text)
                else:
                    suggestions = []
                failure = None
                if classifier is None:
                    if model_error:
                        failure = model_error
                    else:
                        try:
                            local_model.validate_weights(c["model"])
                            port = stack.enter_context(local_model.server(c))
                            local_model.verify(port, c["model"])

                            def classifier(text, folders):
                                return local_model.suggest(port, c["model"], text, folders)
                        except Problem as e:
                            model_error = failure = str(e)
                try:
                    raw = classifier(text, folders) if classifier else {}
                except Problem as e:
                    raw, failure = {}, str(e)
                if failure and c["reviewOnly"]:
                    # Conservative local metadata hints still help manual review when Ollama is unavailable.
                    lines = [
                        line.strip() for line in text.split("\f", 1)[0].splitlines() if line.strip()
                    ]
                    types = [heading(line) for line in lines[:18] if heading(line)]
                    names = [m[1] for line in lines[:8] if (m := ISSUER.fullmatch(line))]
                    raw = dict(
                        kind=types[0] if types and len(set(types)) == 1 else "",
                        sender=names[0]
                        if len(set(names)) == 1
                        else (lines[0] if len(lines) > 1 and heading(lines[1]) else ""),
                        description="",
                    )
                try:
                    plan = evaluate(
                        raw,
                        text,
                        name,
                        folders,
                        metadata=timestamps,
                        minimum=c["minYear"],
                        mappings=mappings,
                        scanned=scanned,
                        prefix_separator=c["prefixSeparator"],
                        create_missing=c["createPrefixFolders"] and archive_id is not None,
                        occupied=occupied,
                    )
                    plan["suggestions"] = suggestions
                    if failure:
                        plan["routed"] = False
                        plan["reason"] = failure + " Review the local suggestions and metadata."
                    elif c["reviewOnly"] and plan["routed"]:
                        plan["reason"] = "Manual review is enabled. Confirm the filing details."
                    if (
                        not c["reviewOnly"]
                        and c["keepOriginalOnPrefix"]
                        and explicit
                        and prefixed_folder in targets
                        and not create
                    ):
                        normal = plan["routed"] and plan["confidence"] >= c["threshold"]
                        try:
                            output_name(plan, path.suffix)
                        except Problem:
                            normal = False
                        # Prefix came from the user's existing filename, not the model or document.
                        # Reject adversarial document text and explicitly incomplete first pages.
                        page_labels = [m[1] for m in LATER.finditer(text.split("\f", 1)[0])]
                        safe = not DIRECTIVE.search(" ".join(text.split())) and not (
                            page_labels and page_labels[0] != "1"
                        )
                        if not normal and safe and plan["folder"] == prefixed_folder:
                            plan.update(
                                keepOriginalName=True,
                                reason="Explicit filename prefix; keeping the original name because naming evidence is incomplete.",
                            )
                finally:
                    del text
                binding["target"] = (
                    "create:" + archive_id
                    if plan.get("createFolder")
                    else targets.get(plan["folder"])
                )
                if (
                    content_digest(path, stamp) != binding["digest"]
                    or folder_id(path.parent) != binding["parent"]
                ):
                    raise Problem("The document changed. It will be scanned again.")
                duplicate = duplicate_reason(store, path, stamp, binding["digest"])
                if duplicate:
                    plan["duplicate"] = True
                    raise Problem(duplicate)
                store.put(path, stamp, "review", plan, **binding)
                if not c["reviewOnly"] and (
                    plan.get("keepOriginalName")
                    or (plan["routed"] and plan["confidence"] >= c["threshold"])
                ):
                    creating = bool(plan.get("createFolder"))
                    result = file_plan(store, path, stamp, plan, binding)
                    if creating and result == "filed":
                        targets[plan["folder"]] = binding["target"]
                        occupied.append(plan["folder"])
                        folders.append(plan["folder"])
                else:
                    raise Problem(plan["reason"])
            except (Problem, OSError) as e:
                reason = str(e) if isinstance(e, Problem) else "The file or folder is unavailable."
                store.put(path, stamp, "review", dict(plan, reason=reason), **binding)
                store.event(item, "Needs review", name, reason)
                result = "review"
            totals[result] += 1
    if total:
        progress(total)
    return totals


def setup_draft(store, req):
    """Validate only the explicit setup choices; do not persist or enumerate files."""
    required = {"inbox", "archive", "model", "endpoint"}
    flags = {"allowSyncedInbox", "allowSyncedArchive"}
    if not required <= set(req) <= required | flags:
        raise Problem("Choose both folders and a local model first.")
    if any(not isinstance(req[k], str) or not req[k] for k in required):
        raise Problem("Complete the folder and model choices.")
    if any(type(req.get(k, False)) is not bool for k in flags):
        raise Problem("Confirm each iCloud folder explicitly.")
    c = {**store.config, **{k: False for k in flags}, **req, "enabled": True}
    c["model"] = model_name(c["model"])
    endpoint(c["endpoint"])
    return c


def check_filing_folders(c):
    inbox, archive = Path(c["inbox"]), Path(c["archive"])
    if inbox == archive or inbox in archive.parents:
        raise Problem("Choose an Inbox separate from the archive root.")
    with filing_scope(c), directory(archive) as a, directory(inbox) as i:
        if os.fstat(a).st_dev != os.fstat(i).st_dev:
            raise Problem("Atomic filing needs the Inbox and archive on the same local volume.")
        if any(not os.access(path, os.R_OK | os.W_OK | os.X_OK) for path in (inbox, archive)):
            raise Problem("Allow read and write access to both selected folders.")


def health(store, draft=None):
    c = store.config if draft is None else draft
    checks = []

    def check(name, fn, success):
        try:
            value = fn()
            checks.append(
                dict(name=name, ok=True, detail=success(value) if callable(success) else success)
            )
            return True
        except (Problem, OSError, subprocess.SubprocessError) as e:
            checks.append(
                dict(
                    name=name,
                    ok=False,
                    detail=str(e) if isinstance(e, Problem) else "Unavailable on this Mac.",
                )
            )
            return False

    check(
        "Apple Vision",
        lambda: subprocess.run(
            [pdf_reader(), "--health"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
        "On-device PDF reading and English/German text recognition.",
    )
    installed = check(
        "Ollama installation", local_model.installed_version, lambda v: "Installed version: " + v
    )
    weights = check(
        "Model weights",
        lambda: local_model.validate_weights(c["model"]),
        c["model"] + " — verified local GGUF weights.",
    )

    def service():
        if not installed or not weights:
            raise Problem(
                "Not checked: resolve the Ollama installation or model weights above first."
            )
        with local_model.server(c) as port:
            local_model.verify(port, c["model"])

    check(
        "Private inference",
        service,
        "Model metadata verified in private Ollama. Internet blocked. Model loading is tested during document processing.",
    )

    def locations():
        if draft is not None:
            return check_filing_folders(c)
        if not c["enabled"]:
            raise Problem("Choose the Inbox and archive in setup.")
        with directory(Path(c["archive"])) as archive, directory(Path(c["inbox"])) as inbox:
            if os.fstat(archive).st_dev != os.fstat(inbox).st_dev:
                raise Problem("Atomic filing needs the Inbox and archive on the same local volume.")
            if not os.access(c["inbox"], os.R_OK | os.W_OK):
                raise Problem("Allow access to the Inbox in Finder.")

    check(
        "Filing folders",
        locations,
        "Same local volume. iCloud folders explicitly allowed; downloaded files only."
        if c.get("allowSyncedInbox") or c.get("allowSyncedArchive")
        else "Inbox and archive are on the same local volume.",
    )
    check(
        "Local journal",
        lambda: store.db.execute("SELECT 1"),
        "SQLite on this Mac. Sensitive file locations encrypted.",
    )
    return checks
