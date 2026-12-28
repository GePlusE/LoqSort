"""Pinned local filesystem operations for proposals, exclusive moves and recovery."""

import contextlib
import ctypes
import errno
import fcntl
import hashlib
import os
from pathlib import Path
import stat

from .privacy import Problem, identity
from .volumes import SF_DATALESS, guard_cloud_path, local_folder, prevent_materialization

CHANGED = "The document or folder changed. Scan the Inbox again."


@contextlib.contextmanager
def directory(path):
    # Pin each ancestor. A Finder folder replaced by a symlink cannot redirect a move.
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise Problem("An archive location is invalid.")
    guard_cloud_path(path)
    prevent_materialization()
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            before = os.stat(part, dir_fd=fd, follow_symlinks=False)
            if before.st_flags & SF_DATALESS:
                raise Problem("Keep this folder downloaded in Finder before scanning.")
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
            if os.fstat(fd).st_flags & SF_DATALESS:
                raise Problem("Keep this folder downloaded in Finder before scanning.")
        local_folder(path, fd)
        yield fd
    finally:
        os.close(fd)


def fingerprint(path):
    try:
        with directory(path.parent) as parent:
            st = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            return identity(st) if stat.S_ISREG(st.st_mode) else None
    except (OSError, Problem):
        return None


def node(st):
    return f"{st.st_dev}:{st.st_ino}"


def folder_id(path):
    with directory(path) as fd:
        return node(os.fstat(fd))


def absent(path):
    with directory(path.parent) as parent:
        try:
            os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return True
        return False


@contextlib.contextmanager
def opened(parent, name, stamp):
    st = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if st.st_flags & SF_DATALESS:
        raise Problem("Download this document in Finder before scanning again.")
    if not stat.S_ISREG(st.st_mode) or identity(st) != stamp:
        raise Problem(CHANGED)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=parent), "rb") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current = os.fstat(f.fileno())
        if (
            identity(current) != stamp
            or st.st_ctime_ns != current.st_ctime_ns
            or current.st_flags & SF_DATALESS
        ):
            raise Problem(CHANGED)
        yield f


def stable_read(f, stamp, *, capture=False):
    before = os.fstat(f.fileno())
    if identity(before) != stamp or before.st_flags & SF_DATALESS:
        raise Problem(CHANGED)
    f.seek(0)
    if capture:
        if before.st_size > 128 * 1024**2:
            raise Problem("This file exceeds the 128 MB reading limit.")
        data = f.read(before.st_size + 1)
        if len(data) != before.st_size:
            raise Problem(CHANGED)
        digest = hashlib.sha256(data).hexdigest()
    else:
        data = None
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
        digest = h.hexdigest()
    after = os.fstat(f.fileno())
    if (
        identity(after) != stamp
        or before.st_ctime_ns != after.st_ctime_ns
        or after.st_flags & SF_DATALESS
    ):
        raise Problem(CHANGED)
    return data, digest, after


def snapshot(path, stamp):
    with directory(path.parent) as parent, opened(parent, path.name, stamp) as f:
        data, digest, info = stable_read(f, stamp, capture=True)
        return data, digest, info, node(os.fstat(parent))


def content_digest(path, stamp):
    with directory(path.parent) as parent, opened(parent, path.name, stamp) as f:
        return stable_read(f, stamp)[1]


def exclusive_rename(src, name, dst, target):
    rename = ctypes.CDLL(None, use_errno=True).renameatx_np
    if rename(src, os.fsencode(name), dst, os.fsencode(target), 4):  # RENAME_EXCL
        code = ctypes.get_errno()
        if code == errno.EEXIST:
            raise Problem("A file already uses the destination name.")
        if code == errno.EXDEV:
            raise Problem("Atomic filing requires both folders on the same local volume.")
        raise Problem("Finder permissions or the destination prevented the move.")


def verified_move(source, dest, stamp, digest, parents, *, dry_run, prepare):
    if not digest:
        raise Problem("This proposal needs a fresh scan to verify its contents.")
    with (
        directory(source.parent) as src,
        directory(dest.parent) as dst,
        opened(src, source.name, stamp) as f,
    ):
        bound = node(os.fstat(src)), node(os.fstat(dst))
        if bound != parents:
            raise Problem(CHANGED)
        if os.fstat(src).st_dev != os.fstat(dst).st_dev:
            raise Problem("Atomic filing requires both folders on the same local volume.")
        if not absent(dest):
            raise Problem("A file already uses the destination name.")
        prepare()
        _, actual, checked = stable_read(f, stamp)
        if actual != digest or (folder_id(source.parent), folder_id(dest.parent)) != bound:
            raise Problem(CHANGED)
        named = os.stat(source.name, dir_fd=src, follow_symlinks=False)
        if identity(named) != stamp or named.st_ctime_ns != checked.st_ctime_ns:
            raise Problem(CHANGED)
        if dry_run:
            return
        exclusive_rename(src, source.name, dst, dest.name)
        os.fsync(dst)
        os.fsync(src)
        if (folder_id(source.parent), folder_id(dest.parent)) != bound or fingerprint(
            dest
        ) != stamp:
            raise Problem("The move needs inspection in Finder.")
        if stable_read(f, stamp)[1] != digest:
            raise Problem("The document changed during the move. Check both Finder folders.")


def verified_new_folder(source, root, name, stamp, digest, parents, *, dry_run):
    """Check a planned absent direct folder, or create it exclusively under a pinned root.

    Stage the new directory with an unguessable private name and atomically rename
    without replacement. Never remove an existing folder, including after failure.
    """
    from .prefix import name_key, valid_name
    import uuid

    if not valid_name(name) or not digest:
        raise Problem("Choose a valid new first-level archive folder.")

    def require_missing(fd):
        # Each directory enumeration gets its own open file description.
        cursor = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
        try:
            with os.scandir(cursor) as entries:
                if any(name_key(entry.name) == name_key(name) for entry in entries):
                    raise Problem("The proposed new folder already exists. Scan again.")
        finally:
            os.close(cursor)

    with (
        directory(source.parent) as src,
        directory(root) as archive,
        opened(src, source.name, stamp) as f,
    ):
        bound = node(os.fstat(src)), node(os.fstat(archive))
        if bound != parents:
            raise Problem(CHANGED)
        if os.fstat(src).st_dev != os.fstat(archive).st_dev:
            raise Problem("Atomic filing requires both folders on the same local volume.")
        _, actual, checked = stable_read(f, stamp)
        if actual != digest or (folder_id(source.parent), folder_id(root)) != bound:
            raise Problem(CHANGED)
        named = os.stat(source.name, dir_fd=src, follow_symlinks=False)
        if identity(named) != stamp or named.st_ctime_ns != checked.st_ctime_ns:
            raise Problem(CHANGED)
        require_missing(archive)
        if dry_run:
            return None
        staging = ".loqsort-new-" + uuid.uuid4().hex
        os.mkdir(staging, 0o700, dir_fd=archive)
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        # Any interrupted creation may leave an empty directory; never delete one
        # on recovery because a concurrent writer could have placed content in it.
        new = os.open(staging, flags, dir_fd=archive)
        try:
            identity_new = node(os.fstat(new))
            if node(os.stat(staging, dir_fd=archive, follow_symlinks=False)) != identity_new:
                raise Problem(CHANGED)
            if (folder_id(source.parent), folder_id(root)) != bound:
                raise Problem(CHANGED)
            # The exclusive rename also rejects a case-insensitive name collision.
            require_missing(archive)
            exclusive_rename(archive, staging, archive, name)
            os.fsync(archive)
            if node(os.stat(name, dir_fd=archive, follow_symlinks=False)) != identity_new:
                raise Problem(CHANGED)
            if folder_id(root) != bound[1] or folder_id(root / name) != identity_new:
                raise Problem(CHANGED)
            cursor = os.open(".", flags, dir_fd=archive)
            try:
                with os.scandir(cursor) as entries:
                    if sum(name_key(e.name) == name_key(name) for e in entries) != 1:
                        raise Problem("The proposed new folder name is ambiguous. Scan again.")
            finally:
                os.close(cursor)
            return identity_new
        finally:
            os.close(new)
