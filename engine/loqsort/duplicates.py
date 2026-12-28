"""Look for byte-identical peers in the Inbox and eligible first-level filing folders."""

import os
from pathlib import Path
import stat

from .files import content_digest, directory, node
from .privacy import Problem, identity
from .storage import EXTENSIONS


def duplicate_reason(store, source, stamp, digest):
    original = source.lstat()
    if identity(original) != stamp:
        raise Problem("The document changed. Scan again.")
    root = Path(store.config["archive"])
    for folder in [source.parent, *(root / name for name in store.folders())]:
        with directory(folder) as fd, os.scandir(fd) as entries:
            for entry in entries:
                path = folder / entry.name
                if (
                    path == source
                    or entry.name.startswith(".")
                    or path.suffix.lower() not in EXTENSIONS
                ):
                    continue
                try:
                    peer = entry.stat(follow_symlinks=False)
                    if not stat.S_ISREG(peer.st_mode) or peer.st_size != original.st_size:
                        continue
                    if node(peer) == node(original):
                        return "Another filename refers to the same file. Review both names."
                    if content_digest(path, identity(peer)) == digest:
                        return "A byte-identical copy exists. Both documents have been kept."
                except FileNotFoundError:
                    raise Problem("The duplicate check changed. Scan again.")
    return ""
