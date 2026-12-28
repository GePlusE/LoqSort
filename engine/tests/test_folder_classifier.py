"""Synthetic-only tests for learned review suggestions and fallbacks."""

from pathlib import Path
import hashlib
import json
import hmac
import pytest
from conftest import office_bytes, PROPOSAL
from loqsort import folder_classifier
from loqsort.files import folder_id
from loqsort.review_index import build_reference
from loqsort.workflow import scan, extract

TELEKOM = "Deutsche Telekom Mobilfunk Tarif Datenvolumen Mobiltelefon Kundenservice SIM Karte"
AOK = "AOK Krankenkasse Mitgliedschaft Gesundheitskarte Versicherung Beitrag Versichertenservice"


def seed(store):
    root = Path(store.config["archive"])
    for folder, text in [("Telekom", TELEKOM), ("AOK", AOK)]:
        for extra in ("Januar Rechnung", "Februar Bescheid", "März Schreiben"):
            (root / folder / (extra + ".docx")).write_bytes(office_bytes(lines=[text, extra]))
    assert build_reference(store, extract, lambda _: None)["indexed"] == 6
    archive = folder_id(root)
    targets = {folder_id(root / f): f for f in ("Telekom", "AOK")}
    return archive, targets


def test_content_only_keyed_features():
    def ref(s):
        return hmac.digest(b"fixture", s.encode(), "sha256").hex()

    text = "Fiktive Firma Testdokument Sommer 2026"
    counts = folder_classifier.features(text, ref)
    assert counts == folder_classifier.features(text, ref)
    assert counts != folder_classifier.features(text + " abweichend", ref)
    assert all(len(k) == 33 and k[0] in "wc" for k in counts)
    assert "Fiktive Firma" not in json.dumps(counts)
    assert (
        len(folder_classifier.features(" ".join(f"ab{i}cd" for i in range(5000)), ref))
        <= folder_classifier.MAX_TERMS_PER_DOCUMENT
    )


def test_learned_review_rank_and_no_automatic_move(store, add_doc):
    pytest.importorskip("sklearn")
    archive, targets = seed(store)
    store.configure({"reviewOnly": True})
    source = add_doc("AOK__opposite.docx", office_bytes(lines=[TELEKOM, "April neue Rechnung"]))
    assert scan(store, True, lambda _: None, lambda *_: PROPOSAL)["review"] == 1
    row = store.state()["queue"][0]
    assert row["suggestions"][0]["method"] == "classifier"
    assert row["suggestions"][0]["folder"] == "Telekom"
    assert row["folder"] == "AOK"  # explicit prefix remains authoritative
    assert source.exists()
    rank = store.review_index.ranker(archive, targets)
    assert rank(AOK + " April neue Bescheinigung")[0]["folder"] == "AOK"
    assert not rank("xyzqq zzzxxx pppqqq")
    raw = (store.home / "journal.sqlite3").read_bytes()
    assert TELEKOM.encode() not in raw and AOK.encode() not in raw
    with store.db:
        store.review_index.clear(archive)
    assert not store.review_index.ranker(archive, targets)(TELEKOM)


def test_legacy_and_failure_use_lexical(store, monkeypatch):
    archive, targets = seed(store)
    monkeypatch.setattr(folder_classifier, "fit", lambda *_: None)
    fallback = store.review_index.ranker(archive, targets)(TELEKOM)
    assert fallback[0]["folder"] == "Telekom" and "method" not in fallback[0]


def test_old_reference_without_v2_vectors_remains_usable(store):
    archive, targets = seed(store)
    index = store.review_index
    with store.db:
        for row in store.db.execute("SELECT payload FROM review_examples").fetchall():
            p = json.loads(store.loc.open(row[0]))
            p.pop("classifierVersion")
            p.pop("classifierCounts")
            index.put(p)
    suggestions = index.ranker(archive, targets)(TELEKOM)
    assert suggestions[0]["folder"] == "Telekom" and "method" not in suggestions[0]


def test_fit_requires_two_examples_per_class(store):
    index = store.review_index
    data = [
        index.payload("1:1", f"2:{i}", hashlib.sha256(str(i).encode()).hexdigest(), text)
        for i, text in enumerate((TELEKOM, AOK))
    ]
    assert folder_classifier.fit(data, index.ref) is None


def test_fit_once_lazily_and_retrain(store, monkeypatch):
    archive, targets = seed(store)
    calls = []
    monkeypatch.setattr(folder_classifier, "fit", lambda examples, _: calls.append(len(examples)))
    rank = store.review_index.ranker(archive, targets)
    assert not calls
    assert rank(TELEKOM)
    assert rank(AOK)
    assert calls == [6]
    rank = store.review_index.ranker(archive, targets)
    assert rank(TELEKOM)
    assert calls == [6, 6]


def test_rare_destination_preserves_lexical_match(store):
    pytest.importorskip("sklearn")
    archive, _ = seed(store)
    root = Path(store.config["archive"])
    (root / "Rare").mkdir()
    unusual = "Zahnspange Kieferorthopädie Retainer Kassenbehandlung Praxis Heilplan Zahnarzt"
    (root / "Rare" / "old.docx").write_bytes(office_bytes(lines=[unusual, "Oktober"]))
    build_reference(store, extract, lambda _: None)
    targets = {folder_id(root / f): f for f in ("Telekom", "AOK", "Rare")}
    rank = store.review_index.ranker(archive, targets)
    result = rank(unusual + " neuer Heilplan")
    assert result[0]["folder"] == "Rare" and "method" not in result[0]


def test_confirmed_learning_and_undo_refresh_training(store, add_doc, monkeypatch):
    from loqsort.workflow import approve

    archive, targets = seed(store)
    calls = []
    monkeypatch.setattr(
        folder_classifier,
        "fit",
        lambda examples, _: calls.append(
            (len(examples), sum(bool(p["_reviewEvent"]) for p in examples))
        ),
    )
    store.configure({"reviewOnly": True})
    src = add_doc(data=office_bytes(lines=PROPOSAL_TEXT()))
    scan(store, True, lambda _: None, lambda *_: PROPOSAL)
    row = store.state()["queue"][0]
    approve(
        store,
        {
            **row,
            "folder": "Telekom",
            "sender": "Deutsche Telekom",
            "kind": "Rechnung",
            "date": "2026-11-17",
            "description": "Mobilfunk November",
            "learn": True,
        },
    )
    assert not src.exists()
    assert store.review_index.ranker(archive, targets)(TELEKOM)
    assert calls[-1] == (7, 1)
    event = next(e["id"] for e in store.state()["history"] if e["canUndo"])
    store.undo(event)
    assert store.review_index.ranker(archive, targets)(TELEKOM)
    assert calls[-1] == (6, 0)


def PROPOSAL_TEXT():
    return [
        "Deutsche Telekom",
        "Rechnung",
        "Rechnungsdatum: 2026-11-17",
        "Gegenstand: Mobilfunk November",
        TELEKOM,
    ]
