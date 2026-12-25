import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from review_budget import ACTION, ReviewBudget, Rejected


class ReviewBudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "review.sqlite"
        self.store = ReviewBudget(self.path)
        self.addCleanup(self.store.close)
        self.store.create_run("run", 1)

    def approve(self, request="req", target="checkout", expires=1100):
        self.store.approve("run", request, ACTION, target, expires)

    def dispatch(self, request="req", target="checkout", now=1000):
        return self.store.dispatch("run", request, ACTION, target, now)

    def count(self):
        return self.store.db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]

    def test_replay_after_reopen_and_expiry_does_not_charge_again(self):
        self.approve()
        first = self.dispatch()
        with closing(ReviewBudget(self.path)) as resumed:
            self.assertEqual(first, resumed.dispatch("run", "req", ACTION, "checkout", 1200))
        self.assertEqual(self.count(), 1)
        self.assertFalse(first["remediation_executed"])

    def test_immutable_budget_across_reopen(self):
        with closing(ReviewBudget(self.path)) as resumed:
            resumed.create_run("run", 1)
            with self.assertRaisesRegex(Rejected, "immutable"):
                resumed.create_run("run", 2)
        self.assertEqual(self.store.db.execute("SELECT budget FROM runs").fetchone()[0], 1)

    def test_missing_target_and_expiry_do_not_charge(self):
        with self.assertRaisesRegex(Rejected, "approval required"):
            self.dispatch()
        self.approve()
        with self.assertRaisesRegex(Rejected, "approval required"):
            self.dispatch(target="other")
        with self.assertRaisesRegex(Rejected, "expired"):
            self.dispatch(now=1100)
        self.assertEqual(self.count(), 0)

    def test_conflicting_replay_and_approval(self):
        self.approve()
        self.approve()
        self.dispatch()
        with self.assertRaisesRegex(Rejected, "Conflicting review request"):
            self.dispatch(target="other")
        with self.assertRaisesRegex(Rejected, "Conflicting approval"):
            self.approve(expires=1200)
        self.assertEqual(self.count(), 1)

    def test_unknown_run_and_action_and_cross_run(self):
        self.approve()
        self.store.create_run("other", 1)
        for run, action, message in (("missing", ACTION, "Unknown"),
                                     ("other", ACTION, "approval required"),
                                     ("run", "restart_server", "Invalid review request")):
            with self.subTest(run=run, action=action):
                with self.assertRaisesRegex(Rejected, message):
                    self.store.dispatch(run, "req", action, "checkout", 1000)
        self.assertEqual(self.count(), 0)

    def test_invalid_types_and_bounds(self):
        for bad in (True, -1, 101, 1.5, "1", None):
            with self.subTest(bad=bad):
                with self.assertRaises(Rejected):
                    self.store.create_run("other", bad)
        for bad in (True, -1, 1.5, "1", None, 2**63):
            with self.subTest(bad=bad):
                with self.assertRaises(Rejected):
                    self.approve(expires=bad)
                with self.assertRaises(Rejected):
                    self.dispatch(now=bad)
        with self.assertRaisesRegex(Rejected, "^Invalid review request\\.$"):
            self.dispatch(target="private marker with spaces")
        self.assertEqual(self.count(), 0)

    def test_exhausted_and_zero_budget(self):
        self.approve()
        self.approve("next")
        self.dispatch()
        with self.assertRaisesRegex(Rejected, "exhausted"):
            self.dispatch(request="next")
        self.store.create_run("zero", 0)
        self.store.approve("zero", "z", ACTION, "checkout", 1100)
        with self.assertRaisesRegex(Rejected, "exhausted"):
            self.store.dispatch("zero", "z", ACTION, "checkout", 1000)
        self.assertEqual(self.count(), 1)

    def test_concurrent_last_slot_one_receipt(self):
        self.approve("left")
        self.approve("right")
        ready = Barrier(2)
        def attempt(request):
            with closing(ReviewBudget(self.path)) as other:
                ready.wait(timeout=5)
                try:
                    return other.dispatch("run", request, ACTION, "checkout", 1000)["status"]
                except Rejected as exc:
                    return str(exc)
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt, ("left", "right")))
        self.assertCountEqual(outcomes, ["diagnostic_review_recorded", "Review budget exhausted."])
        self.assertEqual(self.count(), 1)

    def test_storage_error_rolls_back_without_leaking_internal_message(self):
        self.approve()
        self.store.db.execute("""CREATE TRIGGER fixture_abort AFTER INSERT ON receipts
            BEGIN SELECT RAISE(ABORT, 'private-internal-marker'); END""")
        with self.assertRaisesRegex(Rejected, "^Review store unavailable\\.$"):
            self.dispatch()
        self.assertEqual(self.count(), 0)
        self.store.db.execute("DROP TRIGGER fixture_abort")
        self.dispatch()
        self.assertEqual(self.count(), 1)


if __name__ == "__main__":
    unittest.main()
