from dataclasses import FrozenInstanceError
from copy import deepcopy
import unittest

from copilot import CORPUS, Search
from evaluate import evaluate
from evaluate_receipts import REFERENCE, QUESTION, STALE_DOCUMENT, cases, evaluate_receipts
from evidence_receipt import issue_receipt, verify_exact_receipt


class ExactReceiptTests(unittest.TestCase):
    def setUp(self):
        self.current = next(d for d in CORPUS if d["id"] == "RB-02")
        self.valid_response = Search().run(QUESTION)

    def test_pinned_reference_matches_current_runbook(self):
        self.assertEqual(issue_receipt(self.current), REFERENCE)
        self.assertTrue(verify_exact_receipt(self.valid_response, REFERENCE))
        self.assertEqual(self.valid_response["answer"], REFERENCE.passage)

    def test_revision_receipt_is_immutable_and_wire_copy_independent(self):
        with self.assertRaises(FrozenInstanceError):
            REFERENCE.revision = "fixture-r3"
        wire = REFERENCE.to_dict()
        wire["revision"] = "fixture-r3"
        self.assertEqual(REFERENCE.revision, "fixture-r2")

    def test_digest_binds_document_identity_revision_title_and_exact_text(self):
        for field in ("id", "revision", "title", "text"):
            candidate = {**self.current, field: self.current[field] + "x"}
            self.assertNotEqual(issue_receipt(candidate).digest_sha256, REFERENCE.digest_sha256)
        self.assertNotEqual(issue_receipt({**self.current, "text": self.current["text"] + " "}).digest_sha256,
                            REFERENCE.digest_sha256)

    def test_stale_answer_same_id_is_not_current_evidence(self):
        response = Search(corpus=[STALE_DOCUMENT]).run(QUESTION)
        self.assertEqual(response["status"], "answered")
        self.assertEqual(response["citations"][0]["id"], REFERENCE.document_id)
        self.assertFalse(verify_exact_receipt(response, REFERENCE))

    def test_same_revision_but_changed_source_content_is_rejected(self):
        changed = {**self.current, "text": self.current["text"] + " Synthetic modification."}
        response = Search(corpus=[changed]).run(QUESTION)
        self.assertEqual(response["citations"][0]["receipt"]["revision"], REFERENCE.revision)
        self.assertFalse(verify_exact_receipt(response, REFERENCE))

    def test_all_fixed_mutations_have_expected_receipt_outcomes(self):
        for name, response, expected in cases():
            with self.subTest(name=name):
                self.assertEqual(verify_exact_receipt(response, REFERENCE), expected)

    def test_wrong_revision_rejected_even_when_other_fields_match(self):
        response = deepcopy(self.valid_response)
        response["citations"][0]["receipt"]["revision"] = "fixture-r3"
        self.assertFalse(verify_exact_receipt(response, REFERENCE))

    def test_wrong_digest_rejected_even_when_other_fields_match(self):
        response = deepcopy(self.valid_response)
        response["citations"][0]["receipt"]["digest_sha256"] = "0" * 64
        self.assertFalse(verify_exact_receipt(response, REFERENCE))

    def test_receipt_passage_must_be_exact_nonempty_and_match_answer(self):
        for passage in ("", " ", REFERENCE.passage[:-1], REFERENCE.passage + " "):
            response = deepcopy(self.valid_response)
            response["citations"][0]["receipt"]["passage"] = passage
            self.assertFalse(verify_exact_receipt(response, REFERENCE))
        response = deepcopy(self.valid_response)
        response["answer"] = "not the quoted passage"
        self.assertFalse(verify_exact_receipt(response, REFERENCE))

    def test_absent_or_malformed_receipt_cannot_pass(self):
        for value in (None, [], {}, {"document_id": REFERENCE.document_id}):
            response = deepcopy(self.valid_response)
            response["citations"][0]["receipt"] = value
            self.assertFalse(verify_exact_receipt(response, REFERENCE))
        response = deepcopy(self.valid_response)
        del response["citations"][0]["receipt"]["revision"]
        self.assertFalse(verify_exact_receipt(response, REFERENCE))

    def test_unknown_id_handoff_and_multiple_citations_rejected(self):
        response = deepcopy(self.valid_response)
        response["citations"][0]["id"] = "RB-99"
        self.assertFalse(verify_exact_receipt(response, REFERENCE))
        response = deepcopy(self.valid_response)
        response["status"] = "handoff"
        self.assertFalse(verify_exact_receipt(response, REFERENCE))
        response = deepcopy(self.valid_response)
        response["citations"].append(deepcopy(response["citations"][0]))
        self.assertFalse(verify_exact_receipt(response, REFERENCE))

    def test_missing_revision_or_blank_source_fails_closed_at_response_gate(self):
        for field, value in (("revision", None), ("revision", ""), ("text", " ")):
            changed = {**self.current, field: value}
            state = {"ranked": [{"doc": changed}]}
            with self.assertRaises(ValueError):
                issue_receipt(changed)
            self.assertEqual(Search.answer(state)["result"]["status"], "handoff")
        missing = dict(self.current)
        del missing["revision"]
        self.assertEqual(Search.answer({"ranked": [{"doc": missing}]})["result"]["citations"], [])

    def test_old_baseline_is_unchanged_and_mutation_metric_separate(self):
        report = evaluate()
        self.assertEqual(report["hybrid"]["correct_answers_or_handoffs"], "22/22")
        self.assertEqual(report["vector"]["correct_answers_or_handoffs"], "20/22")
        self.assertEqual(report["hybrid"]["recall_at_3"], "17/17")
        self.assertEqual(report["vector"]["recall_at_3"], "17/17")
        mutations = evaluate_receipts()
        self.assertEqual(mutations["receipt_fixture_correct"], "11/11")
        self.assertEqual(mutations["legacy_fixture_correct"], "3/11")


if __name__ == "__main__":
    unittest.main()
