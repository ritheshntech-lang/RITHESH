import io
from http.server import ThreadingHTTPServer
from threading import Thread
import unittest
from benchmark import benchmark, request_once, sse_lines, stats
from mock_server import Handler

class BenchmarkTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_sse_multiline(self):
        self.assertEqual(list(sse_lines(io.BytesIO(b":comment\r\ndata: hello\r\ndata: world\r\n\r\n"))), ["hello\nworld"])

    def test_fake_stream(self):
        r = benchmark(self.url, "mock", 6, 2, 8, 5, 1)
        self.assertEqual(r["succeeded"], 6)
        self.assertEqual(r["usage_coverage"], 6)
        self.assertEqual(r["error_rate"], 0)
        self.assertGreater(r["completion_tokens_per_s"], 0)
        self.assertLessEqual(r["ttft"]["p95_ms"], r["end_to_end"]["p95_ms"])

    def test_http_error_is_a_failure(self):
        r = request_once(self.url + "/wrong", "mock", "prompt", 8, 5)
        self.assertIn("404", r["error"])
        self.assertIsNone(r["ttft_s"])

    def test_p95_nearest_rank(self):
        self.assertEqual(stats([x / 1000 for x in range(1, 21)])["p95_ms"], 19)

if __name__ == "__main__":
    unittest.main()
