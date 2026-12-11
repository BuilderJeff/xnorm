"""Draw a sample of resolved Polymarket markets, store it, and summarize it."""

from __future__ import annotations

import gzip
import json
import random
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np

from .bootstrap import bootstrap_ci
from .buckets import LABELS
from .core import path_terms, resample_first, with_settlement
from .polymarket import MarketInfo, PolymarketClient

HOUR = 3600
DAY = 86400
HOURLY_RETENTION = 85 * DAY  # hourly buckets are kept for about 90 days

_CRYPTO = re.compile(
    r"\b(bitcoin|btc|ethereum|eth|solana|sol|xrp|dogecoin|doge|bnb|crypto|cryptocurrency)\b", re.I
)


def is_crypto_price(question: str) -> bool:
    """True for questions that name a crypto asset.

    The paper leaves crypto price and trading contracts out. This is a keyword
    test on the question text, so it is a rough version of that exclusion.
    """
    return bool(_CRYPTO.search(question))


@dataclass(frozen=True)
class Pool:
    """One way of pulling prices, with the lifetime buckets it can serve."""

    name: str
    grain: int
    buckets: tuple[str, ...]
    max_pages: int  # cap on Gamma pages of 100 markets scanned for this pool


HOURLY = Pool("hourly", HOUR, tuple(LABELS[:5]), 400)
THREE_HOURLY = Pool("3-hourly", 3 * HOUR, tuple(LABELS[4:]), 60)


def _scan(
    client: PolymarketClient, pool: Pool, as_of: int, per_bucket: int, seed: int
) -> dict[str, list[MarketInfo]]:
    """Reservoir-sample ``per_bucket`` markets for each bucket the pool serves."""
    rng = random.Random(f"{seed}:{pool.name}")
    kept: dict[str, list[MarketInfo]] = {b: [] for b in pool.buckets}
    seen: dict[str, int] = {b: 0 for b in pool.buckets}
    if pool is HOURLY:
        floor = as_of - HOURLY_RETENTION
        stream = client.resolved_markets(end_date_max=as_of - DAY, max_pages=pool.max_pages)
    else:
        # listed before as_of-100d and still scheduled to run past as_of-70d,
        # so the scheduled lifetime is at least 30 days
        floor = None
        stream = client.resolved_markets(
            start_date_max=as_of - 100 * DAY, end_date_min=as_of - 70 * DAY, max_pages=pool.max_pages
        )
    for m in stream:
        if floor is not None and m.start_ts < floor:
            if m.start_ts < floor - 7 * DAY:
                break
            continue
        if m.bucket not in kept or is_crypto_price(m.question):
            continue
        seen[m.bucket] += 1
        slot = kept[m.bucket]
        if len(slot) < per_bucket:
            slot.append(m)
        else:
            j = rng.randrange(seen[m.bucket])
            if j < per_bucket:
                slot[j] = m
    return kept


def draw_sample(
    client: PolymarketClient,
    as_of: int,
    per_bucket: int = 60,
    seed: int = 7,
    log: Callable[[str], None] = lambda s: print(s, file=sys.stderr),
) -> dict:
    """Pull prices for a stratified sample and return it as a plain dict.

    Markets are stratified by scheduled lifetime. Buckets under 30 days (and
    30d-90d where hourly history exists) use hourly prices. The two longest
    buckets also use 3-hour prices, because hourly history for old markets is
    no longer served.
    """
    records = []
    for pool in (HOURLY, THREE_HOURLY):
        log(f"scanning market lists for the {pool.name} pool")
        kept = _scan(client, pool, as_of, per_bucket, seed)
        for bucket in pool.buckets:
            for n, m in enumerate(kept[bucket], 1):
                log(f"{pool.name} {bucket} {n}/{len(kept[bucket])} {m.id}")
                if pool is HOURLY:
                    ts, px = client.price_history(
                        m.token_id, m.start_ts - HOUR, m.last_ts + DAY, pool.grain
                    )
                else:
                    ts, px = client.price_history_max(m.token_id, pool.grain)
                if len(ts) < 2:
                    continue
                records.append(
                    {
                        "id": m.id,
                        "event": m.event_id,
                        "question": m.question,
                        "bucket": bucket,
                        "pool": pool.name,
                        "grain": pool.grain,
                        "lifetime": m.lifetime,
                        "settlement": m.settlement,
                        "volume": round(m.volume, 2),
                        "t": ts,
                        "p": [round(x, 5) for x in px],
                    }
                )
    return {
        "meta": {
            "source": "Polymarket Gamma API and Data API v2 prices-history",
            "as_of": datetime.fromtimestamp(as_of, timezone.utc).strftime("%Y-%m-%d"),
            "per_bucket": per_bucket,
            "seed": seed,
            "volume_min_usd": 1000,
            "xnorm_version": "0.1.0",
        },
        "markets": records,
    }


def save_sample(sample: dict, path: str | Path) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(sample, fh, separators=(",", ":"))


def load_sample(path: str | Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def market_terms(rec: dict) -> tuple[float, float, int] | None:
    """Movement, reduction and number of price changes for one stored market."""
    t, p = resample_first(rec["t"], rec["p"], rec["grain"])
    p = with_settlement(p, rec["settlement"])
    if p.size < 2:
        return None
    pt = path_terms(p)
    return pt.movement, pt.reduction, int(p.size - 1)


def summarize(
    sample: dict, n_boot: int = 2000, cluster: str = "market", seed: int = 0
) -> list[dict]:
    """x_norm per (pool, lifetime bucket) with a clustered bootstrap interval.

    ``cluster`` is "market" or "event". Movement and reduction are pooled over
    the markets in a group before the ratio is taken.
    """
    if cluster not in ("market", "event"):
        raise ValueError("cluster must be 'market' or 'event'")
    groups: dict[tuple[str, str], list[tuple[float, float, str, int]]] = {}
    for rec in sample["markets"]:
        terms = market_terms(rec)
        if terms is None:
            continue
        key = (rec["pool"], rec["bucket"])
        cid = rec["event"] if cluster == "event" else rec["id"]
        groups.setdefault(key, []).append((terms[0], terms[1], cid, terms[2]))
    pool_order = {"hourly": 0, "3-hourly": 1}
    rows = []
    for (pool, bucket), vals in sorted(
        groups.items(), key=lambda kv: (pool_order[kv[0][0]], LABELS.index(kv[0][1]))
    ):
        m = np.array([v[0] for v in vals])
        r = np.array([v[1] for v in vals])
        if r.sum() <= 0:
            continue
        clusters = [v[2] for v in vals]
        lo, hi = bootstrap_ci(m, r, clusters, n_boot=n_boot, seed=seed)
        rows.append(
            {
                "pool": pool,
                "bucket": bucket,
                "markets": len(vals),
                "clusters": len(set(clusters)),
                "price_changes": sum(v[3] for v in vals),
                "x_norm": float(m.sum() / r.sum()),
                "ci_low": lo,
                "ci_high": hi,
            }
        )
    return rows
