import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from demo import run
from gateway import Store, create_app, signature, work_once

class GatewayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(os.environ.get("TEST_DATABASE_URL", str(Path(self.tmp.name) / "test.sqlite3")))
        self.client = TestClient(create_app(self.store, "test-only", lambda: 1000))
        self.id = uuid.uuid4().hex

    def post(self, name="Demo", ts="1000", valid=True):
        body = json.dumps({"id":self.id,"email":"demo@example.test","name":name}).encode()
        signed = signature("test-only",ts,body) if valid else "0"*64
        return self.client.post("/webhooks/crm", content=body,
                                headers={"x-webhook-timestamp":ts,"x-webhook-signature":signed})

    def test_http_auth_dedup_and_conflict(self):
        self.assertEqual(self.post(valid=False).status_code, 401)
        self.assertEqual(self.post(ts="100").status_code, 401)
        self.assertEqual(self.post().json()["status"], "accepted")
        self.assertEqual(self.post().json()["status"], "duplicate")
        self.assertEqual(self.post(name="Different").status_code, 409)

    def test_crash_between_delivery_and_ack(self):
        baseline = self.store.crm_count()
        self.post()
        eid, body, _, stale = self.store.claim(1000, lease=3)
        self.assertEqual(eid,self.id)
        self.store.write_mock_crm(eid,body)
        self.assertIsNone(self.store.claim(1002))
        eid, body, count, fresh = self.store.claim(1003)
        self.assertEqual(count, 2)
        self.assertFalse(self.store.finish(eid, stale, "delivered", 1003))
        self.store.write_mock_crm(eid,body)
        self.assertTrue(self.store.finish(eid, fresh, "delivered", 1003))
        self.assertEqual(self.store.crm_count(), baseline + 1)

    def test_payload_limit_and_valid_signature_reject_invalid_event(self):
        invalid = b'{"id":"not-valid#","name":"Demo","email":"fake@example.test"}'
        oversize = b" " * 16385
        for payload, code in ((invalid,422),(oversize,413)):
            result = self.client.post("/webhooks/crm",content=payload,headers={
                "x-webhook-timestamp":"1000","x-webhook-signature":signature("test-only","1000",payload)})
            self.assertEqual(result.status_code,code)

    def test_timeout_after_crm_commit_retries_without_duplicate(self):
        baseline = self.store.crm_count()
        self.assertEqual(self.post().json()["status"], "accepted")
        deliveries = []

        def lose_first_response(eid, body):
            deliveries.append((eid, body))
            self.store.write_mock_crm(eid, body)
            if len(deliveries) == 1:
                raise TimeoutError("synthetic response lost after commit")

        self.assertEqual(work_once(self.store, lose_first_response, 1000), "retry")
        self.assertEqual(self.store.status(self.id), {"status": "queued", "attempts": 1})
        self.assertEqual(self.store.crm_count(), baseline + 1)
        self.assertEqual(work_once(self.store, lose_first_response, 1001), "idle")
        self.assertEqual(len(deliveries), 1)
        self.assertEqual(work_once(self.store, lose_first_response, 1002), "delivered")
        self.assertEqual(self.store.status(self.id), {"status": "delivered", "attempts": 2})
        self.assertEqual(self.store.crm_count(), baseline + 1)
        self.assertEqual(len(deliveries), 2)
        self.assertEqual(deliveries[0], deliveries[1])
        self.assertEqual(deliveries[0][0], self.id)

    def test_bounded_dead_letter(self):
        self.post()
        def outage(*_): raise OSError("offline")
        self.assertEqual(work_once(self.store, outage, 1000, max_attempts=1), "dead")
        self.assertEqual(self.store.status(self.id)["status"], "dead")

    def test_demo_durable_recovery(self):
        result = run()
        self.assertEqual(result["event"], {"status":"delivered","attempts":2})
        self.assertEqual(result["crm_records"],1)
        self.assertEqual((result["outage"], result["early_poll"]), ("retry","idle"))

if __name__ == "__main__":
    unittest.main()
