"""Market-lifetime buckets used in the paper.

Lifetime is the scheduled time from a market's listed start to its listed end,
not the span over which prices were observed.
"""

from __future__ import annotations

HOUR = 3600
DAY = 24 * HOUR

#: (label, lower bound in seconds inclusive, upper bound in seconds exclusive)
BUCKETS: list[tuple[str, float, float]] = [
    ("<1h", 0, HOUR),
    ("1h-1d", HOUR, DAY),
    ("1d-7d", DAY, 7 * DAY),
    ("7d-30d", 7 * DAY, 30 * DAY),
    ("30d-90d", 30 * DAY, 90 * DAY),
    (">=90d", 90 * DAY, float("inf")),
]

LABELS: list[str] = [b[0] for b in BUCKETS]


def lifetime_bucket(seconds: float) -> str:
    """Label of the bucket that holds a lifetime given in seconds."""
    if seconds < 0:
        raise ValueError("lifetime cannot be negative")
    for label, lo, hi in BUCKETS:
        if lo <= seconds < hi:
            return label
    raise AssertionError("unreachable")
