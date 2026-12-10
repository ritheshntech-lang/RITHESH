import unittest

from copilot import CORPUS, Search, tokens
from evaluate import evaluate


class Copilot(unittest.TestCase):
    def setUp(self):
        self.s = Search()

    def test_cited_answer_is_exact_runbook_evidence(self):
        result = self.s.run("why did my webhook return HTTP 500?")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["citations"][0]["id"], "RB-02")
        self.assertEqual(result["answer"], CORPUS[1]["text"])

    def test_unsupported_question_hands_off(self):
        self.assertEqual(self.s.run("Where do I submit my travel receipts?")["status"], "handoff")

    def test_ambiguous_query_hands_off(self):
        self.assertEqual(self.s.run("webhook")["citations"], [])

    def test_blank_raises(self):
        with self.assertRaises(ValueError):
            self.s.run("  ")

    def test_normalization(self):
        self.assertEqual(tokens("My webhooks and DB"), ["webhook", "database"])

    def test_repeatable_eval(self):
        self.assertEqual(evaluate(), evaluate())
        self.assertEqual(evaluate()["hybrid"]["unsupported_abstained"], "5/5")


if __name__ == "__main__":
    unittest.main()
