from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from cli import dispatch
from loqsort import local_model, releases
from loqsort.privacy import Problem, model_name
from loqsort.workflow import health


def test_uppercase_quantization_tags_remain_local():
    assert model_name("qwen3.5:9b-q4_K_M") == "qwen3.5:9b-q4_K_M"
    assert model_name("gemma4:12b-it-q4_K_M") == "gemma4:12b-it-q4_K_M"
    for value in (
        "gemma4:Cloud",
        "gemma4:Q4_K_M-CLOUD",
        "local:cloud-custom",
        "LOCAL:latest",
        "local:../x",
    ):
        with pytest.raises(Problem):
            model_name(value)


def manifest(store, data):
    (store / "blobs").mkdir(exist_ok=True)

    def layer(content, media_type):
        digest = hashlib.sha256(content).hexdigest()
        (store / "blobs" / ("sha256-" + digest)).write_bytes(content)
        return {"digest": "sha256:" + digest, "size": len(content), "mediaType": media_type}

    target = store / "manifests/registry.ollama.ai/library/example/7b-Q4_K_M"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            {
                "config": layer(b"{}", "application/vnd.ollama.image.config"),
                "layers": [layer(data, "application/vnd.ollama.image.model")],
            }
        )
    )
    return target


def test_missing_incomplete_and_unsupported_weights(tmp_path):
    name = "example:7b-Q4_K_M"
    with pytest.raises(Problem, match="not installed"):
        local_model.validate_weights(name, tmp_path)
    v2 = tmp_path / "manifests-v2/ollama.com/library/example/7b-Q4_K_M"
    v2.parent.mkdir(parents=True)
    v2.write_text("{}")
    with pytest.raises(Problem, match="newer manifest format"):
        local_model.validate_weights(name, tmp_path)
    legacy = manifest(tmp_path, b"safetensors")
    with pytest.raises(Problem, match="Unsupported model weight format"):
        local_model.validate_weights(name, tmp_path)
    legacy = manifest(tmp_path, b"GGUFsynthetic")
    local_model.validate_weights(name, tmp_path)
    blob = json.loads(legacy.read_text())["layers"][0]["digest"].replace(":", "-")
    (tmp_path / "blobs" / blob).unlink()
    with pytest.raises(Problem, match="incomplete"):
        local_model.validate_weights(name, tmp_path)


def test_version_parser_prefers_client_version_and_sandbox(monkeypatch):
    monkeypatch.setattr(local_model, "executable", lambda: "/fake/ollama")

    def run(args, **kw):
        assert args[0] == "/usr/bin/sandbox-exec" and args[-2:] == ["/fake/ollama", "--version"]
        assert "(deny network-outbound)" in args[4] and "(deny network-inbound)" in args[4]
        assert "OLLAMA_NO_CLOUD" in kw["env"] and kw["env"]["HOME"] != str(Path.home())
        return SimpleNamespace(
            stdout="ollama version is 0.1.0\n",
            stderr="Warning: client version is 0.24.0\nOther private diagnostic",
        )

    monkeypatch.setattr(local_model.subprocess, "run", run)
    assert local_model.installed_version() == "0.24.0"


def fake_local_api(monkeypatch, status, payload):
    class Response:
        def read(self, n):
            return json.dumps(payload).encode()

    Response.status = status

    class Connection:
        def __init__(self, host, port, **kw):
            assert host == "127.0.0.1"

        def request(self, *args):
            pass

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(local_model.http.client, "HTTPConnection", Connection)


@pytest.mark.parametrize(
    "status,payload",
    [
        (412, {}),
        (
            500,
            {
                "error": "pull model manifest: 412: The model you are attempting to pull requires a newer version of Ollama."
            },
        ),
        (200, {"error": "requires a newer version of Ollama"}),
    ],
)
def test_update_required_error_is_specific(monkeypatch, status, payload):
    fake_local_api(monkeypatch, status, payload)
    with pytest.raises(Problem, match="requires a newer Ollama version"):
        local_model.api(11459, "pull", {"model": "example:latest"})


def test_runtime_incompatibility_is_not_reported_as_missing_weights(monkeypatch):
    monkeypatch.setattr(local_model.time, "sleep", lambda _: None)
    monkeypatch.setattr(local_model, "validate_weights", lambda n: None)
    monkeypatch.setattr(local_model, "api", lambda *args: {"models": []})
    with pytest.raises(Problem, match="weights exist, but this Ollama runtime"):
        local_model.verify(11459, "example:latest")

    def api(port, route, *args):
        if route == "tags":
            return {"models": [{"name": "example:latest"}]}
        raise local_model.RequestFailed("detail must not leak")

    monkeypatch.setattr(local_model, "api", api)
    with pytest.raises(Problem, match="could not verify the model") as blocked:
        local_model.verify(11459, "example:latest")
    assert "detail must not leak" not in str(blocked.value)


def test_health_never_fetches_release_and_shows_version(store, monkeypatch):
    from loqsort import workflow

    monkeypatch.setattr(workflow, "pdf_reader", lambda: "/fake/reader")
    monkeypatch.setattr(workflow.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(local_model, "installed_version", lambda: "0.24.0")
    monkeypatch.setattr(local_model, "validate_weights", lambda model: None)

    @contextmanager
    def server(config):
        yield 11459

    monkeypatch.setattr(local_model, "server", server)
    monkeypatch.setattr(local_model, "verify", lambda *args: None)
    monkeypatch.setattr(releases, "latest_stable", lambda: pytest.fail("Unexpected online query"))
    output = dispatch(store, "health", {})
    assert len(output) == 6 and all(item["ok"] for item in output)
    assert output[1]["detail"] == "Installed version: 0.24.0"
    assert "GGUF" in output[2]["detail"] and "Model metadata verified" in output[3]["detail"]

    def missing(model):
        raise Problem("The selected model is not installed locally.")

    monkeypatch.setattr(local_model, "validate_weights", missing)
    monkeypatch.setattr(
        local_model, "server", lambda *args: pytest.fail("Unexpected runtime start")
    )
    output = health(store)
    assert not output[2]["ok"] and not output[3]["ok"] and "Not checked" in output[3]["detail"]


def test_online_release_only_confirmed_and_fixed_request(store, monkeypatch):
    requests = []

    class Response:
        status = 200

        def read(self, n):
            return b'{"tag_name":"v0.40.26","prerelease":false,"draft":false}'

    class Connection:
        def __init__(self, host, **kw):
            requests.append(("host", host))

        def request(self, method, path, **kw):
            requests.append((method, path, kw))

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(releases.http.client, "HTTPSConnection", Connection)
    monkeypatch.setattr(releases, "installed_version", lambda: "0.24.0")
    for value in ({}, {"confirmed": "yes"}, {"confirmed": 1}):
        with pytest.raises(Problem):
            dispatch(store, "ollama-version-check", value)
    assert requests == []
    result = dispatch(store, "ollama-version-check", {"confirmed": True, "model": "PRIVATE"})
    assert result == {"installed": "0.24.0", "latest": "0.40.26", "relation": "update-available"}
    assert requests[0] == ("host", "api.github.com") and requests[1][:2] == (
        "GET",
        "/repos/ollama/ollama/releases/latest",
    )
    assert "PRIVATE" not in str(requests) and "0.24.0" not in str(requests)
    monkeypatch.setattr(releases, "installed_version", lambda: "0.40.26")
    assert releases.compare()["relation"] == "current"
    monkeypatch.setattr(releases, "installed_version", lambda: "0.41.0-beta.1")
    assert releases.compare()["relation"] == "ahead"
    monkeypatch.setattr(releases, "installed_version", lambda: "0.40.26-rc.1")
    assert releases.compare()["relation"] == "update-available"
    Response.status = 307
    with pytest.raises(Problem, match="could not be checked"):
        releases.latest_stable()
