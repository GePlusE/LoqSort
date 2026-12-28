import json
import pytest
from loqsort import local_model
from loqsort.privacy import Problem


def fields():
    return {k: "fictional" for k in local_model.FIELDS}


def test_metadata_extraction_reserves_budget_for_json(monkeypatch):
    seen = []

    def api(port, route, body, timeout):
        seen.append(dict(body))
        return {"response": json.dumps(fields())}

    monkeypatch.setattr(local_model, "api", api)
    assert local_model.suggest(1, "fixture:local", "Fictional document", ["Fixture"]) == fields()
    assert seen[0]["think"] is False
    assert seen[0]["options"]["num_predict"] == 512


def test_old_model_specific_rejection_retries_without_think(monkeypatch):
    seen = []

    def api(port, route, body, timeout):
        seen.append(dict(body))
        if "think" in body:
            raise local_model.ThinkingUnsupported("safe error")
        return {"response": json.dumps(fields())}

    monkeypatch.setattr(local_model, "api", api)
    assert local_model.suggest(1, "fixture:local", "Fiction", ["Fixture"]) == fields()
    assert len(seen) == 2 and seen[0]["think"] is False and "think" not in seen[1]


def test_length_and_incomplete_responses_fail_closed(monkeypatch):
    for result in (
        {"response": "", "thinking": "fixture", "done_reason": "length"},
        {"response": '{"sender":"fixture"}'},
        {"response": "not json"},
    ):
        monkeypatch.setattr(local_model, "api", lambda *_a, **_k: result)
        with pytest.raises(Problem):
            local_model.suggest(1, "fixture:local", "Fiction", ["Fixture"])


def test_no_retry_on_other_local_error(monkeypatch):
    seen = []

    def api(*args, **kwargs):
        seen.append(1)
        raise local_model.RequestFailed("safe error")

    monkeypatch.setattr(local_model, "api", api)
    with pytest.raises(Problem):
        local_model.suggest(1, "fixture:local", "Fiction", ["Fixture"])
    assert len(seen) == 1


def test_thinking_unsupported_error_identification():
    with pytest.raises(local_model.ThinkingUnsupported):
        local_model._runtime_error({"error": "model does not support thinking"})
    with pytest.raises(local_model.ThinkingUnsupported):
        local_model._runtime_error({"error": 'json: unknown field "think"'})


def test_runtime_readiness_transient_show_error(monkeypatch):
    monkeypatch.setattr(local_model, "validate_weights", lambda n: None)
    monkeypatch.setattr(local_model.time, "sleep", lambda _: None)
    attempts = []

    def api(port, route, *args):
        if route == "tags":
            return {"models": [{"name": "fixture:local"}]}
        attempts.append(1)
        if len(attempts) < 3:
            raise local_model.RequestFailed("not ready")
        return {"details": {"format": "gguf"}}

    monkeypatch.setattr(local_model, "api", api)
    local_model.verify(1, "fixture:local")
    assert len(attempts) == 3


def test_truncated_result_retries_once_with_larger_budget(monkeypatch):
    budgets = []

    def api(port, route, body, timeout):
        budgets.append(body["options"]["num_predict"])
        if len(budgets) == 1:
            return {"response": "", "done_reason": "length"}
        return {"response": json.dumps(fields())}

    monkeypatch.setattr(local_model, "api", api)
    assert local_model.suggest(1, "fixture:local", "Fiction", ["Fixture"]) == fields()
    assert budgets == [512, 1024]


def test_retry_failure_reports_only_fixed_category(monkeypatch):
    seen = []

    def api(*args, **kwargs):
        seen.append(1)
        return {"response": "sensitive fixture", "done_reason": "length"}

    monkeypatch.setattr(local_model, "api", api)
    with pytest.raises(local_model.TruncatedProposal, match="structured output budget"):
        local_model.suggest(1, "fixture:local", "Fiction", ["Fixture"])
    assert len(seen) == 2
