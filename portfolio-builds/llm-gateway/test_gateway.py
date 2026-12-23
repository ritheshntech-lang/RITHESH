import json
import unittest
from uuid import UUID

from fastapi.testclient import TestClient
import httpx
from gateway import Provider, Result, create_app, compatible_provider, mock_provider

class GatewayTest(unittest.TestCase):
    def request(self,*providers, total=1, attempt=0.03):
        return TestClient(create_app(providers,total,attempt)).post("/classify",json={"message":"Invoice question"})
    def event_rows(self, logs):
        events = []
        for record in logs.records:
            self.assertIsNone(record.exc_info)
            self.assertIsNone(record.stack_info)
            event = json.loads(record.getMessage())
            self.assertEqual(set(event), {"event", "request_id", "status", "elapsed_ms"})
            self.assertEqual(event["event"], "classify_request")
            self.assertGreaterEqual(event["elapsed_ms"], 0)
            self.assertEqual(UUID(event["request_id"]).version, 4)
            events.append(event)
        return events

    def test_invalid_payloads_return_generic_correlated_errors_without_upstream(self):
        calls = []
        async def complete(message):
            calls.append(message)
            return Result('{"summary":"not called","category":"general"}', None)
        client = TestClient(create_app([Provider("test", complete)]))
        extra_marker = "SYNTHETIC_PRIVATE_INPUT_418"
        malformed_marker = "SYNTHETIC_MALFORMED_INPUT_429"
        key_marker = "SYNTHETIC_SECRET_BEARER_451"
        spoofed_id = "SYNTHETIC_CLIENT_ID_470"
        headers = {"Authorization": "Bearer " + key_marker, "X-Request-ID": spoofed_id,
                   "Content-Type": "application/json"}
        with self.assertLogs("llm_gateway.requests", level="INFO") as logs:
            responses = [
                client.post("/classify", json={"message": "valid", "extra": extra_marker}, headers=headers),
                client.post("/classify", content=('{"message":"' + malformed_marker).encode(), headers=headers),
            ]
        self.assertEqual(calls, [])
        events = self.event_rows(logs)
        self.assertEqual(len(events), 2)
        self.assertNotEqual(events[0]["request_id"], events[1]["request_id"])
        for response, event in zip(responses, events):
            self.assertEqual(response.status_code, 422)
            self.assertEqual(event["status"], 422)
            self.assertEqual(response.headers["X-Request-ID"], event["request_id"])
            self.assertEqual(response.json(), {"error": "Invalid request", "request_id": event["request_id"]})
        combined = " ".join(logs.output + [response.text for response in responses])
        for marker in (extra_marker, malformed_marker, key_marker, spoofed_id, "extra_forbidden", "json_invalid", "Traceback"):
            self.assertNotIn(marker, combined)

    def test_provider_content_not_logged_even_when_valid_summary_is_returned(self):
        marker = "SYNTHETIC_PROVIDER_CONTENT_482"
        async def invalid(_):
            return Result(json.dumps({"summary": marker, "category": "invalid"}), None)
        async def valid(_):
            return Result(json.dumps({"summary": marker, "category": "general"}), None)
        with self.assertLogs("llm_gateway.requests", level="INFO") as logs:
            response = self.request(Provider("bad", invalid), Provider("good", valid))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"]["summary"], marker)
        self.assertTrue(response.json()["fallback_used"])
        self.assertNotIn(marker, " ".join(logs.output))
        self.assertEqual(self.event_rows(logs)[0]["status"], 200)

    def test_unexpected_exception_not_returned_or_logged(self):
        marker = "SYNTHETIC_EXCEPTION_WITH_KEY_486"
        async def crash(_):
            raise RuntimeError(marker)
        with self.assertLogs("llm_gateway.requests", level="INFO") as logs:
            response = self.request(Provider("unexpected", crash))
        self.assertEqual(response.status_code, 500)
        events = self.event_rows(logs)
        self.assertEqual(response.json(), {"error": "Internal error", "request_id": events[0]["request_id"]})
        self.assertNotIn(marker, response.text + " ".join(logs.output))
        self.assertNotIn("Traceback", " ".join(logs.output))

    def test_timeout_and_fallback_with_no_guessed_cost(self):
        response = self.request(mock_provider("mock-primary","timeout"),mock_provider("mock-secondary","ok"))
        self.assertEqual(response.status_code,200)
        data=response.json()
        self.assertEqual(data["answer"]["category"],"billing")
        self.assertTrue(data["fallback_used"])
        self.assertEqual(data["attempts"][0]["outcome"],"timeout")
        self.assertIsNone(data["attempts"][0]["estimated_cost_usd"])
        self.assertEqual(data["attempts"][1]["estimated_cost_usd"],"0.00000180")
    def test_structured_validation_falls_back_and_preserves_usage(self):
        r=self.request(mock_provider("mock-primary","invalid"),mock_provider("mock-secondary","ok"))
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["attempts"][0]["outcome"],"invalid_structured_output")
        self.assertIsNotNone(r.json()["attempts"][0]["usage"])
    def test_total_deadline_skips_second(self):
        r=self.request(mock_provider("mock-primary","timeout"),mock_provider("mock-secondary","ok"),total=0.02,attempt=0.5)
        self.assertEqual(r.status_code,504)
        self.assertEqual(len(r.json()["detail"]["attempts"]),1)
    def test_no_valid_provider(self):
        r=self.request(mock_provider("mock-primary","rate-limit"),mock_provider("mock-secondary","invalid"))
        self.assertEqual(r.status_code,502)
    def test_compatible_loopback_transport(self):
        def respond(request):
            self.assertEqual(request.headers["authorization"],"Bearer fake-key")
            self.assertEqual(request.url.host,"provider.example.test")
            return httpx.Response(200,json={"choices":[{"message":{"content":'{"category":"billing","summary":"Handle billing."}'}}],
                "usage":{"prompt_tokens":9,"completion_tokens":4}})
        p=compatible_provider("real-port","https://provider.example.test/v1/chat/completions","fake-key","fake-model",
                              transport=httpx.MockTransport(respond))
        r=self.request(p)
        self.assertEqual(r.status_code,200)
        self.assertFalse(r.json()["fallback_used"])
        self.assertEqual(r.json()["attempts"][0]["usage"]["prompt_tokens"],9)
    def test_auth_failure_does_not_forward_user_data(self):
        p=compatible_provider("primary","https://provider.example.test/v1/chat/completions","fake-key","fake-model",
            transport=httpx.MockTransport(lambda r: httpx.Response(401)))
        r=self.request(p,mock_provider("mock-secondary","ok"))
        self.assertEqual(r.status_code,502)
        self.assertEqual(len(r.json()["detail"]["attempts"]),1)

if __name__ == "__main__":
    unittest.main()
