import json
from itertools import permutations
import unittest
from triage import InvalidBatch, ROOT, WINDOW, _unique_json_object, load_events, metrics, run


class TriageTests(unittest.TestCase):
    def setUp(self):
        self.events = load_events(ROOT / "fixtures" / "telemetry.json")

    def test_deduplicates_and_cites_only_matching_evidence(self):
        r = run(self.events)
        checkout = next(i for i in r["incidents"] if i["service"] == "checkout")
        self.assertEqual(checkout["alert_ids"], ["a-101", "a-102", "a-103"])
        self.assertEqual([log["id"] for log in checkout["evidence"]], ["l-101", "l-102"])
        self.assertEqual(checkout["runbook_id"], "DB-01")
        self.assertTrue(all(i["status"] == "human_review_required" and not i["remediation_executed"] for i in r["incidents"]))

    def test_withholds_runbook_when_evidence_missing(self):
        catalog = run(self.events)["incidents"][0]
        self.assertEqual(catalog["service"], "catalog")
        self.assertFalse(catalog["evidence"])
        self.assertIsNone(catalog["runbook_id"])

    def test_distant_burst_separate(self):
        self.events.append({**self.events[0], "id": "a-104", "ts": self.events[0]["ts"] + WINDOW + 1})
        self.assertEqual(len(run(self.events)["incidents"]), 3)

    def test_untrusted_mode_not_accepted(self):
        self.events[0]["synthetic"] = False
        with self.assertRaisesRegex(ValueError, "synthetic"):
            run(self.events)

    def test_conflicting_ids_fail_closed_in_either_order(self):
        alert = self.events[0]
        log = self.events[4]
        conflicts = [
            (alert, {**alert, "service": "other-service"}),
            (log, {**log, "message": "untrusted replacement text"}),
            (alert, {**log, "id": alert["id"]}),
            ({**alert, "metadata": True}, {**alert, "metadata": 1}),
        ]
        for pair in conflicts:
            for batch in permutations(pair):
                with self.subTest(pair=pair, batch=batch):
                    with self.assertRaisesRegex(InvalidBatch, "^Conflicting synthetic telemetry event IDs\\.$"):
                        run(list(batch))

    def test_typed_validation_rejects_entire_batch(self):
        original = self.events[0]
        invalid = [
            None, {},
            *[{k: v for k, v in original.items() if k != missing}
              for missing in ("id", "service", "signal", "kind", "ts", "synthetic")],
            {**original, "id": []}, {**original, "service": " "},
            {**original, "signal": 1}, {**original, "ts": True},
            {**original, "ts": "1000"}, {**original, "ts": 1.0},
            {**original, "synthetic": 1}, {**original, "kind": "unknown"},
            {**original, "kind": "log"},
            {**original, "kind": "log", "message": []},
            {**original, "kind": "log", "message": " "},
        ]
        for event in invalid:
            with self.subTest(event=event):
                with self.assertRaisesRegex(InvalidBatch, "^Invalid synthetic telemetry event\\.$"):
                    run([original, event])
        with self.assertRaisesRegex(InvalidBatch, "^Expected a list of synthetic events\\.$"):
            run({"events": self.events})

    def test_tied_alerts_and_logs_are_deterministic_for_all_fixture_orders(self):
        a = self.events[0]
        b = {**a, "id": "a-100"}
        log_a = {**a, "kind": "log", "id": "l-101", "message": "one"}
        log_b = {**log_a, "id": "l-102", "message": "two"}
        expected = run([b, a, log_a, log_b])
        for order in permutations([a, b, log_b, log_a, dict(reversed(list(log_a.items())))]):
            self.assertEqual(run(list(order)), expected)
        incident = expected["incidents"][0]
        self.assertEqual(incident["alert_ids"], ["a-100", "a-101"])
        self.assertEqual([e["id"] for e in incident["evidence"]], ["l-101", "l-102"])

    def test_outside_window_or_unrelated_logs_are_not_cited(self):
        alert = self.events[0]
        log = self.events[4]
        r = run([alert, {**log, "ts": alert["ts"] - WINDOW - 1},
                 {**log, "id": "mismatch-signal", "signal": "latency"},
                 {**log, "id": "mismatch-service", "service": "catalog"}])
        item = r["incidents"][0]
        self.assertEqual(item["evidence"], [])
        self.assertIsNone(item["runbook_id"])
        self.assertEqual(item["status"], "human_review_required")
        self.assertFalse(item["remediation_executed"])

    def test_duplicate_json_fields_are_rejected(self):
        with self.assertRaisesRegex(InvalidBatch, "^Invalid synthetic telemetry batch\\.$"):
            json.loads('{"id":"first","id":"second"}', object_pairs_hook=_unique_json_object)

    def test_metrics(self):
        self.assertIn("triage_grouped_alerts 4", metrics(run(self.events)))


if __name__ == "__main__":
    unittest.main()
