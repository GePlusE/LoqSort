"""Darwin statfs64 local-volume check. File-provider roots may hydrate or sync a document."""

from contextlib import contextmanager
from contextvars import ContextVar
import ctypes
import stat
import os
from pathlib import Path

from .privacy import Problem

# Apple's TN3150 (macOS dataless files). Process-local policy; no change to
# Finder or iCloud settings. Fail closed if the OS cannot disable hydration.
SF_DATALESS = 0x40000000
IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES = 3
IOPOL_SCOPE_PROCESS = 0
IOPOL_MATERIALIZE_DATALESS_FILES_OFF = 1
_cloud_roots = ContextVar("filing_icloud_roots", default=())
_cloud_denied = ContextVar("filing_icloud_denied_roots", default=())


def prevent_materialization():
    lib = ctypes.CDLL(None, use_errno=True)
    if (
        lib.setiopolicy_np(
            IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES,
            IOPOL_SCOPE_PROCESS,
            IOPOL_MATERIALIZE_DATALESS_FILES_OFF,
        )
        != 0
        or lib.getiopolicy_np(IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES, IOPOL_SCOPE_PROCESS)
        != IOPOL_MATERIALIZE_DATALESS_FILES_OFF
    ):
        raise Problem("This Mac cannot prevent automatic cloud downloads. Filing is blocked.")


def cloud_locations():
    library = Path.home() / "Library"
    return library / "Mobile Documents" / "com~apple~CloudDocs", (
        library / "CloudStorage",
        library / "Mobile Documents",
    )


def contains(root, path):
    return root == path or root in path.parents


@contextmanager
def filing_scope(config):
    # Only the two confirmed filing roots may permit iCloud, never arbitrary
    # cloud paths, model weights, or the application's local journal.
    icloud, _ = cloud_locations()
    roots = []
    denied = []
    for key, flag in (("inbox", "allowSyncedInbox"), ("archive", "allowSyncedArchive")):
        path = Path(config[key])
        if path.is_absolute() and ".." not in path.parts and contains(icloud, path):
            (roots if config.get(flag) is True else denied).append(path)
    token = _cloud_roots.set(tuple(roots))
    denial = _cloud_denied.set(tuple(denied))
    try:
        yield
    finally:
        _cloud_denied.reset(denial)
        _cloud_roots.reset(token)


def guard_cloud_path(path, *, allow_icloud=True):
    icloud, providers = cloud_locations()
    if not any(contains(root, path) for root in providers):
        return
    if (
        allow_icloud
        and contains(icloud, path)
        and any(contains(root, path) for root in _cloud_roots.get())
        and not any(contains(root, path) for root in _cloud_denied.get())
    ):
        return
    if allow_icloud and contains(icloud, path):
        raise Problem("Allow this iCloud folder explicitly, then keep it downloaded in Finder.")
    raise Problem("Choose an on-device folder outside cloud storage.")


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


def local_folder(path, fd, *, allow_icloud=True):
    guard_cloud_path(path, allow_icloud=allow_icloud)
    volume = StatFS()
    if ctypes.CDLL(None).fstatfs64(fd, ctypes.byref(volume)) or not volume.flags & 0x1000:
        raise Problem("Choose a folder on a locally mounted disk.")
    if os.fstat(fd).st_flags & SF_DATALESS:
        raise Problem("Choose a fully downloaded local folder.")


@contextmanager
def local_blob(path):
    """Open an installed model artifact without hydrating a cloud placeholder."""
    prevent_materialization()
    resolved = path.resolve(strict=True)
    guard_cloud_path(resolved, allow_icloud=False)
    if resolved.lstat().st_flags & SF_DATALESS:
        raise Problem("Model weights must be fully downloaded on this Mac.")
    with os.fdopen(os.open(resolved, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise Problem("Model weights must be regular local files.")
        local_folder(resolved, file.fileno(), allow_icloud=False)
        yield file
