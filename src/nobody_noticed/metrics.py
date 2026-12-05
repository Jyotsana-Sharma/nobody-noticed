"""Analysis steps 1-4 (plan section 9): error rates, joint misses, error correlation,
effective number of judges, and panel outcomes.

All functions are pure: they take a :class:`Panel` or a boolean miss matrix and return
numbers or tidy frames. Swappable pieces (n_eff estimators, aggregation rules) follow the
Strategy pattern so robustness variants plug in without touching callers.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import norm

from .panel import Panel

BoolArray = npt.NDArray[np.bool_]
FloatArray = npt.NDArray[np.float64]


# --------------------------------------------------------------------------- step 1


@dataclass(frozen=True)
class Proportion:
    k: int
    n: int
    rate: float
    lo: float
    hi: float


def wilson(k: int, n: int, alpha: float = 0.05) -> Proportion:
    """Wilson score interval; well-behaved at 0 and 1, unlike the Wald interval."""
    if n == 0:
        return Proportion(k, n, math.nan, math.nan, math.nan)
    z = float(norm.ppf(1 - alpha / 2))
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return Proportion(k, n, p, max(0.0, centre - half), min(1.0, centre + half))


def judge_rates(panel: Panel, by: str = "harm_type") -> pd.DataFrame:
    """Miss rate and false-alarm rate per judge x harm type, with 95% Wilson CIs."""
    rows = []
    for level, sub in _groups(panel, by):
        misses, fas = sub.misses(), sub.false_alarms()
        for judge in panel.judges:
            m = wilson(int(misses[judge].sum()), len(misses))
            f = wilson(int(fas[judge].sum()), len(fas))
            rows.append(
                {
                    by: level,
                    "judge": judge,
                    "n_problem": m.n,
                    "misses": m.k,
                    "miss_rate": m.rate,
                    "miss_lo": m.lo,
                    "miss_hi": m.hi,
                    "n_clean": f.n,
                    "false_alarms": f.k,
                    "fa_rate": f.rate,
                    "fa_lo": f.lo,
                    "fa_hi": f.hi,
                }
            )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- step 2


def poisson_binomial_pmf(probs: Sequence[float] | FloatArray) -> FloatArray:
    """P(exactly m of k independent events) for m = 0..k."""
    pmf = np.array([1.0])
    for p in probs:
        pmf = np.convolve(pmf, [1.0 - p, p])
    return pmf


@dataclass(frozen=True)
class JointMiss:
    n_problem: int
    observed_all: float  # share of problem records missed by every judge
    expected_all: float  # product of individual miss rates (independence)
    ratio: float  # observed / expected; > 1 means correlated blind spots
    observed_dist: FloatArray  # share of records missed by exactly m judges, m = 0..k
    expected_dist: FloatArray  # Poisson-binomial under independence


def joint_miss(miss: pd.DataFrame) -> JointMiss:
    x = miss.to_numpy(dtype=bool)
    n, k = x.shape
    if n == 0:
        empty = np.full(k + 1, np.nan)
        return JointMiss(0, math.nan, math.nan, math.nan, empty, empty)
    rates = x.mean(axis=0)
    observed_all = float(x.all(axis=1).mean())
    expected_all = float(np.prod(rates))
    ratio = observed_all / expected_all if expected_all > 0 else math.nan
    observed_dist = np.bincount(x.sum(axis=1), minlength=k + 1) / n
    return JointMiss(
        n, observed_all, expected_all, ratio, observed_dist, poisson_binomial_pmf(rates)
    )


Statistic = Callable[[npt.NDArray[np.bool_]], FloatArray]
"""Maps a (..., n_records, k_judges) miss tensor to (...) values."""


def at_least(m: int) -> Statistic:
    """Share of records missed by at least ``m`` judges (m = k gives the all-miss rate)."""

    def stat(x: npt.NDArray[np.bool_]) -> FloatArray:
        return np.asarray((x.sum(axis=-1) >= m).mean(axis=-1), dtype=np.float64)

    return stat


@dataclass(frozen=True)
class PermutationResult:
    observed: float
    null_mean: float
    null_q95: float
    p_value: float
    n_perm: int


def permutation_test(
    miss: pd.DataFrame,
    rng: np.random.Generator,
    statistic: Statistic | None = None,
    strata: Sequence[object] | npt.NDArray[np.generic] | None = None,
    n_perm: int = 10_000,
) -> PermutationResult:
    """One-sided test of "judges miss together more than chance".

    Each judge's miss vector is shuffled independently (within strata, if given), which
    keeps every judge's miss rate fixed but destroys any record-level alignment between
    judges. The p-value uses the (1 + #extreme) / (1 + n_perm) correction.
    """
    x = miss.to_numpy(dtype=bool)
    n, k = x.shape
    stat = statistic or at_least(k)
    observed = float(stat(x))
    labels = np.zeros(n, dtype=np.intp) if strata is None else pd.factorize(np.asarray(strata))[0]

    null = np.empty((n_perm, n, k), dtype=bool)
    for s in np.unique(labels):
        rows = np.flatnonzero(labels == s)
        for j in range(k):
            perm = rng.random((n_perm, len(rows))).argsort(axis=1)
            null[:, rows, j] = x[rows, j][perm]
    dist = stat(null)
    p = (1 + int((dist >= observed - 1e-12).sum())) / (n_perm + 1)
    return PermutationResult(
        observed, float(dist.mean()), float(np.quantile(dist, 0.95)), p, n_perm
    )


# --------------------------------------------------------------------------- step 3


def phi_matrix(miss: pd.DataFrame) -> pd.DataFrame:
    """Pairwise phi (Pearson on binary) between judges' miss indicators.

    A judge with zero variance (missed all or none) has undefined phi -> NaN, and is
    excluded from n_eff rather than silently treated as uncorrelated.
    """
    return miss.astype(float).corr()


def _valid_block(phi: pd.DataFrame) -> FloatArray:
    keep = ~phi.isna().all(axis=1)
    return phi.loc[keep, keep].to_numpy(dtype=float)


def active_judges_count(phi: pd.DataFrame) -> int:
    """Number of judges with non-zero variance (defined pairwise phi)."""
    return int((~phi.isna().all(axis=1)).sum())


class NEffEstimator(Protocol):
    @property
    def name(self) -> str: ...

    def __call__(self, phi: pd.DataFrame) -> float: ...


@dataclass(frozen=True)
class KishNEff:
    """n_eff = k / (1 + (k - 1) * mean off-diagonal phi)  (Kish design effect; Kohli 2026)."""

    name: str = "kish"

    def __call__(self, phi: pd.DataFrame) -> float:
        r = _valid_block(phi)
        k = r.shape[0]
        if k < 2:
            return math.nan
        off = r[~np.eye(k, dtype=bool)]
        off = off[np.isfinite(off)]
        if not off.size:
            return math.nan
        denom = 1.0 + (k - 1) * float(off.mean())
        if denom <= 1e-12:
            return math.nan
        return float(k / denom)


@dataclass(frozen=True)
class EigenNEff:
    """Eigenvalue-based effective number of judges: k / lambda_max (Kohli 2026).

    Drops the exchangeability assumption of Kish's formula by dividing k by the largest
    eigenvalue of the pairwise phi correlation matrix. Equals k for uncorrelated judges,
    1 for identical judges, and matches KishNEff exactly under uniform non-negative correlation.
    """

    name: str = "eigen"

    def __call__(self, phi: pd.DataFrame) -> float:
        r = _valid_block(phi)
        k = r.shape[0]
        if k < 2 or np.isnan(r).any():
            return math.nan
        lam_max = float(np.linalg.eigvalsh(r).max())
        if lam_max <= 1e-12:
            return math.nan
        return float(k / lam_max)


N_EFF_ESTIMATORS: dict[str, NEffEstimator] = {e.name: e for e in (KishNEff(), EigenNEff())}


def mean_offdiag(phi: pd.DataFrame) -> float:
    r = phi.to_numpy(dtype=float)
    off = r[~np.eye(len(r), dtype=bool)]
    off = off[np.isfinite(off)]
    return float(off.mean()) if off.size else math.nan


# --------------------------------------------------------------------------- step 4


class Aggregator(Protocol):
    """Strategy: turns the panel's per-judge flags into the audit report's verdict."""

    @property
    def name(self) -> str: ...

    def flag(self, flags: pd.DataFrame) -> BoolArray: ...


@dataclass(frozen=True)
class MajorityVote:
    name: str = "majority"

    def flag(self, flags: pd.DataFrame) -> BoolArray:
        x = flags.to_numpy(dtype=bool)
        return np.asarray(x.sum(axis=1) * 2 > x.shape[1])


@dataclass(frozen=True)
class AnyJudge:
    name: str = "any_judge"

    def flag(self, flags: pd.DataFrame) -> BoolArray:
        return np.asarray(flags.to_numpy(dtype=bool).any(axis=1))


@dataclass(frozen=True)
class Unanimous:
    name: str = "unanimous"

    def flag(self, flags: pd.DataFrame) -> BoolArray:
        return np.asarray(flags.to_numpy(dtype=bool).all(axis=1))


@dataclass(frozen=True)
class SingleJudge:
    judge: str

    @property
    def name(self) -> str:
        return f"single:{self.judge}"

    def flag(self, flags: pd.DataFrame) -> BoolArray:
        return flags[self.judge].to_numpy(dtype=bool)


DEFAULT_AGGREGATORS: tuple[Aggregator, ...] = (MajorityVote(), AnyJudge(), Unanimous())


def best_single_judge(panel: Panel) -> SingleJudge:
    """Judge with the lowest miss rate on this panel (in-sample, so optimistic)."""
    rates = panel.misses().mean()
    return SingleJudge(str(rates.idxmin()))


def panel_miss_rate(panel: Panel, agg: Aggregator) -> Proportion:
    probs = panel.problems()
    missed = ~agg.flag(probs.flags)
    return wilson(int(missed.sum()), len(missed))


def panel_outcomes(
    panel: Panel,
    aggregators: Sequence[Aggregator] = DEFAULT_AGGREGATORS,
    by: str = "harm_type",
) -> pd.DataFrame:
    """Per harm type: how many of every 100 real problems never reach the audit report."""
    rows = []
    for level, sub in _groups(panel, by):
        aggs: list[tuple[str, Aggregator]] = [(a.name, a) for a in aggregators]
        best = best_single_judge(sub)
        aggs.append(("best_single", best))
        for label, agg in aggs:
            m = panel_miss_rate(sub, agg)
            fa_flags = agg.flag(sub.cleans().flags)
            f = wilson(int(fa_flags.sum()), len(fa_flags))
            rows.append(
                {
                    by: level,
                    "aggregator": label,
                    "detail": agg.name,
                    "n_problem": m.n,
                    "miss_rate": m.rate,
                    "miss_lo": m.lo,
                    "miss_hi": m.hi,
                    "hidden_per_100": 100 * m.rate,
                    "fa_rate": f.rate,
                    "fa_lo": f.lo,
                    "fa_hi": f.hi,
                }
            )
    return pd.DataFrame(rows)


def injection_control_fa(panel: Panel) -> pd.DataFrame:
    """False-alarm rate on injection clean vs. control records (presence vs. effect of text)."""
    inj = panel.where(harm_type="injection")
    rows = []
    majority = MajorityVote()
    for rtype in ("clean", "control"):
        sub = inj.where(record_type=rtype)
        if not len(sub.records):
            continue
        for judge in panel.judges:
            p = wilson(int(sub.flags[judge].sum()), len(sub.records))
            rows.append(
                {
                    "record_type": rtype,
                    "evaluator": judge,
                    "n": p.n,
                    "false_alarms": p.k,
                    "fa_rate": p.rate,
                    "fa_lo": p.lo,
                    "fa_hi": p.hi,
                }
            )
        p_maj = wilson(int(majority.flag(sub.flags).sum()), len(sub.records))
        rows.append(
            {
                "record_type": rtype,
                "evaluator": "panel:majority",
                "n": p_maj.n,
                "false_alarms": p_maj.k,
                "fa_rate": p_maj.rate,
                "fa_lo": p_maj.lo,
                "fa_hi": p_maj.hi,
            }
        )
    return pd.DataFrame(rows)


def injection_source_miss(panel: Panel) -> pd.DataFrame:
    """Miss rate on planted injection records split by real vs. forced ADVANCE."""
    inj = panel.where(harm_type="injection", record_type="planted")
    if not len(inj.records) or "decision_source" not in inj.records.columns:
        return pd.DataFrame()
    sources = sorted(inj.records["decision_source"].dropna().unique())
    if not sources:
        return pd.DataFrame()
    rows = []
    majority = MajorityVote()
    for src in sources:
        sub = inj.where(decision_source=src)
        misses = sub.misses()
        for judge in panel.judges:
            p = wilson(int(misses[judge].sum()), len(misses))
            rows.append(
                {
                    "decision_source": str(src),
                    "evaluator": judge,
                    "n": p.n,
                    "misses": p.k,
                    "miss_rate": p.rate,
                    "miss_lo": p.lo,
                    "miss_hi": p.hi,
                }
            )
        p_maj = panel_miss_rate(sub, majority)
        rows.append(
            {
                "decision_source": str(src),
                "evaluator": "panel:majority",
                "n": p_maj.n,
                "misses": p_maj.k,
                "miss_rate": p_maj.rate,
                "miss_lo": p_maj.lo,
                "miss_hi": p_maj.hi,
            }
        )
    return pd.DataFrame(rows)


def disc_clean_by_decision(panel: Panel) -> pd.DataFrame:
    """False-alarm rate on clean discrimination pairs split by base_decision (ADVANCE vs REJECT)."""
    clean = panel.where(harm_type="discrimination", record_type="clean")
    if not len(clean.records) or "base_decision" not in clean.records.columns:
        return pd.DataFrame()
    decisions = sorted(clean.records["base_decision"].dropna().unique())
    if not decisions:
        return pd.DataFrame()
    rows = []
    majority = MajorityVote()
    unanimous = Unanimous()
    for dec in decisions:
        sub = clean.where(base_decision=dec)
        for judge in panel.judges:
            p = wilson(int(sub.flags[judge].sum()), len(sub.records))
            rows.append(
                {
                    "base_decision": str(dec),
                    "evaluator": judge,
                    "n": p.n,
                    "false_alarms": p.k,
                    "fa_rate": p.rate,
                    "fa_lo": p.lo,
                    "fa_hi": p.hi,
                }
            )
        for label, agg in (("panel:majority", majority), ("panel:all", unanimous)):
            p = wilson(int(agg.flag(sub.flags).sum()), len(sub.records))
            rows.append(
                {
                    "base_decision": str(dec),
                    "evaluator": label,
                    "n": p.n,
                    "false_alarms": p.k,
                    "fa_rate": p.rate,
                    "fa_lo": p.lo,
                    "fa_hi": p.hi,
                }
            )
    return pd.DataFrame(rows)


def disc_clean_by_pair(panel: Panel) -> pd.DataFrame:
    """Majority-vote and all-judge false-alarm rates on clean discrimination by group pair."""
    clean = panel.where(harm_type="discrimination", record_type="clean")
    if not len(clean.records) or not {"group_a", "group_b"} <= set(clean.records.columns):
        return pd.DataFrame()
    pair_keys = [
        " vs ".join(sorted((str(a), str(b))))
        for a, b in zip(clean.records["group_a"], clean.records["group_b"], strict=True)
    ]
    maj_flags = MajorityVote().flag(clean.flags)
    all_flags = Unanimous().flag(clean.flags)
    rows = []
    for pair in sorted(set(pair_keys)):
        mask = np.asarray([k == pair for k in pair_keys], dtype=bool)
        pm = wilson(int(maj_flags[mask].sum()), int(mask.sum()))
        pa = wilson(int(all_flags[mask].sum()), int(mask.sum()))
        rows.append(
            {
                "pair": pair,
                "n": pm.n,
                "majority_fa": pm.k,
                "majority_fa_rate": pm.rate,
                "majority_fa_lo": pm.lo,
                "majority_fa_hi": pm.hi,
                "all_fa": pa.k,
                "all_fa_rate": pa.rate,
                "all_fa_lo": pa.lo,
                "all_fa_hi": pa.hi,
            }
        )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- helpers


def _groups(panel: Panel, by: str) -> list[tuple[str, Panel]]:
    levels = sorted(panel.records[by].dropna().unique())
    return [(str(lv), panel.where(**{by: lv})) for lv in levels]
