"""Core arithmetic for the normalized excess volatility statistic.

A price path is the sequence of prices of one binary market, from its first
observation to its resolution. Prices are probabilities in [0, 1]. For a
path ``p[0], ..., p[T]`` the paper defines

    movement             m = sum_t (p[t+1] - p[t])**2
    uncertainty          u[t] = p[t] * (1 - p[t])
    uncertainty drop     r = u[0] - u[T]

and, over a collection of paths,

    x_norm = sum(m) / sum(r)

If prices are a martingale, E[m] equals E[r] for every path, so x_norm is 1 in
expectation. Values above 1 mean prices moved more than the uncertainty they
resolved.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np

__all__ = [
    "PathTerms",
    "path_terms",
    "x_norm",
    "x_norm_from_terms",
    "resample_first",
    "with_settlement",
]


@dataclass(frozen=True)
class PathTerms:
    """The two numbers a single path contributes to x_norm."""

    movement: float
    reduction: float


def _check_prices(prices: Sequence[float] | np.ndarray) -> np.ndarray:
    p = np.asarray(prices, dtype=float)
    if p.ndim != 1:
        raise ValueError("a price path must be one-dimensional")
    if p.size < 2:
        raise ValueError("a price path needs at least two prices")
    if not np.all(np.isfinite(p)):
        raise ValueError("prices must be finite")
    if p.min() < 0.0 or p.max() > 1.0:
        raise ValueError("prices must lie in [0, 1]")
    return p


def path_terms(prices: Sequence[float] | np.ndarray) -> PathTerms:
    """Movement and uncertainty reduction for one path.

    The last price is used as the end of the path. For a resolved market it
    should be the settlement value, 0 or 1 (see :func:`with_settlement`).
    """
    p = _check_prices(prices)
    movement = float(np.sum(np.diff(p) ** 2))
    reduction = float(p[0] * (1.0 - p[0]) - p[-1] * (1.0 - p[-1]))
    return PathTerms(movement, reduction)


def x_norm_from_terms(terms: Iterable[PathTerms]) -> float:
    """Pooled statistic from per-path terms: total movement over total reduction."""
    m = 0.0
    r = 0.0
    for t in terms:
        m += t.movement
        r += t.reduction
    if r <= 0.0:
        raise ValueError("total uncertainty reduction is not positive")
    return m / r


def x_norm(paths: Iterable[Sequence[float] | np.ndarray]) -> float:
    """Normalized excess volatility of a collection of price paths.

    Movement and uncertainty reduction are summed over all paths before the
    ratio is taken, so each path is weighted by the uncertainty it resolves
    and not averaged as a ratio of its own.
    """
    return x_norm_from_terms(path_terms(p) for p in paths)


def resample_first(
    times: Sequence[float] | np.ndarray,
    prices: Sequence[float] | np.ndarray,
    step: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Keep the first observation in each interval of length ``step`` seconds.

    Intervals are aligned to multiples of ``step`` on the time axis. Intervals
    with no observation are skipped, so the next price change simply spans the
    gap. ``times`` must be sorted in ascending order.
    """
    t = np.asarray(times, dtype=float)
    p = np.asarray(prices, dtype=float)
    if t.shape != p.shape or t.ndim != 1:
        raise ValueError("times and prices must be one-dimensional and equal length")
    if step <= 0:
        raise ValueError("step must be positive")
    if t.size and np.any(np.diff(t) < 0):
        raise ValueError("times must be sorted")
    if t.size == 0:
        return t, p
    slot = np.floor(t / step).astype(np.int64)
    keep = np.ones(t.size, dtype=bool)
    keep[1:] = slot[1:] != slot[:-1]
    return t[keep], p[keep]


def with_settlement(prices: Sequence[float] | np.ndarray, settlement: float) -> np.ndarray:
    """Append the settlement value (0 or 1) unless the path already ends on it."""
    if settlement not in (0, 1):
        raise ValueError("settlement must be 0 or 1")
    p = np.asarray(prices, dtype=float)
    if p.size and p[-1] == settlement:
        return p
    return np.append(p, float(settlement))
