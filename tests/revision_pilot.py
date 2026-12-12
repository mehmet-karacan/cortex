"""Yetkili yerel checkout’lardan yapısal revizyon kabulünü tekrarlar."""

import argparse
import json
import subprocess
from collections import Counter
from contextlib import closing, nullcontext
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi.testclient import TestClient

from apps.management.pipeline import worker_build
from apps.management.build_models import BuildPolicy
from apps.management.queue import Queue
from apps.management.registry import transaction
from apps.management.worker import run_once
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import open_package
from packages.knowledge.catalog import Catalog
from tests.test_t13 import ORIGIN, fixture


DDL = {".sql", ".json", ".pks", ".pkb"}
BACKEND = {".java", ".jrxml"}
WEB = {".js", ".jsx", ".ts", ".tsx"}
SOURCES = {
    "gpu": [
        ("gpu-db", "db", "ddl_export", ("gpu_user", "innova_odi"), DDL),
        ("gpu-fusion", "backend", "document", ("gpu-backend",), BACKEND),
        ("gpu-fusion", "frontend", "document", ("gpu-ui",), WEB),
        ("gpu-fusion", "partner-backend", "document", ("partner-backend",), BACKEND),
        ("gpu-fusion", "partner-ui", "document", ("partner-ui",), WEB),
    ],
    "sky": [
        ("sky-db", "db", "ddl_export", ("ttbp", "innova_odi"), DDL),
        ("sky-microservis", "backend", "document", ("sky_backend",), BACKEND),
        ("sky-spring-ui", "frontend", "document", ("app", "pages", "component", "lib", "utils"), WEB),
    ],
}


def archive_checkout(checkout, paths, suffixes, *, revision="HEAD"):
    git = ["git", "-C", str(checkout)]
    revision = subprocess.check_output([*git, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}"],
                                       text=True).strip()
    payload = subprocess.check_output([*git, "archive", "--format=zip", revision, "--", *paths])
    packed = BytesIO()
    with ZipFile(BytesIO(payload)) as source, ZipFile(packed, "w", ZIP_DEFLATED) as target:
        selected = [entry for entry in source.infolist() if not entry.is_dir() and Path(entry.filename).suffix.lower() in suffixes]
        names = Counter(entry.filename.casefold() for entry in selected)
        for entry in selected:
            if names[entry.filename.casefold()] == 1:
                target.writestr(entry.filename, source.read(entry))
    packed.seek(0)
    return packed, dict(git_revision=revision, selected=len(selected), excluded_name_collisions=sum(n for n in names.values() if n > 1))


def verify_catalog(path, project):
    manifest, database = open_package(path, project)
    with closing(database):
        catalog = Catalog(manifest, database, {"catalog:read", "catalog:source.read"})
        exact = {}
        for component in ("db", "backend", "frontend"):
            sample = database.execute(
                "SELECT e.qualified_name,e.kind FROM entity e JOIN source_file f ON f.id=e.source_file_id "
                "JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id WHERE s.component_id=? "
                "AND e.verification_status='VERIFIED' GROUP BY e.qualified_name,e.kind HAVING count(*)=1 "
                "ORDER BY min(e.id) LIMIT 8", (component,),
            ).fetchall()
            score = 0
            for name, kind in sample:
                rows, _ = catalog.search(name, [kind], [component], limit=1)
                score += int(bool(rows and rows[0]["qualified_name"] == name and catalog.entity_evidence(rows[0]["id"], 1)))
            exact[component] = score
        assert sum(exact.values()) == 24, exact
        return dict(compiler=manifest["provenance"]["compiler_version"], counts=catalog.visible_counts(), exact=exact,
                    coverage=manifest["coverage"], embedding=manifest["provenance"]["model_profile"]["embedding"]["enabled"])


def run(projects, odi, runtime, use_models=False):
    if use_models and BuildPolicy.environment() is None:
        raise ValueError("BUILD_MODEL_POLICY_REQUIRED")
    results = dict(built_at=datetime.now(UTC).isoformat(), scope="real-local-readonly-snapshots", models=use_models, projects={})
    headers = {"origin": ORIGIN, "authorization": "Bearer local-test-both"}
    with TemporaryDirectory(prefix="cortex-revision-pilot-") as temporary:
        workspace = Path(temporary)
        database = workspace / "management.sqlite"
        create_database(database, "management")
        app, gpu, sky = fixture(database, workspace)
        with TestClient(app) as client:
            for code, project in (("gpu", gpu), ("sky", sky)):
                ids, sources = [], {}

                def add(kind, component, stream, filename):
                    upload = client.post("/api/v1/imports", headers=headers, data={"project_id": project, "kind": kind},
                                         files={"file": (filename, stream, "application/octet-stream")})
                    assert upload.status_code == 202, (component, upload.status_code)
                    receipt = upload.json()
                    created = client.post("/api/v1/sources", headers=headers, json=dict(
                        project_id=project, source_key=component, component_id=component, kind=kind, subpath=".",
                        input_handle=receipt["input_handle"], auto_build=False, required_for_publish=True,
                    ))
                    assert created.status_code == 201, (component, created.status_code)
                    ids.append(created.json()["id"])
                    return receipt["sha256"]

                for repo, component, kind, paths, suffixes in SOURCES[code]:
                    zip_file, metadata = archive_checkout(projects / repo, paths, suffixes)
                    sources[component] = metadata | {"archive_sha256": add(kind, component, zip_file, component+".zip")}
                if code == "gpu":
                    with odi.open("rb") as stream:
                        sources["odi"] = {"archive_sha256": add("odi_export", "odi", stream, odi.name)}
                started = perf_counter()
                created = client.post("/api/v1/jobs", headers=headers,
                                      json=dict(project_id=project, source_ids=ids, build_mode="full"))
                assert created.status_code == 202, (code, created.status_code)
                queue = Queue(database)
                job = created.json()["id"]
                if use_models:
                    print(code, "building_with_management_models", flush=True)
                configuration = nullcontext() if use_models else patch("apps.management.pipeline.BuildPolicy.environment", return_value=None)
                try:
                    with configuration:
                        run_once(queue, "revision-pilot", lambda lease, stop: worker_build(queue, workspace, lease, stop))
                except ValueError:
                    if not use_models:
                        raise
                seconds = perf_counter() - started
                usage = {}
                if use_models:
                    with transaction(database) as db:
                        usage = dict(db.execute("SELECT count(*) AS calls,sum(c.input_tokens) AS input_tokens,"
                                                "sum(c.output_tokens) AS output_tokens,sum(c.cost_nano_usd) AS cost_nano_usd,"
                                                "sum(c.cost_nano_usd IS NULL) AS unknown_cost_calls FROM model_call c "
                                                "JOIN task t ON t.id=c.task_id WHERE t.job_id=?", (job,)).fetchone())
                status = client.get(f"/api/v1/jobs/{job}", headers=headers).json()
                if status["status"] != "SUCCEEDED":
                    results["projects"][code] = dict(status=status["status"], error_code=status["error_code"], sources=sources,
                                                       usage=usage, build_seconds=round(seconds, 3), mcp_wire_tools=None)
                    print(code, status["status"], status["error_code"], usage, flush=True)
                    continue
                response = client.get("/api/v1/packages", headers=headers, params={"project_id": project}).json()
                artifact = response["items"][0]
                package = artifact["package_id"]
                summary = verify_catalog(workspace / "packages" / package, code)
                if runtime:
                    subprocess.run([str(runtime), "-m", "tests.pilot_wire", str(workspace), package, code],
                                   check=True, capture_output=True, timeout=45)
                results["projects"][code] = summary | dict(status=status["status"], sources=sources, usage=usage,
                                                           package_manifest_sha256=artifact["manifest_sha256"],
                                                           build_seconds=round(seconds, 3), mcp_wire_tools=5 if runtime else None)
                print(code, summary["counts"], summary["exact"], flush=True)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_root", type=Path)
    parser.add_argument("odi_11g", type=Path)
    parser.add_argument("--runtime-python", type=Path)
    parser.add_argument("--models", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.project_root, args.odi_11g, args.runtime_python, args.models)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
