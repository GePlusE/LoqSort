"""Private, review-only archive similarities. No raw text or file paths retained."""

from collections import Counter, defaultdict
from pathlib import Path
import hmac
import json
import math
import os
import random
import re
import stat
import unicodedata

from .files import directory, folder_id, snapshot
from .privacy import Problem, identity
from .learning import FeedbackLedger
from . import folder_classifier

WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
STOP = frozenset(
    "der die das den dem des ein eine und oder zu mit von für auf im am an ist sind bei als es in ihr ihre sie wir unser unsere the a an and of for from with to on is are your our".split()
)
MAX_BASELINE = 1000


class ReviewIndex:
    def __init__(self, store):
        self.store = store
        self.db = store.db
        self.key = hmac.digest(store.loc.key, b"LoqSort/review-index/v1", "sha256")
        self.feedback = FeedbackLedger(self.db, store.loc.key)
        self.db.execute("""CREATE TABLE IF NOT EXISTS review_examples (
            scope TEXT NOT NULL, doc TEXT NOT NULL, event INTEGER NOT NULL,
            payload TEXT NOT NULL, PRIMARY KEY(scope,doc,event)) WITHOUT ROWID""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS review_pending (
            event INTEGER PRIMARY KEY, payload TEXT NOT NULL)""")

    def ref(self, value):
        return hmac.digest(self.key, value.encode(), "sha256").hex()

    def vector(self, text):
        tokens = [
            w
            for w in WORD.findall(unicodedata.normalize("NFKC", text[:16000]).casefold())
            if len(w) >= 3 and w not in STOP
        ]
        counts = Counter()
        for word in tokens:
            counts["w" + self.ref("word:" + word)] += 1
            padded = "^" + word + "$"
            for i in range(len(padded) - 2):
                counts["c" + self.ref("char:" + padded[i : i + 3])] += 1
        return dict(counts), self.ref("template:" + " ".join(tokens))

    def payload(self, archive, folder, digest, text):
        counts, template = self.vector(text)
        if not counts:
            return None
        return dict(
            archive=archive,
            folder=folder,
            digest=digest,
            counts=counts,
            template=template,
            classifierVersion=folder_classifier.VERSION,
            classifierCounts=folder_classifier.features(text, self.ref),
        )

    def put(self, payload, event=0):
        self.db.execute(
            "INSERT OR REPLACE INTO review_examples VALUES(?,?,?,?)",
            (
                self.ref(payload["archive"]),
                self.ref(payload["digest"]),
                event,
                self.store.loc.seal(json.dumps(payload)),
            ),
        )

    def stage(self, event, payload):
        if payload:
            self.db.execute(
                "INSERT INTO review_pending VALUES(?,?)",
                (event, self.store.loc.seal(json.dumps(payload))),
            )

    def finish(self, event):
        pending = self.db.execute(
            "SELECT payload FROM review_pending WHERE event=?", (event["id"],)
        ).fetchone()
        if pending:
            p = json.loads(self.store.loc.open(pending[0]))
            if p["digest"] != event["digest"] or p["folder"] != event["dstdir"]:
                raise Problem("The learning confirmation changed.")
            self.feedback.record_confirmed(p["archive"], p["digest"], p["folder"])
            self.db.execute(
                "DELETE FROM review_examples WHERE scope=? AND doc=?",
                (self.ref(p["archive"]), self.ref(p["digest"])),
            )
            self.put(p, event["id"])
            self.db.execute("DELETE FROM review_pending WHERE event=?", (event["id"],))
        if event["action"] == "Undo":
            previous = self.db.execute(
                "SELECT payload FROM review_examples WHERE event=?", (event["reverses"],)
            ).fetchone()
            if previous:
                p = json.loads(self.store.loc.open(previous[0]))
                self.feedback.revoke(p["archive"], p["digest"])
                self.db.execute("DELETE FROM review_examples WHERE event=?", (event["reverses"],))

    def clear(self, archive):
        self.db.execute("DELETE FROM review_examples WHERE scope=?", (self.ref(archive),))
        self.feedback.clear(archive)
        self.store.clear_suggestions()

    def count(self, archive):
        return self.db.execute(
            "SELECT COUNT(*) FROM review_examples WHERE scope=?", (self.ref(archive),)
        ).fetchone()[0]

    def ranker(self, archive, folders, *, use_classifier=True, classifier_limit=None):
        # Resolve only currently pinned destinations. Review overrides a baseline for identical bytes.
        grouped = defaultdict(list)
        for row in self.db.execute(
            "SELECT event,payload FROM review_examples WHERE scope=?", (self.ref(archive),)
        ):
            p = json.loads(self.store.loc.open(row[1]))
            if p["folder"] in folders and (
                not row[0] or self.feedback.matches(archive, p["digest"], p["folder"])
            ):
                # Event priority is ephemeral; it is not a feature or a label.
                grouped[p["digest"]].append((row[0], {**p, "_reviewEvent": row[0]}))
        templates = defaultdict(list)
        for group in grouped.values():
            reviewed = [p for event, p in group if event]
            eligible = reviewed or [p for _, p in group]
            if len({p["folder"] for p in eligible}) == 1:
                p = max(eligible, key=lambda p: (p["_reviewEvent"], p.get("classifierVersion", 0)))
                templates[p["template"]].append(p)
        examples = [
            max(rows, key=lambda p: (p["_reviewEvent"], p.get("classifierVersion", 0)))
            for rows in templates.values()
            if len({p["folder"] for p in rows}) == 1
        ]
        if not examples:
            return lambda text: []
        supervised = None
        attempted = False
        # Count document frequency, not number of occurrences.
        df = Counter(term for p in examples for term in p["counts"])
        idf = {k: 1 + math.log((len(examples) + 1) / (v + 1)) for k, v in df.items()}
        unknown = 1 + math.log(len(examples) + 1)

        def normalize(counts):
            w = {
                k: (1 + math.log(v)) * idf.get(k, unknown) * (1 if k.startswith("w") else 0.35)
                for k, v in counts.items()
            }
            norm = math.sqrt(sum(v * v for v in w.values()))
            return {k: v / norm for k, v in w.items()} if norm else {}

        postings = defaultdict(list)
        for i, p in enumerate(examples):
            for term, weight in normalize(p["counts"]).items():
                postings[term].append((i, weight))

        def lexical(text):
            scores = defaultdict(float)
            for term, weight in normalize(self.vector(text)[0]).items():
                for i, doc_weight in postings.get(term, ()):
                    scores[i] += weight * doc_weight
            by_folder = defaultdict(list)
            for i, value in scores.items():
                if value >= 0.25:
                    by_folder[examples[i]["folder"]].append(min(1, value))
            candidates = [(folders[f], round(max(values), 3)) for f, values in by_folder.items()]
            return [
                dict(folder=f, similarity=s)
                for f, s in sorted(candidates, key=lambda x: (-x[1], x[0]))[:3]
            ]

        def rank(text):
            nonlocal supervised, attempted
            similar = lexical(text)
            # Require local retrieval evidence before showing supervised ranks.
            # Train at most once per scan, never for an empty/unchanged inbox.
            if not similar or not use_classifier:
                return similar
            if not attempted:
                attempted = True
                supervised = (
                    folder_classifier.fit(examples, self.ref)
                    if classifier_limit is None
                    else folder_classifier.fit(examples, self.ref, max_documents=classifier_limit)
                )
            if not supervised:
                return similar
            predict, trained = supervised
            if similar[0]["folder"] not in {folders[f] for f in trained if f in folders}:
                return similar
            predicted = predict(text)
            if not predicted or not any(
                folders.get(f) in {s["folder"] for s in similar} for f, _ in predicted
            ):
                return similar
            # A class score is not a calibrated probability. Keep the existing
            # transport field for compatibility, but label its distinct origin.
            return [
                dict(folder=folders[f], similarity=round(score, 3), method="classifier")
                for f, score in predicted
                if f in folders
            ][:3] or similar

        return rank


def build_reference(store, extract, emit, *, limit=MAX_BASELINE):
    """Explicit local read-only snapshot of curated archive; never moves files."""
    if type(limit) is not int or not 1 <= limit <= 2000:
        raise Problem("Invalid reference sample limit.")
    if not store.config["enabled"]:
        raise Problem("Choose the archive first.")
    root = Path(store.config["archive"])
    archive = folder_id(root)
    index = store.review_index
    targets = {folder: folder_id(root / folder) for folder in store.folders()}
    # A previous app-filed document must never become a baseline label.
    app_filed = {
        r[0]
        for r in store.db.execute(
            "SELECT digest FROM events WHERE action='Filed' AND digest IS NOT NULL"
        )
    }
    buckets = defaultdict(list)

    def visit(path, label, depth):
        if depth > 8 or len(buckets[label]) >= limit or os.path.lexists(path / ".git"):
            return
        try:
            with directory(path) as fd, os.scandir(fd) as entries:
                for e in sorted(entries, key=lambda x: x.name.casefold()):
                    if len(buckets[label]) >= limit:
                        break
                    if e.name.startswith(".") or Path(e.name).suffix.lower() in {
                        ".app",
                        ".bundle",
                        ".photoslibrary",
                        ".framework",
                        ".pages",
                        ".numbers",
                        ".key",
                    }:
                        continue
                    s = e.stat(follow_symlinks=False)
                    if s.st_flags & 0x40000000:
                        continue
                    child = path / e.name
                    if stat.S_ISDIR(s.st_mode):
                        visit(child, label, depth + 1)
                    elif (
                        stat.S_ISREG(s.st_mode)
                        and child.suffix.lower() in {".pdf", ".docx", ".xlsx"}
                        and 0 < s.st_size <= 128 * 1024**2
                    ):
                        buckets[label].append((child, identity(s)))
        except (Problem, OSError):
            return

    for folder in targets:
        visit(root / folder, folder, 1)
    rng = random.Random(452)
    labels = sorted(buckets)
    rng.shuffle(labels)
    for label in labels:
        rng.shuffle(buckets[label])
    chosen = []
    while labels and len(chosen) < limit:
        remaining = []
        for label in labels:
            if len(chosen) >= limit:
                break
            if buckets[label]:
                chosen.append((label, *buckets[label].pop()))
            if buckets[label]:
                remaining.append(label)
        labels = remaining
    rows = {}
    conflicts = set()
    for checked, (label, path, stamp) in enumerate(chosen, 1):
        try:
            if folder_id(root / label) != targets[label]:
                raise Problem("Archive folder changed.")
            data, digest, _, _ = snapshot(path, stamp)
            if digest not in app_filed and digest not in conflicts:
                text, _, _ = extract(data, path.suffix.lower())
                payload = index.payload(archive, targets[label], digest, text)
                if payload:
                    if digest in rows and rows[digest]["folder"] != payload["folder"]:
                        conflicts.add(digest)
                        rows.pop(digest)
                    else:
                        rows[digest] = payload
        except (Problem, OSError, ValueError):
            pass
        emit(dict(event="scan_progress", checked=checked, total=len(chosen)))
    if folder_id(root) != archive or any(folder_id(root / f) != v for f, v in targets.items()):
        raise Problem("The archive changed. Build the reference again.")
    if not rows:
        raise Problem(
            "No readable curated reference documents were found. Existing reference was retained."
        )
    with store.db:
        store.db.execute(
            "DELETE FROM review_examples WHERE scope=? AND event=0", (index.ref(archive),)
        )
        for payload in rows.values():
            index.put(payload)
        store.clear_suggestions()
    return dict(selected=len(chosen), indexed=len(rows))
