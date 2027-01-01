"""Fixed mutation fixture showing the legacy ID-only evidence check's blind spot."""
from copy import deepcopy
import json

from copilot import Search
from evidence_receipt import EvidenceReceipt, verify_exact_receipt

QUESTION = "why did my webhook return HTTP 500?"
# Separately frozen expected receipt. Deliberately NOT generated from Search's
# currently retrieved document. Re-label explicitly if this fixture changes.
REFERENCE = EvidenceReceipt(
    "RB-02", "fixture-r2",
    "39e863d08bfc2b12da7cf213b49bd55de6f94fceba8a21cd34d0bb1dc80825f4",
    "Webhook delivery returns HTTP 500",
    "An HTTP 500 or internal server error on the webhook receiver means processing failed. Find the request ID in application logs, check downstream dependencies and database connectivity, then let the sender retry with the same event ID. Do not replay blindly.",
)
# Invented older revision, not a claim about prior published runbook content.
STALE_DOCUMENT = {
    "id": "RB-02", "revision": "fixture-r1", "title": "Webhook delivery returns HTTP 500",
    "text": "An HTTP 500 internal server error on a webhook receiver means processing failed. "
            "Inspect response logs and retry once after five seconds.",
}


def cases():
    valid = Search().run(QUESTION)
    stale = Search(corpus=[STALE_DOCUMENT]).run(QUESTION)
    # Fail visibly if the setup changes; otherwise a mutation of a handoff could
    # hide a regression in the fixture rather than test the evidence boundary.
    if valid.get("status") != "answered" or stale.get("status") != "answered":
        raise RuntimeError("fixture needs a current and stale answered response")
    yield "exact_current", valid, True
    yield "stale_same_id", stale, False

    def mutate_receipt(field, value):
        changed = deepcopy(valid)
        changed["citations"][0]["receipt"][field] = value
        return changed

    yield "wrong_revision", mutate_receipt("revision", "fixture-r3"), False
    yield "wrong_digest", mutate_receipt("digest_sha256", "0" * 64), False
    yield "wrong_passage", mutate_receipt("passage", "Unrelated fictional passage."), False
    yield "empty_passage", mutate_receipt("passage", " "), False
    no_revision = deepcopy(valid)
    del no_revision["citations"][0]["receipt"]["revision"]
    yield "missing_revision", no_revision, False
    no_receipt = deepcopy(valid)
    del no_receipt["citations"][0]["receipt"]
    yield "missing_receipt", no_receipt, False
    unknown = deepcopy(valid)
    unknown["citations"][0]["id"] = "RB-99"
    unknown["citations"][0]["receipt"]["document_id"] = "RB-99"
    yield "unknown_id", unknown, False
    wrong_answer = deepcopy(valid)
    wrong_answer["answer"] = "Wrong answer with an otherwise valid receipt."
    yield "wrong_answer", wrong_answer, False
    yield "handoff", Search().run("Where do I submit my travel receipts?"), False


def evaluate_receipts():
    rows = []
    for name, response, expected_match in cases():
        # Match the legacy supported-case evaluation.py rule exactly.
        picked = response["citations"][0]["id"] if response["citations"] else None
        legacy = picked == REFERENCE.document_id
        strict = verify_exact_receipt(response, REFERENCE)
        rows.append({"case": name, "expected_match": expected_match,
                     "legacy_id_match": legacy, "exact_receipt_match": strict})
    return {
        "legacy_fixture_correct": f'{sum(r["legacy_id_match"] == r["expected_match"] for r in rows)}/{len(rows)}',
        "receipt_fixture_correct": f'{sum(r["exact_receipt_match"] == r["expected_match"] for r in rows)}/{len(rows)}',
        "cases": rows,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate_receipts(), indent=2))
