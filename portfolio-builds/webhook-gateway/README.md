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
