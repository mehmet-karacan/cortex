"""Büyük ODI exportlarını diske dosya yolları açmadan ve akışlı olarak alır."""
import hashlib
import io
import stat
import zipfile
from pathlib import PurePosixPath

from packages.compiler.ingest import SIGNATURE, SourceFile, file_status, relative_path
from packages.compiler.odi import sanitize_stream


ODI_BYTES = 2 * 1024**3


class CheckedStream:
    def __init__(self, stream):
        self.stream = stream
        self.size = 0
        self.digest = hashlib.sha256()

    def read(self, size):
        block = self.stream.read(size)
        self.size += len(block)
        if self.size > ODI_BYTES:
            raise ValueError("ODI_RESOURCE_LIMIT")
        self.digest.update(block)
        return block


def _xml(stream, name):
    checked = CheckedStream(stream)
    text = sanitize_stream(checked, only_11g=True)
    if file_status(name) or SIGNATURE.search(text):
        raise ValueError("IMPORT_REJECTED")
    return SourceFile(name, checked.digest.hexdigest(), text, "ACCEPTED")


def import_odi(stream, filename):
    extension = PurePosixPath(filename).suffix.lower()
    if extension == ".xml":
        return (_xml(stream, filename),)
    if extension == ".7z":
        return _7z(stream)
    if extension != ".zip":
        raise ValueError("IMPORT_KIND_INVALID")
    try:
        with zipfile.ZipFile(stream) as archive:
            files = []
            seen = set()
            for entry in archive.infolist():
                name = relative_path(entry.orig_filename.removesuffix("/") if entry.is_dir() else entry.orig_filename)
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if len(seen) >= 1000 or name.casefold() in seen or mode not in (
                    0, stat.S_IFDIR if entry.is_dir() else stat.S_IFREG,
                ):
                    raise ValueError("ARCHIVE_MEMBER_REJECTED")
                seen.add(name.casefold())
                if not entry.is_dir():
                    if PurePosixPath(name).suffix.lower() != ".xml" or entry.file_size > ODI_BYTES:
                        raise ValueError("ARCHIVE_MEMBER_REJECTED")
                    files.append(entry)
            if len(files) != 1:
                raise ValueError("ODI_XML_REQUIRED")
            with archive.open(files[0]) as source:
                return (_xml(source, files[0].orig_filename),)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as error:
        raise ValueError("ARCHIVE_REJECTED") from error


def _7z(stream):
    from packages.compiler.odi_sevenzip import open_odi_member
    with open_odi_member(stream, ODI_BYTES) as (source, name):
        return (_xml(source, name),)
