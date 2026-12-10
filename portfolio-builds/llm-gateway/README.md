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
