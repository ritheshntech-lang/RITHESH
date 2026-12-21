# Support Engineer Copilot

A local, read-only retrieval demo for support questions over ten fictional runbooks. A question goes through retrieval and an evidence check before the tool returns a cited answer or a handoff. It returns the original runbook passage, not generated troubleshooting steps. No keys, model account, or ticket-system access are needed.

## Quick start (Python 3.11+)

    python copilot.py 'Why did my webhook return HTTP 500?'
    python copilot.py 'How do I update my home address?'
    python evaluate.py
    python -m unittest discover -s tests -v

The first answer cites RB-02; the second returns a handoff with no citations. Handoff is an output state, not a ticket or notification. Citations identify [runbooks.json](runbooks.json) entries by ID.

## HTTP API, optional

    python -m pip install -r requirements.txt
    python -m uvicorn api:app --host 127.0.0.1 --port 8010

    curl -sS http://127.0.0.1:8010/ask -H 'Content-Type: application/json' -d '{"question":"database connection pool timeout","mode":"hybrid"}'

Leave this unauthenticated demo on localhost. It reads a checked-in corpus; there is no tenant isolation.

## Retrieval and evaluation

- **Vector baseline:** cosine similarity on 256-dimensional signed feature-hashed token vectors. These are deterministic local embeddings, not learned semantic embeddings.
- **Hybrid + rerank:** blend cosine similarity and a BM25-style lexical score, then weight query-term and title coverage in the final score.
- **Answer gate:** require enough matching evidence and a clear lead over the runner-up. Thresholds are development heuristics, not calibrated probabilities.

Run evaluate.py on the same 22 checked-in questions (17 supported and five unsupported):

| Mode | Correct response or handoff | Recall@3 | Mean reciprocal rank | Unsupported handed off |
| --- | ---: | ---: | ---: | ---: |
| Vector | 20/22 | 17/17 | 1.0 | 5/5 |
| Hybrid | 22/22 | 17/17 | 1.0 | 5/5 |

Both modes ranked the right document first on the 17 supported questions; the difference on this fixture comes from the response gate, not improved rank. The small synthetic development fixture is not an independent or production benchmark.

## Supplemental evaluation: paraphrases and near misses

Run `python3 evaluate_paraphrases.py` locally. Twenty additional synthetic questions use the same ten runbooks and unchanged ranking and answer thresholds. Ten are paraphrased covered scenarios; ten are unsupported, including nearby questions whose exact answer does not appear in the runbooks. None repeats the original evaluation's wording exactly. This is a small, author-designed holdout, not production traffic or a security evaluation.

| Mode | Correct citation on supported cases | Recall@3 (supported) | Unsupported handed off without a citation |
| --- | ---: | ---: | ---: |
| Vector | 3/10 | 9/10 | 7/10 |
| Hybrid | 4/10 | 9/10 | 6/10 |

In both modes the right runbook usually ranked in the top three, but much less often reached the final answer. For example, both handed off “The replacement Kubernetes pods never become ready for traffic” despite the readiness runbook. Hybrid gave one more correct supported answer and one more incorrect answer on unsupported inputs than vector in this sample. The runner prints every mismatch; do not lower the evidence threshold based on recall alone. Keep this set frozen when tuning and verify on separately labeled new questions.

## LangGraph and pgvector, optional

    python -m pip install -r requirements-optional.txt
    python copilot.py 'webhook returns HTTP 500' --langgraph

The LangGraph adapter executes the same retrieve → conditional answer or handoff state graph. Set COPILOT_LANGGRAPH=1 to enable the graph through HTTP.

For pgvector, set COPILOT_PG_DSN (outside source control) to a disposable Postgres database you own, with pgvector installed and permission to create the extension and a demo table. Run python pg_backend.py to seed the ten fictional vectors, then start the FastAPI entry point with COPILOT_PG_DSN set. It queries Postgres for similarity but uses the same local text and retrieval gate. The standard CLI and evaluation do not need a database. An isolated smoke run verified PostgreSQL 16.2 / pgvector 0.6.2 seeding and six results matching the local backend across both retrieval modes.

Extractive output makes citation checks easy but cannot synthesize multiple runbooks. Feature hashing is cheap and reproducible but weak on unfamiliar wording. Production use would require validated source access, unseen eval questions, and an operational review queue.
