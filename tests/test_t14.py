import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from apps.management.publication import activate
from packages.compiler.build import build_package
from packages.compiler.model import canonical
from packages.knowledge import file_digest
from packages.knowledge.current import CurrentPackage, read_pointer
from tests.test_t08 import ddl_source


class PublicationTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.key = Ed25519PrivateKey.generate()
        self.current = CurrentPackage(self.root / "deployment", "gpu", "synthetic-app", "local-test",
                                      self.key.public_key())

    def candidate(self, label, previous=None):
        path = self.root / label
        manifest = build_package(path, "gpu", "snapshot", (ddl_source(f"CREATE TABLE GPU.{label} (ID NUMBER);"),),
                                 package_id=label)
        checksum = file_digest(path / "manifest.json")
        source = manifest["source_snapshot"]["items"][0]
        receipt = dict(project_id="gpu", environment="local-test", application_release_id="synthetic-app",
                       candidate_sha256=checksum, sources={"ddl": {
                           part: source[part] for part in ("component_id", "revision", "content_sha256")
                       }})
        return path, receipt, dict(project="gpu", environment="local-test", release_id="synthetic-app",
                                    expected_previous=previous, key=self.key.public_key(), expected_hash=checksum)

    def sign(self, receipt):
        signature = self.key.sign(canonical(receipt).encode()).hex()
        return canonical(dict(payload=receipt, signature=signature)).encode()

    def test_switch_is_current_only_and_old_handle_remains_coherent(self):
        first, receipt, options = self.candidate("FIRST")
        activate(self.current.root, first, receipt_bytes=self.sign(receipt), **options)
        old, reading = self.current()
        self.addCleanup(reading.close)
        second, receipt, options = self.candidate("SECOND", "FIRST")
        activate(self.current.root, second, receipt_bytes=self.sign(receipt), **options)
        manifest, database = self.current()
        with closing(database):
            self.assertEqual(manifest["package_id"], "SECOND")
            self.assertEqual(database.execute("SELECT count(*) FROM entity WHERE qualified_name='GPU.FIRST'").fetchone(), (0,))
        self.assertEqual(old["package_id"], "FIRST")
        self.assertEqual(reading.execute("SELECT count(*) FROM entity WHERE qualified_name='GPU.FIRST'").fetchone(), (1,))

    def test_wrong_project_partial_and_failed_pointer_leave_active(self):
        first, receipt, options = self.candidate("FIRST")
        activate(self.current.root, first, receipt_bytes=self.sign(receipt), **options)
        second, receipt, options = self.candidate("SECOND", "FIRST")
        with self.assertRaisesRegex(ValueError, "DEPLOYMENT_MISMATCH"):
            activate(self.current.root, second, receipt_bytes=self.sign(receipt | {"project_id": "sky"}), **options)
        with self.assertRaisesRegex(ValueError, "RELEASE_SOURCES_MISMATCH"):
            activate(self.current.root, second, receipt_bytes=self.sign(receipt | {"sources": {}}), **options)
        original = os.replace
        def fail_pointer(source, destination):
            if destination.name == "current.json":
                raise OSError("synthetic sharing violation")
            return original(source, destination)
        with patch("apps.management.publication.os.replace", side_effect=fail_pointer), self.assertRaises(OSError):
            activate(self.current.root, second, receipt_bytes=self.sign(receipt), **options)
        self.assertEqual(read_pointer(self.current.root)["package_id"], "FIRST")
        recovered = activate(self.current.root, second, receipt_bytes=self.sign(receipt), **options)
        self.assertEqual(recovered["activation_sequence"], 2)

    def test_competing_publisher_and_rollback_keep_current_release_coherent(self):
        first, first_receipt, first_options = self.candidate("FIRST")
        second, second_receipt, second_options = self.candidate("SECOND", "FIRST")
        activate(self.current.root, first, receipt_bytes=self.sign(first_receipt), **first_options)
        lock = self.current.root / ".publish.lock"
        with lock.open("xb"):
            with self.assertRaisesRegex(ValueError, "PUBLICATION_BUSY"):
                activate(self.current.root, second, receipt_bytes=self.sign(second_receipt), **second_options)
            self.assertEqual(read_pointer(self.current.root)["package_id"], "FIRST")
        lock.unlink()
        activate(self.current.root, second, receipt_bytes=self.sign(second_receipt), **second_options)
        rollback = activate(self.current.root, first, receipt_bytes=self.sign(first_receipt),
                            **(first_options | {"expected_previous": "SECOND"}))
        self.assertEqual(rollback["activation_sequence"], 3)
        restarted = CurrentPackage(self.current.root, "gpu", "synthetic-app", "local-test", self.key.public_key())
        manifest, database = restarted()
        with closing(database):
            self.assertEqual(manifest["package_id"], "FIRST")
            self.assertEqual(database.execute("SELECT count(*) FROM entity WHERE qualified_name='GPU.SECOND'").fetchone(), (0,))

    def test_requires_activation_proof_and_expected_application_release(self):
        with self.assertRaises((OSError, ValueError)):
            self.current()
        path, receipt, options = self.candidate("FIRST")
        activate(self.current.root, path, receipt_bytes=self.sign(receipt), **options)
        other = CurrentPackage(self.current.root, "gpu", "different-release", "local-test", self.key.public_key())
        with self.assertRaisesRegex(ValueError, "DEPLOYMENT_MISMATCH"):
            other()

    def test_rejects_an_unregistered_sqlite_view_and_preserves_active_release(self):
        first, receipt, options = self.candidate("FIRST")
        activate(self.current.root, first, receipt_bytes=self.sign(receipt), **options)
        second, receipt, options = self.candidate("SECOND", "FIRST")
        knowledge = second / "knowledge.sqlite"
        with closing(sqlite3.connect(knowledge)) as database:
            database.execute("CREATE VIEW EXTRA AS SELECT 1")
        manifest_file = second / "manifest.json"
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        manifest["artifacts"]["knowledge"].update(sha256=file_digest(knowledge), bytes=knowledge.stat().st_size)
        manifest_file.write_text(canonical(manifest), encoding="utf-8")
        checksum = file_digest(manifest_file)
        with self.assertRaisesRegex(ValueError, "RELEASE_SCHEMA_REJECTED"):
            activate(self.current.root, second, receipt_bytes=self.sign(receipt | {"candidate_sha256": checksum}),
                     **(options | {"expected_hash": checksum}))
        self.assertEqual(read_pointer(self.current.root)["package_id"], "FIRST")
