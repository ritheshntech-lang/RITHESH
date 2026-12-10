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
