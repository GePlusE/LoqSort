"""Offline model suggestions. Hardware fit is a conservative estimate, not a quality benchmark."""

import math
import os
import shutil

from . import local_model
from .privacy import Problem, model_name
from .files import directory

GB = 1_000_000_000
GIB = 1024**3
# Exact GGUF tags and approximate full download sizes checked against the
# official Ollama catalog 2026-12-27. RAM floors leave room for macOS and inference.
CATALOG = (
    ("gemma4:31b-it-q4_K_M", "Gemma 4 · 31B", 20.0, 40),
    ("gemma4:26b-a4b-it-q4_K_M", "Gemma 4 · 26B", 18.0, 32),
    ("qwen3.5:27b-q4_K_M", "Qwen 3.5 · 27B", 17.0, 32),
    ("gemma4:12b-it-q4_K_M", "Gemma 4 · 12B", 8.0, 16),
    ("gemma4:e4b-it-q4_K_M", "Gemma 4 · E4B", 6.6, 12),
    ("gemma4:e2b-it-q4_K_M", "Gemma 4 · E2B", 4.6, 12),
    ("qwen3.5:4b-q4_K_M", "Qwen 3.5 · 4B", 3.3, 10),
    ("qwen3.5:2b-q4_K_M", "Qwen 3.5 · 2B", 1.9, 8),
)


def installed_models(store):
    """Bounded, local-only legacy Ollama manifest inventory. No runtime, no network."""
    found = []
    remaining = 256
    root = store / "manifests" / "registry.ollama.ai" / "library"
    try:
        with directory(root) as fd, os.scandir(fd) as repositories:
            for repo in repositories:
                if remaining <= 0:
                    break
                remaining -= 1
                if not repo.is_dir(follow_symlinks=False):
                    continue
                try:
                    with directory(root / repo.name) as repo_fd, os.scandir(repo_fd) as tags:
                        for tag in tags:
                            if remaining <= 0:
                                break
                            remaining -= 1
                            if not tag.is_file(follow_symlinks=False):
                                continue
                            try:
                                name = model_name(repo.name + ":" + tag.name)
                                local_model.validate_weights(name, store)
                                found.append(name)
                            except (Problem, OSError, ValueError):
                                continue
                except (Problem, OSError):
                    continue
    except (Problem, OSError):
        pass
    return sorted(set(found))


def recommendations(memory_gib, free_bytes, installed):
    installed = set(installed)
    choices = []
    for tag, title, size, minimum in CATALOG:
        is_installed = tag in installed
        fits = memory_gib >= minimum
        room = free_bytes is not None and free_bytes >= math.ceil(
            (size + max(2.0, size * 0.20)) * GB
        )
        # Keep visible installed choices regardless of size, but do not recommend
        # downloads whose storage or RAM fit is unknown or insufficient.
        if (fits and room) or is_installed:
            choices.append(
                dict(
                    tag=tag,
                    title=title,
                    sizeGB=size,
                    minimumRAM=minimum,
                    installed=is_installed,
                    fits=fits,
                    downloadFits=room,
                )
            )
    # Prefer the highest suitable model in the conservative built-in catalog.
    recommended = next(
        (c["tag"] for c in choices if c["fits"] and (c["installed"] or c["downloadFits"])), None
    )
    # Show a second family among the three visible choices when possible,
    # while keeping the main recommendation and one lighter alternative.
    if recommended:
        preferred = next(c for c in choices if c["tag"] == recommended)
        family = recommended.split(":")[0]
        suitable = [
            c
            for c in choices
            if c["fits"] and (c["downloadFits"] or c["installed"]) and c != preferred
        ]
        lighter = next(
            (
                c
                for c in suitable
                if c["tag"].split(":")[0] == family and c["sizeGB"] < preferred["sizeGB"]
            ),
            None,
        )
        alternate = next((c for c in suitable if c["tag"].split(":")[0] != family), None)
        first = [c for c in (preferred, lighter, alternate) if c is not None]
        choices = first + [c for c in choices if c not in first]
    # Smaller alternatives remain available; custom installed GGUF models are
    # selectable, but are never claimed to have a measured hardware fit.
    for name in sorted(installed - {c["tag"] for c in choices}):
        choices.append(
            dict(
                tag=name,
                title=name,
                sizeGB=None,
                minimumRAM=None,
                installed=True,
                fits=None,
                downloadFits=True,
            )
        )
    return dict(
        memoryGB=memory_gib,
        freeGB=None if free_bytes is None else free_bytes // GB,
        recommended=recommended,
        choices=choices,
    )


def local_options():
    try:
        memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // GIB
    except (ValueError, OSError):
        memory = 0
    store = local_model.MODEL_STORE
    # Look up capacity on the actual model disk, or its nearest existing
    # ancestor (before Ollama is installed). This never reads user documents.
    free = None
    for p in (store, *store.parents):
        try:
            with directory(p):
                free = shutil.disk_usage(p).free
            break
        except (Problem, OSError):
            if p.exists():
                break
    choices = recommendations(memory, free, installed_models(store))
    try:
        choices["ollamaVersion"] = local_model.installed_version()
    except Problem:
        choices["ollamaVersion"] = None
    return choices
