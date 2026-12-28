# LoqSort

LoqSort is a local-first macOS menu bar utility that helps you organize documents into an existing Finder archive. It proposes a destination and a consistent filename; you remain in control of filing decisions.

**Status: personal beta.** The current build is designed for supervised review, not unattended filing of important documents. Recognition of real-world metadata and unfamiliar folder categories requires further validation. No notarized release is available yet.

## Screenshots

**Review before filing.** Inspect document thumbnails, proposed metadata and destination folders; correct the suggestion or keep the original filename. A manually confirmed filename can omit the description. When keeping a manually confirmed filename that contains a valid folder prefix, replace the prefix and separator with the confirmed document date, preserving the rest. Automatic original-name fallback remains unchanged.

![LoqSort Review Queue in light mode, showing document thumbnails and destination suggestions](docs/screenshots/review.png)

**Understand your archive.** Local statistics distinguish confirmed and corrected suggestions, completed moves and archive totals.

![LoqSort Statistics in dark mode, with filing feedback and archive inventory](docs/screenshots/statistics-dark.png)

<details>
<summary>Explore guided setup and the local model picker</summary>

The onboarding flow explains what stays on the Mac and guides you through selecting a suitable local model.

![LoqSort onboarding: privacy and local processing](docs/screenshots/onboarding-privacy.png)

![LoqSort onboarding: hardware-aware local model selection](docs/screenshots/onboarding-models.png)

</details>

*Screenshots show the actual beta interface with fictional demonstration documents and statistics, not real user data.*

## What it does

- Watches a selected Inbox for PDFs (including scans), DOCX and XLSX files.
- Extracts text locally with PDFKit, Apple Vision and Office XML parsing.
- Suggests document metadata with a locally installed Ollama GGUF model.
- Suggests existing archive destinations using a local classifier and explicitly approved examples. Corrections can contribute to future suggestions.
- Offers a configurable filename prefix, such as `Insurance__Document.pdf`, to explicitly choose a destination. New first-level folders are opt-in.
- Provides document previews, manual review, original-filename filing, a searchable audit history, Show in Finder and Undo.
- Shows local filing feedback and an on-demand archive inventory.
- Uses an indigo accent and custom archive icon; Settings can follow the system accent instead.

LoqSort does not replace your folder structure or require a proprietary document library. The menu-bar item stays available in the background. Opening a window temporarily makes LoqSort a regular Mac app with a Dock icon, application menu and window switching; closing the window returns it to menu-bar-only mode.

## Privacy and safety

Document processing and model inference stay on the Mac. The app does not require an account or transmit document text to a cloud inference provider. Model installation and a separate version lookup involve explicit online actions. See [privacy and limitations](docs/PRIVACY.md) for what is stored, the local runtime restrictions, and known boundaries.

Dry run and mandatory manual review are enabled on first setup. Back up files before enabling real moves. Review all suggestions, especially dates, issuer names and document types. A filename prefix is an explicit user direction, not evidence that the classifier recognized the document. The confidence indicator represents rule evidence, not a calibrated probability of correctness.

## Build locally

Requirements:

- Apple Silicon Mac running macOS 26 or newer.
- Xcode with Swift 6.2 (or compatible Command Line Tools for the standalone transport checks).
- Python 3.11 (tested) and the pinned dependencies below.
- Ollama and a compatible local GGUF model for inference. The current default is `gemma4:12b-it-q4_K_M`; choose a model suitable for your hardware.

From the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r engine/requirements-lock.txt
./build.sh
```

The signed local build is written to `dist/LoqSort.app`. No files are installed or app launched unless requested. Local builds may use ad hoc signing; they are not notarized for distribution. `./build.sh --open` launches the build, or open it in Finder. This clean build uses its own `LoqSort` app-data directory and does not migrate previous experimental journals automatically.

### First run

1. Choose a local Inbox and an existing archive, then choose a local model. If you already use iCloud Drive, explicitly allow it per folder; only downloaded files are processed, Apple sync remains separate, and manual review is initially enabled. Users may disable manual review explicitly after acknowledging the risk of synchronized incorrect moves. Set up Ollama and download weights only if you approve the explicit installation action.
2. Optionally build a local reference from a manually curated archive. This is separate from folder setup and requires your confirmation.
3. Keep **Dry run** and **Require manual review** enabled. Add copies of documents to the Inbox, run **Check Inbox**, and inspect suggested destinations and names in Review Queue.
4. When ready to actually file copies, turn off Dry run while leaving manual review enabled. Approve each document, optionally using **File & Learn**. **History** searches original and archived filenames and archive folders. **Show in Finder** identifies an unchanged filed document; **Undo & Review** restores its original location and opens it for a new filing decision. The file is not moved again until explicitly confirmed.
5. Open **Statistics** to see completed moves and review feedback; select **Count Archive** to count visible files and folders without opening their contents.

## Development

```sh
.venv/bin/python -m pytest -q engine
swift test --disable-sandbox
tools/selftest.sh
```

See [development and verification](CONTRIBUTING.md) and [architecture](ARCHITECTURE.md). All automated tests use synthetic documents and isolated state directories. The optional packaged integration tests exercise the actual reader and local model.

## License

LoqSort's original code is licensed under the [GNU General Public License, version 3](LICENSE) (`GPL-3.0-only`). Third-party components retain their own licenses; see [NOTICE](NOTICE), [BAMA's MIT license](LICENSES/BAMA-MIT.txt), and the [dependency and distribution review](docs/LICENSING.md). Ollama and model weights are installed separately; their own license terms apply.

The repository contains source code, not a public binary release. The current local build is not cleared for redistribution; see the binary-release checklist in the licensing review.
