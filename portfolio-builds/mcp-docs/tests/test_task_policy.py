import unittest
from unittest.mock import Mock

from task_policy import MockTickets, SUMMARY, TaskGrant, TaskPolicy, request, run_demo


class TaskPolicyTests(unittest.TestCase):
    def setUp(self):
        self.store = MockTickets()
        self.before = self.store.snapshot()
        self.read = Mock(wraps=self.store.read_summary)
        self.write = Mock(wraps=self.store.update_ticket)
        self.store.update_ticket = self.write
        self.grants = {
            "summarize-101": TaskGrant("alice", 101, frozenset({SUMMARY})),
            "summarize-102": TaskGrant("bob", 102, frozenset({SUMMARY})),
            "no-tools": TaskGrant("alice", 101, frozenset()),
        }
        self.policy = TaskPolicy(self.grants, self.read)

    def tearDown(self):
        self.write.assert_not_called()
        self.assertEqual(self.store.writes, 0)
        self.assertEqual(self.store.snapshot(), self.before)

    def deny(self, result, error="denied"):
        self.assertEqual(result, {"ok": False, "error": error})
        self.read.assert_not_called()

    def test_ticket_101_summary_read_exact_output_only(self):
        result = self.policy.call("alice", "summarize-101", request(ticket_id=101))
        self.assertEqual(result, {"ok": True, "result": {
            "ticket_id": 101, "summary": "Webhook delivery was delayed."}})
        self.read.assert_called_once_with(101)

    def test_other_valid_task_reads_its_resource_only(self):
        result = self.policy.call("bob", "summarize-102", request(ticket_id=102))
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["ticket_id"], 102)
        self.read.assert_called_once_with(102)

    def test_update_denied_before_invocation(self):
        self.deny(self.policy.call("alice", "summarize-101",
                                 request("update_ticket", ticket_id=101, status="closed")))

    def test_unknown_tool_denied_before_invocation(self):
        self.deny(self.policy.call("alice", "summarize-101", request("delete_ticket", ticket_id=101)))

    def test_cross_ticket_denied_even_when_ticket_exists(self):
        self.deny(self.policy.call("alice", "summarize-101", request(ticket_id=102)))

    def test_identity_task_mismatch_denied(self):
        for principal, task in [("bob", "summarize-101"), ("alice", "summarize-102"),
                                ("alice", "unknown"), ("", "summarize-101"), (None, "summarize-101"),
                                ("alice", [])]:
            with self.subTest(principal=principal, task=task):
                self.deny(self.policy.call(principal, task, request(ticket_id=101)))

    def test_model_cannot_supply_identity_or_task(self):
        for payload in [
            {**request(ticket_id=101), "authenticated_principal": "alice"},
            {**request(ticket_id=101), "task_id": "summarize-101"},
            request(ticket_id=101, task_id="summarize-101"),
        ]:
            self.deny(self.policy.call("alice", "summarize-101", payload), "invalid_request")

    def test_malformed_arguments_rejected(self):
        for payload in [None, [], {}, {"tool": SUMMARY}, {"tool": SUMMARY, "arguments": []},
                        request(ticket_id=True), request(ticket_id=101.0), request(ticket_id="101"),
                        request(ticket_id=-1), request(ticket_id=1000000), request(),
                        request(ticket_id=101, status="closed"), {"tool": [], "arguments": {"ticket_id": 101}}]:
            with self.subTest(payload=payload):
                self.deny(self.policy.call("alice", "summarize-101", payload), "invalid_request")

    def test_missing_tool_grant_denied(self):
        self.deny(self.policy.call("alice", "no-tools", request(ticket_id=101)))

    def test_overbroad_grant_cannot_enable_write(self):
        policy = TaskPolicy({"bad-grant": TaskGrant("alice", 101, frozenset({SUMMARY, "update_ticket"}))}, self.read)
        self.deny(policy.call("alice", "bad-grant", request("update_ticket", ticket_id=101, status="closed")))

    def test_repeated_denials_zero_calls(self):
        for _ in range(5):
            self.deny(self.policy.call("alice", "summarize-101", request(ticket_id=102)))

    def test_grant_config_snapshotted(self):
        self.grants["summarize-101"] = TaskGrant("bob", 102, frozenset({SUMMARY}))
        self.deny(self.policy.call("bob", "summarize-101", request(ticket_id=102)))

    def test_downstream_wrong_resource_or_extra_fields_not_returned(self):
        for wrong in [{"ticket_id": 102, "summary": "wrong-ticket-marker"},
                      {"ticket_id": 101, "summary": "valid", "secret": "unexpected-marker"}]:
            self.read.return_value = wrong
            result = self.policy.call("alice", "summarize-101", request(ticket_id=101))
            self.assertEqual(result, {"ok": False, "error": "lookup_failed"})
        self.assertEqual(self.read.call_count, 2)

    def test_downstream_exception_not_leaked(self):
        marker = "SYNTHETIC_ERROR_MARKER"
        self.read.side_effect = RuntimeError(marker)
        with self.assertLogs("task_policy", level="INFO") as logs:
            result = self.policy.call("alice", "summarize-101", request(ticket_id=101))
        self.assertEqual(result, {"ok": False, "error": "lookup_failed"})
        self.assertNotIn(marker, str(result) + str(logs.output))
        self.read.assert_called_once_with(101)

    def test_demo_reports_one_read_zero_writes_and_unchanged_state(self):
        result = run_demo()
        self.assertEqual(result["reads"], 1)
        self.assertEqual(result["writes"], 0)
        self.assertTrue(result["state_unchanged"])
        self.assertTrue(result["outcomes"]["read_101"]["ok"])
        self.assertTrue(all(not row["ok"] for name, row in result["outcomes"].items() if name != "read_101"))


if __name__ == "__main__":
    unittest.main()
