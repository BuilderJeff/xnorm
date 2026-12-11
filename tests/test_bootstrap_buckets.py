import numpy as np
import pytest

from xnorm import bootstrap_ci, lifetime_bucket, path_terms
from test_core import _posterior_paths


@pytest.mark.parametrize(
    "seconds,label",
    [
        (0, "<1h"),
        (3599, "<1h"),
        (3600, "1h-1d"),
        (86399, "1h-1d"),
        (86400, "1d-7d"),
        (7 * 86400, "7d-30d"),
        (30 * 86400, "30d-90d"),
        (90 * 86400 - 1, "30d-90d"),
        (90 * 86400, ">=90d"),
        (10**9, ">=90d"),
    ],
)
def test_bucket_edges(seconds, label):
    assert lifetime_bucket(seconds) == label


def test_negative_lifetime():
    with pytest.raises(ValueError):
        lifetime_bucket(-1)


def test_ci_brackets_estimate_and_benchmark_for_martingale():
    paths = _posterior_paths(600, 30, scale=1.0, seed=5)
    terms = [path_terms(p) for p in paths]
    m = np.array([t.movement for t in terms])
    r = np.array([t.reduction for t in terms])
    lo, hi = bootstrap_ci(m, r, n_boot=500, seed=0)
    assert lo < m.sum() / r.sum() < hi
    assert lo < 1.0 < hi


def test_ci_excludes_one_for_overreaction():
    paths = _posterior_paths(600, 30, scale=2.0, seed=6)
    terms = [path_terms(p) for p in paths]
    m = np.array([t.movement for t in terms])
    r = np.array([t.reduction for t in terms])
    lo, hi = bootstrap_ci(m, r, n_boot=500, seed=0)
    assert lo > 1.0


def test_clusters_widen_the_interval():
    rng = np.random.default_rng(0)
    # 50 clusters of 20 markets that share a common movement level
    level = rng.uniform(0.5, 3.0, 50)
    m = np.repeat(level, 20) * rng.uniform(0.9, 1.1, 1000)
    r = np.full(1000, 1.0)
    clusters = np.repeat(np.arange(50), 20)
    lo1, hi1 = bootstrap_ci(m, r, None, n_boot=500, seed=1)
    lo2, hi2 = bootstrap_ci(m, r, clusters, n_boot=500, seed=1)
    assert (hi2 - lo2) > 2 * (hi1 - lo1)


def test_bootstrap_is_reproducible_and_validates():
    m = np.array([0.2, 0.4, 0.9])
    r = np.array([0.25, 0.2, 0.1])
    assert bootstrap_ci(m, r, seed=3) == bootstrap_ci(m, r, seed=3)
    with pytest.raises(ValueError):
        bootstrap_ci(m, r[:2])
    with pytest.raises(ValueError):
        bootstrap_ci(m, r, clusters=[1, 2])
