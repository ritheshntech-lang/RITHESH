"""Offline evidence grouping. It cannot execute remediation."""
import argparse
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

RUNBOOKS = {
    "database": ("DB-01", "Check the database health and connection-pool saturation, then ask the database owner to review changes."),
    "latency": ("LAT-01", "Compare request latency with traffic and error rates; ask the service owner to review recent deployments."),
}
ROOT = Path(__file__).resolve().parent
WINDOW = 300


class InvalidBatch(ValueError):
    """A synthetic telemetry batch failed validation."""


def _unique_json_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise InvalidBatch("Invalid synthetic telemetry batch.")
        obj[key] = value
    return obj


def load_events(path):
    with Path(path).open(encoding="utf-8") as f:
        return json.load(f, object_pairs_hook=_unique_json_object)


def validate_events(events):
    """Check the whole batch before grouping or citing any record."""
    if not isinstance(events, list):
        raise InvalidBatch("Expected a list of synthetic events.")
    unique = {}
    for event in events:
        if (not isinstance(event, dict)
                or event.get("synthetic") is not True
                or event.get("kind") not in ("alert", "log")
                or type(event.get("ts")) is not int
                or any(not isinstance(event.get(k), str) or not event[k].strip()
                       for k in ("id", "service", "signal"))
                or (event["kind"] == "log"
                    and (not isinstance(event.get("message"), str) or not event["message"].strip()))):
            raise InvalidBatch("Invalid synthetic telemetry event.")
        try:
            # JSON comparison distinguishes, for example, true from 1 in metadata.
            canonical = json.dumps(event, sort_keys=True, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError, RecursionError) as exc:
            raise InvalidBatch("Invalid synthetic telemetry event.") from exc
        old = unique.get(event["id"])
        if old is not None and old[0] != canonical:
            raise InvalidBatch("Conflicting synthetic telemetry event IDs.")
        unique.setdefault(event["id"], (canonical, event))
    return sorted((event for _, event in unique.values()), key=lambda e: (e["ts"], e["id"]))


def sessionize(state):
    """Group matching alerts within 5 minutes of the first alert in a burst."""
    by_key = defaultdict(list)
    for event in state["events"]:
        if event["kind"] != "alert":
            continue
        key = (event["service"], event["signal"])
        by_key[key].append(event)
    incidents = []
    for key, alerts in sorted(by_key.items()):
        groups = []
        for event in alerts:
            if not groups or event["ts"] - groups[-1][0]["ts"] > WINDOW:
                groups.append([])
            groups[-1].append(event)
        for group in groups:
            incidents.append({"service": key[0], "signal": key[1], "opened_at": group[0]["ts"],
                              "last_alert_at": group[-1]["ts"], "alert_ids": [e["id"] for e in group]})
    return {"incidents": incidents}


def attach_evidence(state):
    results = []
    for item in state["incidents"]:
        matching = [e for e in state["events"]
                    if e["kind"] == "log" and e["service"] == item["service"]
                    and e["signal"] == item["signal"]
                    and item["opened_at"] - WINDOW <= e["ts"] <= item["last_alert_at"] + WINDOW]
        evidence = [{"id": e["id"], "message": e["message"], "ts": e["ts"]}
                    for e in sorted(matching, key=lambda e: (abs(item["opened_at"] - e["ts"]), e["ts"], e["id"]))[:3]]
        runbook = RUNBOOKS.get(item["signal"])
        results.append({**item, "evidence": evidence,
                        "runbook_id": runbook[0] if runbook and evidence else None,
                        "recommendation": runbook[1] if runbook and evidence else "Collect more evidence and ask the service owner to review.",
                        "status": "human_review_required", "remediation_executed": False})
    return {"incidents": results}


def run(events, engine="offline"):
    events = validate_events(events)
    if engine == "offline":
        state = {"events": events}
        state.update(sessionize(state))
        return attach_evidence(state)
    from typing import TypedDict
    from langgraph.graph import END, START, StateGraph

    class State(TypedDict, total=False):
        events: list
        incidents: list

    graph = StateGraph(State)
    graph.add_node("group_alerts", sessionize)
    graph.add_node("attach_evidence", attach_evidence)
    graph.add_edge(START, "group_alerts")
    graph.add_edge("group_alerts", "attach_evidence")
    graph.add_edge("attach_evidence", END)
    outcome = graph.compile().invoke({"events": events})
    return {"incidents": outcome["incidents"]}


def metrics(report):
    lines = ["# TYPE triage_incidents gauge", f'triage_incidents {len(report["incidents"])}',
             "# TYPE triage_grouped_alerts gauge",
             f'triage_grouped_alerts {sum(len(i["alert_ids"]) for i in report["incidents"])}',
             "# TYPE triage_evidence_refs gauge",
             f'triage_evidence_refs {sum(len(i["evidence"]) for i in report["incidents"])}']
    return "\n".join(lines) + "\n"


def serve(report, host, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/metrics":
                body, kind = metrics(report).encode(), "text/plain; version=0.0.4"
            elif self.path == "/":
                body, kind = json.dumps(report, indent=2).encode(), "application/json"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    with ThreadingHTTPServer((host, port), Handler) as server:
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=ROOT / "fixtures" / "telemetry.json", type=Path)
    parser.add_argument("--engine", default="offline", choices=("offline", "langgraph"))
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8085)
    opts = parser.parse_args()
    try:
        report = run(load_events(opts.input), opts.engine)
    except InvalidBatch as exc:
        parser.exit(2, f"{exc}\n")
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        parser.exit(2, "Could not read a valid synthetic telemetry JSON file.\n")
    if opts.serve:
        serve(report, opts.host, opts.port)
    else:
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
