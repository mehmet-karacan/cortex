"""Tek SQLite dosyasından güncel salt okunur katalog."""
import logging
import os
import re
import shutil
import sqlite3
import stat
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from uuid import uuid4

from packages.contracts import ROOT, manifest_validator, parse_json
from packages.knowledge import _readonly_authorizer, connect_readonly


PROJECT = re.compile(r"[a-z][a-z0-9_-]{0,63}")
SCHEMA = "SELECT type,name,sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY name"
ERRORS = (OSError, ValueError, sqlite3.Error)


@lru_cache(maxsize=1)
def expected_schema():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript((ROOT / "knowledge.sql").read_text(encoding="utf-8"))
        return db.execute(SCHEMA).fetchall()


def _stamp(info):
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("PACKAGE_FILE_INVALID")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def validate_file(path, project, *, check_integrity=True):
    info = path.lstat()
    _stamp(info)
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("PACKAGE_UNCOMMITTED")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute(SCHEMA).fetchall() != expected_schema():
            raise ValueError("PACKAGE_SCHEMA_MISMATCH")
        row = db.execute("SELECT metadata FROM package_info WHERE singleton=1 AND length(metadata)<=1048576").fetchone()
        if row is None or check_integrity and db.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
            raise ValueError("PACKAGE_INTEGRITY_FAILED")
        manifest = parse_json(row[0])
    # Şema doğrulaması için dosyanın kendi içinde hash alanı bulunmaz.
    if not isinstance(manifest, dict) or "artifacts" in manifest:
        raise ValueError("PACKAGE_METADATA_MISMATCH")
    manifest["artifacts"] = {
        "knowledge": {"path": "knowledge.sqlite", "sha256": "0" * 64, "bytes": info.st_size}, "sbom": None,
    }
    if not manifest_validator().is_valid(manifest) or manifest["project_id"] != project:
        raise ValueError("PACKAGE_PROJECT_OR_METADATA_MISMATCH")
    with closing(connect_readonly(path, manifest, project)) as db:
        embedding = manifest["provenance"]["model_profile"]["embedding"]
        expected_models = [(embedding["model_id"], embedding["model_revision"], embedding["dimensions"])] if embedding["enabled"] else []
        if db.execute("SELECT model_alias,deployment_fingerprint,dimensions FROM vector_model").fetchall() != expected_models:
            raise ValueError("PACKAGE_EMBEDDING_MISMATCH")
    manifest.pop("artifacts")
    return manifest


class StandalonePackage:
    def __init__(self, path, project):
        if not PROJECT.fullmatch(project):
            raise ValueError("RUNTIME_CONFIG_INVALID")
        self.path, self.project = path.absolute(), project
        self._directory = TemporaryDirectory(prefix="cortex-mcp-")
        self._lock = Lock()
        self._refresh_lock = Lock()
        self._stop = Event()
        self._watcher = None
        self._current = None
        self._observed = None
        self._retired = []

    def __enter__(self):
        self.refresh()
        self._watcher = Thread(target=self._watch, name="cortex-sqlite-watch", daemon=True)
        self._watcher.start()
        return self

    def __exit__(self, *_exception):
        self._stop.set()
        self._watcher.join()
        self._directory.cleanup()

    def _watch(self):
        while not self._stop.is_set():
            self.refresh()
            self._stop.wait(1)

    def refresh(self):
        with self._refresh_lock:
            self._refresh()

    def _refresh(self):
        for path in self._retired[:]:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                continue
            self._retired.remove(path)
        temporary = None
        try:
            if any(Path(str(self.path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
                raise ValueError("PACKAGE_UNCOMMITTED")
            observed = _stamp(self.path.lstat())
            if observed == self._observed:
                return
            with self.path.open("rb") as source:
                if _stamp(os.fstat(source.fileno())) != observed:
                    return
                temporary = Path(self._directory.name) / f"{uuid4().hex}.sqlite"
                with temporary.open("xb") as target:
                    shutil.copyfileobj(source, target, length=1024 * 1024)
                if _stamp(os.fstat(source.fileno())) != observed or _stamp(self.path.lstat()) != observed:
                    return
            self._observed = observed
            manifest = validate_file(temporary, self.project)
            if _stamp(self.path.lstat()) != observed:
                return
            with self._lock:
                if self._current:
                    self._retired.append(self._current[1])
                self._current = manifest, temporary
                temporary = None
        except ERRORS:
            if temporary is not None and self._observed is not None:
                logging.warning("SQLite değişimi doğrulanamadı. Son sağlıklı dosya korunuyor.")
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def __call__(self):
        with self._lock:
            if self._current is None:
                raise ValueError("PACKAGE_MISSING")
            manifest, path = self._current
            db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
            try:
                db.execute("PRAGMA query_only=ON")
                db.execute("PRAGMA trusted_schema=OFF")
                db.set_authorizer(_readonly_authorizer)
                return manifest, db
            except BaseException:
                db.close()
                raise
