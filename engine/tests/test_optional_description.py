from pathlib import Path

import pytest

from conftest import PROPOSAL, office_bytes
from loqsort.evidence import output_name
from loqsort.privacy import Problem
from loqsort.workflow import approve, scan


@pytest.mark.parametrize("description", ["", "  \t"])
def test_manual_description_optional_and_undo(store, add_doc, description):
    source = add_doc()
    store.configure({"reviewOnly": True, "dryRun": True})
    assert scan(store, False, lambda _: None, lambda *_: PROPOSAL)["review"] == 1
    item = store.state()["queue"][0]
    approve(store, {**item, "description": description})
    assert source.exists()
    assert store.state()["queue"][0]["state"] == "preview"
    store.configure({"dryRun": False})
    item = store.state()["queue"][0]
    approve(store, {**item, "description": description})
    destination = source.parent.parent / "Telekom" / "2026-11-17_Rechnung_Deutsche Telekom.docx"
    assert destination.exists() and not source.exists()
    event = next(e for e in store.state()["history"] if e["canUndo"])
    store.undo(event["id"])
    assert source.exists() and not destination.exists()


def test_description_optional_does_not_weaken_automatic_naming(store, add_doc):
    with pytest.raises(Problem):
        output_name({**PROPOSAL, "description": ""}, ".docx")
    source = add_doc()
    store.configure({"reviewOnly": False, "threshold": 0.0})
    result = scan(store, False, lambda _: None, lambda *_: {**PROPOSAL, "description": ""})
    assert result["review"] == 1 and source.exists()


@pytest.mark.parametrize(
    "field,value", [("sender", ""), ("kind", ""), ("date", ""), ("description", "/:")]
)
def test_other_required_fields_and_malformed_description_are_blocked(store, add_doc, field, value):
    source = add_doc()
    store.configure({"reviewOnly": True})
    scan(store, False, lambda _: None, lambda *_: PROPOSAL)
    item = store.state()["queue"][0]
    with pytest.raises(Problem):
        approve(store, {**item, field: value})
    assert source.exists()


def test_short_name_collision_preserves_both_files(store, add_doc):
    source = add_doc("Telekom__Fixture.docx", data=office_bytes())
    store.configure({"reviewOnly": True})
    scan(store, False, lambda _: None, lambda *_: PROPOSAL)
    destination = (
        Path(store.config["archive"]) / "Telekom" / "2026-11-17_Rechnung_Deutsche Telekom.docx"
    )
    destination.write_bytes(b"existing file")
    item = store.state()["queue"][0]
    approve(store, {**item, "description": ""})
    assert destination.read_bytes() == b"existing file"
    assert destination.with_stem(destination.stem + " (2)").is_file()
    assert not source.exists()
