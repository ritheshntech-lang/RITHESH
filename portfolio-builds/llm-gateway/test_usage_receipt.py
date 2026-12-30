import json
import unittest
from contextlib import redirect_stdout
from io import StringIO

from demo_usage_receipt import main
from usage_receipt import normalize_cache_writes


class UsageReceiptTest(unittest.TestCase):
    def test_complete_attribution_prevents_double_counting(self):
        result = normalize_cache_writes(100, 60, 40)
        self.assertEqual(result.total_tokens, 100)
        self.assertEqual(result.unattributed_tokens, 0)
        self.assertEqual((result.ttl_5m_tokens, result.ttl_1h_tokens), (60, 40))
        self.assertEqual(100 + 60 + 40, 200)

    def test_partial_attribution_preserves_remainder(self):
        result = normalize_cache_writes(100, 60, 20)
        self.assertEqual(result.unattributed_tokens, 20)
        self.assertEqual(result.total_tokens, 100)

    def test_no_ttl_attribution(self):
        result = normalize_cache_writes(100, 0, 0)
        self.assertEqual(result.unattributed_tokens, 100)

    def test_zero_counts(self):
        self.assertEqual(normalize_cache_writes(0, 0, 0).total_tokens, 0)

    def test_overattributed_counts_rejected(self):
        with self.assertRaisesRegex(ValueError, "exceed"):
            normalize_cache_writes(100, 80, 40)

    def test_invalid_counts_rejected_in_each_field(self):
        for index in range(3):
            for invalid in (True, False, -1, 1.5, 1.0, "5", None):
                args = [100, 20, 30]
                args[index] = invalid
                with self.subTest(index=index, invalid=invalid):
                    with self.assertRaisesRegex(ValueError, "non-negative integer"):
                        normalize_cache_writes(*args)

    def test_disjoint_sum_invariant(self):
        for total in range(11):
            for short_ttl in range(total + 1):
                for long_ttl in range(total - short_ttl + 1):
                    receipt = normalize_cache_writes(total, short_ttl, long_ttl)
                    self.assertEqual(receipt.total_tokens, total)
                    self.assertGreaterEqual(receipt.unattributed_tokens, 0)

    def test_cli_demo_prints_valid_receipts_and_explicit_rejection(self):
        output = StringIO()
        with redirect_stdout(output):
            main()
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(len(rows), 4)
        self.assertEqual([row["normalized_total"] for row in rows[:3]], [100, 100, 100])
        self.assertEqual(rows[0]["naive_overlapping_sum"], 200)
        self.assertEqual(rows[1]["disjoint_buckets"]["unattributed_tokens"], 20)
        self.assertEqual(rows[2]["disjoint_buckets"]["unattributed_tokens"], 100)
        self.assertIn("rejected", rows[3])
        self.assertNotIn("normalized_total", rows[3])


if __name__ == "__main__":
    unittest.main()
