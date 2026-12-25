"""A local, synthetic SQLite review-budget exercise. Never performs remediation."""
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

ACTION = "record_diagnostic_review"
MAX_BUDGET = 100
MAX_TIME = 2**63 - 1


class Rejected(ValueError):
    """A safe, payload-free gate rejection."""


def token(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}", value) is not None


def integer(value, maximum=MAX_TIME):
    return type(value) is int and 0 <= value <= maximum


def require_request(run_id, request_id, action, target):
    if not all(token(v) for v in (run_id, request_id, target)) or action != ACTION:
        raise Rejected("Invalid review request.")


class ReviewBudget:
    """The operator methods are trusted local fixture code, not authentication."""
    def __init__(self, path):
        try:
            self.db = sqlite3.connect(path, timeout=5, isolation_level=None)
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS runs(
                    run_id TEXT PRIMARY KEY, budget INTEGER NOT NULL CHECK(budget BETWEEN 0 AND 100));
                CREATE TABLE IF NOT EXISTS approvals(
                    run_id TEXT NOT NULL REFERENCES runs(run_id),
                    request_id TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL,
                    expires INTEGER NOT NULL, PRIMARY KEY(run_id, request_id));
                CREATE TABLE IF NOT EXISTS receipts(
                    run_id TEXT NOT NULL, request_id TEXT NOT NULL,
                    action TEXT NOT NULL, target TEXT NOT NULL,
                    receipt_id TEXT NOT NULL UNIQUE, accepted_at INTEGER NOT NULL,
                    PRIMARY KEY(run_id, request_id),
                    FOREIGN KEY(run_id, request_id) REFERENCES approvals(run_id, request_id));
            """)
        except sqlite3.Error:
            if hasattr(self, "db"):
                self.db.close()
            raise Rejected("Review store unavailable.") from None

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        try:
            self.db.execute("BEGIN IMMEDIATE")
            yield
            self.db.commit()
        except BaseException as exc:
            try:
                self.db.rollback()
            except sqlite3.Error:
                pass
            if isinstance(exc, sqlite3.Error):
                raise Rejected("Review store unavailable.") from None
            raise

    def _budget(self, run_id):
        row = self.db.execute("SELECT budget FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise Rejected("Unknown review run.")
        return row[0]

    def create_run(self, run_id, budget):
        if not token(run_id) or not integer(budget, MAX_BUDGET):
            raise Rejected("Invalid review run.")
        with self.transaction():
            self.db.execute("INSERT OR IGNORE INTO runs VALUES (?,?)", (run_id, budget))
            if self._budget(run_id) != budget:
                raise Rejected("Run budget is immutable.")

    def approve(self, run_id, request_id, action, target, expires):
        require_request(run_id, request_id, action, target)
        if not integer(expires):
            raise Rejected("Invalid approval expiry.")
        with self.transaction():
            self._budget(run_id)
            old = self.db.execute("SELECT action,target,expires FROM approvals WHERE run_id=? AND request_id=?",
                                  (run_id, request_id)).fetchone()
            if old is None:
                self.db.execute("INSERT INTO approvals VALUES (?,?,?,?,?)", (run_id,request_id,action,target,expires))
            elif old != (action,target,expires):
                raise Rejected("Conflicting approval.")

    def dispatch(self, run_id, request_id, action, target, now):
        require_request(run_id, request_id, action, target)
        if not integer(now):
            raise Rejected("Invalid review clock.")
        with self.transaction():
            budget = self._budget(run_id)
            old = self.db.execute(
                "SELECT action,target,receipt_id,accepted_at FROM receipts WHERE run_id=? AND request_id=?",
                (run_id,request_id)).fetchone()
            if old is not None:
                if old[:2] != (action,target):
                    raise Rejected("Conflicting review request.")
                receipt_id, accepted_at = old[2:]
            else:
                approval = self.db.execute(
                    "SELECT action,target,expires FROM approvals WHERE run_id=? AND request_id=?",
                    (run_id,request_id)).fetchone()
                if approval is None or approval[:2] != (action,target):
                    raise Rejected("Matching approval required.")
                if now >= approval[2]:
                    raise Rejected("Approval expired.")
                used = self.db.execute("SELECT COUNT(*) FROM receipts WHERE run_id=?", (run_id,)).fetchone()[0]
                if used >= budget:
                    raise Rejected("Review budget exhausted.")
                receipt_id, accepted_at = uuid4().hex, now
                self.db.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?)",
                                (run_id,request_id,action,target,receipt_id,accepted_at))
        return {"receipt_id": receipt_id, "run_id": run_id, "request_id": request_id,
                "action": action, "target": target, "accepted_at": accepted_at,
                "status": "diagnostic_review_recorded", "remediation_executed": False}


def main():
    # Fixed local fixture clock; no user input, network, persistent external state or credentials.
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "review.sqlite"
        with closing(ReviewBudget(path)) as store:
            store.create_run("run-demo", 1)
            store.approve("run-demo", "request-1", ACTION, "checkout", 1100)
            store.approve("run-demo", "request-2", ACTION, "catalog", 1100)
            first = store.dispatch("run-demo", "request-1", ACTION, "checkout", 1000)
        with closing(ReviewBudget(path)) as store:
            replay = store.dispatch("run-demo", "request-1", ACTION, "checkout", 1200)
            try:
                store.dispatch("run-demo", "request-2", ACTION, "catalog", 1001)
            except Rejected as exc:
                rejection = str(exc)
            else:
                raise RuntimeError("Budget exercise did not reject.")
            print(json.dumps({"same_receipt_after_restart": first == replay,
                              "receipt_count": store.db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0],
                              "next_request": rejection, "remediation_executed": first["remediation_executed"]}))


if __name__ == "__main__":
    main()
