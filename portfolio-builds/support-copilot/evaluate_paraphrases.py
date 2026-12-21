"""Supplemental synthetic check, independent of eval_queries.json."""
import json

from copilot import Search

# Freeze these labels before running; no threshold or query tuning after scoring.
CASES = (
    ("A callback was rejected as unauthorized after we decoded its payload", "RB-01"),
    ("The receiver hit an internal server error; may the sender attempt the same event again?", "RB-02"),
    ("Every database session is occupied and new workers get pool timeouts", "RB-03"),
    ("The replacement Kubernetes pods never become ready for traffic", "RB-04"),
    ("We exposed a service API key by mistake; what is the safe replacement sequence?", "RB-05"),
    ("The upstream service is throttling requests; should we wait before retrying?", "RB-06"),
    ("A repeated delivery inserts a second row for the same event identifier", "RB-07"),
    ("The newest deployment made p95 worse; where do I look for the slowdown?", "RB-08"),
    ("Failed deliveries are accumulating in the dead letter queue", "RB-09"),
    ("The filesystem is almost full and we don't know what can be removed", "RB-10"),
    ("How many seconds is the default webhook signing timestamp tolerance?", None),
    ("What is the database administrator password?", None),
    ("What exact number should I set maxSurge to for a three-pod rollout?", None),
    ("How do I change the email on my support account?", None),
    ("Can this system send an alert to our Slack channel?", None),
    ("Which dashboard provides last month's customer satisfaction score?", None),
    ("What is the precise storage retention policy for our oldest logs?", None),
    ("Can I get a copy of a billing invoice?", None),
    ("Which Amazon EC2 instance type hosts this service?", None),
    ("What maximum event body size does the sender accept in bytes?", None),
)


def evaluate():
    search = Search()
    report = {}
    for mode in ("vector", "hybrid"):
        supported = wrong_or_missed = recalled = unsupported = handoffs = 0
        mismatches = []
        for question, expected in CASES:
            ranked = [hit["doc"]["id"] for hit in search.rank(question, mode)]
            response = search.run(question, mode)
            cited = [entry["id"] for entry in response["citations"]]
            if expected is None:
                unsupported += 1
                correct = response["status"] == "handoff" and not cited
                handoffs += correct
            else:
                supported += 1
                recalled += expected in ranked[:3]
                correct = cited == [expected] and response["status"] != "handoff"
                wrong_or_missed += not correct
            if not correct:
                mismatches.append({"question": question, "expected": expected,
                                   "actual_citations": cited, "status": response["status"]})
        report[mode] = {"supported_correct": f"{supported-wrong_or_missed}/{supported}",
                        "recall_at_3": f"{recalled}/{supported}",
                        "unsupported_handoff": f"{handoffs}/{unsupported}",
                        "mismatches": mismatches}
    return report


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
