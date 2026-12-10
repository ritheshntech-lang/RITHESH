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


def load_events(path):
    with Path(path).open() as f:
        return json.load(f)


def sessionize(state):
    """Group matching alerts within 5 minutes of the first alert in a burst."""
    by_key = defaultdict(list)
    seen = set()
    for event in state["events"]:
        if not event["synthetic"]:
            raise ValueError("this demo only accepts synthetic events")
        if event["id"] in seen:
            continue
        seen.add(event["id"])
        if event["kind"] != "alert":
            continue
        key = (event["service"], event["signal"])
        by_key[key].append(event)
    incidents = []
    for key, alerts in sorted(by_key.items()):
        alerts.sort(key=lambda e: e["ts"])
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
        matching = {e["id"]: e for e in state["events"]
                    if e["kind"] == "log" and e["service"] == item["service"]
                    and e["signal"] == item["signal"]
                    and item["opened_at"] - WINDOW <= e["ts"] <= item["last_alert_at"] + WINDOW}
        evidence = [{"id": e["id"], "message": e["message"], "ts": e["ts"]}
                    for e in sorted(matching.values(), key=lambda e: (abs(item["opened_at"] - e["ts"]), e["id"]))[:3]]
        runbook = RUNBOOKS.get(item["signal"])
        results.append({**item, "evidence": evidence,
                        "runbook_id": runbook[0] if runbook and evidence else None,
                        "recommendation": runbook[1] if runbook and evidence else "Collect more evidence and ask the service owner to review.",
                        "status": "human_review_required", "remediation_executed": False})
    return {"incidents": results}


def run(events, engine="offline"):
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
    report = run(load_events(opts.input), opts.engine)
    if opts.serve:
        serve(report, opts.host, opts.port)
    else:
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
