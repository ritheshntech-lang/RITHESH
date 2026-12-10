import unittest
from triage import ROOT, WINDOW, load_events, metrics, run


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

    def test_metrics(self):
        self.assertIn("triage_grouped_alerts 4", metrics(run(self.events)))


if __name__ == "__main__":
    unittest.main()
