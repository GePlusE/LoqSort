# Beta verification

A clean macOS build was checked with Python 3.11, Swift 6.2 and a locally installed Gemma GGUF model. All document fixtures in these checks are fictional and the application journals are disposable.

| Check | Result |
| --- | ---: |
| Python source tests | 210 passed |
| Frozen engine and local reader/model integration | 4 passed |
| Swift tests | 3 passed |
| Application fixture self-test | 45 passed |
| Light, dark and compact fixture layout checks | 48 passed |
| Synthetic deterministic evaluation | 40 documents; 28 correct previews, 12 Review, zero incorrect previews |

The final branding build retains the identical tested reader and frozen engine; UI checks were rerun with the selected icon and accent. Code formatting and lint checks pass. The local bundle signature verifies. A transient reader failure in an overlapping build/test run did not recur in the sequential rerun; the packaged tests and snapshot checks should run separately.

These regression checks are not a claim of accuracy on personal documents, or readiness for unattended use. Fresh-machine installation, distribution signing/notarization and independent prospective document validation remain release gates. The actual archive and personal benchmark material are not part of this source repository.

## Optional iCloud Drive folders (2026-12-28)

- 219 Python source tests passed, including nine synthetic iCloud tests; four pre-existing optional packaged tests skipped in the source run.
- Four existing packaged integration tests passed with the local Gemma runtime and fictional documents. An additional packaged test passed against the installed app using a fake home directory and simulated iCloud Drive paths: default denial, explicit Inbox consent, safe review defaults and persistence.
- Three Swift tests, 45 app fixture self-tests, 48 synthetic light/dark/compact snapshots and layout checks passed. No live personal iCloud folder was accessed by these tests.
- The developer API for dataless-file materialization (Apple TN3150) and per-entry flags prevent LoqSort's own automatic hydration; the separate macOS/iCloud sync service is outside the app's control. The synthetic tests do not establish the behavior of a live iCloud provider; confirm the user's selected folders in Health Check and start with a dry run and backups.

## Foreground window activation (2026-12-28)

- UI-only build: the signed Python engine and PDF reader were byte-identical to the tested iCloud-release build. No processing or storage logic changed.
- 53 fixture self-tests passed, including regular macOS activation, actual key-window focus and the LoqSort menu, minimizing/restoring, closing back to accessory mode without quitting, and reopening as a regular app. Third-party AltTab preferences remain outside the application's control.
- The installed app was registered at the original path and observed launching with regular activation when its window opened.

## Single progress counter (2026-12-28)

- 56 app fixture checks passed, including full and compact progress formatting and idle reset. Settings busy snapshots in light/dark show exactly one count and the actual operation name; targeted grid/layout checks passed. The original signed engine and reader are byte-identical to the previous install.

## Review responsiveness and optional automatic filing (2026-12-28)

- 241 Python source tests, two targeted frozen-bundle tests, six Swift tests, 69 application fixture checks, and eight layout checks passed. Six optional packaged tests were skipped during the source-only run. Light and dark Settings and onboarding snapshots were also inspected.
- Three synthetic review runs on an initial set of 150 fictional DOCX documents, 68 folders and 1,000 encrypted reference examples: median time for approval and refreshed state decreased from 3.335 s to 1.480 s; median inbox scan with refreshed state decreased from 4.181 s to 1.773 s. The improved pass used the remaining 147 documents and 1,003 references after three synthetic approvals. These are local engine timings, not human interaction timings or measurements on personal PDFs. File identity, duplicate checks and learning validation remain in place.
- First setup still enables dry run and manual review. Explicitly enabling automatic filing in Settings requires confirmation; opted-in iCloud folders no longer force manual review indefinitely. The synthetic tests do not establish behavior on live iCloud-synced files. Keep backups and check filing outcomes before unattended use.

## Automatic and manual filing breakdown (2026-12-29)

- The Statistics view uses existing local journal counters to show net automatic and manual filings, with a separate unknown category for older untracked events. Restored moves do not contribute to the ring.
- Eleven statistics tests and six Swift tests passed, including a mixed automatic/manual/legacy journal and Undo. The fixture self-test and eleven light, dark and compact layout checks passed; the snapshots cover empty, mixed, all-manual and all-automatic states.
- This UI-only build retains the previous signed engine and reader byte-for-byte. No personal archive or application journal was opened for testing.
