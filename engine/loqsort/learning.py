"""Model-independent local supervision primitives.

No file discovery, text extraction, inference, or filing. Only a verified,
explicitly confirmed correction may enter the ledger. Integration must bind
that confirmation to a successful real move and the current archive identity.
"""

from collections import defaultdict
from dataclasses import dataclass
from enum import Enum
import hmac
import re
import sqlite3

from .privacy import Problem


_DIGEST = re.compile(r"[a-f0-9]{64}")
_NODE = re.compile(r"[0-9]+:[0-9]+")


def _validate(value, pattern):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise Problem("Invalid learning reference.")
    return value


class FeedbackLedger:
    """Archive-scoped keyed references; no OCR, filenames or paths persisted.

    Use the private local Store connection and its existing 32-byte key.
    A keyed digest is not anonymization; the key must stay local. We retain
    one current user-confirmed destination per exact document content.
    """

    def __init__(self, db: sqlite3.Connection, key: bytes):
        if not isinstance(key, bytes) or len(key) != 32:
            raise Problem("The local learning key is unavailable.")
        self.db = db
        self.key = hmac.digest(key, b"LoqSort/feedback/v1", "sha256")
        self.db.execute("""CREATE TABLE IF NOT EXISTS learning_feedback (
            archive_ref BLOB NOT NULL,
            document_ref BLOB NOT NULL,
            folder_ref BLOB NOT NULL,
            PRIMARY KEY (archive_ref, document_ref)) WITHOUT ROWID""")

    def _ref(self, domain, *values):
        # Each field has a restricted alphabet; NUL separators are unambiguous.
        return hmac.digest(
            self.key, b"\0".join([domain, *(value.encode("ascii") for value in values)]), "sha256"
        )

    def _scope(self, archive):
        return self._ref(b"archive", _validate(archive, _NODE))

    def _document(self, archive, digest):
        return self._ref(b"document", archive, _validate(digest, _DIGEST))

    def _folder(self, archive, folder):
        return self._ref(b"folder", archive, _validate(folder, _NODE))

    def record_confirmed(self, archive, digest, folder):
        """Replace an earlier confirmation, only after an explicit real approval.

        Caller must have validated source digest, target identity, consent and
        completed move; this method deliberately has no autonomous write path.
        Caller owns the transaction (including any related journal changes).
        """
        self.db.execute(
            """INSERT INTO learning_feedback VALUES(?,?,?)
            ON CONFLICT(archive_ref,document_ref) DO UPDATE SET
            folder_ref=excluded.folder_ref""",
            (self._scope(archive), self._document(archive, digest), self._folder(archive, folder)),
        )

    def matches(self, archive, digest, folder):
        """Match exact content and current folder identity, never a path string."""
        row = self.db.execute(
            """SELECT folder_ref FROM learning_feedback
            WHERE archive_ref=? AND document_ref=?""",
            (self._scope(archive), self._document(archive, digest)),
        ).fetchone()
        target = self._folder(archive, folder)
        return bool(row and hmac.compare_digest(row[0], target))

    def revoke(self, archive, digest):
        """Remove confirmation (e.g. after Undo or deliberate correction)."""
        self.db.execute(
            """DELETE FROM learning_feedback
            WHERE archive_ref=? AND document_ref=?""",
            (self._scope(archive), self._document(archive, digest)),
        )

    def clear(self, archive):
        """Forget all feedback scoped to one archive; retain other archives."""
        self.db.execute(
            "DELETE FROM learning_feedback WHERE archive_ref=?", (self._scope(archive),)
        )

    def count(self, archive):
        return self.db.execute(
            "SELECT COUNT(*) FROM learning_feedback WHERE archive_ref=?", (self._scope(archive),)
        ).fetchone()[0]


class Provenance(Enum):
    CURATED_BASELINE = "curated_baseline"
    EXPLICIT_REVIEW = "explicit_review"
    AUTOMATIC = "automatic"
    DRY_RUN = "dry_run"
    UNKNOWN = "unknown"


@dataclass(frozen=True, repr=False)
class Example:
    """Ephemeral evidence; the text must not be written to disk or logs."""

    digest: str
    folder_identity: str
    text: str
    provenance: Provenance


def select_training_examples(examples, *, archive, current_folders, feedback):
    """Deduplicate trusted labels; exclude conflicts, untrusted or stale targets.

    Baseline provenance requires a user-authorized snapshot of the manually
    curated archive, not a rescan that treats automatic placements as truth.
    Explicit review requires a content- and folder-bound confirmation.
    """
    _validate(archive, _NODE)
    folders = {_validate(folder, _NODE) for folder in current_folders}
    groups = defaultdict(list)
    for example in examples:
        _validate(example.digest, _DIGEST)
        _validate(example.folder_identity, _NODE)
        if example.folder_identity not in folders or not example.text.strip():
            continue
        if example.provenance is Provenance.CURATED_BASELINE:
            groups[example.digest].append(example)
        elif example.provenance is Provenance.EXPLICIT_REVIEW and feedback.matches(
            archive, example.digest, example.folder_identity
        ):
            groups[example.digest].append(example)
    # A later explicit correction supersedes the older baseline for that file.
    # Otherwise conflicting curated labels are not suitable training evidence.
    selected = []
    for group in groups.values():
        reviewed = [
            example for example in group if example.provenance is Provenance.EXPLICIT_REVIEW
        ]
        eligible = reviewed or group
        if len({example.folder_identity for example in eligible}) == 1:
            selected.append(eligible[0])
    return selected
