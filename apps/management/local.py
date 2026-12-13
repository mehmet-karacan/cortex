"""Yerel yönetim girişleri ve güvenilir kurulum ayarları."""
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import uvicorn
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from apps.management.api import create_app, session_identity
from apps.management.deployment import Deployment
from apps.management.pipeline import worker_build
from apps.management.oracle_sources import migrate as migrate_oracle_sources
from apps.management.source_checks import migrate_source_checks, poll_sources
from apps.management.queue import Queue
from apps.management.worker import run_once
from packages.contracts import parse_json
from packages.knowledge.catalog import Catalog
from packages.knowledge.current import CurrentPackage


def _catalog_reader(targets, environment, key):
    def read(project):
        target = targets.get(project)
        if target:
            return CurrentPackage(target[0], project, target[1], environment, key)()
    return read


def serve(database, workspace, port):
    issuer, audience = os.environ["CORTEX_MANAGEMENT_ISSUER"], os.environ["CORTEX_MANAGEMENT_AUDIENCE"]
    public_key = Path(os.environ["CORTEX_MANAGEMENT_PUBLIC_KEY_FILE"]).read_bytes()
    authenticate = session_identity(issuer, audience, public_key)
    origin = os.environ.get("CORTEX_MANAGEMENT_ORIGIN", f"http://127.0.0.1:{port}")
    settings = os.environ.get("CORTEX_DEPLOYMENT_SETTINGS_FILE")
    deployment, reader = None, None
    if settings:
        config = parse_json(Path(settings).read_bytes())
        key = load_pem_public_key(Path(config["receipt_public_key_file"]).read_bytes())
        targets = {project: (Path(value["root"]), value["expected_release"]) for project, value in config["targets"].items()
                   if project in {"gpu", "sky"}}
        environment = config["environment"]
        deployment = Deployment(database, workspace, environment=environment, receipt_key=key, targets=targets)
        reader = _catalog_reader(targets, environment, key)
    assets = Path(__file__).resolve().parents[2] / "ui" / "dist"
    app = create_app(database, workspace, authenticate, origin=origin, assets=assets, deployment=deployment,
                     current_catalog=reader)
    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False, proxy_headers=False)


def work(database, workspace, owner, single):
    migrate_source_checks(database)
    migrate_oracle_sources(database)
    queue = Queue(database)
    interval = int(os.getenv("CORTEX_SOURCE_POLL_SECONDS", "30"))
    if not 0 <= interval <= 86400 or 0 < interval < 15:
        raise ValueError("SOURCE_POLL_INTERVAL_INVALID")
    next_poll = 0.0
    while True:
        if interval and time.monotonic() >= next_poll:
            next_poll = time.monotonic() + interval
            try:
                poll_sources(queue, workspace)
            except (ValueError, OSError, PermissionError, sqlite3.Error):
                print("Kaynak değişikliği kontrolü tamamlanamadı.", flush=True)
        try:
            found = run_once(queue, owner, lambda lease, stopped: worker_build(queue, workspace, lease, stopped))
        except (ValueError, OSError, sqlite3.Error, RuntimeError):
            if single:
                raise
            print("Worker işi tamamlayamadı. Kalıcı iş kaydını inceleyin.", flush=True)
            found = False
        if single:
            return
        if not found:
            time.sleep(1)
