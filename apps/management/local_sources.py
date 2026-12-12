"""Worker işletim sistemi izinleriyle sınırlandırılmış yerel klasör edinimi."""

import os
import stat
import unicodedata
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from pathlib import Path

from packages.compiler.ingest import EXCLUDED_DIRS, Limits, SourceFile, digest, file_status, inspect, relative_path


ROOTS_ENV = "CORTEX_LOCAL_SOURCE_ROOTS"
EXCLUDED_NAMES = {".netrc", "_netrc", ".npmrc", ".pypirc", "credentials", "passwd", "shadow"}
IGNORED = EXCLUDED_NAMES | EXCLUDED_DIRS
REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def _validate_entry(info, expected):
    if getattr(info, "st_file_attributes", 0) & REPARSE or not expected(info.st_mode):
        raise ValueError("FOLDER_ENTRY_REJECTED")
    if expected == stat.S_ISREG and info.st_nlink != 1:
        raise ValueError("FOLDER_ENTRY_REJECTED")


def _safe_path(value):
    if not isinstance(value, str) or not value or len(value) > 1024 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("FOLDER_PATH_INVALID")
    path = Path(value)
    if (not path.is_absolute() or path == path.parent or path.drive.startswith("\\\\")
            or ".." in path.parts or any(":" in part for part in path.parts[1:])):
        raise ValueError("FOLDER_PATH_INVALID")
    relative_path("/".join(path.parts[1:]))
    return path


def _ignored(name):
    name = unicodedata.normalize("NFKC", name).casefold()
    return name.startswith(".") or name in IGNORED


def _folder_policy(value, workspace, project_code):
    folder = _safe_path(value)
    roots = os.environ.get(f"{ROOTS_ENV}_{project_code.upper()}", "")
    if not roots:
        raise ValueError("FOLDER_ROOTS_REQUIRED")
    allowed = [_safe_path(root) for root in roots.split(os.pathsep)]
    local = os.environ.get("LOCALAPPDATA")
    protected = [Path(workspace).absolute(), Path(__file__).resolve().parents[2]]
    if local and Path(local).is_absolute():
        protected.append(Path(local) / "cortex")
    home = Path.home()
    if (folder == home or any(folder.is_relative_to(area) for area in protected)
            or not any(folder.is_relative_to(root) and not any(_ignored(part) for part in (root.name, *folder.relative_to(root).parts))
                       for root in allowed)):
        raise ValueError("FOLDER_OUTSIDE_ROOTS")
    return folder, set(protected)


if os.name == "nt":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _create_file = _kernel.CreateFileW
    _create_file.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                            wintypes.DWORD, wintypes.HANDLE)
    _create_file.restype = wintypes.HANDLE
    _reopen_file = _kernel.ReOpenFile
    _reopen_file.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD)
    _reopen_file.restype = wintypes.HANDLE
    _close_handle = _kernel.CloseHandle
    _close_handle.argtypes = (wintypes.HANDLE,)
    _close_handle.restype = wintypes.BOOL
    _invalid_handle = ctypes.c_void_p(-1).value
    _share_read = 1
    _read_attributes = 0x80
    _read_contents = 0x80000000
    _open_existing = 3
    _open_reparse_point = 0x00200000
    _directory_access = 0x02000000

    @contextmanager
    def _windows_handle(path, access, expected):
        # Do not follow any reparse point. No delete sharing pins every opened ancestor.
        handle = _create_file(str(path), access, _share_read, None, _open_existing,
                              _directory_access | _open_reparse_point, None)
        if handle == _invalid_handle:
            raise OSError(ctypes.get_last_error())
        try:
            _validate_entry(path.lstat(), expected)
            yield handle
        finally:
            _close_handle(handle)

    @contextmanager
    def _directory(path, parent=None, name=None):
        with _windows_handle(path, _read_attributes, stat.S_ISDIR):
            yield path

    @contextmanager
    def _file(path, parent, name):
        with _windows_handle(path, _read_contents, stat.S_ISREG) as handle:
            # The descriptor owns its handle and closes it independently.
            copied = _reopen_file(handle, _read_contents, _share_read, _open_reparse_point)
            if copied == _invalid_handle:
                raise OSError(ctypes.get_last_error())
            try:
                fd = msvcrt.open_osfhandle(copied, os.O_RDONLY | os.O_BINARY)
            except OSError:
                _close_handle(copied)
                raise
            with os.fdopen(fd, "rb") as stream:
                yield stream
else:
    @contextmanager
    def _directory(path, parent=None, name=None):
        fd = os.open(name if name is not None else path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        try:
            yield fd
        finally:
            os.close(fd)

    @contextmanager
    def _file(path, parent, name):
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            yield stream


@contextmanager
def _open_folder(value, workspace, project_code):
    folder, protected = _folder_policy(value, workspace, project_code)
    try:
        with ExitStack() as directories:
            path = Path(folder.anchor)
            handle = directories.enter_context(_directory(path))
            for part in folder.parts[1:]:
                path /= part
                handle = directories.enter_context(_directory(path, handle, part))
            yield folder, handle, protected
    except OSError:
        raise ValueError("FOLDER_UNREADABLE") from None


def check_folder(value, workspace, project_code):
    with _open_folder(value, workspace, project_code) as (folder, handle, _):
        with os.scandir(handle) as entries:
            next(entries, None)
        return folder


def import_folder(value, workspace, project_code, limits=Limits(), *, stopped=None):
    # Bound both raw input and the serialized snapshot; nested archives are not expanded here.
    limits = replace(limits, total=min(limits.total, 128 * 1024 * 1024))
    files, keys, count, total = [], set(), 0, 0

    def visit(folder, handle, base, protected):
        nonlocal count, total
        with os.scandir(handle) as entries:
            for entry in entries:
                if stopped is not None and stopped.is_set():
                    raise ValueError("SOURCE_ACQUISITION_CANCELLED")
                count += 1
                if count > limits.entries:
                    raise ValueError("FOLDER_RESOURCE_LIMIT")
                if _ignored(entry.name):
                    continue
                child = folder / entry.name
                if child in protected:
                    continue
                path = relative_path(base + entry.name)
                # Windows scandir metadata omits the file index and hard-link count.
                info = child.lstat() if os.name == "nt" else entry.stat(follow_symlinks=False)
                key = path.casefold()
                if key in keys:
                    raise ValueError("FOLDER_PATH_COLLISION")
                keys.add(key)
                if stat.S_ISDIR(info.st_mode):
                    _validate_entry(info, stat.S_ISDIR)
                    with _directory(child, handle, entry.name) as nested:
                        visit(child, nested, path + "/", protected)
                    continue
                _validate_entry(info, stat.S_ISREG)
                status = file_status(path)
                if status == "SECRET_EXCLUDED":
                    continue
                if status:
                    files.append(SourceFile(path, digest(path.encode()), None, status))
                    continue
                if info.st_size > limits.file or total + info.st_size > limits.total:
                    raise ValueError("FOLDER_RESOURCE_LIMIT")
                with _file(child, handle, entry.name) as stream:
                    opened = os.fstat(stream.fileno())
                    _validate_entry(opened, stat.S_ISREG)
                    if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                        raise ValueError("FOLDER_ENTRY_CHANGED")
                    data = stream.read(min(limits.file, limits.total - total) + 1)
                    closed = os.fstat(stream.fileno())
                    if closed.st_mtime_ns != opened.st_mtime_ns or len(data) != opened.st_size:
                        raise ValueError("FOLDER_ENTRY_CHANGED")
                total += len(data)
                files.append(inspect(path, data, limits))

    with _open_folder(value, workspace, project_code) as (folder, handle, protected):
        visit(folder, handle, "", protected)
    if not files:
        raise ValueError("FOLDER_EMPTY")
    return tuple(sorted(files, key=lambda file: file.path))
