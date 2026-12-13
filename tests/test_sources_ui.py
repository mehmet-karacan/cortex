import io
import os
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

import httpx
from fastapi.testclient import TestClient

from apps.management.bitbucket import Bitbucket
from apps.management.local_sources import ROOTS_ENV, import_folder
from apps.management.pipeline import worker_build
from apps.management.source_checks import poll_sources
from apps.management.publication import approve
from apps.management.queue import Queue
from apps.management.registry import now, require_complete_sources, transaction
from apps.management.worker import run_once
from packages.compiler.ingest import Limits
from packages.contracts import read_manifest
from packages.contracts.sqlite_schema import create_database
from tests.test_t13 import ORIGIN, fixture


class SourceWorkflowTests(TestCase):
    def setUp(self):
        self.tmp_path = Path(self.enterContext(TemporaryDirectory()))
        root = self.tmp_path / "application"
        root.mkdir()
        database = root / "management.sqlite"
        create_database(database, "management")
        source_root = self.tmp_path / "sources"
        source_root.mkdir()
        self.enterContext(patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.tmp_path / "empty-settings"),
            f"{ROOTS_ENV}_GPU": str(source_root),
        }))
        for key in tuple(os.environ):
            if key.startswith("CORTEX_BUILD_") or key == "CORTEX_MODEL_PROFILE_PATH":
                os.environ.pop(key)
        application, gpu, sky = fixture(database, root)
        headers = {"origin": ORIGIN, "authorization": "Bearer local-test-gpu"}
        client = self.enterContext(TestClient(application))
        self.app_state = client, headers, root, database, gpu, sky, source_root

    def test_five_sources_and_full_or_partial_scan_use_one_persisted_job(self):
        client, headers, root, database, gpu, sky, source_root = self.app_state
        source_options = {"project_id": gpu, "auto_build": False, "required_for_publish": False}
        sources, directories = [], []
        for index in range(5):
            directory = source_root / f"girdi-{index}"
            directory.mkdir()
            directories.append(directory)
            (directory / "table.sql").write_text(f"CREATE TABLE GPU.TABLE_{index}(ID NUMBER);", encoding="utf-8")
            response = client.post("/api/v1/sources", headers=headers, json=source_options | {
                "kind": "local_folder", "folder_path": str(directory), "display_name": f"Kaynak {index}",
            })
            assert response.status_code == 201, response.text
            source = response.json()
            assert source["last_scan_status"] == "IDLE" and source["last_scan_at"] is None
            assert source["kind"] == "local_folder" and source["source_name"] == f"Kaynak {index}"
            sources.append(source)

        def build(selection, key, scope):
            request_headers = headers | {"Idempotency-Key": key}
            body = {"project_id": gpu, "build_mode": "full"} | selection
            accepted = client.post("/api/v1/jobs", headers=request_headers, json=body)
            assert accepted.status_code == 202, accepted.text
            job = accepted.json()
            assert job["status"] == "QUEUED" and job["source_scope"] == scope
            repeated = client.post("/api/v1/jobs", headers=request_headers, json=body)
            assert repeated.json()["id"] == job["id"]
            queue = Queue(database)
            assert run_once(queue, "fixture-worker", lambda lease, stop: worker_build(queue, root, lease, stop))
            assert not run_once(queue, "fixture-worker", lambda lease, stop: worker_build(queue, root, lease, stop))
            result = client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()
            assert result["status"] == "SUCCEEDED"
            return result

        listing = client.get("/api/v1/jobs", headers=headers, params={"project_id": gpu}).json()
        assert listing["items"] == []
        first = build({"source_ids": [sources[0]["id"]]}, "tekli", "partial")
        overview = client.get("/api/v1/catalog/overview", headers=headers, params={"project_id": gpu}).json()
        assert overview["data_status"] == "empty" and overview["partial_available"]
        scoped = client.get("/api/v1/catalog/overview", headers=headers, params={"project_id": gpu, "job_id": first["id"]})
        assert scoped.json()["source_scope"] == "partial"
        assert first["source_names"] == ["Kaynak 0"]
        current = client.get("/api/v1/sources", headers=headers, params={"project_id": gpu}).json()["items"]
        assert [item["last_scan_status"] for item in current].count("SUCCEEDED") == 1
        full = build({"selection": "all"}, "tum", "full")
        assert sorted(full["source_names"]) == [f"Kaynak {index}" for index in range(5)]
        assert client.get("/api/v1/catalog", headers=headers, params={"project_id": gpu, "kind": "table"}).json()["source_scope"] == "full"

        (directories[0] / "table.sql").write_text("CREATE TABLE GPU.UPDATED(ID NUMBER);", encoding="utf-8")
        check = client.get(f"/api/v1/sources/{sources[0]['id']}/check", headers=headers, params={"project_id": gpu})
        assert check.json()["status"] == "CHANGED"
        partial = build({"source_ids": [sources[0]["id"], sources[1]["id"]]}, "secilen", "partial")
        assert sorted(partial["source_names"]) == ["Kaynak 0", "Kaynak 1"]
        manifest = read_manifest(root / "packages" / partial["package_id"] / "manifest.json")
        assert len(manifest["source_snapshot"]["items"]) == 2
        assert manifest["coverage"]["blocking_issue_count"] == 3
        with self.assertRaisesRegex(ValueError, "PACKAGE_COVERAGE_BLOCKED"):
            approve(database, root / "packages", partial["package_id"], "test", {"gpu"}, {"package:approve"})
        with transaction(database) as db:
            db.execute("UPDATE task SET checkpoint_json=json_remove(checkpoint_json,'$.source_scope') "
                       "WHERE task_key='acquire' AND job_id IN (?,?)", (full["id"], partial["id"]))
            artifact = db.execute("SELECT * FROM build_artifact WHERE job_id=?", (partial["id"],)).fetchone()
            with self.assertRaisesRegex(ValueError, "PACKAGE_SCOPE_INCOMPLETE"):
                require_complete_sources(db, artifact)

        def tables(**options):
            response = client.get("/api/v1/catalog", headers=headers, params={"project_id": gpu, "kind": "table"} | options)
            assert response.status_code == 200, response.text
            return {row["qualified_name"] for row in response.json()["items"]}

        assert tables() == {f"GPU.TABLE_{index}" for index in range(5)}
        assert tables(job_id=partial["id"]) == {"GPU.UPDATED", "GPU.TABLE_1"}
        overview = client.get("/api/v1/catalog/overview", headers=headers, params={"project_id": gpu}).json()
        assert overview["source_scope"] == "full" and overview["sources_changed"]
        wrong = client.get("/api/v1/catalog", headers=headers, params={"project_id": sky, "job_id": partial["id"]})
        assert wrong.status_code == 403
        wrong = client.get("/api/v1/catalog", headers=headers | {"authorization": "Bearer local-test-both"},
                           params={"project_id": sky, "job_id": partial["id"]})
        assert wrong.status_code == 403
        removed = client.delete(f"/api/v1/sources/{sources[0]['id']}", headers=headers | {"If-Match": "1"},
                                params={"project_id": gpu})
        assert removed.status_code == 200
        assert tables() == {f"GPU.TABLE_{index}" for index in range(5)}
        assert "GPU.UPDATED" in tables(job_id=partial["id"])
        with self.assertRaisesRegex(ValueError, "PACKAGE_SCOPE_INCOMPLETE"):
            approve(database, root / "packages", full["package_id"], "test", {"gpu"}, {"package:approve"})
        revised = build({"selection": "all"}, "tum-yeni", "full")
        assert len(revised["source_names"]) == 4 and tables() == {f"GPU.TABLE_{index}" for index in range(1, 5)}


    def test_all_sources_ignores_list_page_and_reports_limit(self):
        client, headers, _, database, gpu, _, _ = self.app_state

        def source_rows(start, stop):
            stamp = now()
            with transaction(database) as db:
                db.executemany(
                    "INSERT INTO source_config (id,project_id,source_key,kind,created_by,created_at,updated_by,updated_at) "
                    "VALUES (?,?,?,'document','fixture',?,'fixture',?)",
                    [(str(uuid4()), gpu, f"girdi-{index}", stamp, stamp) for index in range(start, stop)],
                )

        source_rows(0, 105)
        page = client.get("/api/v1/sources", headers=headers, params={"project_id": gpu, "limit": 100}).json()
        assert len(page["items"]) == 100 and page["next_cursor"]
        body = {"project_id": gpu, "selection": "all", "build_mode": "full"}
        retry_headers = headers | {"Idempotency-Key": "tum-enventer"}
        result = client.post("/api/v1/jobs", headers=retry_headers, json=body)
        assert result.status_code == 202 and len(result.json()["source_names"]) == 105
        source_rows(105, 513)
        with patch("apps.management.pipeline.new_policy", side_effect=AssertionError("idempotent replay read settings")):
            replay = client.post("/api/v1/jobs", headers=retry_headers, json=body)
        assert replay.status_code == 202 and replay.json()["id"] == result.json()["id"]
        conflict = client.post("/api/v1/jobs", headers=retry_headers, json=body | {"build_mode": "reuse_validated_cache"})
        assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "BUILD_IDEMPOTENCY_CONFLICT"
        rejected = client.post("/api/v1/jobs", headers=headers, json=body)
        assert rejected.status_code == 422 and rejected.json()["error"]["code"] == "BUILD_SOURCE_LIMIT"
        selection = client.post("/api/v1/jobs", headers=headers, json={
            "project_id": gpu, "source_ids": [page["items"][0]["id"]], "build_mode": "full",
        })
        assert selection.status_code == 422 and selection.json()["error"]["code"] == "BUILD_SOURCE_LIMIT"
        assert len(client.get("/api/v1/jobs", headers=headers, params={"project_id": gpu}).json()["items"]) == 1


    def test_local_folder_policy_and_inventory(self):
        client, headers, workspace, _, gpu, sky, source_root = self.app_state
        directory = source_root / "data"
        directory.mkdir()
        (directory / "one.sql").write_text("CREATE TABLE GPU.PUBLIC(ID NUMBER);", encoding="utf-8")
        (directory / ".env").write_text("SYNTHETIC_SETTING=local-fixture", encoding="utf-8")
        (directory / "private.txt").write_text("password=fixture-only", encoding="utf-8")
        (directory / "attachment.zip").write_bytes(b"Not an expanded archive")
        body = {"project_id": gpu, "kind": "local_folder", "folder_path": str(directory)}
        preview = client.post("/api/v1/sources/preview", headers=headers, json=body)
        assert preview.status_code == 200 and preview.json()["status"] == "PASS"
        sky_root = self.tmp_path / "sky"
        sky_root.mkdir()
        os.environ[f"{ROOTS_ENV}_SKY"] = str(sky_root)
        both = headers | {"authorization": "Bearer local-test-both"}
        cross_project = client.post("/api/v1/sources/preview", headers=both, json=body | {"project_id": sky})
        assert cross_project.status_code == 200 and cross_project.json()["status"] == "OUTSIDE_ROOTS"
        rejected = client.post("/api/v1/sources", headers=both, json=body | {
            "project_id": sky, "auto_build": False, "required_for_publish": True,
        })
        assert rejected.status_code == 422
        outside = client.post("/api/v1/sources/preview", headers=headers, json=body | {"folder_path": str(self.tmp_path)})
        assert outside.json()["status"] == "OUTSIDE_ROOTS"
        traversal = source_root / ".." / source_root.name / directory.name
        assert client.post("/api/v1/sources/preview", headers=headers, json=body | {"folder_path": str(traversal)}).json()["status"] == "INVALID_PATH"
        captured = {file.path: (file.text, file.status) for file in import_folder(str(directory), workspace, "gpu")}
        assert ".env" not in captured
        assert captured["private.txt"] == (None, "SECRET_EXCLUDED")
        assert captured["attachment.zip"] == (None, "UNSUPPORTED_FORMAT")
        assert captured["one.sql"][1] == "ACCEPTED"
        for limits in (replace(Limits(), entries=2), replace(Limits(), file=4)):
            with self.assertRaisesRegex(ValueError, "FOLDER_RESOURCE_LIMIT"):
                import_folder(str(directory), workspace, "gpu", limits)
        outside_file = self.tmp_path / "outside.sql"
        outside_file.write_text("CREATE TABLE GPU.OUTSIDE(ID NUMBER);", encoding="utf-8")
        os.link(outside_file, directory / "linked.sql")
        with self.assertRaisesRegex(ValueError, "FOLDER_ENTRY_REJECTED"):
            import_folder(str(directory), workspace, "gpu")
        os.environ[ROOTS_ENV] = str(source_root)
        os.environ.pop(f"{ROOTS_ENV}_GPU")
        assert client.post("/api/v1/sources/preview", headers=headers, json=body).json()["status"] == "ROOTS_REQUIRED"


    def test_poll_checks_watched_only_and_never_queues_a_build(self):
        from datetime import UTC, datetime, timedelta
        from unittest.mock import patch

        client, headers, workspace, database, gpu, _, source_root = self.app_state
        instant = datetime(2026, 12, 13, tzinfo=UTC)

        def add(name, interval):
            folder = source_root / name
            folder.mkdir()
            (folder / "table.sql").write_text(f"CREATE TABLE GPU.{name}(ID NUMBER);", encoding="utf-8")
            response = client.post("/api/v1/sources", headers=headers, json={
                "project_id": gpu, "kind": "local_folder", "folder_path": str(folder), "check_minutes": interval,
                "auto_build": False, "required_for_publish": True,
            })
            assert response.status_code == 201, response.text
            return response.json()["id"]

        watched, failed, manual = add("watched", 10), add("failed", 15), add("manual", None)

        def read(row, *_):
            if row["id"] == failed:
                raise ValueError("FIXTURE_NETWORK_FAILURE")
            return "synthetic-revision"

        with (patch("apps.management.pipeline.source_revision", side_effect=read) as acquire,
                patch("apps.management.pipeline.from_environment") as gateway):
            poll_sources(Queue(database), workspace, clock=lambda: instant)
            assert sorted(call.args[0]["id"] for call in acquire.call_args_list) == sorted([watched, failed])
            instant += timedelta(minutes=9)
            poll_sources(Queue(database), workspace, clock=lambda: instant)
            assert acquire.call_count == 2
            instant += timedelta(minutes=1)
            poll_sources(Queue(database), workspace, clock=lambda: instant)
            assert acquire.call_count == 3 and acquire.call_args.args[0]["id"] == watched
            gateway.assert_not_called()
        sources = client.get("/api/v1/sources", headers=headers, params={"project_id": gpu}).json()["items"]
        by_id = {row["id"]: row for row in sources}
        assert by_id[manual]["freshness"] is None
        assert by_id[failed]["freshness"]["status"] == "UNAVAILABLE"
        assert by_id[watched]["freshness"]["status"] == "NOT_BUILT"
        assert client.get("/api/v1/jobs", headers=headers, params={"project_id": gpu}).json()["items"] == []

    def test_source_observation_lease_is_single_writer(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        from apps.management.source_checks import check_source

        client, headers, root, database, gpu, _, source_root = self.app_state
        folder = source_root / "lease-source"
        folder.mkdir()
        (folder / "table.sql").write_text("CREATE TABLE GPU.LEASE_FIXTURE(ID NUMBER);", encoding="utf-8")
        body = {"project_id": gpu, "kind": "local_folder", "folder_path": str(folder),
                "auto_build": False, "required_for_publish": True}
        invalid = client.post("/api/v1/sources", json=body | {"check_minutes": 11}, headers=headers)
        assert invalid.status_code == 422
        response = client.post("/api/v1/sources", json=body | {"check_minutes": 60}, headers=headers)
        assert response.status_code == 201 and response.json()["check_minutes"] == 60
        source = response.json()["id"]
        entered, release = Event(), Event()

        def read(*_):
            entered.set()
            assert release.wait(8)
            return "fixture-revision"

        with patch("apps.management.pipeline.source_revision", side_effect=read) as observed, ThreadPoolExecutor() as pool:
            first = pool.submit(check_source, database, root, gpu, source, {"gpu"})
            try:
                assert entered.wait(8)
                assert check_source(database, root, gpu, source, {"gpu"}) == {"status": "CHECKING"}
            finally:
                release.set()
            result = first.result(timeout=8)
        assert result["status"] == "NOT_BUILT" and result["next_check_at"]
        observed.assert_called_once()

    def test_project_connections_keep_credentials_separate_and_verify_remote_branch(self):
        from apps.management.api import Principal, create_app
        from apps.management.bitbucket_profiles import client_for_profile
        from tests.test_t13 import SCOPES

        _, _, root, database, gpu, sky, _ = self.app_state
        Path(os.environ["LOCALAPPDATA"]).mkdir()
        os.environ["PI_GIT_ALLOWED_ORIGIN"] = "https://bitbucket.example.test"
        # Mevcut proje kayıtlarını ve fixture kimlik doğrulamasını koruyan güvenli istemci.
        client = self.enterContext(TestClient(self.app_state[0].app, base_url=ORIGIN, client=("127.0.0.1", 60000)))
        headers = {"Origin": ORIGIN, "Authorization": "Bearer local-test-both"}
        base = "/api/v1/connections"
        secrets = ("fixture-gpu-token", "fixture-sky-token")
        profiles = []
        for project, token in zip((gpu, sky), secrets):
            response = client.post(base + "/bitbucket", headers=headers, json={
                "project_id": project, "label": "Sentetik Bağlantı",
                "base_url": "https://bitbucket.example.test/bitbucket", "secret": token, "authentication": "user_token",
            })
            assert response.status_code == 201, response.text
            assert token not in response.text and "base_url" not in response.json()
            profiles.append(response.json()["id"])
        bad = client.post(base + "/bitbucket", headers=headers, json={
            "project_id": gpu, "label": "Farklı Sunucu", "base_url": "https://untrusted.invalid",
            "secret": "fixture-rejected", "authentication": "user_token",
        })
        assert bad.status_code == 422

        calls, source_ids = [], []
        unavailable = set()

        def remote(profile):
            def respond(request):
                project = "GPU" if profile["project_id"] == gpu else "SKY"
                token = secrets[0] if project == "GPU" else secrets[1]
                assert request.headers["authorization"] == "Bearer " + token
                assert request.url.host == "bitbucket.example.test"
                path = request.url.path
                calls.append((project, path))
                if path.endswith("/default-branch"):
                    return httpx.Response(200, json={"id": "refs/heads/main"})
                if path.endswith("/commits"):
                    if project in unavailable:
                        return httpx.Response(503)
                    assert request.url.params.get("until") == "refs/heads/main"
                    return httpx.Response(200, json={"values": [{"id": "a" * 40}]})
                page = request.url.params.get("start") == "50"
                return httpx.Response(200, json={"values": [{"project": {"key": project}, "slug": "second" if page else "repo"}],
                                                 "isLastPage": page, "nextPageStart": 50})
            return client_for_profile(profile, transport=httpx.MockTransport(respond))

        with patch("apps.management.api.load_bitbucket", side_effect=remote):
            for project, profile, code in zip((gpu, sky), profiles, ("GPU", "SKY")):
                url = f"{base}/{profile}/repositories"
                params = {"project_id": project}
                first = client.get(url, headers=headers, params=params).json()
                assert first == {"items": [{"reference": f"{code}/repo"}], "next_cursor": "50"}
                assert client.get(url, headers=headers, params=params | {"cursor": 50}).json() == {
                    "items": [{"reference": f"{code}/second"}], "next_cursor": None,
                }
                saved = client.post("/api/v1/sources", headers=headers, json={
                    "project_id": project, "kind": "git", "connection_profile_id": profile,
                    "repository_ref": f"https://bitbucket.example.test/bitbucket/scm/{code}/repo.git",
                    "required_for_publish": True, "auto_build": True, "check_minutes": 15,
                })
                assert saved.status_code == 201 and saved.json()["default_branch"] == "main", saved.text
                source_ids.append(saved.json()["id"])
            forbidden = client.get(f"{base}/{profiles[0]}/repositories", headers=headers, params={"project_id": sky})
            assert forbidden.status_code == 403
        assert len(calls) == 8
        restart = create_app(database, root, lambda token: Principal("sentetik-kullanıcı",
                             SCOPES | {"settings:manage"}, {"gpu", "sky"}) if token == "local-test-both" else None,
                             origin=ORIGIN)
        with TestClient(restart, base_url=ORIGIN) as after, patch("apps.management.pipeline.client_for_profile", side_effect=remote):
            unavailable.add("GPU")
            for project, source_id, profile in zip((gpu, sky), source_ids, profiles):
                response = after.post(f"/api/v1/sources/{source_id}/check", params={"project_id": project}, headers=headers)
                assert response.status_code == 200, response.text
                assert response.json()["status"] == ("UNAVAILABLE" if project == gpu else "NOT_BUILT")
                assert response.json()["next_check_at"]
                visible = after.get("/api/v1/sources", params={"project_id": project}, headers=headers).json()["items"]
                assert len(visible) == 1 and visible[0]["id"] == source_id
                assert visible[0]["connection_profile_id"] == profile and visible[0]["default_branch"] == "main"
                assert visible[0]["check_minutes"] == 15
        with transaction(database) as db:
            assert db.execute("SELECT count(*) FROM job").fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM model_call").fetchone()[0] == 0
        assert all(token.encode() not in database.read_bytes() for token in secrets)

    def test_bitbucket_preview_and_git_build_use_trusted_profile(self):
        client, headers, workspace, database, gpu, _, _ = self.app_state
        root_url = "https://bitbucket.example.test/bitbucket"
        os.environ["BITBUCKET_BASE_URL"] = root_url
        os.environ["PI_GIT_ALLOWED_ORIGIN"] = "https://bitbucket.example.test"
        revision = "a" * 40
        paths = []
        archive = io.BytesIO()
        with ZipFile(archive, "w") as writer:
            writer.writestr("project/sub/main.sql", "CREATE TABLE GPU.GIT_FIXTURE(ID NUMBER);")

        def response(request):
            assert request.method == "GET" and request.url.host == "bitbucket.example.test"
            assert request.headers["authorization"] == "Bearer local-fixture"
            path = request.url.path
            paths.append(path)
            if path.endswith("/branches"):
                if request.url.params["start"] == "1":
                    return httpx.Response(200, json={"values": [{"displayId": "release/new", "latestCommit": revision}],
                                                     "isLastPage": True})
                return httpx.Response(200, json={"values": [{"displayId": "main", "latestCommit": revision, "isDefault": True}],
                                                 "isLastPage": False, "nextPageStart": 1})
            if path.endswith("/default-branch"):
                return httpx.Response(200, json={"id": "refs/heads/main"})
            if path.endswith("/commits"):
                if request.url.params["until"] != "refs/heads/main":
                    return httpx.Response(404)
                return httpx.Response(200, json={"values": [{"id": revision}]})
            if path.endswith("/browse/project/sub"):
                assert request.url.params["at"] == revision and request.url.params["type"] == "true"
                return httpx.Response(200, json={"type": "DIRECTORY"})
            if path.endswith("/archive"):
                assert request.url.params["at"] == revision
                return httpx.Response(200, content=archive.getvalue())
            return httpx.Response(404)

        def mock_connection(*_):
            return Bitbucket(base_url=root_url, origin="https://bitbucket.example.test", authentication="user_token",
                             credential="local-fixture", transport=httpx.MockTransport(response))

        preview = {"project_id": gpu, "kind": "git", "repository_ref": root_url + "/scm/EXAMPLE/depo.git",
                   "subpath": "project/sub", "default_branch": "main"}
        with patch("apps.management.source_forms.load_bitbucket", mock_connection), \
                patch("apps.management.pipeline.load_bitbucket", mock_connection):
            result = client.post("/api/v1/sources/preview", headers=headers, json=preview).json()
            assert result["status"] == "PASS" and result["repository_ref"] == "EXAMPLE/depo"
            assert result["default_branch"] == "main" and result["items"][0]["is_default"]
            another = client.post("/api/v1/sources/preview", headers=headers, json=preview | {"cursor": result["next_cursor"]}).json()
            assert another["items"][0]["name"] == "release/new" and another["next_cursor"] is None
            assert client.post("/api/v1/sources/preview", headers=headers,
                               json=preview | {"subpath": "absent"}).json()["status"] == "PATH_NOT_FOUND"
            assert client.post("/api/v1/sources/preview", headers=headers,
                               json=preview | {"default_branch": "absent"}).json()["status"] == "NOT_FOUND"
            rejection = dict(preview, repository_ref="https://other.example.test/scm/EXAMPLE/depo.git")
            before = len(paths)
            assert client.post("/api/v1/sources/preview", headers=headers, json=rejection).json()["status"] == "ORIGIN_REJECTED"
            assert len(paths) == before
            source = client.post("/api/v1/sources", headers=headers, json=preview | {
                "auto_build": False, "required_for_publish": True,
            })
            assert source.status_code == 201, source.text
            job = client.post("/api/v1/jobs", headers=headers, json={
                "project_id": gpu, "selection": "all", "build_mode": "full",
            }).json()
            queue = Queue(database)
            assert run_once(queue, "fixture-worker", lambda lease, stop: worker_build(queue, workspace, lease, stop))
            state = client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()
            assert state["status"] == "SUCCEEDED" and state["source_names"] == ["EXAMPLE/depo"]
        for error, status in [
            ("MISSING_CREDENTIAL", "MISSING_CREDENTIAL"), ("BITBUCKET_AUTH_FAILED", "AUTH_REJECTED"),
            ("BITBUCKET_TLS_FAILED", "TLS_FAILED"), ("BITBUCKET_TRANSPORT_FAILED", "NETWORK_FAILED"),
        ]:
            with patch("apps.management.source_forms.load_bitbucket", side_effect=ValueError(error)):
                assert client.post("/api/v1/sources/preview", headers=headers, json=preview).json()["status"] == status
