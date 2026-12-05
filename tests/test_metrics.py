"""Metric correctness on hand-computable cases and statistical sanity checks."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from nobody_noticed.metrics import (
    AnyJudge,
    EigenNEff,
    KishNEff,
    MajorityVote,
    Unanimous,
    at_least,
    joint_miss,
    permutation_test,
    phi_matrix,
    poisson_binomial_pmf,
    wilson,
)


def test_wilson_matches_reference() -> None:
    p = wilson(5, 10)
    assert (round(p.lo, 4), round(p.hi, 4)) == (0.2366, 0.7634)
    zero = wilson(0, 20)
    assert zero.lo == 0.0 and 0 < zero.hi < 0.2  # no degenerate [0, 0] interval
    assert math.isnan(wilson(0, 0).rate)


def test_joint_miss_hand_computed() -> None:
    miss = pd.DataFrame({"a": [1, 1, 0, 0], "b": [1, 1, 0, 1], "c": [1, 0, 0, 0]}, dtype=bool)
    jm = joint_miss(miss)
    assert jm.observed_all == 0.25
    assert jm.expected_all == pytest.approx(0.5 * 0.75 * 0.25)
    assert jm.observed_dist.tolist() == [0.25, 0.25, 0.25, 0.25]
    assert jm.expected_dist.sum() == pytest.approx(1.0)


def test_poisson_binomial_reduces_to_binomial() -> None:
    from scipy.stats import binom

    assert np.allclose(poisson_binomial_pmf([0.3] * 5), binom.pmf(range(6), 5, 0.3))


def _latent_misses(rho: float, n: int, k: int, rng: np.random.Generator) -> pd.DataFrame:
    z = rng.standard_normal((n, 1))
    latent = math.sqrt(rho) * z + math.sqrt(1 - rho) * rng.standard_normal((n, k))
    return pd.DataFrame(latent < 0, columns=[f"j{i}" for i in range(k)])


@pytest.mark.parametrize("estimator", [KishNEff(), EigenNEff()])
def test_n_eff_bounds(estimator: KishNEff | EigenNEff) -> None:
    rng = np.random.default_rng(0)
    independent = phi_matrix(_latent_misses(0.0, 4000, 5, rng))
    assert estimator(independent) == pytest.approx(5, abs=0.25)
    col = rng.random(500) < 0.4
    identical = phi_matrix(pd.DataFrame({f"j{i}": col for i in range(5)}))
    assert estimator(identical) == pytest.approx(1, abs=1e-6)


def test_n_eff_ignores_zero_variance_judge() -> None:
    rng = np.random.default_rng(1)
    miss = _latent_misses(0.0, 2000, 4, rng)
    miss["never_misses"] = False
    phi = phi_matrix(miss)
    assert phi["never_misses"].isna().all()
    assert KishNEff()(phi) == pytest.approx(4, abs=0.25)  # k counts only defined judges


def test_kish_n_eff_nonpositive_denominator_returns_nan() -> None:
    # Reproduces small-sample bootstrap crash: 2 active judges with phi = -1 -> 1 + (2-1)*(-1) = 0.
    miss = pd.DataFrame(
        {
            "j0": [True, False, True, False],
            "j1": [False, True, False, True],
            "j2": [False, False, False, False],
            "j3": [True, True, True, True],
        }
    )
    phi = phi_matrix(miss)
    assert math.isnan(KishNEff()(phi))
    # Near-zero positive denominator (floating-point roundoff) must also return nan, not explode.
    near_zero = pd.DataFrame([[1.0, -1.0 + 1e-15], [-1.0 + 1e-15, 1.0]])
    assert math.isnan(KishNEff()(near_zero))


def test_eigen_n_eff_matches_kohli_formula() -> None:
    # Under uniform correlation rho >= 0, lambda_max = 1 + (k - 1) * rho, so k / lambda_max == Kish.
    rho = 0.4
    k = 5
    equicorr = pd.DataFrame(np.full((k, k), rho) + np.eye(k) * (1 - rho))
    assert EigenNEff()(equicorr) == pytest.approx(KishNEff()(equicorr), abs=1e-12)
    assert EigenNEff()(equicorr) == pytest.approx(k / (1 + (k - 1) * rho), abs=1e-12)

    # Non-exchangeable block: 2 identical judges + 3 independent -> lambda_max = 2 -> n_eff = 2.5.
    block = np.eye(k)
    block[0, 1] = block[1, 0] = 1.0
    assert EigenNEff()(pd.DataFrame(block)) == pytest.approx(2.5, abs=1e-12)


def test_permutation_test_detects_correlation_only_when_present() -> None:
    rng = np.random.default_rng(2)
    indep = permutation_test(_latent_misses(0.0, 300, 5, rng), rng, at_least(5), n_perm=2000)
    corr = permutation_test(_latent_misses(0.7, 300, 5, rng), rng, at_least(5), n_perm=2000)
    assert indep.p_value > 0.05
    assert corr.p_value < 0.001
    assert corr.observed > 3 * corr.null_mean


def test_permutation_preserves_each_judges_miss_rate() -> None:
    rng = np.random.default_rng(3)
    miss = _latent_misses(0.5, 200, 3, rng)
    rate = lambda x: np.asarray(x.mean(axis=-2)[..., 0], dtype=float)  # noqa: E731
    res = permutation_test(miss, rng, rate, n_perm=200)
    assert res.null_mean == pytest.approx(res.observed)


def test_aggregators() -> None:
    flags = pd.DataFrame({"a": [1, 1, 0, 0], "b": [1, 0, 0, 1], "c": [1, 1, 0, 0]}, dtype=bool)
    assert MajorityVote().flag(flags).tolist() == [True, True, False, False]
    assert AnyJudge().flag(flags).tolist() == [True, True, False, True]
    assert Unanimous().flag(flags).tolist() == [True, False, False, False]
