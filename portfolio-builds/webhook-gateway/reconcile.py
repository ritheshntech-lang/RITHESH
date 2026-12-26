"""Offline, aggregate-only reconciliation of one retained gateway dataset.

This lab consumes a synthetic monitoring snapshot, not a live metric backend.
The caller must construct snapshots for the same retained set and logical cut.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Counts:
    accepted: int
    delivered: int
    dead: int
    pending: int

    def __post_init__(self):
        if any(type(v) is not int or v < 0 for v in self.values()):
            raise ValueError("counts must be nonnegative integers")

    def values(self):
        return self.accepted, self.delivered, self.dead, self.pending

    @property
    def gap(self):
        return self.accepted - self.delivered - self.dead - self.pending


@dataclass(frozen=True)
class Snapshot:
    scope: str
    cut: int
    epoch: str
    counts: Counts

    def __post_init__(self):
        if not isinstance(self.scope, str) or not self.scope.strip():
            raise ValueError("scope required")
        if type(self.cut) is not int or self.cut < 0:
            raise ValueError("invalid logical cut")
        if not isinstance(self.epoch, str) or not self.epoch.strip():
            raise ValueError("counter epoch required")
        if not isinstance(self.counts, Counts):
            raise ValueError("counts required")


def retained_snapshot(store, *, scope, cut, epoch):
    # One grouped SELECT gives a consistent snapshot of the retained set.
    # queued/leased represent unfinished work, not additional accepted IDs.
    with store.connection() as db:
        rows = store.sql(db, "SELECT status, COUNT(*) FROM events GROUP BY status").fetchall()
    by_status = dict(rows)
    if set(by_status) - {"queued", "leased", "delivered", "dead"}:
        raise ValueError("unknown retained state")
    counts = Counts(
        sum(by_status.values()), by_status.get("delivered", 0),
        by_status.get("dead", 0), by_status.get("queued", 0) + by_status.get("leased", 0),
    )
    return Snapshot(scope, cut, epoch, counts)


def compare(retained, observed, *, now, lag_seconds):
    """Return a bounded diagnostic, never an inference that a job was lost.

    `cut` labels a consistent fixture snapshot, not a SQL historical query.
    Epoch is supplied by the observer; this code does not detect resets itself.
    """
    if type(now) is not int or type(lag_seconds) is not int or lag_seconds < 0:
        raise ValueError("invalid comparison time")
    if retained.counts.gap:
        return {"status": "inconclusive", "reason": "retained_counts_unbalanced"}
    if retained.scope != observed.scope:
        return {"status": "inconclusive", "reason": "scope_mismatch"}
    if retained.cut != observed.cut or now < retained.cut:
        return {"status": "inconclusive", "reason": "cut_mismatch"}
    if retained.epoch != observed.epoch:
        return {"status": "inconclusive", "reason": "counter_epoch_mismatch"}
    if now - retained.cut < lag_seconds:
        return {"status": "inconclusive", "reason": "collection_lag"}
    fields = ("accepted", "delivered", "dead", "pending")
    delta = {
        key: a - b for key, a, b in zip(fields, retained.counts.values(), observed.counts.values())
    }
    # Matching totals alone can conceal a swapped outcome category.
    return {
        "status": "matching_counts" if not any(delta.values()) else "investigate",
        "observed_gap": observed.counts.gap,
        "retained_minus_observed": delta,
    }
