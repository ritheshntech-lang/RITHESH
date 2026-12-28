"""Single-sender offline outbox rehearsal. A gateway ACK is not CRM delivery."""
from contextlib import closing, contextmanager
import sqlite3
import time
from gateway import Event, signature

class Outbox:
    def __init__(self, path):
        self.path = str(path)
        with self.db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS outbox (
                id TEXT PRIMARY KEY, body TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('pending', 'acknowledged', 'conflict')),
                attempts INTEGER NOT NULL DEFAULT 0
            )""")

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            with db:
                yield db

    def enqueue(self, event):
        event = Event.model_validate(event)
        body = event.model_dump_json()
        with self.db() as db:
            cur = db.execute("INSERT INTO outbox(id,body,state) VALUES (?,?,'pending') ON CONFLICT(id) DO NOTHING", (event.id, body))
            if cur.rowcount:
                return "queued"
            saved = db.execute("SELECT body FROM outbox WHERE id=?", (event.id,)).fetchone()[0]
            return "duplicate" if saved == body else "conflict"

    def status(self, event_id):
        with self.db() as db:
            row = db.execute("SELECT state, attempts FROM outbox WHERE id=?", (event_id,)).fetchone()
        return {"state": row[0], "attempts": row[1]} if row else None

    def flush_one(self, send):
        """One explicit attempt; call only from one sender when connected.

        send(id, exact_body) returns a response with status_code and json().
        Exceptions or malformed acknowledgments leave the record pending.
        """
        with self.db() as db:
            row = db.execute("SELECT id,body FROM outbox WHERE state='pending' ORDER BY rowid LIMIT 1").fetchone()
            if row is None:
                return "idle"
            eid, body = row
            db.execute("UPDATE outbox SET attempts=attempts+1 WHERE id=?", (eid,))
        # Committed attempt before I/O. A crash therefore cannot erase the record.
        try:
            response = send(eid, body.encode("utf-8"))
            if response.status_code == 409:
                state = "conflict"
            elif response.status_code == 202:
                ack = response.json()
                if not isinstance(ack, dict) or ack.get("id") != eid or ack.get("status") not in ("accepted", "duplicate"):
                    return "retry"
                state = "acknowledged"
            else:
                return "retry"
        except (OSError, TimeoutError, ValueError):
            return "retry"
        with self.db() as db:
            db.execute("UPDATE outbox SET state=? WHERE id=? AND state='pending'", (state, eid))
        return state

def signed_sender(client, secret, clock=time.time):
    """Sign on every attempt; never persist the signing secret in the outbox."""
    def send(_eid, body):
        timestamp = str(int(clock()))
        import httpx
        try:
            return client.post("/webhooks/crm", content=body, headers={
                "x-webhook-timestamp": timestamp,
                "x-webhook-signature": signature(secret, timestamp, body),
            })
        except httpx.RequestError as exc:
            raise OSError("synthetic transport failure") from exc
    return send
