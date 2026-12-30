"""Offline lab: normalize overlapping cache-write counts into disjoint buckets.

This is a synthetic reporting contract, not a provider response parser.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class CacheWriteReceipt:
    ttl_5m_tokens: int
    ttl_1h_tokens: int
    unattributed_tokens: int

    @property
    def total_tokens(self) -> int:
        return self.ttl_5m_tokens + self.ttl_1h_tokens + self.unattributed_tokens


def normalize_cache_writes(
    aggregate_tokens: int, ttl_5m_tokens: int, ttl_1h_tokens: int
) -> CacheWriteReceipt:
    """Require an aggregate that already includes the two TTL sub-buckets.

    Missing or malformed counts must be resolved by a provider-specific
    adapter before calling this function. It never guesses missing usage.
    """
    counts = {
        "aggregate_tokens": aggregate_tokens,
        "ttl_5m_tokens": ttl_5m_tokens,
        "ttl_1h_tokens": ttl_1h_tokens,
    }
    for name, count in counts.items():
        if type(count) is not int or count < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    attributed = ttl_5m_tokens + ttl_1h_tokens
    if attributed > aggregate_tokens:
        raise ValueError("TTL sub-buckets exceed the aggregate")
    return CacheWriteReceipt(
        ttl_5m_tokens, ttl_1h_tokens, aggregate_tokens - attributed
    )
