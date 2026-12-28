# Architecture

LoqSort separates native presentation, local document reading and filing policy. The process boundary is also a privacy boundary: the UI does not contain model clients or direct filesystem-moving logic.

```text
SwiftUI menu bar / Review window
        │  JSON request + progress / response over pipes
        ▼
LoqSortKit.EngineProcess → Python engine (one locked command)
        ├── document extraction → PDFKit / Vision helper, or Office XML
        ├── private Ollama loopback → metadata proposal
        ├── local reference index / CPU classifier → folder suggestions
        ├── evidence, identity and duplicate validation
        └── local SQLite journal → exclusive same-volume move / Undo
```

## Modules

| Path | Responsibility |
| --- | --- |
| `Sources/LoqSort` | Application shell, typed UI models, asynchronous state and feature views |
| `Sources/LoqSort/Features` | Review, History, Health Check, onboarding, settings and statistics |
| `Sources/LoqSort/UI` | Shared controls and local document preview |
| `Sources/LoqSort/Development` | Synthetic fixture adapter, visual snapshots and application self-test |
| `Sources/LoqSortKit` | JSON Lines process transport and bounded thumbnail generation |
| `Sources/LoqSortReader` | Standalone PDFKit/Vision on-device reader |
| `engine/loqsort` | Domain rules and persistence; environment-independent logic where practical |
| `engine/cli.py` | Command dispatch; stable JSON interface to the native app |
| `engine/tests`, `Tests` | Synthetic unit, safety and integration fixtures |
| `engine/evaluation` | Reproducible fictional-document evaluation only |

## Processing lifecycle

The Inbox watcher asks the engine to scan stable supported files. A proposal binds extracted metadata and an intended destination to source bytes, folder identities and a proposal revision. The reference index offers suggestions; it never independently authorizes a move. Deterministic evidence checks and a manual-review setting constrain the proposal. Missing or risky evidence stays in Review.

Before a real move the engine records intent in its journal and verifies identity, digest, destination and collision constraints. The same-volume exclusive rename does not overwrite existing files. Recovery reconciles interrupted moves; Undo is a separate journaled move which checks the destination digest, restores the exact original path and reverses associated learning. The engine serializes commands with a local lock.

## Engine protocol

Invoke `Contents/MacOS/loqsort-engine COMMAND` with one JSON object on standard input. Standard output contains newline-delimited JSON progress and exactly one final `{"ok": true, "data": ...}` or `{"ok": false, "error": ...}` response. No raw parser/model errors cross this interface. The primary commands are:

- `state`, `configure`, `setup-check`, `complete-setup`: preferences and current state.
- `scan`: scan Inbox; `retry: true` also rechecks review/preview proposals.
- `approve`: explicit proposal revision, selected metadata and folder; options for duplicate confirmation, learning and original filename.
- `undo`: completed move ID.
- `build-reference`, `clear-reference`: explicit local learning controls.
- `archive-statistics`: explicit metadata-only inventory; no document opens.
- `health`, `model-options`: local component and hardware checks.
- `download`, `setup-page`, `ollama-version-check`: explicit online setup/check commands.

Ollama inference is confined to a private numeric loopback listener. Use a fresh `LOQSORT_HOME` and synthetic folders for development; never test with a live personal journal. See [privacy](docs/PRIVACY.md).
