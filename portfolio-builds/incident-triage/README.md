# Incident Triage Copilot

Turn a flood of synthetic alerts into a short queue for an operator. The output groups by service and signal in a five-minute window, collapses exact duplicate records, attaches nearby same-service log lines by ID, and offers an allowlisted runbook suggestion only when there is evidence. It never executes remediation. This deterministic demo does not use an LLM or claim to identify root cause.

## Run offline

From this directory, with Python 3.10 or later and no tokens:

```sh
python triage.py
python -m unittest -v
python triage.py --serve
# In another terminal:
curl -fsS http://127.0.0.1:8085/metrics
```

The sample has two incidents and four distinct alerts. Checkout has three alerts and cites `l-101` and `l-102`; the unrelated catalog database log is excluded. The catalog latency alert has insufficient evidence, so its report asks the operator to collect more. The local HTTP server is a demo, not a production ingest or action API.

## Input integrity

The input must be a JSON array of synthetic objects. Each event needs a nonblank string `id`, `service`, and `signal`; `kind` must be `alert` or `log`; `ts` must be an integer Unix timestamp (not a Boolean); and `synthetic` must be JSON `true`. Logs must have a nonblank `message`. Extra JSON fields are permitted and count toward record identity. Matching IDs must have identical JSON content (ignoring object key order). A conflicting ID, duplicate JSON object key, or invalid record rejects the whole batch before any report or HTTP server is started. The CLI exits 2 with a generic message, without printing input values. Alerts sort by time then ID; evidence ranks by proximity to the first alert, then by time and ID.

## Persistent review budget (separate local exercise)

The standard-library SQLite demo records a synthetic diagnostic review only; it cannot perform remediation. Run:

```sh
python -B review_budget.py
python -B -m unittest -v
```

The CLI uses a temporary on-disk SQLite file, a fixed fixture clock, and two connections opened sequentially. It establishes one immutable slot for a stable run ID, records an approved review, reopens the same database and returns the original receipt, then rejects a different request because the slot is used. Replays of an already recorded exact request return the original receipt even after expiry: no new operation or budget charge occurs. Fresh requests require matching unexpired approval; `now >= expires` is expired. The allowlisted action is `record_diagnostic_review`; approval binds run ID, request ID, action, target, expiry. Run budgets are integers 0–100; timestamps are nonnegative signed 64-bit integers, not Booleans. Identifier strings use a constrained ASCII token format.

SQLite uses `BEGIN IMMEDIATE`, uniqueness and foreign keys; an accepted receipt is the only budget charge. A conflicting approval, altered target, unknown run, invalid request, expired approval, or exhausted budget is rejected. The trusted fixture operator methods are not production authentication; the DB owner can alter the database. No live provider, LangGraph persistence integration, or network action is part of this extension.

**Observed 2026-12-25:** all 19 lab tests passed (9 new, 10 preceding), including two separate connections competing for the final slot, restart replay, approval rejection, and injected write rollback without leaking internal error text. The CLI reported `same_receipt_after_restart: true`, `receipt_count: 1`, budget exhaustion, and `remediation_executed: false`. The original triage CLI still reported 2 incidents, 4 unique alerts, 2 citations. The entire eight-lab suite was not rerun.

## Optional integrations

- **LangGraph:** install `requirements-langgraph.txt` in a virtual environment and run `python triage.py --engine langgraph`. This orchestrates the same grouping/evidence functions as two graph nodes; the default is the dependency-free path. No model provider is required.
- **Prometheus + Grafana:** with Docker Compose and access to pull images, run `docker compose -f monitoring/compose.yaml up`. Grafana at `http://127.0.0.1:3000` provisions the Synthetic Incident Triage dashboard (standard initial local Grafana login; do not expose it). Prometheus scrapes the Python exporter; the dashboard shows report counts, not a live incident stream. After use, run `docker compose -f monitoring/compose.yaml down`.
- Fixture timestamps are Unix seconds. Logs match only the same service and signal within five minutes of the incident boundary. Evidence is capped at three items. No external action is available even if the report is reviewed.

## Verification boundary

The default CLI, unit tests, and local HTTP endpoint are verifiable without infrastructure. Optional package and container paths require those runtimes; this is not a production incident-response deployment.
