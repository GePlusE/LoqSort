"""An actual child-process interruption on synthetic files, never a user store."""

import os
from pathlib import Path
import subprocess
import sys
import time

from conftest import office_bytes, TEXT
from loqsort.storage import Store


def test_forced_interruption_and_reopen(tmp_path):
    root = tmp_path / "Archive"
    inbox = tmp_path / "Inbox"
    private = tmp_path / "State"
    target = root / "Telekom"
    target.mkdir(parents=True)
    inbox.mkdir()
    contents = {}
    for i in range(2):
        p = inbox / f"Telekom__{i}.docx"
        contents[p] = office_bytes(lines=[*TEXT, f"Fiktives Dokument {i}"])
        p.write_bytes(contents[p])
        old = time.time() - 10
        os.utime(p, (old, old))
    s = Store(private)
    s.configure(
        dict(
            archive=str(root),
            inbox=str(inbox),
            enabled=True,
            dryRun=False,
            reviewOnly=False,
            keepOriginalOnPrefix=True,
        )
    )
    s.close()
    # Abort at the precise journaled atomic-rename boundary, after the rename
    # succeeded but before SQLite marks it complete. Child never opens real data.
    script = """
import os,sys
from pathlib import Path
from loqsort.storage import Store
from loqsort import workflow,files
s=Store(Path(sys.argv[1]))
rename=files.exclusive_rename
def killed(*args):
    rename(*args)
    os._exit(79)
files.exclusive_rename=killed
workflow.scan(s,True,lambda _:None,lambda *_:{})
"""
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    child = subprocess.run(
        [sys.executable, "-c", script, str(private)], env=env, capture_output=True, timeout=20
    )
    assert child.returncode == 79
    s = Store(private)
    try:
        # Exactly one completed move is recovered; second is untouched.
        assert len(list(target.iterdir())) == 1
        moved = next(iter(target.iterdir()))
        original = inbox / moved.name
        assert moved.read_bytes() == contents[original] and not original.exists()
        remaining = next(p for p in contents if p != original)
        assert remaining.read_bytes() == contents[remaining]
        event = next(e for e in s.state()["history"] if e["canUndo"])
        s.undo(event["id"])
        assert all(p.read_bytes() == data for p, data in contents.items())
        assert not list(target.iterdir())
        from loqsort.workflow import scan

        totals = scan(s, True, lambda _: None, lambda *_: {})
        assert totals["filed"] == 1 and totals["skipped"] == 1
        assert original.read_bytes() == contents[original]
    finally:
        s.close()
