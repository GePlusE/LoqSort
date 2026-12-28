# Development and verification

Use small, reviewable changes. Preserve the folder structure, local-only processing and safe defaults. A proposal is not permission to move a document; never weaken evidence checks merely to increase the automatic filing rate.

## Setup

Install the Python dependencies from `engine/requirements-lock.txt` in a project virtual environment (see README) and use Xcode's Swift 6.2 toolchain. `engine/requirements-dev.txt` lists the direct development and classifier dependencies; the lock records the versions from the verified Python 3.11 build. The build does not install dependencies or download models. The frozen engine includes its own Python runtime and classifier dependencies. A model must already be installed for integration tests involving Ollama.

```sh
.venv/bin/python -m pytest -q engine
swift test --disable-sandbox
./build.sh
tools/selftest.sh
tools/snap.sh
tools/grid-lint.sh
swift tools/check-layout.swift shots/*-layout.json
```

`tools/selftest.sh` and `tools/snap.sh` use the fixture adapter, not personal data. Screenshots are generated and ignored. `tools/test-core.sh` provides a standalone transport check if a full Swift Testing toolchain is unavailable.

To test the actual packaged reader and local runtime with disposable synthetic data:

```sh
LOQSORT_TEST_APP="$PWD/dist/LoqSort.app" \
LOQSORT_TEST_MODEL=gemma4:12b-it-q4_K_M \
.venv/bin/python -m pytest -q engine/tests/test_bundle.py
```

You can optionally set `LOQSORT_OLLAMA_BINARY` to a trusted local executable. No model downloads are performed by the tests. The synthetic evaluation harness also supports deterministic proposals and the packaged reader:

```sh
.venv/bin/python engine/evaluation/evaluate.py stub
.venv/bin/python engine/evaluation/metadata_review.py
```

The metadata evaluation uses an installed local Gemma model and fictional documents. Treat these tests as regression checks, not a claim about live data accuracy.

## Code and safety review

- Use meaningful domain names, clear failure paths, typing where useful and concise comments explaining non-obvious constraints.
- Preserve the engine's lock, encrypted locators, local network restrictions, exclusive moves and recovery logic.
- Unit tests should cover the success path, failure path, Dry run, interruption and Undo where a feature touches filing.
- Changes to UI should be checked in light, dark and compact windows. Prefer native controls and consistent spacing.
- Never commit actual personal documents, application databases, model weights, secrets or screenshots of private data. Use fictional fixtures and explicitly scoped, disposable directories.
- Do not publish credentials or personal details in bug reports. Avoid sharing raw journal or model output.

A production release also requires independent prospective accuracy testing, completion of the [binary-distribution license checklist](docs/LICENSING.md), a fresh-Mac installation check and signing/notarization. Do not equate passing tests with a production release.

Optional formatting checks:

```sh
.venv/bin/python -m pip install -r engine/requirements-lint.txt
.venv/bin/ruff check engine tools/classifier_licenses.py
.venv/bin/ruff format --check engine tools/classifier_licenses.py
xcrun swift-format lint --recursive Sources Tests Package.swift tools engine/tests/make_pdf.swift
```

See [design system](design/DESIGN-SYSTEM.md) for color and icon tokens.
