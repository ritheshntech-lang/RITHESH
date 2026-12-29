# MCP Developer Docs Assistant

A read-only Model Context Protocol (MCP) service exposing a fictional versioned Orders API catalog and changelog. It answers narrow documentation questions without browsing the internet or calling a live orders system.

## Offline CLI (Python 3.11+)

    python catalog.py search 'cursor pagination' --version v2
    python catalog.py endpoint GET '/v1/orders/{id}'
    python catalog.py changes --version v2
    python -m unittest discover -s tests -v

The deprecated v1 GET route identifies its /v2/orders/{id} replacement and cites docs.json#D-101. That ID locates a row in [docs.json](docs.json). Changelog citations point to [changelog.json](changelog.json). Unknown exact routes return found: false instead of invented endpoints.

## Connect an MCP client

    python -m pip install -r requirements.txt
    python server.py

The server runs in stdio mode, not as a standalone interactive CLI or HTTP service. Configure the client to launch your Python interpreter with the absolute path to server.py. Exact configuration keys vary by client.

| Tool | Use it for |
| --- | --- |
| search_docs(query, version?, limit?) | Find routes by terms, optionally scoped to v1 or v2 |
| get_endpoint(method, path) | Read an exact route template, citation and any replacement |
| list_changes(version?) | Read changelog entries with citations |

All tools are annotated read-only and don't execute commands, read arbitrary paths, write to the catalog, or make network calls. MCP annotations are client hints; the code enforces the static data boundary. The test suite exercises a real stdio client/server round trip when MCP is installed; the offline catalog tests run without it.

Try: “Is GET /v1/orders/{id} deprecated, and what replaces it?” Call get_endpoint first. Present the deprecation status and replacement, then cite docs.json#D-101. Ask next “What changed in v2?” and cite the appropriate changelog result.

## Session-owner policy rehearsal (local, synthetic)

A session identifier locates context; it is not proof of who is asking. This
separate, standard-library policy adapter simulates an authenticated principal
supplied by an already-trusted caller. It is **not connected to the original
stdio server** and does not implement HTTP authentication, token verification,
expiration, revocation, persistence, or a production authorization service.
The existing public fictional catalog is unchanged; no documents are actually
private. For this rehearsal, access is restricted by synthetic API version.

```mermaid
flowchart LR
  A[Trusted fixture principal] --> G[Session owner check]
  B[Untrusted method and path] --> G
  G --> P[Validate request and resource scope]
  P -->|Allowed| C[Read-only exact catalog lookup]
  G -->|Denied| D[Generic result; no lookup]
  P -->|Denied or invalid| D
```

An allowed request retains the original citation and replacement. A v1 record
can expose v2 replacement metadata, so this intentionally conservative policy
requires both versions for v1. Rejecting unknown or unauthorized routes before
lookup prevents an unauthorized call from learning details through the tool.
Only the exact endpoint lookup is wrapped; search and changelog are not secured
by this prototype. A POST route lookup reads documentation only; it never makes
an HTTP POST request. Real shared deployments must bind sessions to verified
identity at the transport boundary and enforce authorization on every tool and
resource, including output metadata, expiry and revocation.

Run the tests from this directory:

```sh
python -m unittest discover -s tests -v
```

Try the policy independently of a running server:

```python
from session_policy import Session, SessionPolicy

policy = SessionPolicy({"session-a": Session("alice", frozenset({"v1", "v2"}))})
request = {"method": "GET", "path": "/v1/orders/{id}"}
print(policy.call("alice", "session-a", request)["result"]["source"])
print(policy.call("bob", "session-a", request))
```

Expected and locally observed: `docs.json#D-101` for Alice, and
`{'ok': False, 'error': 'denied'}` for Bob. The tests use a counting mock
around the real catalog function; denied, malformed and replayed denied calls
perform zero lookups. A simulated downstream exception and malformed input
are returned generically without echoing synthetic markers in the tested
application log or response. This does not prove safe external/proxy logs or
successful response content for arbitrary catalogs.

On 27 Dec 2026, the six original tests and twelve policy tests passed locally
(18 total, including the original real MCP stdio test). No deployed auth or live
client integration was tested. The pinned MCP 1.x dependency was not upgraded.

Reference: [MCP reference servers v2.10.0 release notes](https://github.com/modelcontextprotocol/servers/releases/tag/v2.10.0)
for the general lesson of binding legacy HTTP sessions to their initializing
principal, not a claim that this separate rehearsal reproduces that patch.

## Task-scoped ticket permission rehearsal (local, synthetic)

A separate standard-library fixture demonstrates a narrower permission than a
session: an already-trusted caller binds the principal and task, and the model
can propose only a tool name and its arguments. For task `summarize-101`, Alice
may read the summary of fictional ticket 101. The task does not grant an update
or access to ticket 102. A fixed, read-only dispatch replaces arbitrary
tool execution.

```mermaid
flowchart LR
  A[Trusted principal and selected task] --> P[Task owner and grant]
  B[Proposed tool and arguments] --> P
  P --> S[Allowlisted read and exact ticket ID]
  S -->|Allowed| R[Mock summary lookup]
  R --> V[Validate returned shape and ID]
  V --> O[Summary only]
  P -->|Denied| D[Generic failure before invocation]
  S -->|Denied or invalid| D
  V -->|Unexpected response| F[Generic lookup failure]
```

Run from this directory:

```sh
python task_policy.py
python -m unittest discover -s tests -v
```

| Demo case | Expected | Observed locally |
| --- | --- | --- |
| Alice, summarize-101, summary of ticket 101 | Read allowed | Exact ID and summary |
| Update ticket 101, unknown tool, no allowed tool | Denied | No invocation |
| Ticket 102, wrong identity or unknown task | Denied | No invocation |
| Ticket ID passed as string | Invalid | No invocation |
| End of all eight demo calls | One read, zero writes, unchanged tickets | 1 read, 0 writes, unchanged |

The 15 new tests also cover attempted caller/task injection, booleans and
oversized IDs, repeated denials, copied grant configuration, an overbroad
grant that still cannot allow writes, and unexpected downstream fields,
resource IDs or exceptions. On 29 Dec 2026, 32 offline tests passed (15 new,
17 prior), plus the original real MCP stdio discovery/read test against the
unchanged server and catalog. Total: 33 passing tests. The new fixture performs
no actual ticket or MCP calls, does not issue tokens, and does not implement
production authentication, task lifecycle, consent, expiry, revocation,
concurrency, authorization for the original server, or a durable audit log.

The write canary is deliberately not wired into the policy. This proves only
that the tested local entry point does not invoke writes or alter the fixture,
not that an arbitrary integration or live backend has no side effects.
