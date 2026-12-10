"""Measure an OpenAI-compatible SSE chat-completions endpoint."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import statistics
from time import perf_counter
from urllib.request import Request, urlopen

PROMPTS = [
    "Write a five-line Bash script that checks whether a directory exists.",
    "Explain Kubernetes readiness versus liveness in two sentences.",
    "Write a short checklist for recovering from a failed deployment.",
    "Describe how a work queue helps a system handle spikes in load.",
]

def sse_lines(stream):
    """Parse multi-line SSE data fields, ignoring comments and unknown fields."""
    data = []
    for raw in stream:
        line = raw.decode("utf-8").rstrip("\r\n")
        if not line:
            if data:
                yield "\n".join(data)
                data = []
        elif line.startswith("data:"):
            data.append(line[5:].lstrip(" "))
    if data:
        yield "\n".join(data)

def request_once(base_url, model, prompt, max_tokens, timeout):
    started = perf_counter()
    ttft = None
    tokens = None
    completed = False
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if token := os.environ.get("VLLM_API_KEY"):
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps({
        "model": model, "messages": [{"role": "user", "content": prompt}],
        "stream": True, "stream_options": {"include_usage": True},
        "max_tokens": max_tokens, "temperature": 0
    }).encode()
    req = Request(base_url.rstrip("/") + "/chat/completions", data=data, headers=headers)
    try:
        with urlopen(req, timeout=timeout) as response:
            if response.headers.get_content_type() != "text/event-stream":
                raise ValueError("server did not return a text/event-stream response")
            for payload in sse_lines(response):
                if payload == "[DONE]":
                    completed = True
                    break
                event = json.loads(payload)
                if event.get("error"):
                    raise ValueError("server returned a streaming error")
                for choice in event.get("choices", []):
                    if ttft is None and choice.get("delta", {}).get("content"):
                        ttft = perf_counter() - started
                usage = event.get("usage") or {}
                if isinstance(usage.get("completion_tokens"), int):
                    tokens = usage["completion_tokens"]
        if not completed or ttft is None:
            raise ValueError("incomplete stream or no generated text")
        return {"ttft_s": ttft, "latency_s": perf_counter() - started,
                "completion_tokens": tokens, "error": None}
    except (OSError, ValueError) as exc:
        # HTTPError's string contains only status/reason; never log auth/prompt.
        return {"ttft_s": None, "latency_s": perf_counter() - started,
                "completion_tokens": None, "error": str(exc)}

def stats(values):
    if not values:
        return None
    ordered = sorted(values)
    return {"p50_ms": round(statistics.median(ordered) * 1000, 2),
            "p95_ms": round(ordered[math.ceil(.95 * len(ordered)) - 1] * 1000, 2)}

def benchmark(base_url, model, requests, concurrency, max_tokens, timeout, warmups):
    def work(i):
        return request_once(base_url, model, PROMPTS[i % len(PROMPTS)], max_tokens, timeout)
    for i in range(warmups):
        warmup = work(i)
        if warmup["error"]:
            raise RuntimeError(f"Warmup failed: {warmup['error']}")
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        rows = list(pool.map(work, range(requests)))
    elapsed = perf_counter() - started
    ok = [x for x in rows if not x["error"]]
    counts = [x["completion_tokens"] for x in ok if x["completion_tokens"] is not None]
    return {"model": model, "requests": requests, "concurrency": concurrency,
            "max_tokens": max_tokens, "warmups": warmups,
            "pattern": "closed loop; warmups excluded; 4 fixed prompts",
            "elapsed_s": round(elapsed, 4), "succeeded": len(ok),
            "errors": [x["error"] for x in rows if x["error"]],
            "error_rate": (requests - len(ok)) / requests,
            "requests_per_s": round(len(ok) / elapsed, 2),
            "ttft": stats([x["ttft_s"] for x in ok]),
            "end_to_end": stats([x["latency_s"] for x in ok]),
            "usage_coverage": len(counts),
            "completion_tokens_per_s": round(sum(counts) / elapsed, 2)
                    if counts and len(counts) == len(ok) else None}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--model", required=True)
    parser.add_argument("--requests", type=int, default=40)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--max-tokens", type=int, default=64)
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--warmups", type=int, default=4)
    parser.add_argument("--config", required=True, help="Record server settings label")
    parser.add_argument("--target-kind", choices=["mock", "vllm"], required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if min(args.requests, args.concurrency, args.max_tokens, args.timeout) <= 0 or args.warmups < 0:
        parser.error("requests, concurrency, max-tokens and timeout must be positive; warmups nonnegative")
    try:
        result = benchmark(args.url, args.model, args.requests, args.concurrency,
                           args.max_tokens, args.timeout, args.warmups)
    except RuntimeError as exc:
        parser.exit(2, f"{exc}\n")
    result.update(config=args.config, target_kind=args.target_kind)
    output = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    print(output, end="")
    return 1 if result["errors"] else 0

if __name__ == "__main__":
    raise SystemExit(main())
