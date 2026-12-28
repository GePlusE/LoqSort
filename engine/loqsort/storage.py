import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import uuid
from .files import directory, fingerprint, content_digest, folder_id, verified_move, absent

from .evidence import field, words
from .privacy import Locators, Problem, endpoint, mask, model_name
from .prefix import filename_remainder, validate_separator
from .review_index import ReviewIndex
from .statistics import filing_summary
from .volumes import SF_DATALESS, filing_scope, prevent_materialization

DEFAULT = dict(
    inbox=str(Path.home() / "Documents" / "Inbox"),
    archive=str(Path.home() / "Documents"),
    model="gemma4:12b-it-q4_K_M",
    endpoint="http://127.0.0.1:11459",
    threshold=0.90,
    minYear=1990,
    senderFolders={},
    dryRun=True,
    enabled=False,
    notifications=False,
    prefixSeparator="__",
    createPrefixFolders=False,
    reviewOnly=True,
    keepOriginalOnPrefix=False,
    allowSyncedInbox=False,
    allowSyncedArchive=False,
)
EXTENSIONS = {".pdf", ".docx", ".xlsx"}
EMPTY = dict(
    sender="",
    kind="",
    date="",
    description="",
    folder="",
    confidence=0.0,
    evidence=[],
    dateSource="unknown",
    dateFallback=True,
    duplicate=False,
    createFolder=False,
    keepOriginalName=False,
    suggestions=[],
)


class Store:
    def __init__(self, home):
        prevent_materialization()
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        with directory(home.resolve()):
            pass
        self.home = home
        self.lock = (home / "engine.lock").open("a+b")
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.loc = Locators(home)
        self.db = sqlite3.connect(home / "journal.sqlite3")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY, source TEXT, stamp TEXT, state TEXT, metadata TEXT);
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY, item TEXT, at TEXT, action TEXT, name TEXT, detail TEXT,
                src TEXT, dst TEXT, stamp TEXT, phase TEXT, reverses INTEGER);
            CREATE TABLE IF NOT EXISTS filing_feedback (
                event INTEGER PRIMARY KEY, route TEXT NOT NULL, folder_verdict TEXT NOT NULL,
                name_verdict TEXT NOT NULL, renamed INTEGER NOT NULL, manual INTEGER NOT NULL);
        """)
        for table, columns in [
            ("events", ("digest", "srcdir", "dstdir")),
            ("items", ("digest", "parent", "target", "proposal", "observed")),
        ]:
            existing = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
            for column in columns:
                if column not in existing:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
        self.configfile = home / "config.json"
        self.config = dict(DEFAULT)
        self.mapping_ids = {}
        if self.configfile.exists():
            raw = json.loads(self.configfile.read_text())
            self.config.update(json.loads(self.loc.open(raw["settings"])))
            if "mappingIDs" in raw:
                self.mapping_ids = json.loads(self.loc.open(raw["mappingIDs"]))
        self.review_index = ReviewIndex(self)
        with filing_scope(self.config):
            self.recover()

    def close(self):
        self.db.close()
        self.lock.close()

    def configure(self, changes):
        if not isinstance(changes, dict) or not set(changes) <= DEFAULT.keys():
            raise Problem("Unknown setting.")
        c = {**self.config, **changes}
        # A previous consent must not follow a folder change unless the new
        # request explicitly contains the new folder's acknowledgement.
        for key, flag in (("inbox", "allowSyncedInbox"), ("archive", "allowSyncedArchive")):
            if c[key] != self.config[key] and flag not in changes:
                c[flag] = False
        endpoint(c["endpoint"])
        validate_separator(c["prefixSeparator"])
        c["model"] = model_name(c["model"])
        if type(c["minYear"]) is not int or not 1 <= c["minYear"] <= datetime.date.today().year:
            raise Problem("Choose a valid earliest document year.")
        if (
            type(c["threshold"]) not in (int, float)
            or not 0.0 <= c["threshold"] <= 1.0
            or any(
                type(c[k]) is not bool
                for k in (
                    "dryRun",
                    "enabled",
                    "notifications",
                    "createPrefixFolders",
                    "reviewOnly",
                    "keepOriginalOnPrefix",
                    "allowSyncedInbox",
                    "allowSyncedArchive",
                )
            )
        ):
            raise Problem("Invalid filing settings.")
        # On newly allowed synced folders, stay review-first unless the
        # caller explicitly chose automatic filing. Existing choices persist.
        if "reviewOnly" not in changes and any(
            c[flag] and (not self.config[flag] or c[key] != self.config[key])
            for key, flag in (("inbox", "allowSyncedInbox"), ("archive", "allowSyncedArchive"))
        ):
            c["reviewOnly"] = True
        for key in ("archive", "inbox"):
            p = Path(c[key]).expanduser()
            if not p.is_absolute() or p.is_symlink():
                raise Problem("Choose a regular local folder.")
            c[key] = str(p.resolve())
        with filing_scope(c):
            self._configure_folders(c)

    def _configure_folders(self, c):
        inbox, archive = Path(c["inbox"]), Path(c["archive"])
        if inbox == archive or inbox in archive.parents:
            raise Problem("Choose an Inbox separate from the archive root.")
        mappings = c["senderFolders"]
        if (
            not isinstance(mappings, dict)
            or len(mappings) > 256
            or any(
                not isinstance(k, str) or not k or field(k) != k or not isinstance(v, str)
                for k, v in mappings.items()
            )
        ):
            raise Problem("Use a short sender name and an existing folder for each mapping.")
        if len({words(k) for k in mappings}) != len(mappings):
            raise Problem("A sender can have only one approved mapping.")
        if c["archive"] != self.config["archive"] and self.config["senderFolders"] and mappings:
            raise Problem("Remove previous sender mappings before changing archives.")
        if mappings != self.config["senderFolders"] and not set(mappings.values()) <= set(
            self.folders(c)
        ):
            raise Problem("Map each sender to an existing filing folder.")
        if c["enabled"]:
            if not archive.is_dir():
                raise Problem("Choose an existing archive folder.")
            with directory(archive):
                pass
            if not inbox.exists():
                with directory(inbox.parent):
                    inbox.mkdir()
            with directory(inbox):
                pass
        mapping_ids = {
            k: (
                self.mapping_ids.get(k)
                if self.config["senderFolders"].get(k) == v
                else folder_id(archive / v)
            )
            for k, v in mappings.items()
        }
        temporary = self.home / "config.new"
        temporary.write_text(
            json.dumps(
                {
                    "settings": self.loc.seal(json.dumps(c)),
                    "mappingIDs": self.loc.seal(json.dumps(mapping_ids)),
                }
            )
        )
        os.replace(temporary, self.configfile)
        if any(
            c[k] != self.config[k]
            for k in (
                "archive",
                "inbox",
                "minYear",
                "senderFolders",
                "prefixSeparator",
                "createPrefixFolders",
                "reviewOnly",
                "keepOriginalOnPrefix",
                "allowSyncedInbox",
                "allowSyncedArchive",
            )
        ):
            with self.db:
                self.db.execute(
                    "UPDATE items SET proposal=NULL WHERE state IN ('review','preview')"
                )
                self.db.execute(
                    "UPDATE items SET proposal=hex(randomblob(16)), target=NULL WHERE state='restored'"
                )
        self.config = c
        self.mapping_ids = mapping_ids
        self.event("", "Settings saved", "", "Filing preferences updated.")

    def event(
        self,
        item,
        action,
        name,
        detail,
        src=None,
        dst=None,
        stamp=None,
        phase="complete",
        reverses=None,
        digest=None,
        learning=None,
        feedback=None,
    ):
        at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        parent_ids = (folder_id(src.parent), folder_id(dst.parent)) if src and dst else (None, None)
        with self.db:
            row = self.db.execute(
                "INSERT INTO events VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    item,
                    at,
                    action,
                    mask(name),
                    mask(detail),
                    self.loc.seal(src) if src else None,
                    self.loc.seal(dst) if dst else None,
                    stamp,
                    phase,
                    reverses,
                    digest,
                    *parent_ids,
                ),
            )
            if feedback is not None:
                self.db.execute(
                    "INSERT INTO filing_feedback VALUES(?,?,?,?,?,?)", (row.lastrowid, *feedback)
                )
            if learning is not None:
                self.review_index.stage(row.lastrowid, learning)
            return row.lastrowid

    def folders(self, config=None):
        config = config or self.config
        root, inbox = Path(config["archive"]), Path(config["inbox"])
        with directory(root) as fd:
            with os.scandir(fd) as entries:
                return sorted(
                    e.name
                    for e in entries
                    if not e.name.startswith(".")
                    and e.is_dir(follow_symlinks=False)
                    and not e.stat(follow_symlinks=False).st_flags & SF_DATALESS
                    and root / e.name != inbox
                    and root / e.name not in inbox.parents
                    and Path(e.name).suffix.lower()
                    not in {
                        ".app",
                        ".bundle",
                        ".framework",
                        ".photoslibrary",
                        ".pages",
                        ".numbers",
                        ".key",
                    }
                    and not os.path.lexists(root / e.name / ".git")
                )

    def source_id(self, path):
        return hashlib.sha256(os.fsencode(path)).hexdigest()

    def put(self, path, stamp, state, metadata, *, digest, parent, target, observed):
        meta = {k: metadata.get(k, v) for k, v in EMPTY.items()}
        meta.update(name=mask(path.name), reason=metadata.get("reason", ""))
        # Only the encrypted locator holds an exact folder name containing private digits.
        meta["folderKey"] = self.loc.seal(meta["folder"])
        meta["folder"] = mask(meta["folder"])
        meta["suggestionsKey"] = self.loc.seal(json.dumps(meta.pop("suggestions")))
        with self.db:
            self.save_item(path, stamp, state, meta, digest, parent, target, observed)

    def save_item(self, path, stamp, state, meta, digest, parent, target, observed):
        self.db.execute(
            "INSERT OR REPLACE INTO items VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                self.source_id(path),
                self.loc.seal(path),
                stamp,
                state,
                json.dumps(meta),
                digest,
                parent,
                target,
                uuid.uuid4().hex,
                observed,
            ),
        )

    def record(self, row):
        meta = json.loads(row["metadata"])
        meta["folder"] = self.loc.open(meta.pop("folderKey"))
        meta["suggestions"] = (
            json.loads(self.loc.open(meta.pop("suggestionsKey")))
            if "suggestionsKey" in meta
            else []
        )
        if row["state"] == "restored":
            meta["reason"] = "Restored to the Inbox. Confirm before filing again."
        source = self.loc.open(row["source"])
        return dict(
            meta,
            manualPrefixRemainder=filename_remainder(
                Path(source).name, self.config["prefixSeparator"]
            ),
            id=row["id"],
            proposal=row["proposal"] or "",
            previewStamp=row["stamp"],
            state=row["state"],
            path=source,
        )

    def clear_suggestions(self):
        # Refresh existing reviews after reference deletion/rebuild. Old tokens
        # are no longer valid and must be rescanned before confirmation.
        empty = self.loc.seal("[]")
        for row in self.db.execute(
            "SELECT id,metadata,state FROM items WHERE state IN ('review','preview','restored')"
        ).fetchall():
            meta = json.loads(row["metadata"])
            meta["suggestionsKey"] = empty
            self.db.execute(
                "UPDATE items SET metadata=?,proposal=? WHERE id=?",
                (
                    json.dumps(meta),
                    uuid.uuid4().hex if row["state"] == "restored" else None,
                    row["id"],
                ),
            )

    def finish(self, row):
        self.review_index.finish(row)
        undo = row["action"] == "Undo"
        self.db.execute("UPDATE events SET phase='complete' WHERE id=?", (row["id"],))
        destination = Path(self.loc.open(row["dst"]))
        observed = str(destination.lstat().st_ctime_ns)
        if not undo:
            self.db.execute(
                "UPDATE items SET state='filed', observed=? WHERE id=? AND stamp=? AND digest=?",
                (observed, row["item"], row["stamp"], row["digest"]),
            )
        else:
            # Several generations of scans can share one Inbox pathname. Never attach a
            # later proposal to a restored original, including during crash recovery.
            previous = self.db.execute(
                "SELECT metadata FROM items WHERE id=? AND stamp=? AND digest=?",
                (row["item"], row["stamp"], row["digest"]),
            ).fetchone()
            meta = (
                json.loads(previous[0])
                if previous
                else dict(
                    EMPTY, name=mask(destination.name), reason="", folderKey=self.loc.seal("")
                )
            )
            self.save_item(
                destination,
                row["stamp"],
                "restored",
                meta,
                row["digest"],
                row["dstdir"],
                row["srcdir"],
                observed,
            )
            self.db.execute("UPDATE events SET phase='undone' WHERE id=?", (row["reverses"],))

    def recover(self):
        for row in self.db.execute("SELECT * FROM events WHERE phase='pending'").fetchall():
            src, dest = (Path(self.loc.open(row[k])) for k in ("src", "dst"))
            try:
                completed = (
                    bool(row["digest"])
                    and absent(src)
                    and row["srcdir"] == folder_id(src.parent)
                    and row["dstdir"] == folder_id(dest.parent)
                    and content_digest(dest, row["stamp"]) == row["digest"]
                )
            except (OSError, Problem):
                completed = False
            with self.db:
                if completed:
                    self.finish(row)
                else:
                    self.db.execute(
                        "UPDATE events SET phase='failed',detail=? WHERE id=?",
                        ("Move interrupted or blocked. Check both folders.", row["id"]),
                    )
                    self.db.execute("DELETE FROM review_pending WHERE event=?", (row["id"],))

    def move(self, item, src, dst, stamp, digest, parents, undo=None, learning=None, feedback=None):
        dry = self.config["dryRun"]
        action = "Undo" if undo else "Filed"
        detail = mask(dst.name)
        event = None

        def prepare():
            nonlocal event
            if not dry:
                event = self.event(
                    item,
                    action,
                    src.name,
                    detail,
                    src,
                    dst,
                    stamp,
                    "pending",
                    undo,
                    digest,
                    learning,
                    feedback,
                )

        try:
            verified_move(src, dst, stamp, digest, parents, dry_run=dry, prepare=prepare)
        except (Problem, OSError):
            if event is not None:
                self.recover()
            raise
        if dry:
            self.event(item, "Dry-run undo" if undo else "Dry run", src.name, detail)
        else:
            with self.db:
                self.finish(self.db.execute("SELECT * FROM events WHERE id=?", (event,)).fetchone())

    def undo(self, event):
        row = self.db.execute(
            "SELECT * FROM events WHERE id=? AND action='Filed' AND phase='complete'", (event,)
        ).fetchone()
        if not row:
            raise Problem("This move is no longer available to undo.")
        src, dst = (Path(self.loc.open(row[k])) for k in ("dst", "src"))
        parents = row["dstdir"] or folder_id(src.parent), row["srcdir"] or folder_id(dst.parent)
        self.move(row["item"], src, dst, row["stamp"], row["digest"], parents, undo=event)

    def history_record(self, row):
        event = dict(
            id=row["id"],
            at=row["at"],
            action=row["action"],
            name=row["name"],
            detail=row["detail"],
            phase=row["phase"],
            canUndo=bool(row["digest"]) and row["phase"] == "complete" and row["action"] == "Filed",
        )
        if row["action"] == "Filed" and row["src"] and row["dst"]:
            try:
                source, destination = (Path(self.loc.open(row[k])) for k in ("src", "dst"))
            except (Problem, ValueError, TypeError):
                return event
            # Existing encrypted locators are opened only in the local process.
            # Exact names support local search; displayed audit labels remain masked.
            event.update(
                itemID=row["item"],
                destinationFolder=mask(destination.parent.name),
                searchKeys=[source.name, destination.name, destination.parent.name],
            )
        return event

    def history_location(self, event):
        if type(event) is not int:
            raise Problem("Choose a completed filing in History.")
        row = self.db.execute(
            "SELECT * FROM events WHERE id=? AND action='Filed' AND phase='complete'", (event,)
        ).fetchone()
        if not row or not row["digest"] or not row["dst"] or not row["dstdir"]:
            raise Problem("This entry is not a verified, completed filing.")
        try:
            path = Path(self.loc.open(row["dst"]))
            if (
                folder_id(path.parent) != row["dstdir"]
                or content_digest(path, row["stamp"]) != row["digest"]
            ):
                raise Problem("Changed recorded location.")
        except (OSError, Problem, ValueError, TypeError):
            raise Problem(
                "The filed document is missing, changed, or not downloaded. "
                "Check the last recorded archive folder in Finder."
            ) from None
        return {"path": str(path)}

    def state(self):
        c = self.config
        queue = []
        if c["enabled"]:
            for row in self.db.execute(
                "SELECT * FROM items WHERE state IN ('review','preview','restored') ORDER BY rowid DESC"
            ):
                item = self.record(row)
                p = Path(item["path"])
                if p.parent == Path(c["inbox"]) and fingerprint(p) == row["stamp"]:
                    queue.append(item)
        events = [
            self.history_record(row)
            for row in self.db.execute("SELECT * FROM events ORDER BY id DESC")
        ]
        try:
            folders = self.folders() if c["enabled"] else []
        except (OSError, Problem):
            folders = []
        try:
            reference_count = (
                self.review_index.count(folder_id(Path(c["archive"]))) if c["enabled"] else 0
            )
        except (OSError, Problem):
            reference_count = 0
        return dict(
            config=c,
            queue=queue,
            history=events,
            folders=folders,
            referenceCount=reference_count,
            statistics=filing_summary(self.db, len(queue)),
        )
