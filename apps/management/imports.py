import hashlib
import os
from tempfile import NamedTemporaryFile
from uuid import uuid4

from apps.management.registry import now, transaction, verify_project
from packages.compiler.ingest import Limits, import_archive, import_file, relative_path
from packages.compiler.odi_import import ODI_BYTES, import_odi


def import_source(database_path, root, project, actor, project_codes, kind, filename, stream, limits=None):
    if kind not in {"ddl_export", "odi_export", "document"}:
        raise ValueError("IMPORT_KIND_INVALID")
    if limits is None:
        limits = Limits(file=64 * 1024 * 1024) if kind == "odi_export" else Limits()
    filename = relative_path(filename)
    if "/" in filename:
        raise ValueError("IMPORT_NAME_INVALID")
    extension = filename.rsplit(".", 1)[-1].lower()
    root.mkdir(parents=True, exist_ok=True)
    receipt = str(uuid4())
    stored = root / receipt
    timestamp = now()
    with transaction(database_path) as database:
        verify_project(database, project, project_codes)
    maximum = ODI_BYTES if kind == "odi_export" else limits.archive
    size, hasher = 0, hashlib.sha256()
    with NamedTemporaryFile(dir=root, delete=False) as quarantine:
        temporary = quarantine.name
        try:
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > maximum:
                    raise ValueError("IMPORT_RESOURCE_LIMIT")
                hasher.update(block)
                quarantine.write(block)
            quarantine.flush()
            os.fsync(quarantine.fileno())
        except BaseException:
            quarantine.close()
            os.unlink(temporary)
            raise
    checksum = hasher.hexdigest()
    try:
        try:
            with open(temporary, "rb") as source:
                if kind == "odi_export":
                    files = import_odi(source, filename)
                else:
                    files = (import_archive(source, limits, kind=kind) if extension == "zip"
                             else (import_file(source, filename, limits, kind=kind),))
            if not any(file.text is not None for file in files):
                raise ValueError("IMPORT_EMPTY")
        except ValueError:
            with transaction(database_path) as database:
                database.execute(
                    "INSERT INTO import_receipt VALUES (?,?,?,?,?,?,'REJECTED',?,?,?,?)",
                    (receipt, project, kind, filename, checksum, size, actor, timestamp, actor, timestamp),
                )
            raise ValueError("IMPORT_REJECTED") from None
        os.replace(temporary, stored)
        try:
            with transaction(database_path) as database:
                database.execute(
                    "INSERT INTO import_receipt VALUES (?,?,?,?,?,?,'VALIDATED',?,?,?,?)",
                    (receipt, project, kind, filename, checksum, size, actor, timestamp, actor, timestamp),
                )
        except BaseException:
            stored.unlink(missing_ok=True)
            raise
        return receipt, files
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
