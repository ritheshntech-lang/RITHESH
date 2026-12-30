"""Run four fictional receipts; no network, credentials, or billing call."""
from dataclasses import asdict
import json

from usage_receipt import normalize_cache_writes


def main():
    for total, short_ttl, long_ttl in (
        (100, 60, 40), (100, 60, 20), (100, 0, 0), (100, 80, 40)
    ):
        row = {"aggregate": total, "ttl_5m": short_ttl, "ttl_1h": long_ttl}
        try:
            receipt = normalize_cache_writes(total, short_ttl, long_ttl)
        except ValueError as exc:
            row["rejected"] = str(exc)
        else:
            row["naive_overlapping_sum"] = total + short_ttl + long_ttl
            row["disjoint_buckets"] = asdict(receipt)
            row["normalized_total"] = receipt.total_tokens
        print(json.dumps(row))


if __name__ == "__main__":
    main()
