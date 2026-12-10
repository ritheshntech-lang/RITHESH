# LLM serving benchmark

A standard-library load driver for an OpenAI-compatible streaming **vLLM** endpoint. It measures time to first non-empty text delta (TTFT), end-to-end latency, request throughput, error rate, and reported completion tokens per second. Percentiles exclude failed requests; error rate uses all measured requests. For TTFT, chunk arrival (not server-side token timing) is measured, so network, protocol, and client overhead are included. It does not approximate token counts from bytes. The driver uses bounded concurrent workers and excludes warmups.

## Reproduce locally, without a GPU

Python 3.10+. In one shell run `python mock_server.py --port 8000`; in another:

```sh
python benchmark.py --model mock --config loopback-sse --target-kind mock \
  --requests 12 --concurrency 3 --warmups 2 --output mock-results.json
python -m unittest -v
```

The mock fixture tests streaming parsing, timings, error handling and report plumbing. Its speed is **not** GPU or model performance.

## Two-configuration experiment on your own vLLM server

Use an environment with a compatible GPU and an installed, pinned vLLM release. Record model revision, vLLM version, GPU allocation, precision, CUDA/driver, network/client location and relevant server logs. The example uses a small model; download/cache it before comparing. Use a private endpoint or secure access; do not benchmark infrastructure you do not control or have permission to test.

1. Serve `Qwen/Qwen2.5-0.5B-Instruct`: `vllm serve Qwen/Qwen2.5-0.5B-Instruct --host 127.0.0.1 --port 8000 --max-num-seqs 8`.
2. After readiness, run the driver below with configuration name A. Repeat at least three times; preserve the separate JSONs.
3. Stop the server. Repeat with identical software, hardware and arguments except `--max-num-seqs 32`, configuration name B. If the machine cannot sustain both configs without memory pressure, reduce both limits; record the change. Compare medians across repeated runs.

```sh
python benchmark.py --model Qwen/Qwen2.5-0.5B-Instruct \
  --config A-max-num-seqs-8 --target-kind vllm \
  --requests 100 --concurrency 16 --warmups 8 --max-tokens 64 --output a-run1.json
```

If a server requires auth, set `VLLM_API_KEY` using your local secret mechanism. Remember that every prompt is repeated: caching may affect results. Track this in both runs or design a fixed non-repeating corpus when testing real workload diversity. Compare p95 TTFT, p95 end-to-end, completed tokens/s and errors together; a higher tokens/s result with a higher error rate is not automatically better. No GPU execution or performance claim is included here.
