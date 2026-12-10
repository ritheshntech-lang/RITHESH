"""Small HTTP application used as a defensive delivery lab."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class App(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/health"):
            self.send_error(404)
            return
        ready = os.environ.get("APP_READY", "1") == "1"
        response = json.dumps({"build": os.environ.get("BUILD_ID", "local"), "ready": ready}).encode()
        self.send_response(200 if ready or self.path == "/" else 503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)
    def log_message(self, *_):
        pass


def main():
    with ThreadingHTTPServer((os.getenv("APP_HOST", "127.0.0.1"), int(os.getenv("APP_PORT", "8080"))), App) as server:
        # A local subprocess demo uses the explicit first line to learn the bound port.
        print(server.server_port, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
