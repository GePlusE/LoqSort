import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest

from loqsort.learning import Example, FeedbackLedger, Provenance, select_training_examples
from loqsort.privacy import Problem


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.feedback = FeedbackLedger(self.db, b"a" * 32)
        self.archive = "10:100"
        self.first = "10:101"
        self.second = "10:102"
        self.document = digest("synthetic fictional invoice")

    def tearDown(self):
        self.db.close()

    def select(self, rows):
        return select_training_examples(
            rows,
            archive=self.archive,
            current_folders={self.first, self.second},
            feedback=self.feedback,
        )

    def example(self, folder, provenance, doc=None, text="Fictional invoice"):
        return Example(doc or self.document, folder, text, provenance)

    def test_exact_confirmation_is_scoped_to_archive_and_folder(self):
        self.feedback.record_confirmed(self.archive, self.document, self.first)
        self.assertTrue(self.feedback.matches(self.archive, self.document, self.first))
        self.assertFalse(self.feedback.matches(self.archive, self.document, self.second))
        self.assertFalse(self.feedback.matches("10:200", self.document, self.first))
        self.assertFalse(self.feedback.matches(self.archive, digest("changed"), self.first))

    def test_correction_replaces_and_revoke_removes(self):
        self.feedback.record_confirmed(self.archive, self.document, self.first)
        self.feedback.record_confirmed(self.archive, self.document, self.second)
        self.assertEqual(self.feedback.count(self.archive), 1)
        self.assertFalse(self.feedback.matches(self.archive, self.document, self.first))
        self.assertTrue(self.feedback.matches(self.archive, self.document, self.second))
        self.feedback.revoke(self.archive, self.document)
        self.assertEqual(self.feedback.count(self.archive), 0)

    def test_clear_is_archive_scoped(self):
        for root in (self.archive, "10:200"):
            self.feedback.record_confirmed(root, self.document, self.first)
        self.feedback.clear(self.archive)
        self.assertEqual(self.feedback.count(self.archive), 0)
        self.assertTrue(self.feedback.matches("10:200", self.document, self.first))

    def test_approval_is_transactional(self):
        self.db.commit()
        self.feedback.record_confirmed(self.archive, self.document, self.first)
        self.db.rollback()
        self.assertFalse(self.feedback.matches(self.archive, self.document, self.first))

    def test_malformed_references_fail(self):
        for root, doc, folder in (
            ("Some private path", self.document, self.first),
            (self.archive, "not a digest", self.first),
            (self.archive, self.document, "some folder"),
        ):
            with self.assertRaises(Problem):
                self.feedback.record_confirmed(root, doc, folder)
        self.assertEqual(self.feedback.count(self.archive), 0)

    def test_untrusted_or_unconfirmed_never_train(self):
        self.assertEqual(
            self.select(
                [
                    self.example(self.first, Provenance.AUTOMATIC),
                    self.example(self.first, Provenance.DRY_RUN),
                    self.example(self.first, Provenance.UNKNOWN),
                    self.example(self.first, Provenance.EXPLICIT_REVIEW),
                ]
            ),
            [],
        )
        self.feedback.record_confirmed(self.archive, self.document, self.first)
        self.assertEqual(self.select([self.example(self.second, Provenance.EXPLICIT_REVIEW)]), [])
        self.assertEqual(self.select([self.example(self.first, Provenance.AUTOMATIC)]), [])

    def test_explicit_correction_supersedes_baseline(self):
        old = self.example(self.first, Provenance.CURATED_BASELINE)
        corrected = self.example(self.second, Provenance.EXPLICIT_REVIEW)
        self.feedback.record_confirmed(self.archive, self.document, self.second)
        self.assertEqual(self.select([old, corrected]), [corrected])

    def test_unconfirmed_conflict_is_excluded_and_duplicates_collapse(self):
        a = self.example(self.first, Provenance.CURATED_BASELINE)
        b = self.example(self.second, Provenance.CURATED_BASELINE)
        self.assertEqual(self.select([a, b]), [])
        self.assertEqual(self.select([a, a]), [a])

    def test_stale_folder_and_empty_text_not_used(self):
        self.assertEqual(
            self.select(
                [
                    self.example("10:999", Provenance.CURATED_BASELINE),
                    self.example(self.first, Provenance.CURATED_BASELINE, text="  "),
                ]
            ),
            [],
        )

    def test_no_raw_digest_or_identity_in_local_file_and_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "feedback.sqlite3"
            with sqlite3.connect(path) as db:
                ledger = FeedbackLedger(db, b"a" * 32)
                ledger.record_confirmed(self.archive, self.document, self.first)
            db.close()
            raw = path.read_bytes()
            for value in (self.archive, self.first, self.document):
                self.assertNotIn(value.encode(), raw)
            with sqlite3.connect(path) as reopened:
                self.assertTrue(
                    FeedbackLedger(reopened, b"a" * 32).matches(
                        self.archive, self.document, self.first
                    )
                )
                self.assertFalse(
                    FeedbackLedger(reopened, b"b" * 32).matches(
                        self.archive, self.document, self.first
                    )
                )
            reopened.close()


if __name__ == "__main__":
    unittest.main()
