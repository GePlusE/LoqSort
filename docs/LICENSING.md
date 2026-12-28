# Licensing and distribution review

Reviewed 2026-12-28 for the source tree, locked Python environment, and actual Apple Silicon `dist/LoqSort.app` freeze archive. The project is licensed as **GPL-3.0-only**; the full license is in [LICENSE](../LICENSE). This is an engineering compliance inventory, not legal certification.

## Source repository

| Component | License / relationship | Review |
| --- | --- | --- |
| Original LoqSort Swift, Python, tests, documentation and SVG icons | GPL-3.0-only | Project license selected. Original assets; native Apple system symbols/frameworks are not vendored. |
| BAMA-derived macOS scaffold and build/verification tooling | MIT | Original copyright and full MIT license preserved in [LICENSES/BAMA-MIT.txt](../LICENSES/BAMA-MIT.txt) and [NOTICE](../NOTICE). MIT permits incorporation into the GPL project. |
| Swift targets | No external Swift Package Manager dependencies | App, reader, and tests are defined in `Package.swift`. macOS SwiftUI, AppKit, Foundation, Vision, PDFKit, CryptoKit and other OS frameworks are used as supplied by the system, not redistributed. Apple's SDK/toolchain remains separate. |
| PDF/Office readers | Original Swift/stdlib code, system PDFKit/Vision, XML/ZIP parsing | No separately vendored commercial OCR engine or Office SDK. |
| Ollama | MIT, separately installed | [Ollama upstream license](https://github.com/ollama/ollama/blob/main/LICENSE). LoqSort launches the separately installed compatible local runtime; neither runtime binaries nor weights are in the source checkout or app package. |

No dependency in the reviewed source inventory was identified as preventing a GPLv3 source release. All referenced Python packages are separately installed through the requirements files; their license terms are not replaced by the project's license. This is not a guarantee of rights in material introduced in future changes.

## Pinned Python development and runtime dependencies

Checked the installed distributions' metadata and license files against `engine/requirements-lock.txt` and `engine/requirements-lint.txt`. The actual frozen archive was inspected using PyInstaller's archive reader, rather than assuming that the requirements list equals the contents of the binary.

| Package (version) | License | In current freeze |
| --- | --- | --- |
| numpy 2.4.6 | BSD-3-Clause; additional 0BSD, MIT, Zlib, CC0 subcomponents; wheel notices | yes |
| scipy 1.17.1 | BSD-3-Clause, wheel-bundled native libraries below | yes |
| scikit-learn 1.9.1 | BSD-3-Clause, OpenMP runtime below | yes |
| joblib 1.6.0 | BSD-3-Clause | yes |
| threadpoolctl 3.8.0 | BSD-3-Clause | yes |
| cloudpickle 3.1.3 | BSD-3-Clause | yes |
| narwhals 2.31.0 | MIT | yes |
| packaging 26.4 | Apache-2.0 OR BSD-2-Clause | yes |
| pytest 8.4.2 | MIT | yes (development dependency inadvertently collected) |
| iniconfig 2.3.1 | MIT | yes |
| pluggy 1.7.0 | MIT | yes |
| Pygments 2.21.1 | BSD-2-Clause | yes |
| setuptools 82.0.0 | MIT, with vendored subcomponents | yes (from build environment; not originally pinned) |
| PyInstaller 6.20.0 | GPL-2.0-or-later with bootloader distribution exception; some files Apache-2.0 | packager and bootloader |
| pyinstaller-hooks-contrib 2026.11 | standard hooks GPL-2.0-or-later; runtime hooks Apache-2.0 | build hooks; emitted runtime hooks as applicable |
| altgraph 0.17.5 | MIT | build only |
| macholib 1.16.4 | MIT | build only |
| Ruff 0.11.13 | MIT | lint only |
| pip 26.0.1 | MIT, vendors under separate terms | environment tooling; no pip code observed in archive |

PyInstaller's [distribution exception](https://www.pyinstaller.org/en/stable/license.html) expressly allows the generated application's own license, subject to bundled dependency licenses.

The frozen setuptools vendor modules include backports.tarfile 1.2.0 (MIT), importlib_metadata 8.7.1 (Apache-2.0), jaraco.context 6.1.0, jaraco.functools 4.4.0, jaraco.text 4.0.0, more-itertools 10.8.0, tomli 2.4.0, wheel 0.46.3 and zipp 3.23.0 (MIT), and packaging 26.0 (Apache-2.0 OR BSD-2-Clause). These versions are from the installed setuptools vendor metadata. Its installed-only vendors not observed in the freeze (including autocommand, LGPLv3) are not treated as distributed runtime components. Repeat the inventory after changing the build environment.

## Additional native components in the actual freeze

| Binary/library | License evidence / distribution consideration |
| --- | --- |
| CPython 3.11.15 and stdlib | PSF and historical Python licenses; CPython includes other notices; use the complete corresponding Python license material. |
| OpenSSL 3.6.2 `libssl.3`, `libcrypto.3` | Apache-2.0; include its license and any required notices. |
| XZ 5.8.3 `liblzma.5` | Wheel/build host's XZ COPYING identifies liblzma as 0BSD; retain relevant notices and verify actual build. |
| mpdecimal 4.0.1 `libmpdec.4` | BSD-2-Clause terms in build host's COPYRIGHT.txt; preserve notice. |
| SQLite 3.53.1 `libsqlite3` | [SQLite public domain](https://sqlite.org/copyright.html); record provenance. |
| SciPy `libgcc_s.1.1`, `libgfortran.5` | GPL-3.0-or-later with GCC Runtime Library Exception 3.1, according to the installed SciPy wheel notice. Identify corresponding compiler-runtime source/build revision; the exception does not remove obligations for distributing the runtime itself. |
| SciPy `libquadmath.0` | LGPL-2.1-or-later according to SciPy's wheel notice. Provide complete applicable LGPL text, corresponding source and practical ability to modify/replace/relink the library as required by the chosen method. |
| scikit-learn `libomp` | LLVM OpenMP runtime (LLVM uses Apache-2.0 with LLVM exception; historical releases had different terms). Actual binary was identified; exact upstream build revision and associated notice need confirmation before redistribution. |
| BLAS/LAPACK and wheel internals | NumPy/SciPy wheel notices identify OpenBLAS/LAPACK and associated terms; current freeze has no separate OpenBLAS dylib. Preserve all wheel notices; confirm exact compiled provider and source if distributing native binaries. |

The local app already includes the seven classifier wheels' notices plus the BAMA notice. That is **not** a complete binary distribution license package: it did not cover all collected Python dependencies, Python runtime libraries or native-source obligations. The root GPL text is included in new local builds. Do not publish this app binary as a GitHub Release or DMG yet.

## Model catalog (separate user download)

All eight exact recommended GGUF tags were checked against the public Ollama registry manifests on 2026-12-28; each license blob's SHA-256 matched its manifest digest. Each contained Apache License 2.0. No Gemma-specific prohibited-use or noncommercial terms were found in those license layers. This is a snapshot of the exact checked tags; registry tags and license layers can change.

| Model tags | License at review |
| --- | --- |
| `gemma4:31b-it-q4_K_M`, `gemma4:26b-a4b-it-q4_K_M`, `gemma4:e4b-it-q4_K_M`, `gemma4:e2b-it-q4_K_M` | Apache-2.0; license digest prefix `7339fa418c9ad3e8e` |
| `gemma4:12b-it-q4_K_M` | Apache-2.0; license digest prefix `0d542e0c8804e39aa` |
| `qwen3.5:27b-q4_K_M`, `qwen3.5:4b-q4_K_M`, `qwen3.5:2b-q4_K_M` | Apache-2.0; license digest prefix `50cbab8a892c5f299` |

See the [Gemma catalog](https://ollama.com/library/gemma4) and [Qwen catalog](https://ollama.com/library/qwen3.5). Model weights and experimental models are not redistributed. A custom model can have different terms; review the exact installed model's license before use or redistribution. The GPL project license does not relicense third-party weights.

## Release checklist

Source-only publication and packaged binary redistribution are different steps. Before publishing a binary:

- [ ] Freeze in a clean, pinned production environment; exclude test/lint dependencies that do not belong in the app. Inspect the actual freeze again, including vendored modules and every native dependency. Record versions, origin and hashes in a release-specific manifest/SBOM.
- [ ] Include complete applicable licenses and notices, including the native runtime and vendored components; check each against the actual artifact (not just package metadata).
- [ ] Provide the precise corresponding source and build scripts for the GPL-covered binary and bundled GPL/LGPL runtime components; retain the exact upstream revisions/patches and a compliant retrievable source offer alongside the download. See [GPLv3 §6](https://www.gnu.org/licenses/gpl-3.0.html#section6), [GCC exception](https://www.gnu.org/licenses/gcc-exception-3.1.html), and [LGPLv2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html). Verify the ability to rebuild/replace LGPL components with the chosen packaging/signing mechanism and applicable installation-information requirements. Generic links to moving upstream branches alone are insufficient evidence of corresponding source.
- [ ] Do not bundle Ollama or model weights unless separately reviewing each exact release and its redistribution terms.
- [ ] Validate installation on a fresh Mac, with independent document tests and signing/notarization. The private supervised beta is not a redistributable release.

For the source-only repository, preserve the project GPL text and existing third-party notices, exclude `dist/`, `.venv/`, model data and private files, and check Git identity before the first commit.
