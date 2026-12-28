"""Darwin statfs64 local-volume check. File-provider roots may hydrate or sync a document."""

from contextlib import contextmanager
import ctypes
import stat
import os
from pathlib import Path

from .privacy import Problem


class StatFS(ctypes.Structure):
    _fields_ = [
        ("block_size", ctypes.c_uint32),
        ("io_size", ctypes.c_int32),
        ("counts", ctypes.c_uint64 * 5),
        ("fsid", ctypes.c_int32 * 2),
        ("owner", ctypes.c_uint32),
        ("type", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("subtype", ctypes.c_uint32),
        ("names", ctypes.c_char * (16 + 1024 + 1024)),
        ("extra", ctypes.c_uint32 * 8),
    ]


def local_folder(path, fd):
    home = Path.home() / "Library"
    if any(
        root == path or root in path.parents
        for root in (home / "CloudStorage", home / "Mobile Documents")
    ):
        raise Problem("Choose an on-device folder outside cloud storage.")
    volume = StatFS()
    if ctypes.CDLL(None).fstatfs64(fd, ctypes.byref(volume)) or not volume.flags & 0x1000:
        raise Problem("Choose a folder on a locally mounted disk.")
    if os.fstat(fd).st_flags & 0x40000000:
        raise Problem("Choose a fully downloaded local folder.")


@contextmanager
def local_blob(path):
    """Open an installed model artifact without hydrating a cloud placeholder."""
    resolved = path.resolve(strict=True)
    with os.fdopen(os.open(resolved, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise Problem("Model weights must be regular local files.")
        local_folder(resolved, file.fileno())
        yield file
