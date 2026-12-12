import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from apps.management.queue import Queue, event_frames
from apps.management.registry import new_project, now, transaction
from packages.contracts.sqlite_schema import create_database


class QueueTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        path = Path(scratch.name) / "management.sqlite"
        create_database(path, "management")
        with transaction(path) as db:
            self.project = new_project(db, "gpu", "GPU", "operator", {"gpu"})
            db.execute("INSERT INTO source_snapshot VALUES (?,?,?,?,'unverified',NULL,?,?)",
                       ("fixture", self.project, "0" * 64, "1" * 64, "operator", now()))
        self.instant = datetime.now(UTC)
        self.queue = Queue(path, lambda: self.instant)
        self.job = self.queue.enqueue(self.project, "fixture", "operator", {"gpu"})
        self.checkpoint = dict(key="parse:1", kind="parse", fingerprint="v1", output_bytes=b"stable",
                               completed=1, total=2)

    def test_expiry_fences_old_worker_after_resume(self):
        first = self.queue.claim("worker1", duration=1)
        self.assertIsNone(self.queue.claim("worker2"))
        initial = self.queue.checkpoint(first, **self.checkpoint)
        self.instant += timedelta(seconds=2)
        self.assertIsNone(self.queue.claim("worker2"))
        self.assertEqual(self.queue.replay(self.job, {"gpu"})[-1]["event_type"], "interrupted")
        self.queue.transition(self.job, "operator", {"gpu"}, "resume")
        second = self.queue.claim("worker2")
        self.assertEqual(initial, self.queue.checkpoint(second, **self.checkpoint))
        with self.assertRaisesRegex(RuntimeError, "LEASE_LOST"):
            self.queue.finish(first, True)
        with self.assertRaisesRegex(ValueError, "CHECKPOINT_MISMATCH"):
            self.queue.checkpoint(second, **(self.checkpoint | {"output_bytes": b"partial"}))

    def test_enqueue_is_idempotent_and_replay_is_scoped(self):
        self.assertEqual(self.job, self.queue.enqueue(self.project, "fixture", "operator", {"gpu"}))
        queued = self.queue.replay(self.job, {"gpu"})[0]
        self.queue.claim("worker")
        events = self.queue.replay(self.job, {"gpu"}, queued["id"])
        self.assertEqual([event["event_type"] for event in events], ["started"])
        self.assertIn(f"id: {events[0]['id']}\nevent: started", next(event_frames(events)))
        with self.assertRaises(PermissionError):
            self.queue.replay(self.job, {"sky"})

    def test_cancellation_is_terminal(self):
        lease = self.queue.claim("worker")
        self.assertEqual(self.queue.transition(self.job, "operator", {"gpu"}, "cancel"), "CANCELLING")
        self.assertFalse(self.queue.heartbeat(lease))
        with self.assertRaisesRegex(RuntimeError, "CANCEL_REQUESTED"):
            self.queue.checkpoint(lease, **self.checkpoint)
        self.queue.finish(lease, True)
        self.assertEqual(self.queue.replay(self.job, {"gpu"})[-1]["event_type"], "cancelled")
