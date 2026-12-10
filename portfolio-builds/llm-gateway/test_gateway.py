import unittest

from fastapi.testclient import TestClient
import httpx
from gateway import create_app, compatible_provider, mock_provider

class GatewayTest(unittest.TestCase):
    def request(self,*providers, total=1, attempt=0.03):
        return TestClient(create_app(providers,total,attempt)).post("/classify",json={"message":"Invoice question"})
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
