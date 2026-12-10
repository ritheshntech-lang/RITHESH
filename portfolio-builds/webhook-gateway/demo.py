"""Offline deterministic demo, through HTTP intake and durable worker."""
import json
from pathlib import Path
import tempfile
from fastapi.testclient import TestClient
from gateway import Store, create_app, signature, work_once

def run():
    now = 1_800_000_000
    secret = "synthetic-local-demo-only"
    with tempfile.TemporaryDirectory() as tmp:
        file = str(Path(tmp) / "demo.sqlite3")
        store = Store(file)
        client = TestClient(create_app(store, secret, lambda: now))
        body = json.dumps({"id":"demo-42","email":"demo@example.test","name":"Fictional Customer"}).encode()
        ts = str(now)
        headers = {"X-Webhook-Timestamp":ts,"X-Webhook-Signature":signature(secret,ts,body)}
        first = client.post("/webhooks/crm", content=body, headers=headers).json()
        duplicate = client.post("/webhooks/crm", content=body, headers=headers).json()
        def outage(*_):
            raise OSError("synthetic outage")
        down = work_once(store, outage, now)
        store = Store(file)  # new instance, same durable file
        before_retry = work_once(store, store.write_mock_crm, now + 1)
        recovered = work_once(store, store.write_mock_crm, now + 2)
        return {"intake":first,"repeat":duplicate,"outage":down,"early_poll":before_retry,
                "recovery":recovered,"event":store.status("demo-42"),"crm_records":store.crm_count()}

if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
