import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from apps.management.bitbucket import Bitbucket
from apps.management.registry import new_connection, new_git_source, new_project, transaction
from apps.management.settings import resolve
from packages.contracts.sqlite_schema import create_database


class RegistryTests(unittest.TestCase):
    def test_project_scope_and_refs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.sqlite"
            create_database(path, "management")
            with transaction(path) as database:
                gpu = new_project(database, "gpu", "GPU", "operator", {"gpu"})
                sky = new_project(database, "sky", "SKY", "operator", {"sky"})
                arguments = dict(label="Kurum", server_profile="kurum", auth="user_token")
                with self.assertRaises(PermissionError):
                    new_connection(database, gpu, "operator", {"sky"}, reference="env:BITBUCKET_TOKEN", **arguments)
                with self.assertRaises(ValueError):
                    new_connection(database, gpu, "operator", {"gpu"}, reference="sensitive", **arguments)
                profile = new_connection(
                    database, gpu, "operator", {"gpu"}, reference="env:BITBUCKET_TOKEN", **arguments
                )
                source = dict(profile=profile, key="backend", component="core", repository="GPU/backend")
                with self.assertRaises(PermissionError):
                    new_git_source(database, sky, "operator", {"sky"}, **source)
                new_git_source(database, gpu, "operator", {"gpu"}, **source)
                self.assertEqual(database.execute("SELECT secret_ref FROM connection_profile").fetchone()[0],
                                 "env:BITBUCKET_TOKEN")

    def test_controlled_secret_file_without_interpolation(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"LOCALAPPDATA": directory}, clear=True):
            file = Path(directory) / "cortex" / ".env"
            file.parent.mkdir()
            file.write_text("BITBUCKET_TOKEN=${EXAMPLE}\n", encoding="utf-8")
            self.assertEqual(resolve("env:BITBUCKET_TOKEN"), "${EXAMPLE}")
            with self.assertRaises(ValueError):
                resolve("env:OTHER")


class BitbucketTests(unittest.TestCase):
    def connection(self, handle, origin="https://git.example.invalid"):
        return Bitbucket(
            base_url="https://git.example.invalid/bitbucket", origin=origin, authentication="user_token",
            credential="mock-token", transport=httpx.MockTransport(handle),
        )

    def test_pinned_archive_uses_read_only_endpoints(self):
        digest = "f" * 40

        def handle(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.headers["Authorization"], "Bearer mock-token")
            if request.url.path.endswith("/default-branch"):
                return httpx.Response(200, json={"id": "refs/heads/release/v1"})
            if request.url.path.endswith("/commits"):
                self.assertEqual(request.url.params["until"], "refs/heads/release/v1")
                return httpx.Response(200, json={"values": [{"id": digest}]})
            self.assertTrue(request.url.path.endswith("/archive"))
            self.assertEqual(request.url.params["at"], digest)
            return httpx.Response(200, content=b"archive")

        with self.connection(handle) as remote:
            target = io.BytesIO()
            remote.archive("GPU/backend", remote.pin("GPU/backend"), target, 8)
            self.assertEqual(target.getvalue(), b"archive")
            with self.assertRaisesRegex(ValueError, "REF_NOT_PINNED"):
                remote.archive("GPU/backend", "main", target, 8)

    def test_redirect_origin_and_diagnostics_do_not_leak_credential(self):
        def handle(_):
            return httpx.Response(302, headers={"Location": "https://other.invalid"}, text="mock-token")
        with self.assertRaisesRegex(ValueError, "^ORIGIN_REJECTED$"):
            self.connection(handle, "https://other.invalid")
        with self.connection(handle) as remote, self.assertRaisesRegex(ValueError, "^BITBUCKET_READ_REJECTED$"):
            remote.pin("GPU/backend")
