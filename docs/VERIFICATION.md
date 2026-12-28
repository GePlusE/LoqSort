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
