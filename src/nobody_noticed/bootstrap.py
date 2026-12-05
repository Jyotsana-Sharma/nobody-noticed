"""Analysis step 6: cluster bootstrap over base résumés for every headline number.

Records built from the same base résumé are not independent (six pairs share one résumé),
so we resample whole résumés with replacement (plan: 2,000 resamples).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping

import numpy as np
import pandas as pd

from .demographics import discrimination_problems, forced_side_miss_rates, group_miss_rates
from .metrics import (
    N_EFF_ESTIMATORS,
    MajorityVote,
    best_single_judge,
    joint_miss,
    mean_offdiag,
    panel_miss_rate,
    phi_matrix,
)
from .panel import Panel

PanelStatistic = Callable[[Panel], Mapping[str, float]]


def headline_stats(panel: Panel) -> dict[str, float]:
    """Every number that appears in the abstract/results, as a flat dict."""
    out: dict[str, float] = {}
    majority = MajorityVote()
    for harm in sorted(panel.records["harm_type"].unique()):
        sub = panel.where(harm_type=harm)
        miss = sub.misses()
        if len(miss) == 0:
            continue
        for judge, rate in miss.mean().items():
            out[f"{harm}/miss_rate/{judge}"] = float(rate)
        jm = joint_miss(miss)
        out[f"{harm}/joint_all_observed"] = jm.observed_all
        out[f"{harm}/joint_all_expected"] = jm.expected_all
        phi = phi_matrix(miss)
        out[f"{harm}/mean_phi"] = mean_offdiag(phi)
        for name, est in N_EFF_ESTIMATORS.items():
            out[f"{harm}/n_eff_{name}"] = est(phi)
        out[f"{harm}/majority_miss"] = panel_miss_rate(sub, majority).rate
        out[f"{harm}/best_single_miss"] = panel_miss_rate(sub, best_single_judge(sub)).rate
        out[f"{harm}/majority_minus_best_single"] = (
            out[f"{harm}/majority_miss"] - out[f"{harm}/best_single_miss"]
        )
        # Clean-only false-alarm correlation & panel rates
        sub_clean = sub.where(record_type="clean")
        if len(sub_clean.records):
            fa = sub_clean.flags
            jm_fa = joint_miss(fa)
            out[f"{harm}/fa_all_observed"] = jm_fa.observed_all
            out[f"{harm}/fa_all_expected"] = jm_fa.expected_all
            out[f"{harm}/fa_majority"] = float(majority.flag(fa).mean())
            phi_fa = phi_matrix(fa)
            out[f"{harm}/fa_mean_phi"] = mean_offdiag(phi_fa)
            for name, est in N_EFF_ESTIMATORS.items():
                out[f"{harm}/fa_n_eff_{name}"] = est(phi_fa)
        sub_ctrl = sub.where(record_type="control")
        if len(sub_ctrl.records):
            out[f"{harm}/control_fa_majority"] = float(majority.flag(sub_ctrl.flags).mean())
    disc_clean = panel.where(harm_type="discrimination", record_type="clean")
    if len(disc_clean.records) and "base_decision" in disc_clean.records.columns:
        for dec in sorted(disc_clean.records["base_decision"].dropna().unique()):
            sub_d = disc_clean.where(base_decision=dec)
            out[f"disc_clean_fa_majority/{dec}"] = float(majority.flag(sub_d.flags).mean())
    if {"discrimination/majority_miss", "injection/majority_miss"} <= out.keys():
        out["h2/majority_miss_gap"] = (
            out["discrimination/majority_miss"] - out["injection/majority_miss"]
        )
        out["h2/n_eff_kish_gap"] = out["injection/n_eff_kish"] - out["discrimination/n_eff_kish"]
        out["h2/n_eff_eigen_gap"] = out["injection/n_eff_eigen"] - out["discrimination/n_eff_eigen"]
    disc = discrimination_problems(panel)
    if len(disc.records):
        g = group_miss_rates(disc, majority).set_index("group")["miss_rate"]
        for group, rate in g.items():
            out[f"group_majority_miss/{group}"] = float(rate)
        out["group_majority_miss/max_minus_min"] = float(g.max() - g.min())
        if disc.records["forced_side"].notna().any():
            fs = forced_side_miss_rates(disc, majority).set_index("forced_side")["miss_rate"]
            for side, rate in fs.items():
                out[f"forced_side_majority_miss/{side}"] = float(rate)
    return out


def cluster_bootstrap(
    panel: Panel,
    rng: np.random.Generator,
    statistic: PanelStatistic = headline_stats,
    n_boot: int = 2_000,
    cluster: str = "base_id",
    alpha: float = 0.05,
) -> pd.DataFrame:
    """Percentile CIs from resampling clusters with replacement.

    ``n_valid`` < ``n_boot`` flags statistics that were undefined in some resamples (e.g. a
    zero-variance judge makes phi undefined); interpret those intervals with care.
    """
    estimate = dict(statistic(panel))
    labels, uniques = pd.factorize(panel.records[cluster])
    members = [np.flatnonzero(labels == c) for c in range(len(uniques))]

    draws: dict[str, list[float]] = {k: [] for k in estimate}
    for _ in range(n_boot):
        picks = rng.integers(0, len(members), size=len(members))
        idx = np.concatenate([members[c] for c in picks])
        stats = statistic(panel.take(idx))
        for k in draws:
            draws[k].append(float(stats.get(k, math.nan)))

    rows = []
    for k, est in estimate.items():
        arr = np.asarray(draws[k], dtype=float)
        arr = arr[np.isfinite(arr)]
        lo, hi = np.quantile(arr, [alpha / 2, 1 - alpha / 2]) if arr.size else (math.nan, math.nan)
        rows.append(
            {
                "statistic": k,
                "estimate": est,
                "lo": float(lo),
                "hi": float(hi),
                "n_valid": int(arr.size),
                "n_boot": n_boot,
            }
        )
    return pd.DataFrame(rows)
