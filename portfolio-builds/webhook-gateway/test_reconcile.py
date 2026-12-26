import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from gateway import Store, create_app, signature, work_once
from reconcile import Counts, Snapshot, compare, retained_snapshot


class ReconciliationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = str(Path(self.temp.name) / "gateway.sqlite3")
        self.store = Store(self.path)
        self.client = TestClient(create_app(self.store, "test-only", lambda: 1000))

    def post(self, eid):
        body = json.dumps({"id": eid, "name": "Fictional", "email": "demo@example.test"}).encode()
        response = self.client.post("/webhooks/crm", content=body, headers={
            "x-webhook-timestamp": "1000",
            "x-webhook-signature": signature("test-only", "1000", body),
        })
        self.assertEqual(response.status_code, 202)
        return response.json()["status"]

    def snap(self, cut=1002):
        return retained_snapshot(self.store, scope="isolated-fixture", cut=cut, epoch="fixture-1")

    def fixture(self):
        for eid in ("A", "B", "C"):
            self.assertEqual(self.post(eid), "accepted")
        self.assertEqual(self.post("A"), "duplicate")
        # A succeeds, B fails definitively, C stays queued.
        self.assertEqual(work_once(self.store, self.store.write_mock_crm, 1000), "delivered")
        def offline(*_):
            raise OSError("synthetic")
        self.assertEqual(work_once(self.store, offline, 1000, max_attempts=1), "dead")
        self.store = Store(self.path)
        result = self.snap()
        self.assertEqual(result.counts, Counts(3, 1, 1, 1))
        return result

    def check(self, retained, observed, now=1007, lag=5):
        return compare(retained, observed, now=now, lag_seconds=lag)

    def test_empty_store_balances(self):
        self.assertEqual(self.snap().counts, Counts(0, 0, 0, 0))

    def test_duplicate_restart_and_matching_counts(self):
        r = self.fixture()
        self.assertEqual(self.check(r, r)["status"], "matching_counts")
        self.assertEqual(self.store.crm_count(), 1)

    def test_missing_failure(self):
        r = self.fixture()
        observed = replace(r, counts=Counts(3, 1, 0, 1))
        self.assertEqual(self.check(r, observed), {
            "status": "investigate", "observed_gap": 1,
            "retained_minus_observed": {"accepted": 0, "delivered": 0, "dead": 1, "pending": 0},
        })

    def test_balanced_but_wrong_category(self):
        r = self.fixture()
        result = self.check(r, replace(r, counts=Counts(3, 2, 0, 1)))
        self.assertEqual((result["status"], result["observed_gap"]), ("investigate", 0))

    def test_retry_and_lease_not_new_acceptance(self):
        self.post("A")
        def offline(*_):
            raise OSError("synthetic")
        self.assertEqual(work_once(self.store, offline, 1000), "retry")
        self.assertEqual(self.snap().counts, Counts(1, 0, 0, 1))
        claimed = self.store.claim(1002)
        self.assertIsNotNone(claimed)
        self.assertEqual(self.snap().counts, Counts(1, 0, 0, 1))
        self.assertEqual(self.post("A"), "duplicate")
        self.assertEqual(self.snap().counts, Counts(1, 0, 0, 1))
        self.store.finish(claimed[0], claimed[3], "delivered", 1003)
        self.assertEqual(self.snap(1003).counts, Counts(1, 1, 0, 0))

    def test_collection_lag_and_boundary(self):
        r = self.fixture()
        o = replace(r, counts=Counts(3, 1, 0, 1))
        self.assertEqual(self.check(r, o, now=1006)["reason"], "collection_lag")
        self.assertEqual(self.check(r, o, now=1007)["status"], "investigate")

    def test_wrong_scope_cut_and_epoch(self):
        r = self.fixture()
        for fields, reason in [
            ({"scope": "other"}, "scope_mismatch"),
            ({"cut": 1001}, "cut_mismatch"),
            ({"epoch": "restarted"}, "counter_epoch_mismatch"),
        ]:
            with self.subTest(reason=reason):
                self.assertEqual(self.check(r, replace(r, **fields)), {
                    "status": "inconclusive", "reason": reason
                })

    def test_invalid_values_fail_closed(self):
        for n in (-1, True, 1.0):
            with self.subTest(n=n), self.assertRaises(ValueError):
                Counts(n, 0, 0, 0)
        with self.assertRaises(ValueError):
            Snapshot("", 1000, "x", Counts(0, 0, 0, 0))
        with self.assertRaises(ValueError):
            self.check(self.snap(), self.snap(), lag=-1)

    def test_unknown_retained_state_rejected_without_payload(self):
        self.post("A")
        with self.store.connection() as db:
            self.store.sql(db, "UPDATE events SET status=?", ("unexpected-private-marker",))
        with self.assertRaisesRegex(ValueError, "^unknown retained state$"):
            self.snap()

    def test_unbalanced_retained_and_future_cut_inconclusive(self):
        r = self.fixture()
        self.assertEqual(self.check(replace(r, counts=Counts(4, 1, 1, 1)), r)["reason"],
                         "retained_counts_unbalanced")
        self.assertEqual(self.check(r, r, now=1001)["reason"], "cut_mismatch")


if __name__ == "__main__":
    unittest.main()
