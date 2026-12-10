from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
import tempfile
import unittest
from dataset import LABELS, generate, load, save
from evaluate import NaiveBayes, metrics, prompt_messages, prompt_prediction

class ClassifierTest(unittest.TestCase):
    def test_family_and_text_isolation(self):
        a, b, c = generate().values()
        for i, x in enumerate((a, b, c)):
            for y in (a, b, c)[i+1:]:
                for field in ("id", "family", "text"):
                    self.assertFalse({r[field] for r in x} & {r[field] for r in y})

    def test_known_training_pattern(self):
        train = generate()["train"]
        self.assertEqual(NaiveBayes().fit(train).predict("charged twice for purchase"), "billing")

    def test_invalid_outputs_are_counted(self):
        m = metrics([{"label": s} for s in LABELS], [*LABELS[:-1], "explanation"])
        self.assertEqual(m["accuracy"], .75)
        self.assertEqual(m["invalid_outputs"], 1)
        self.assertEqual(m["confusion_expected_rows"]["service"]["invalid"], 1)

    def test_prompt_uses_train_examples_only(self):
        data = generate()
        row = data["test"][0]
        messages = prompt_messages(data["train"], row["text"])
        self.assertEqual(messages[-1], {"role": "user", "content": row["text"]})
        self.assertEqual([m["content"] for m in messages if m["role"] == "assistant"], list(LABELS))
        self.assertNotIn(messages[-1], messages[:-1])

    def test_prompt_transport_with_mock_endpoint(self):
        observed = []
        class Fixture(BaseHTTPRequestHandler):
            def do_POST(self):
                observed.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"choices":[{"message":{"content":"access"}}]}')
            def log_message(self, *args):
                pass
        with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                actual = prompt_prediction(generate()["train"], "Need to log in",
                                           f"http://127.0.0.1:{server.server_port}/v1", "mock")
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(actual, "access")
        path, payload = observed.pop()
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(payload["temperature"], 0)
        self.assertEqual(payload["messages"][-1], {"role": "user", "content": "Need to log in"})

    def test_roundtrip_dataset(self):
        with tempfile.TemporaryDirectory() as directory:
            save(Path(directory))
            self.assertEqual(load(directory, "test"), generate()["test"])

if __name__ == "__main__":
    unittest.main()
