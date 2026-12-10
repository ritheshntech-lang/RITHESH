"""Local read-only search over an invented order API."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
DOCS = json.loads((ROOT / "docs.json").read_text(encoding="utf8"))
CHANGES = json.loads((ROOT / "changelog.json").read_text(encoding="utf8"))


def words(s):
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def cite(row, file):
    return {**row, "source": file + "#" + row["id"]}


def validate_version(version):
    if version not in {None, "v1", "v2"}:
        raise ValueError("version must be v1 or v2")


def search_docs(query: str, version: str | None = None, limit: int = 3) -> list[dict]:
    """Search the local synthetic API catalog. Optionally scope to v1 or v2."""
    validate_version(version)
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 250 or type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("provide a query of 1–250 characters and a limit of 1–10")
    terms = words(query) - {"a", "the", "what", "is", "how", "to", "v1", "v2"}
    ranks = []
    for row in DOCS:
        if version and version != row["version"]:
            continue
        primary = words(row["method"] + " " + row["path"] + " " + row["summary"])
        secondary = words(row["notes"])
        path_score = 6 if row["path"].lower() in query.lower().split() else 0
        rank = path_score + 2*len(terms & primary) + len(terms & secondary)
        if rank > 0:
            ranks.append((rank, row))
    ranks.sort(key=lambda item: (-item[0], item[1]["deprecated"], item[1]["id"]))
    return [cite(row, "docs.json") for _, row in ranks[:limit]]


def get_endpoint(method: str, path: str) -> dict:
    """Look up an exact HTTP method and route template such as GET /v1/orders/{id}."""
    result = next((d for d in DOCS if d["method"] == method.strip().upper() and d["path"] == path.strip()), None)
    if result is None:
        return {"found": False, "message": "No exact route. Use search_docs to find a route template."}
    return {"found": True, **cite(result, "docs.json")}


def list_changes(version: str | None = None) -> list[dict]:
    """Read changelog entries for v1, v2, or both."""
    validate_version(version)
    return [cite(row, "changelog.json") for row in CHANGES if version is None or version == row["version"]]


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--version", choices=["v1", "v2"])
    e = sub.add_parser("endpoint")
    e.add_argument("method")
    e.add_argument("path")
    c = sub.add_parser("changes")
    c.add_argument("--version", choices=["v1", "v2"])
    a = p.parse_args()
    if a.command == "search":
        result = search_docs(a.query, a.version)
    elif a.command == "endpoint":
        result = get_endpoint(a.method, a.path)
    else:
        result = list_changes(a.version)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
