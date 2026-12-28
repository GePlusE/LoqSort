#!/usr/bin/env python3
"""One JSON request on stdin. JSON Lines events and exactly one final response on stdout."""

import json
import os
from pathlib import Path
import sys

from loqsort import local_model, releases, model_catalog
from loqsort.privacy import Problem, model_name
from loqsort.storage import Store
from loqsort.workflow import approve, health, scan, extract, setup_draft, check_filing_folders
from loqsort.review_index import build_reference
from loqsort.files import folder_id
from loqsort.statistics import archive_summary
from loqsort.volumes import filing_scope


def emit(value):
    print(json.dumps(value, separators=(",", ":")), flush=True)


def dispatch(store, command, req):
    with filing_scope(store.config):
        return _dispatch(store, command, req)


def _dispatch(store, command, req):
    if command == "state":
        return store.state()
    if command == "configure":
        store.configure(req)
    elif command == "history-location":
        return store.history_location(req.get("id"))
    elif command == "archive-statistics":
        if req.get("confirmed") is not True:
            raise Problem("Confirm counting the local archive first.")
        return archive_summary(store.config)
    elif command == "model-options":
        return model_catalog.local_options()
    elif command == "setup-check":
        if store.config["enabled"]:
            raise Problem("Setup is already complete. Use Settings and Health Check.")
        return health(store, setup_draft(store, req))
    elif command == "complete-setup":
        if store.config["enabled"]:
            raise Problem("Setup is already complete.")
        choices = {
            k: req.get(k)
            for k in (
                "inbox",
                "archive",
                "model",
                "endpoint",
                "allowSyncedInbox",
                "allowSyncedArchive",
            )
        }
        draft = setup_draft(store, choices)
        check_filing_folders(draft)
        if set(req) != set(store.config):
            raise Problem("Incomplete setup preferences.")
        # First use always previews and requires review. No automatic archive reference.
        store.configure(
            {
                **req,
                **choices,
                "enabled": True,
                "dryRun": True,
                "reviewOnly": True,
                "senderFolders": {},
            }
        )
    elif command == "scan":
        retry = req.get("retry") is True
        totals = scan(store, retry, emit)
        if retry or totals["filed"] + totals["review"] + totals["preview"]:
            store.event(
                "",
                "Inbox checked",
                "",
                f"{totals['filed']} filed · {totals['review']} for review · {totals['preview']} dry runs",
            )
        if req.get("includeState") is True:
            # One locked operation, one state snapshot; the UI has no reason
            # to start a second frozen process just to refresh its queue.
            return {**totals, "state": store.state()}
        return totals
    elif command == "build-reference":
        if req.get("confirmed") is not True:
            raise Problem("Confirm the local curated archive selection first.")
        return build_reference(store, extract, emit)
    elif command == "clear-reference":
        if req.get("confirmed") is not True:
            raise Problem("Confirm forgetting the local reference first.")
        with store.db:
            store.review_index.clear(folder_id(Path(store.config["archive"])))
    elif command == "approve":
        approve(store, req)
    elif command == "undo":
        store.undo(req.get("id"))
    elif command == "health":
        checks = health(store)
        passed = sum(c["ok"] for c in checks)
        store.event("", "Health Check", "", f"{passed} of {len(checks)} local checks passed.")
        return checks
    elif command == "ollama-version-check":
        if req.get("confirmed") is not True:
            raise Problem("Confirm the online Ollama release check first.")
        return releases.compare()
    elif command == "download":
        if req.get("confirmed") is not True:
            raise Problem("Confirm the online model download first.")
        name = model_name(req.get("model", ""))
        store.event("", "Model download requested", name, "Online setup confirmed.")
        with local_model.server(
            {**store.config, "endpoint": req.get("endpoint", store.config["endpoint"])}, setup=True
        ) as port:
            result = local_model.api(port, "pull", {"model": name, "stream": False}, timeout=3600)
            if result.get("status") != "success":
                raise Problem("Model download did not finish.")
        local_model.validate_weights(name)
        store.event("", "Model downloaded", name, "Local weights verified.")
    elif command == "setup-page":
        if req.get("confirmed") is not True:
            raise Problem("Confirm opening the download page first.")
        store.event("", "Ollama setup", "", "Opening the download page was confirmed.")
    else:
        raise Problem("Unknown engine command.")
    with filing_scope(store.config):
        return store.state()


def main():
    os.umask(0o077)
    store = None
    try:
        req = json.loads(sys.stdin.buffer.read(65537) or b"{}")
        if not isinstance(req, dict):
            raise Problem("Invalid engine request.")
        command = sys.argv[1] if len(sys.argv) == 2 else ""
        home = Path(
            os.environ.get("LOQSORT_HOME") or Path.home() / "Library/Application Support/LoqSort"
        )
        store = Store(home)
        payload = dispatch(store, command, req)
        emit({"ok": True, "data": payload})
        return 0
    except Exception as error:
        # Never print raw parser, model, filesystem or subprocess errors.
        message = (
            str(error)
            if isinstance(error, Problem)
            else "The local operation could not finish. Check the folders and permissions."
        )
        if store is not None:
            store.event("", "Action blocked", "", message)
        emit({"ok": False, "error": message})
        return 1
    finally:
        if store is not None:
            store.close()


if __name__ == "__main__":
    sys.exit(main())
