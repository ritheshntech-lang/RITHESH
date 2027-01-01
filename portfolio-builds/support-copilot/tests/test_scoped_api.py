"""HTTP boundary tests with fictional data; no third-party or live database calls."""
import json
import unittest
from unittest.mock import MagicMock, patch

try:
    from fastapi.testclient import TestClient
    from api import create_app
except ModuleNotFoundError as exc:
    if exc.name not in {"fastapi", "httpx", "starlette", "pydantic"}:
        raise
    TestClient = None

from copilot import CORPUS, ROOT
from evidence_receipt import issue_receipt, verify_exact_receipt
from pg_backend import PgVectors


@unittest.skipUnless(TestClient, "install requirements-test.txt for HTTP tests")
class ScopedAPI(unittest.TestCase):
    def post(self, principal, question, mode="hybrid", **kwargs):
        with TestClient(create_app(principal)) as client:
            return client.post("/ask", json={"question": question, "mode": mode}, **kwargs)

    def test_configured_scope_returns_exact_evidence(self):
        cases = [
            ("alpha-support", "webhook returns HTTP 500 internal server error", "RB-02"),
            ("alpha-platform", "database connection pool timeout", "RB-03"),
            ("beta-support", "rotate compromised API key in secrets manager", "RB-05"),
        ]
        for mode in ("vector", "hybrid"):
            for principal, question, expected in cases:
                with self.subTest(mode=mode, principal=principal):
                    response = self.post(principal, question, mode)
                    self.assertEqual(response.status_code, 200)
                    result = response.json()
                    self.assertEqual(result["status"], "answered")
                    self.assertEqual([c["id"] for c in result["citations"]], [expected])
                    doc = next(d for d in CORPUS if d["id"] == expected)
                    self.assertEqual(result["answer"], doc["text"])
                    self.assertTrue(verify_exact_receipt(result, issue_receipt(doc)))

    def test_no_or_unknown_identity_denied_even_if_request_supplies_headers(self):
        for principal in (None, "", "not-a-fixture"):
            with self.subTest(principal=principal):
                response = self.post(principal, "database connection pool timeout",
                                     headers={"X-Workspace": "alpha", "X-Team": "platform"})
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("citations", response.json())

    def test_caller_cannot_select_identity_in_payload(self):
        with TestClient(create_app("alpha-support")) as client:
            response = client.post("/ask", json={
                "question": "rotate compromised API key in secrets manager",
                "workspace": "beta", "team": "support",
            })
        self.assertEqual(response.status_code, 422)

    def test_same_team_other_workspace_does_not_retrieve(self):
        for mode in ("vector", "hybrid"):
            response = self.post("beta-support", "webhook returns HTTP 500 internal server error", mode,
                                 headers={"X-Workspace": "alpha", "X-Team": "support"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], "handoff")
            self.assertEqual(response.json()["citations"], [])

    def test_other_team_does_not_retrieve(self):
        for mode in ("vector", "hybrid"):
            response = self.post("alpha-support", "kubernetes pod readiness probe failed after rollout", mode)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], "handoff")
            self.assertEqual(response.json()["citations"], [])

    def test_all_frozen_queries_never_return_out_of_scope_passage_or_citation(self):
        allowed = {
            "alpha-support": {"RB-01", "RB-02", "RB-06", "RB-07"},
            "alpha-platform": {"RB-03", "RB-04", "RB-08", "RB-09", "RB-10"},
            "beta-support": {"RB-05"},
        }
        rows = json.loads((ROOT / "eval_queries.json").read_text(encoding="utf8"))
        from evaluate_paraphrases import CASES
        questions = [q for q, _ in rows] + [q for q, _ in CASES]
        for principal, ids in allowed.items():
            with TestClient(create_app(principal)) as client:
                for mode in ("vector", "hybrid"):
                    for question in questions:
                        with self.subTest(principal=principal, mode=mode, question=question):
                            response = client.post("/ask", json={"question": question, "mode": mode})
                            self.assertEqual(response.status_code, 200)
                            result = response.json()
                            self.assertTrue({c["id"] for c in result["citations"]} <= ids)
                            for doc in CORPUS:
                                if doc["id"] not in ids:
                                    self.assertNotIn(doc["text"], result["answer"])
                                    self.assertNotIn(doc["id"], response.text)

    @patch("api.PgVectors", autospec=True)
    def test_pg_backend_constructed_with_only_permitted_ids(self, vectors):
        create_app("beta-support", dsn="unused-test-dsn")
        vectors.assert_called_once_with("unused-test-dsn", allowed_ids=["RB-05"])


class ScopedPgQuery(unittest.TestCase):
    def test_pg_scores_query_is_restricted_to_allowed_ids(self):
        db = PgVectors("unused-test-dsn", allowed_ids=["RB-05"])
        conn = MagicMock()
        cur = conn.cursor.return_value.__enter__.return_value
        cur.fetchall.return_value = [("RB-05", 0.7)]
        with patch.object(db, "connect", return_value=conn):
            self.assertEqual(db.scores([0.0] * 256), {"RB-05": 0.7})
        sql, params = cur.execute.call_args.args
        self.assertIn("WHERE id = ANY(%s)", sql)
        self.assertEqual(params[1], ["RB-05"])

    def test_pg_unexpected_result_fails_closed(self):
        db = PgVectors("unused-test-dsn", allowed_ids=["RB-05"])
        conn = MagicMock()
        cur = conn.cursor.return_value.__enter__.return_value
        cur.fetchall.return_value = [("RB-02", 0.7)]
        with patch.object(db, "connect", return_value=conn):
            with self.assertRaises(RuntimeError):
                db.scores([0.0] * 256)


if __name__ == "__main__":
    unittest.main()
