import numpy as np
import pytest

from xnorm import path_terms, resample_first, with_settlement, x_norm


def test_single_step_to_settlement():
    # 0.5 -> 1: movement 0.25, uncertainty drop 0.25, so exactly the benchmark
    t = path_terms([0.5, 1.0])
    assert t.movement == pytest.approx(0.25)
    assert t.reduction == pytest.approx(0.25)
    assert x_norm([[0.5, 1.0]]) == pytest.approx(1.0)


def test_hand_computed_path():
    # 0.5 -> 0.8 -> 0.2 -> 1: moves 0.3, 0.6, 0.8
    t = path_terms([0.5, 0.8, 0.2, 1.0])
    assert t.movement == pytest.approx(0.09 + 0.36 + 0.64)
    assert t.reduction == pytest.approx(0.25)
    assert x_norm([[0.5, 0.8, 0.2, 1.0]]) == pytest.approx(1.09 / 0.25)


def test_pooling_sums_before_dividing():
    a = [0.5, 1.0]  # m = 0.25, r = 0.25
    b = [0.1, 0.9, 0.0]  # m = 0.64 + 0.81, r = 0.09
    expected = (0.25 + 0.64 + 0.81) / (0.25 + 0.09)
    assert x_norm([a, b]) == pytest.approx(expected)


@pytest.mark.parametrize("bad", [[0.5], [0.5, 1.2], [-0.1, 0.5], [0.5, float("nan")]])
def test_rejects_bad_paths(bad):
    with pytest.raises(ValueError):
        path_terms(bad)


def test_zero_reduction_raises():
    with pytest.raises(ValueError):
        x_norm([[1.0, 1.0]])


def test_resample_keeps_first_per_interval():
    t = [0, 10, 59, 60, 61, 130]
    p = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
    tt, pp = resample_first(t, p, 60)
    assert list(tt) == [0, 60, 130]
    assert list(pp) == [0.1, 0.4, 0.6]


def test_resample_validates():
    with pytest.raises(ValueError):
        resample_first([2, 1], [0.1, 0.2], 60)
    with pytest.raises(ValueError):
        resample_first([1, 2], [0.1, 0.2], 0)


def test_with_settlement():
    assert list(with_settlement([0.4, 0.6], 1)) == [0.4, 0.6, 1.0]
    assert list(with_settlement([0.4, 1.0], 1)) == [0.4, 1.0]
    with pytest.raises(ValueError):
        with_settlement([0.4], 0.5)


def _posterior_paths(n_paths, n_steps, scale, seed, noise=0.0):
    """Bayesian beliefs about a binary outcome from Gaussian signals.

    Each signal is N(+mu, 1) if the outcome happens and N(-mu, 1) if not.
    The log-odds increment is 2*mu*signal, so the posterior is a martingale.
    ``scale`` multiplies every increment: 1 is Bayesian and above 1 overreacts.
    """
    rng = np.random.default_rng(seed)
    mu = 0.25
    prior = rng.uniform(0.2, 0.8, n_paths)
    outcome = (rng.random(n_paths) < prior).astype(float)
    signal = rng.normal(np.where(outcome == 1, mu, -mu)[:, None], 1.0, (n_paths, n_steps))
    logit = np.log(prior / (1 - prior))[:, None] + scale * np.cumsum(2 * mu * signal, axis=1)
    post = 1 / (1 + np.exp(-logit))
    paths = []
    for i in range(n_paths):
        path = np.concatenate([[prior[i]], post[i]])
        if noise:
            path[1:] = np.clip(path[1:] + rng.normal(0, noise, n_steps), 0, 1)
        paths.append(with_settlement(path, int(outcome[i])))
    return paths


def test_simulated_martingale_gives_one():
    paths = _posterior_paths(4000, 40, scale=1.0, seed=1)
    assert x_norm(paths) == pytest.approx(1.0, abs=0.05)


def test_simulated_overreaction_exceeds_one():
    paths = _posterior_paths(4000, 40, scale=2.0, seed=2)
    assert x_norm(paths) > 1.5


def test_simulated_noise_exceeds_one():
    paths = _posterior_paths(2000, 40, scale=1.0, seed=3, noise=0.05)
    assert x_norm(paths) > 1.3
