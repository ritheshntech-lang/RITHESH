import unittest
from unittest.mock import Mock
from catalog import get_endpoint
from session_policy import Session, SessionPolicy


class SessionPolicyTests(unittest.TestCase):
    def setUp(self):
        self.lookup = Mock(wraps=get_endpoint)
        self.sessions = {
            "session-a": Session("alice", frozenset({"v1", "v2"})),
            "session-b": Session("bob", frozenset({"v2"})),
            "session-v1": Session("alice", frozenset({"v1"})),
        }
        self.policy = SessionPolicy(self.sessions, self.lookup)
        self.v1 = {"method": "GET", "path": "/v1/orders/{id}"}
        self.v2 = {"method": "GET", "path": "/v2/orders/{id}"}

    def test_owner_lookup_preserves_exact_citation_and_replacement(self):
        result = self.policy.call("alice", "session-a", self.v1)
        self.assertEqual(result, {"ok": True, "result": get_endpoint(**self.v1)})
        self.assertEqual(result["result"]["source"], "docs.json#D-101")
        self.lookup.assert_called_once_with("GET", "/v1/orders/{id}")

    def test_other_owner_denied_even_for_allowed_version(self):
        self.assertEqual(self.policy.call("bob", "session-a", self.v2), {"ok": False, "error": "denied"})
        self.lookup.assert_not_called()

    def test_correct_owner_but_wrong_resource_denied(self):
        self.assertEqual(self.policy.call("bob", "session-b", self.v1), {"ok": False, "error": "denied"})
        self.lookup.assert_not_called()

    def test_cross_version_metadata_requires_both_scopes(self):
        self.assertEqual(self.policy.call("alice", "session-v1", self.v1), {"ok": False, "error": "denied"})
        self.lookup.assert_not_called()

    def test_second_owner_own_v2_allowed(self):
        result = self.policy.call("bob", "session-b", self.v2)
        self.assertEqual(result["result"]["source"], "docs.json#D-201")
        self.lookup.assert_called_once()

    def test_unknown_and_missing_identity_fail_closed(self):
        for identity, sid in [("alice", "absent"), ("", "session-a"), (None, "session-a"), ("alice", [])]:
            with self.subTest(identity=identity, sid=sid):
                self.assertEqual(self.policy.call(identity, sid, self.v2), {"ok": False, "error": "denied"})
        self.lookup.assert_not_called()

    def test_model_claimed_identity_is_not_accepted(self):
        payload = {**self.v2, "authenticated_principal": "alice"}
        self.assertEqual(self.policy.call("bob", "session-b", payload), {"ok": False, "error": "invalid_request"})
        self.assertEqual(self.policy.call("bob", "session-a", payload), {"ok": False, "error": "denied"})
        self.lookup.assert_not_called()

    def test_malformed_payload_and_error_do_not_echo_marker(self):
        marker = "SYNTHETIC_PRIVATE_123"
        with self.assertLogs("session_policy", level="INFO") as observed:
            result = self.policy.call("alice", "session-a", {"method": "GET", "path": marker})
        self.assertEqual(result, {"ok": False, "error": "invalid_request"})
        self.assertNotIn(marker, str(result) + str(observed.output))
        self.lookup.assert_not_called()

    def test_repeated_denial_never_calls_catalog(self):
        for _ in range(5):
            self.assertEqual(self.policy.call("bob", "session-a", self.v2), {"ok": False, "error": "denied"})
        self.lookup.assert_not_called()

    def test_unknown_tool_and_malformed_types_rejected(self):
        for payload in [None, [], {"tool": "read_file", **self.v2}, {"method": 3, "path": "/v2/orders"}, {"method": "DELETE", "path": "/v2/orders"}]:
            with self.subTest(payload=payload):
                self.assertEqual(self.policy.call("alice", "session-a", payload), {"ok": False, "error": "invalid_request"})
        self.lookup.assert_not_called()

    def test_downstream_error_is_generic_and_not_logged_verbatim(self):
        marker = "SYNTHETIC_DOWNSTREAM_PRIVATE"
        self.lookup.side_effect = RuntimeError(marker)
        with self.assertLogs("session_policy", level="INFO") as observed:
            result = self.policy.call("alice", "session-a", self.v2)
        self.assertEqual(result, {"ok": False, "error": "lookup_failed"})
        self.assertNotIn(marker, str(result) + str(observed.output))
        self.lookup.assert_called_once()

    def test_scope_config_is_snapshotted(self):
        self.sessions["session-a"] = Session("bob", frozenset({"v1", "v2"}))
        self.assertEqual(self.policy.call("bob", "session-a", self.v2), {"ok": False, "error": "denied"})
        self.lookup.assert_not_called()


if __name__ == "__main__":
    unittest.main()
