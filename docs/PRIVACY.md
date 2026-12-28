# Privacy, storage and limitations

## Data flow

The app accesses the Inbox and archive selected during setup. PDF text and on-device Apple Vision OCR are read in memory by a helper; Office files are parsed locally. Text is submitted only to a private Ollama instance bound to numeric loopback. The engine verifies local GGUF weights, rejects cloud/remote aliases, restricts the inference process's outbound networking and writes, and uses an isolated runtime. OCR text, prompts, and raw model responses are not stored by LoqSort.

The app still needs local filing metadata. The journal and settings live under `~/Library/Application Support/LoqSort` by default (or an explicitly supplied `LOQSORT_HOME`). Sensitive locators are encrypted with an on-device key; selected metadata and visible audit labels are masked where appropriate. The local process can access exact paths for filing and Undo. History search uses the filenames and parent folder recovered from existing encrypted locators in memory only; search terms are not saved, and displayed audit labels remain masked. Show in Finder checks the recorded folder and file identity and contents locally before revealing a still-available filed document; it does not open the document or move it. Missing, changed or undownloaded files are not returned as verified locations. The classifier reference stores keyed feature data derived from approved local examples, not the original text. Its reference can be rebuilt or forgotten in Settings. Archive statistics records only numeric aggregate results and is computed on demand from attributes without reading document text.

Local storage is not a substitute for device security. A user or process with access to the files and key can access local records. Use FileVault and limit other software's access to sensitive folders. Back up originals. LoqSort is not a secure document deletion or anonymization application.

## Online actions

Opening Ollama's download page, fetching model weights and checking the latest version require explicit user action. These connections expose ordinary network metadata to their respective services. They do not include document text or archive contents. Compatible model weights and their licenses are the user's responsibility.

## Filing limits

- Only PDFs, DOCX and XLSX are supported. Encrypted, oversized or unreadable files remain for manual handling. Documents larger than 128 MiB exceed the reader's limit.
- Network-mounted and known cloud-provider locations are rejected by default. You may explicitly allow iCloud Drive for each selected Inbox or archive root; other known cloud providers remain blocked. Apple can independently sync contents and moves in those folders. LoqSort prevents automatic materialization of dataless placeholders using the macOS I/O policy, and checks file/directory flags; use Finder to keep documents downloaded. Manual review is enabled at first setup, including iCloud-enabled setups. Users can explicitly choose automatic filing in Settings after acknowledging that Apple may sync incorrect moves. All file integrity, duplicate and eligible-proposal checks still apply. A separate sync or backup service configured by the user is outside LoqSort's control. The local journal and model weights still require local storage.
- Destinations are first-level archive folders. Moves must stay on the same local volume. Duplicate checks compare supported equal-sized documents in eligible locations, not arbitrary nested archives.
- Model output can be wrong or incomplete. Deterministic checks reduce risk but do not guarantee a correct issuer, filename or destination. Labelled or fallback dates are distinguished; the fallback is not a verified issue date.
- The suggested folder list and confirmation/correction statistics are not independently validated ground truth. Explicit filename-prefix routing is separately reported. Unmeasured, restored/previewed, and unattended decisions must not be interpreted as verified accuracy.
- Undo requires the destination contents and identity to remain unchanged, and the original Inbox name to be available. The app does not remove a folder created during a filing on Undo or crash recovery.

The current beta is intended for supervised local use; review each filing and retain a backup. Independent new-document validation and a distribution security review are still outstanding.
