"""Yerel yönetim girişleri ve güvenilir kurulum ayarları."""
import os
import sqlite3
import time
from pathlib import Path

import uvicorn
from apps.management.api import create_app
from apps.management.pipeline import worker_build
from apps.management.oracle_sources import migrate as migrate_oracle_sources
from apps.management.source_checks import migrate_source_checks, poll_sources
from apps.management.queue import Queue
from apps.management.worker import run_once


def serve(database, workspace, port):
    origin = f"http://127.0.0.1:{port}"
    assets = Path(__file__).resolve().parents[2] / "ui" / "dist"
    app = create_app(database, workspace, None, origin=origin, assets=assets)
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
