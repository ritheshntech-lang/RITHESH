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
    COPILOT_FIXTURE_PRINCIPAL=alpha-platform python -m uvicorn api:app --host 127.0.0.1 --port 8010

    curl -sS http://127.0.0.1:8010/ask -H 'Content-Type: application/json' -d '{"question":"database connection pool timeout","mode":"hybrid"}'

The server operator selects one fictional workspace/team identity at startup. The request cannot choose or override it. An unset or unknown fixture principal is denied with HTTP 403. The scope filters the corpus before vector and lexical search; citations and returned passages can only come from that permitted corpus.

| Fixture principal | Permitted runbooks |
| --- | --- |
| alpha-support | RB-01, RB-02, RB-06, RB-07 |
| alpha-platform | RB-03, RB-04, RB-08, RB-09, RB-10 |
| beta-support | RB-05 |

This is **not authentication or production tenant isolation**. Anyone with access to the running localhost process can use its selected fixture, and all fictional runbooks remain visible in this public repository. Do not run it publicly or store real data here. Production requires authenticated identities, trusted authorization, database-level enforcement and operational review.

Run the HTTP boundary and query construction tests locally:

    python -m pip install -r requirements-test.txt
    python -m unittest discover -s tests -v

They check permitted exact evidence, denied/missing scope, attempted request override, same-team/different-workspace and same-workspace/different-team boundaries, and all 42 frozen questions across three scopes and two retrieval modes (252 HTTP responses). This is a synthetic isolation fixture, not a scoped answer-accuracy benchmark. Pgvector SQL parameter restriction is tested with a mock connection; no live scoped database measurement is implied.

The standard CLI and both evaluation scripts still use the original unscoped synthetic corpus and unchanged thresholds.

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

For pgvector, set COPILOT_PG_DSN (outside source control) to a disposable Postgres database you own, with pgvector installed and permission to create the extension and a demo table. Run python pg_backend.py to seed the ten fictional vectors, then start the FastAPI entry point with COPILOT_PG_DSN set. With a configured fixture identity, HTTP queries Postgres only for the allowed document IDs and then uses the same scoped local text and retrieval gate. The standard CLI and evaluation do not need a database. An earlier isolated unscoped smoke run verified PostgreSQL 16.2 / pgvector 0.6.2 seeding and six results matching the local backend across both retrieval modes. The scoped query construction is mock-tested; the scoped live database path has not been reverified.

Extractive output makes citation checks easy but cannot synthesize multiple runbooks. Feature hashing is cheap and reproducible but weak on unfamiliar wording. Production use would require validated source access, unseen eval questions, and an operational review queue.

## Revision-aware evidence receipt (Jan 1, 2027)

An unchanged document ID is not evidence that the answer used the current
revision. Every answered CLI/API response now includes a `receipt` object in
its citation: document ID, explicit fixture revision, SHA-256, title and the
exact nonempty returned passage. The checksum uses canonical UTF-8 JSON of
`id`, `revision`, `title` and `text` (sorted keys, compact separators, no
whitespace normalization inside values). An incomplete source cannot issue a
receipt and the answer path hands off. These are local fixture revisions, not
claims about the historical publication version of a real runbook.

```mermaid
flowchart LR
  Q[Question] --> R[Existing scoped retrieval and gate]
  R -->|Answer| I[Exact evidence receipt]
  R -->|Insufficient evidence| H[Handoff]
  I --> C[Independent fixed-reference comparison]
  F[Frozen expected ID revision digest and passage] --> C
  C -->|All match| P[Fixture pass]
  C -->|Stale or mismatched| X[Fixture rejection]
```

Run the separately labeled receipt regression:

```sh
python evaluate_receipts.py
python evaluate.py
python -m unittest discover -s tests -v
```

The receipt check uses a frozen expected RB-02 fixture that is not computed
from the retrieved answer. Exact ID, revision, digest, nonempty passage,
source and answer must match; missing data, incorrect passage, unknown
ID, multiple citations or a handoff cannot pass a supported receipt check.
A synthetic older same-ID revision is actually retrieved with the existing
search path; the original ID-only check accepts it, while exact receipt
verification rejects it.

| Separate fixed mutation fixture | Observed on Jan 1 |
| --- | ---: |
| Legacy supported-case ID-only rule | 3/11 decisions correct |
| Exact receipt comparison | 11/11 decisions correct |
| New receipt test methods | 13/13 passed |
| Total lab tests | 29 passed, 1 optional LangGraph skipped |

The unchanged original development fixture still reports vector 20/22 and
hybrid 22/22 correct answer-or-handoff decisions, both with recall@3 of
17/17. These metrics are different: the 11-case mutation fixture measures
deterministic receipt equality, not retrieval accuracy, semantic correctness,
real model hallucinations or an independent benchmark. The receipt is
unkeyed, not a signature or proof of trusted source provenance. The comparison
only works against a separately trusted reference; authenticated storage,
revocation, index refresh, live pgvector and real distributed freshness
remain unverified. No model/provider call or new dependency was added.
