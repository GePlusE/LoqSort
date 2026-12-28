from loqsort import model_catalog
from loqsort.model_catalog import GB, recommendations


def test_conservative_hardware_recommendations():
    for memory, prefix in [
        (8, "qwen3.5:2b"),
        (12, "gemma4:e4b"),
        (16, "gemma4:12b"),
        (24, "gemma4:12b"),
        (32, "gemma4:26b"),
        (48, "gemma4:31b"),
    ]:
        result = recommendations(memory, 100 * GB, [])
        assert result["recommended"].startswith(prefix)
        assert all(row["minimumRAM"] <= memory for row in result["choices"])


def test_storage_and_ram_reserve():
    assert recommendations(16, 5 * GB, [])["recommended"] == "qwen3.5:2b-q4_K_M"
    assert recommendations(16, 1 * GB, [])["recommended"] is None
    assert recommendations(16, None, [])["recommended"] is None
    result = recommendations(8, 1 * GB, ["gemma4:12b-it-q4_K_M", "my-local:latest"])
    assert result["recommended"] is None
    assert len(result["choices"]) == 2
    assert result["choices"][0]["fits"] is False
    assert result["choices"][1]["fits"] is None
    assert all(c["installed"] for c in result["choices"])


def test_existing_fit_needs_no_download_space():
    result = recommendations(16, 0, ["gemma4:12b-it-q4_K_M"])
    assert result["recommended"] == "gemma4:12b-it-q4_K_M"
    assert result["choices"][0]["installed"] and not result["choices"][0]["downloadFits"]


def test_inventory_checks_only_local_regular_manifests(tmp_path, monkeypatch):
    from test_ollama_health import manifest

    manifest(tmp_path, b"GGUFsynthetic")
    (tmp_path / "manifests/registry.ollama.ai/library/example/remote-cloud").write_text("{}")
    (tmp_path / "manifests/registry.ollama.ai/library/example/bad").write_text("{}")
    (tmp_path / "manifests/registry.ollama.ai/library/example/linked").symlink_to(
        tmp_path / "manifests/registry.ollama.ai/library/example/7b-Q4_K_M"
    )
    monkeypatch.setattr(
        model_catalog.local_model,
        "server",
        lambda *a, **k: __import__("pytest").fail("unexpected runtime"),
    )
    assert model_catalog.installed_models(tmp_path) == ["example:7b-Q4_K_M"]


def test_visible_choices_offer_multiple_families():
    result = recommendations(16, 100 * GB, ["gemma4:12b-it-q4_K_M"])
    first = result["choices"][:3]
    assert first[0]["tag"] == result["recommended"]
    assert first[0]["installed"]
    assert any(row["tag"].startswith("qwen") for row in first)
