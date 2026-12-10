"""Durable webhook intake, worker leases, and a synthetic CRM."""
import hashlib
import hmac
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
 id TEXT PRIMARY KEY, body TEXT NOT NULL, status TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0, available DOUBLE PRECISION NOT NULL,
 lease_until DOUBLE PRECISION NOT NULL DEFAULT 0, lease_token TEXT
);
CREATE INDEX IF NOT EXISTS events_poll ON events(status, available, lease_until);
CREATE TABLE IF NOT EXISTS crm_records (id TEXT PRIMARY KEY, body TEXT NOT NULL);
"""

class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,80}$")
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=1, max_length=120)

def signature(secret: str, timestamp: str, body: bytes) -> str:
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()

class Store:
    def __init__(self, target: str):
        self.target = target
        self.postgres = target.startswith(("postgresql://", "postgres://"))

    @contextmanager
    def connection(self):
        if self.postgres:
            import psycopg
            db = psycopg.connect(self.target, connect_timeout=3)
        else:
            db = sqlite3.connect(self.target, timeout=5)
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def sql(self, db, query, args=()):
        return db.execute(query.replace("?", "%s") if self.postgres else query, args)

    def setup(self):
        with self.connection() as db:
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)

    def accept(self, event: Event, now: float) -> str:
        canonical = event.model_dump_json()
        with self.connection() as db:
            cursor = self.sql(db, "INSERT INTO events(id,body,status,available) VALUES (?,?,'queued',?) ON CONFLICT(id) DO NOTHING", (event.id, canonical, now))
            if cursor.rowcount:
                return "accepted"
            stored = self.sql(db, "SELECT body FROM events WHERE id=?", (event.id,)).fetchone()[0]
            return "duplicate" if stored == canonical else "conflict"

    def claim(self, now: float, lease: float = 30):
        # Split transactions avoid a SQLite read-to-write upgrade race. CAS below
        # ensures only the owner of an unexpired token can finish a delivery.
        with self.connection() as db:
            row = self.sql(db, "SELECT id,body,attempts FROM events WHERE (status='queued' AND available<=?) OR (status='leased' AND lease_until<=?) ORDER BY available,id LIMIT 1", (now, now)).fetchone()
        if row is None:
            return None
        token = uuid.uuid4().hex
        with self.connection() as db:
            cursor = self.sql(db, "UPDATE events SET status='leased',lease_until=?,lease_token=?,attempts=attempts+1 WHERE id=? AND attempts=? AND ((status='queued' AND available<=?) OR (status='leased' AND lease_until<=?))", (now+lease, token, row[0], row[2], now, now))
            if cursor.rowcount:
                return row[0], row[1], row[2]+1, token
        return None

    def finish(self, eid, token, status, available):
        with self.connection() as db:
            return bool(self.sql(db, "UPDATE events SET status=?,available=?,lease_until=0,lease_token=NULL WHERE id=? AND status='leased' AND lease_token=?", (status,available,eid,token)).rowcount)

    def status(self, eid):
        with self.connection() as db:
            row = self.sql(db, "SELECT status,attempts FROM events WHERE id=?", (eid,)).fetchone()
        return {"status": row[0], "attempts": row[1]} if row else None

    def write_mock_crm(self, eid, body):
        # Separate transaction models a write that survived a worker crash.
        # A real CRM must support the same stable idempotency key.
        with self.connection() as db:
            self.sql(db, "INSERT INTO crm_records(id,body) VALUES (?,?) ON CONFLICT(id) DO NOTHING", (eid,body))

    def crm_count(self):
        with self.connection() as db:
            return self.sql(db, "SELECT COUNT(*) FROM crm_records").fetchone()[0]

def work_once(store, deliver, now=None, max_attempts=5):
    now = time.time() if now is None else now
    claim = store.claim(now)
    if claim is None:
        return "idle"
    eid, body, attempt, token = claim
    if attempt > max_attempts:
        return "dead" if store.finish(eid, token, "dead", now) else "lease_lost"
    try:
        deliver(eid, body)
    except (OSError, TimeoutError):
        status = "dead" if attempt >= max_attempts else "queued"
        applied = store.finish(eid, token, status, now + min(2 ** attempt, 60))
        return ("retry" if status == "queued" else status) if applied else "lease_lost"
    return "delivered" if store.finish(eid, token, "delivered", now) else "lease_lost"

def create_app(store: Store, secret: str, clock=time.time):
    if not secret:
        raise ValueError("Set WEBHOOK_SECRET to a nonempty signing secret")
    store.setup()
    app = FastAPI(title="Reliable Webhook Gateway")

    @app.post("/webhooks/crm", status_code=202)
    async def receive(request: Request):
        ts = request.headers.get("x-webhook-timestamp", "")
        signed = request.headers.get("x-webhook-signature", "")
        now = clock()
        if not (ts.isascii() and ts.isdecimal() and len(ts) <= 12 and abs(now - int(ts)) <= 300):
            raise HTTPException(401, "Missing or stale signature")
        if len(signed) != 64 or not signed.isascii():
            raise HTTPException(401, "Invalid signature")
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 16384:
                raise HTTPException(413, "Body exceeds 16 KiB")
            body.extend(chunk)
        if not hmac.compare_digest(signature(secret, ts, bytes(body)), signed):
            raise HTTPException(401, "Invalid signature")
        try:
            event = Event.model_validate_json(bytes(body))
        except ValidationError as exc:
            raise HTTPException(422, "Invalid event") from exc
        from starlette.concurrency import run_in_threadpool
        result = await run_in_threadpool(store.accept, event, now)
        if result == "conflict":
            raise HTTPException(409, "Event ID already used with different data")
        return {"id": event.id, "status": result}

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app

def env_store():
    return Store(os.environ.get("DATABASE_URL", "gateway.sqlite3"))

def application():
    return create_app(env_store(), os.environ.get("WEBHOOK_SECRET", ""))
