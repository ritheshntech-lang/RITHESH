# LLM Gateway with Fallbacks

One FastAPI endpoint for structured support-ticket classification. It caps each attempt and the total request, validates the reply before returning it, and reports per-attempt latency, token usage and estimated cost. Mock mode deliberately times out the primary and returns through the secondary.

## Run offline

```sh
python -m pip install -r requirements.txt
python demo.py
python -m unittest -v
```

Or run `uvicorn gateway:create_app --factory --host 127.0.0.1` and POST JSON such as `{"message":"I was billed twice"}` to `/classify`. The seeded example is fictional; the mock costs are nominal, not billable usage.

## Connect actual providers (optional)

Set `LLM_MODE=live`, then configure both `LLM_PRIMARY_` and `LLM_SECONDARY_` prefixes with `URL` (full HTTPS chat-completions endpoint), `API_KEY` and `MODEL`. Both must support an OpenAI-compatible JSON response mode. Optional `INPUT_USD_PER_M` and `OUTPUT_USD_PER_M` pairs use operator-supplied USD per million tokens. Keep secrets out of the repo. Only send data to two vendors when both are approved to process it. This demo does not log or persist ticket text.

Fallback occurs after transient transport, timeout, rate-limit and server failures, or malformed model output. Other upstream rejections stop the request without forwarding it to the second provider. A timeout does not prove the upstream stopped or billed nothing; unknown usage/cost is shown as null, never as zero. No live vendor was called. A mocked HTTP transport verifies the adapter's request, response and token accounting. The endpoint is intended for localhost demos; add authentication, client limits, secure logging and approved data routing before deployment.

## Validation and request logs

Invalid JSON or an invalid input shape returns HTTP 422 with `{"error":"Invalid request","request_id":"<server-generated UUID>"}`. Match the UUID in the `X-Request-ID` response header to the `llm_gateway.requests` INFO event. A caller-supplied ID is ignored. App events for `POST /classify` include only an event name, request ID, numeric status and elapsed milliseconds. Unexpected errors within that boundary return a generic HTTP 500. Configure log levels separately for your web server, proxy and HTTP client; this only controls the gateway's own event and response boundaries.

Local tests use FastAPI's TestClient and fictional markers. They check malformed JSON, a forbidden request field, no upstream calls for invalid input, no echoed marker/header or exception details in invalid responses and captured app events, mocked timeout fallback, and valid and invalid provider output. A successful model summary can still contain text supplied to the provider. This demo does not redact or guarantee safe processing of production data.

## Optional cache-write receipt exercise (offline)

The existing OpenAI-compatible adapter is unchanged. This independent Python-only exercise illustrates one explicit reporting contract: two cache-write TTL buckets (5 minutes and 1 hour) are non-negative integers included within an already-known aggregate. The helper preserves the total by representing only disjoint component buckets, including an explicit unattributed remainder. It rejects boolean, negative, non-integer and over-attributed values rather than fabricating usage.

```sh
python demo_usage_receipt.py
python -m unittest -v test_usage_receipt
```

| Fictional aggregate | 5m | 1h | Unattributed | Correct total | Naive sum |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 60 | 40 | 0 | 100 | 200 |
| 100 | 60 | 20 | 20 | 100 | 180 |
| 100 | 0 | 0 | 100 | 100 | 100 |
| 100 | 80 | 40 | rejected | rejected | not reported |

The demo needs no dependencies beyond Python 3.11+, makes no model request, and uses fictional counts. The tests check the disjoint-sum invariant across all valid splits up to an aggregate of ten. A missing aggregate or missing TTL count is not treated as zero; a real adapter must first establish what the source fields mean. A real estimated cost would also need the applicable rates, units, and provider-specific contract; this helper makes no price or invoice assertion.

Inspired by the overlapping cache-creation accounting issue documented in [Langfuse Python SDK PR #2243](https://github.com/langfuse/langfuse-python/pull/2243), included in [v5.4.0](https://github.com/langfuse/langfuse-python/releases/tag/v5.4.0). This is a standalone synthetic lab, not a reproduction or integration of the SDK fix or live Anthropic usage reporting.
