# Verification notes

These checks ran locally on synthetic fixtures. They do not establish customer
impact, production readiness, security completeness, or model quality in a
real deployment. The project sources and all sample inputs are in this folder.

| Lab | Observed locally | Not established |
|---|---|---|
| 1. Support copilot | 8 tests; cited answers, abstention, real LangGraph branches, and six equivalent results across the local and pgvector backends. The 22-question development fixture scored 20/22 for vector and 22/22 for hybrid; both retrieved the expected document in the top three for all 17 supported questions. | Independent RAG evaluation or scalability. |
| 2. Webhook gateway | Prior demo delivered one record after two attempts; four earlier tests exercised disposable PostgreSQL 16.2. Dec 26: 16 local SQLite tests (6 prior, 10 new). Signed HTTP intake, duplicate, retry and reopen retain unique counts; simulated missing failure gives gap 1 and investigation; balanced wrong category is detected; scope/cut/epoch/lag guards are inconclusive. | Production CRM behavior, live PostgreSQL verification for the new cases, real collector/exporter loss, or historical cohort reconciliation. |
| 3. MCP docs | 6 tests; real MCP stdio tool discovery and calls, including a deprecated route and its cited replacement. | Live API or external MCP client integration. |
| 4. LLM gateway | 6 tests; loopback API adapter, mock provider timeout and fallback, schema checks, and usage accounting. | Hosted model calls, actual billable costs. |
| 5. Incident triage | Dec 24: 10 tests passed, including 120 event-order permutations; validates entire synthetic batch, collapses exact duplicates, rejects conflicting IDs/fields, preserves original CLI report and localhost metrics (2 incidents / 4 alerts / 2 citations). Suggestions remain review-only. See [revision](https://github.com/ritheshntech-lang/RITHESH/commit/60b8e16b628f69bb2aa3b314e55b91274f0f6265). An earlier revision exercised LangGraph; the Dec 24 run used the offline path. Dec 25: 19 local lab tests passed (9 new plus preceding 10). SQLite diagnostic-review receipt replay survived reopening, two separate connections accepted at most one final-slot request, and an injected write rollback left no charge. Original CLI counts preserved. | Updated LangGraph path, Prometheus/Grafana deployment, source authenticity, production authentication, distributed budgets, or real incident outcomes. |
| 6. Secure release | 2 integration tests; a local HTTP 503 blocks the candidate and a stable HTTP 200 remains available. Helm lint and template succeeded. | Container scan and cluster/GitOps deployment or rollback; the local release decision is a rehearsal. |
| 7. Serving benchmark | 4 tests; 12/12 successful requests to the loopback mock SSE service, zero errors. | Any GPU, vLLM, or real-model latency/throughput results. |
| 8. Ticket classifier | 6 tests; trained Naive Bayes and a pinned DistilBERT LoRA adapter on CPU. On the same 48-ticket synthetic holdout: 66.7% / 0.676 macro-F1 (baseline) versus 87.5% / 0.867 (LoRA). | Live-model prompt quality or production ticket performance. |

**Prior suite result:** 42 passing local tests using the documented dependencies. On Dec 24 the revised Incident Triage lab alone passed 10 tests; Dec 25 the expanded lab alone passed 19. Dec 26 the Webhook Gateway suite alone passed 16. The full eight-lab suite was not rerun.
