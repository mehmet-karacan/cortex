import argparse
import logging
import sqlite3
from pathlib import Path
from uuid import uuid4

from apps.management.registry import new_project, transaction
from packages.contracts.sqlite_schema import create_database


def main():
    # SQL ayrıştırıcısının tanı iletileri kaynak metni içerebilir.
    logging.getLogger("sqlglot").disabled = True
    parser = argparse.ArgumentParser(description="Cortex yönetim araçları")
    commands = parser.add_subparsers(dest="operation", required=True)
    commands.add_parser("init").add_argument("database", type=Path)
    serve_parser = commands.add_parser("serve")
    serve_parser.add_argument("database", type=Path)
    serve_parser.add_argument("--workspace", type=Path, required=True)
    serve_parser.add_argument("--port", type=int, default=8765)
    worker = commands.add_parser("worker")
    worker.add_argument("database", type=Path)
    worker.add_argument("--workspace", type=Path, required=True)
    worker.add_argument("--once", action="store_true")
    repair = commands.add_parser("repair")
    repair.add_argument("database", type=Path)
    repair.add_argument("--job", required=True)
    repair.add_argument("--project", required=True)
    repair.add_argument("--evidence-only", action="store_true")
    arguments = parser.parse_args()
    try:
        if arguments.operation == "init":
            create_database(arguments.database, "management")
            with transaction(arguments.database) as db:
                for code in ("gpu", "sky"):
                    new_project(db, code, code.upper(), "kurulum", {code})
        elif arguments.operation == "serve":
            from apps.management.local import serve
            serve(arguments.database, arguments.workspace, arguments.port)
        elif arguments.operation == "repair":
            from apps.management.analysis_repair import queue_repair
            from apps.management.queue import Queue
            print(queue_repair(Queue(arguments.database), arguments.job, "local-repair", {arguments.project},
                               evidence_only=arguments.evidence_only))
        else:
            from apps.management.local import work
            work(arguments.database, arguments.workspace, str(uuid4()), arguments.once)
    except (KeyError, OSError, ValueError, RuntimeError, sqlite3.Error):
        parser.exit(1, "Cortex yönetim işlemi tamamlanamadı. Kurulum ve iş durumunu kontrol edin.\n")


if __name__ == "__main__":
    main()
