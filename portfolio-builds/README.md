# AI Engineering Portfolio Labs

Eight independent, reproducible demos spanning applied AI, backend integrations,
platform reliability, and model engineering. Inputs are fictional or synthetic.
Each project has its own setup, demo, and tests. No project is presented as a
production deployment, and the local demos do not need customer data.

## Project map

| # | Project | What to look for |
|---|---|---|
| 1 | [Support Engineer Copilot](support-copilot/) | Compare retrieval methods and see whether answers cite appropriate runbooks or abstain. |
| 2 | [Reliable Webhook Gateway](webhook-gateway/) | Send the same event twice and verify recovery after a simulated downstream outage. |
| 3 | [MCP Developer Docs Assistant](mcp-docs/) | Discover the tools over MCP and trace an answer back to the relevant API version. |
| 4 | [LLM Gateway with Fallbacks](llm-gateway/) | Observe timeout fallback, output validation, and per-provider accounting. |
| 5 | [Incident Triage Copilot](incident-triage/) | Follow an alert burst to the supporting telemetry and human-reviewed runbook suggestions. |
| 6 | [Secure Release Pipeline](secure-release/) | See a failed check block release and rehearse a rollback after a failed health check. |
| 7 | [LLM Serving Benchmark](serving-benchmark/) | Compare measured throughput and latency across configurations; distinguish mock timings from GPU results. |
| 8 | [Fine-Tuned Ticket Classifier](ticket-classifier/) | Compare approaches on the same held-out labels and inspect class-level errors. |

## Reviewing the work

Start with projects **1** and **2**. Together they show evaluated AI behavior
and an integration that can recover from failure. For a platform interview, add
**5** or **6**; for inference, add **7**.

Use each README's offline demo first. Only start optional external services
with explicit credentials and your own test resources. See
[verification notes](VERIFICATION.md) for the results from the delivery
environment and the checks that still need other infrastructure.

### Run the local test suites

From the repository root with Python 3.11 or newer:

```sh
python -m venv .venv
# Activate .venv, then:
python -m pip install -r portfolio-builds/verification-requirements.txt
python portfolio-builds/verify.py
```

Pass one or more lab directory names to run only those suites. Optional service
setup and full evaluation commands are in each lab's README.
