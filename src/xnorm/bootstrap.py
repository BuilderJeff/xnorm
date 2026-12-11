"""Cluster bootstrap for the pooled x_norm ratio."""

from __future__ import annotations

from typing import Sequence

import numpy as np

__all__ = ["bootstrap_ci"]


def bootstrap_ci(
    movement: Sequence[float] | np.ndarray,
    reduction: Sequence[float] | np.ndarray,
    clusters: Sequence[object] | None = None,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int | None = 0,
) -> tuple[float, float]:
    """Percentile confidence interval for sum(movement) / sum(reduction).

    Whole clusters are resampled with replacement, so paths that share a
    cluster (for example the markets of one event) stay together. With
    ``clusters=None`` every path is its own cluster, which is the market-level
    bootstrap. Per-path ``movement`` and ``reduction`` come from
    :func:`xnorm.core.path_terms`.
    """
    m = np.asarray(movement, dtype=float)
    r = np.asarray(reduction, dtype=float)
    if m.shape != r.shape or m.ndim != 1 or m.size == 0:
        raise ValueError("movement and reduction must be equal-length, non-empty 1-d arrays")
    if clusters is None:
        cm, cr = m, r
    else:
        if len(clusters) != m.size:
            raise ValueError("clusters must have one entry per path")
        _, inv = np.unique(np.asarray(clusters, dtype=object).astype(str), return_inverse=True)
        cm = np.bincount(inv, weights=m)
        cr = np.bincount(inv, weights=r)
    n = cm.size
    rng = np.random.default_rng(seed)
    out = np.empty(n_boot)
    chunk = max(1, 2_000_000 // n)
    done = 0
    while done < n_boot:
        k = min(chunk, n_boot - done)
        idx = rng.integers(0, n, size=(k, n))
        den = cr[idx].sum(axis=1)
        num = cm[idx].sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[done : done + k] = num / den
        done += k
    out = out[np.isfinite(out)]
    if out.size == 0:
        raise ValueError("every bootstrap draw had zero uncertainty reduction")
    lo, hi = np.quantile(out, [alpha / 2, 1 - alpha / 2])
    return float(lo), float(hi)
