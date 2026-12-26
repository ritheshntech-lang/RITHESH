# Reliable Webhook Gateway

Accept HMAC-signed CRM events, store them durably, and have a separate worker deliver them to a deliberately synthetic CRM. Replays create one event and one CRM record. A reused ID with different data returns 409.

## Run the offline demo

```sh
python -m pip install -r requirements.txt
python demo.py
python -m unittest -v
```

The demo uses FastAPI HTTP intake and a temporary SQLite file. It sends a fictional event twice, simulates an outage, creates a fresh database handle to prove state persists, and retries after backoff. The expected result is one CRM record after two delivery attempts. It makes no network calls.

## Run separate processes

Set a strong randomly generated `WEBHOOK_SECRET` in your shell (never commit it), then run `uvicorn gateway:application --factory --host 127.0.0.1` and `python worker.py` in separate terminals. Use the same `DATABASE_URL` in both, or run both in the same folder for the SQLite default. `python worker.py --outage --once` simulates a single CRM failure. `demo.py` is an example of signing the exact request body with a Unix-second timestamp. The service rejects signatures older or newer than five minutes and bounds request bodies to 16 KiB.

For PostgreSQL, install `requirements-postgres.txt` and point `DATABASE_URL` to a dedicated database using a `postgresql://` DSN. The same schema and lease queries work through psycopg. For DB integration tests set `TEST_DATABASE_URL` to a **new empty throwaway database** per invocation; tests leave rows behind in that database. In addition to the SQLite offline demo, four gateway tests exercised a disposable PostgreSQL 16.2 database. No real CRM or WhatsApp is connected.

## Delivery tradeoff

The worker uses leased claims and compare-and-set completion, with bounded exponential retries and a terminal status after five attempts. This is at-least-once delivery; actual one-record semantics depend on the destination honoring the stable event ID. Tests cover both a crash after the CRM write but before acknowledging it and a distinct response-loss case: the mock CRM commits, the delivery callback raises `TimeoutError`, the worker waits through its retry backoff, then sends the same event ID and payload. At synthetic times 1000, 1001, and 1002 the worker reports `retry`, `idle`, and `delivered`, respectively; two attempts produce one new CRM record. The response-loss regression passed as part of six local SQLite tests; it does not establish exactly-once transport, production CRM guarantees, or PostgreSQL behavior for the new case. Before public deployment, add TLS, queue/DB limits, retention and operational policies, monitoring, permissions, and a reviewed retry/dead-letter workflow. Do not expose the sample as a public production endpoint.

## Local telemetry completeness check (Dec 26, 2026)

`reconcile.py` reads aggregate retained gateway states with one grouped SQL query. Each unique accepted ID is counted once; queued and leased records are pending, delivered records are successful, and dead records are terminal failures. It compares that retained snapshot with an explicitly synthetic monitoring snapshot, not a live OpenTelemetry exporter or a production dashboard.

```sh
python -m unittest -v test_reconcile
python -m unittest -v
```

Observed on a temporary SQLite gateway through signed HTTP intake and the worker: three accepted jobs, duplicate A, one delivered, one dead, one pending. Dropping the simulated failure signal gives observed counts (3, 1, 0, 1), gap 1, and `investigate`; matching counts return `matching_counts`, not proof that every job was observed. Swapping two outcome categories is detected even when the total balances. Retries, leased records and database reopening do not inflate unique acceptance. Mismatched scope, logical cut or supplied counter epoch, and an unelapsed lag window, are inconclusive rather than alarms. Ten new tests plus six prior gateway tests passed locally.

The logical cut and counter epoch are asserted by the fixture caller: the schema does not retain historical state transitions, infer counter resets, or query a historical cohort, and this module does not demonstrate actual loss in a live collector. Do not compare unrelated windows, sampled traces or lifetime counters to a current pending gauge. A matched count can hide offsetting omissions or duplicate signals; investigate persistent differences against durable job history and separate exporter monitoring. The diagnostic returns counts and category deltas, never job IDs or event payloads. Keep it internal; there is no new HTTP endpoint. Live PostgreSQL and OpenTelemetry integration remain unverified for this extension.

Reference: [OpenTelemetry: detecting missing telemetry](https://opentelemetry.io/docs/concepts/instrumentation/telemetry-completeness/).
