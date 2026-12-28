import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from gateway import Event, Store, create_app, work_once
from outbox import Outbox, signed_sender

class OfflineOutboxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "sender.sqlite"
        self.store = Store(str(Path(self.tmp.name) / "gateway.sqlite"))
        self.now = 1000
        self.client = TestClient(create_app(self.store, "fixture-secret", lambda: self.now))
        self.addCleanup(self.client.close)
        self.send = signed_sender(self.client, "fixture-secret", lambda: self.now)
        self.event = Event(id="field-001", name="Synthetic entry", email="example@example.test")

    def test_offline_process_restart_and_lost_intake_ack(self):
        # Capture happens in a separate process, which exits before networking.
        subprocess.run([sys.executable, "-c",
            "import sys; from outbox import Outbox; from gateway import Event; "
            "assert Outbox(sys.argv[1]).enqueue(Event.model_validate_json(sys.argv[2])) == 'queued'",
            str(self.path), self.event.model_dump_json()], check=True)
        outbox = Outbox(self.path)
        self.assertEqual(outbox.status(self.event.id), {"state": "pending", "attempts": 0})
        seen = []
        def lost(eid, body):
            seen.append((eid, body))
            response = self.send(eid, body)
            self.assertEqual(response.json()["status"], "accepted")
            raise TimeoutError("fixture response lost after gateway commit")
        self.assertEqual(outbox.flush_one(lost), "retry")
        self.assertEqual(self.store.status(self.event.id), {"status": "queued", "attempts": 0})
        self.assertEqual(outbox.status(self.event.id), {"state": "pending", "attempts": 1})
        self.assertEqual(work_once(self.store, self.store.write_mock_crm, self.now), "delivered")
        self.assertEqual(self.store.crm_count(), 1)
        self.now += 301  # Fresh signature needed; exact event bytes stay stable.
        restarted = Outbox(self.path)
        def received(eid, body):
            seen.append((eid, body))
            response = self.send(eid, body)
            self.assertEqual(response.json()["status"], "duplicate")
            return response
        self.assertEqual(restarted.flush_one(received), "acknowledged")
        self.assertEqual(restarted.status(self.event.id), {"state": "acknowledged", "attempts": 2})
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(work_once(self.store, self.store.write_mock_crm, self.now), "idle")
        self.assertEqual(self.store.crm_count(), 1)
        self.assertEqual(restarted.flush_one(received), "idle")

    def test_capture_duplicate_and_changed_payload(self):
        o = Outbox(self.path)
        self.assertEqual(o.enqueue(self.event), "queued")
        self.assertEqual(o.enqueue(self.event), "duplicate")
        self.assertEqual(o.enqueue(self.event.model_copy(update={"name": "Changed"})), "conflict")
        self.assertEqual(o.status(self.event.id), {"state": "pending", "attempts": 0})
        self.assertEqual(o.flush_one(self.send), "acknowledged")
        with self.store.connection() as db:
            stored = db.execute("SELECT body FROM events WHERE id=?", (self.event.id,)).fetchone()[0]
        self.assertEqual(json.loads(stored)["name"], "Synthetic entry")

    def test_remote_conflict_is_terminal(self):
        altered = self.event.model_copy(update={"name": "Already recorded differently"})
        self.assertEqual(self.store.accept(altered, self.now), "accepted")
        o = Outbox(self.path)
        o.enqueue(self.event)
        self.assertEqual(o.flush_one(self.send), "conflict")
        self.assertEqual(o.status(self.event.id), {"state": "conflict", "attempts": 1})
        self.assertEqual(o.flush_one(self.send), "idle")

    def test_incorrect_ack_keeps_pending(self):
        import httpx
        o = Outbox(self.path)
        o.enqueue(self.event)
        fixtures = [
            httpx.Response(202, json={"id": "other-id", "status": "accepted"}),
            httpx.Response(202, json={"id": self.event.id, "status": "unknown"}),
            httpx.Response(202, text="not json"),
            httpx.Response(200, json={"id": self.event.id, "status": "accepted"}),
            httpx.Response(503),
        ]
        for n, response in enumerate(fixtures, 1):
            self.assertEqual(o.flush_one(lambda *_: response), "retry")
            self.assertEqual(o.status(self.event.id), {"state": "pending", "attempts": n})
        self.assertEqual(o.flush_one(self.send), "acknowledged")

    def test_ack_not_delivery(self):
        o = Outbox(self.path)
        o.enqueue(self.event)
        self.assertEqual(o.flush_one(self.send), "acknowledged")
        self.assertEqual(self.store.status(self.event.id)["status"], "queued")
        self.assertEqual(self.store.crm_count(), 0)
        self.assertEqual(work_once(self.store, self.store.write_mock_crm, self.now), "delivered")
        self.assertEqual(self.store.crm_count(), 1)

    def test_connection_failure_then_reopen(self):
        o = Outbox(self.path)
        o.enqueue(self.event)
        def offline(*_):
            raise OSError("offline")
        self.assertEqual(o.flush_one(offline), "retry")
        o = Outbox(self.path)
        self.assertEqual(o.status(self.event.id), {"state": "pending", "attempts": 1})
        self.assertEqual(o.flush_one(self.send), "acknowledged")

if __name__ == "__main__":
    unittest.main()
