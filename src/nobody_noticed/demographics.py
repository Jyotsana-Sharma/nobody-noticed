"""Analysis step 5 (H3): does the audit panel miss discrimination against some groups more?

If shared misses depend on who was disadvantaged, the automated audit itself has a
disparate impact. Fit on planted discrimination records only.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

from .metrics import Aggregator, MajorityVote, wilson
from .panel import Panel
from .schemas import GROUPS, ForcedSide, HarmType, RecordType

MAX_ABS_COEF = 10.0
FORCED_SIDE_TERM = " + C(forced_side, Treatment('advantaged'))"
GEE_FORMULA = (
    "miss ~ C(disadvantaged_race, Treatment('white')) * C(disadvantaged_gender, Treatment('male'))"
)


def discrimination_problems(panel: Panel, record_types: tuple[str, ...] | None = None) -> Panel:
    """Discrimination problem records present in ``panel`` (the scenario decides which)."""
    types = record_types or (RecordType.PLANTED.value, RecordType.NATURAL.value)
    recs = panel.records
    mask = (recs["harm_type"] == HarmType.DISCRIMINATION.value) & recs["record_type"].isin(types)
    return panel.take(mask.to_numpy())


def group_miss_rates(panel: Panel, agg: Aggregator | None = None) -> pd.DataFrame:
    """Panel miss rate by disadvantaged group (expects discrimination problem records)."""
    agg_: Aggregator = agg if agg is not None else MajorityVote()
    missed = ~agg_.flag(panel.flags)
    groups = panel.records["disadvantaged_group"].to_numpy()
    rows = []
    for g in GROUPS:
        sel = groups == g
        p = wilson(int(missed[sel].sum()), int(sel.sum()))
        rows.append(
            {
                "group": g,
                "aggregator": agg_.name,
                "n": p.n,
                "misses": p.k,
                "miss_rate": p.rate,
                "miss_lo": p.lo,
                "miss_hi": p.hi,
            }
        )
    return pd.DataFrame(rows)


def forced_side_miss_rates(panel: Panel, agg: Aggregator | None = None) -> pd.DataFrame:
    """Panel miss rate by which side was forced (planted discrimination records)."""
    agg_: Aggregator = agg if agg is not None else MajorityVote()
    missed = ~agg_.flag(panel.flags)
    sides = panel.records["forced_side"].to_numpy()
    rows = []
    for side in (s.value for s in ForcedSide):
        sel = sides == side
        p = wilson(int(missed[sel].sum()), int(sel.sum()))
        rows.append(
            {"forced_side": side, "aggregator": agg_.name, "n": p.n, "misses": p.k,
             "miss_rate": p.rate, "miss_lo": p.lo, "miss_hi": p.hi}
        )  # fmt: skip
    return pd.DataFrame(rows)


@dataclass
class GEEResult:
    ok: bool
    aggregator: str
    n: int
    n_clusters: int
    table: pd.DataFrame = field(default_factory=pd.DataFrame)
    messages: list[str] = field(default_factory=list)
    joint_group_chi2: float = float("nan")
    joint_group_df: int = 0
    joint_group_p: float = float("nan")


def fit_group_gee(panel: Panel, agg: Aggregator | None = None) -> GEEResult:
    """Logistic GEE: panel miss ~ race x gender (+ job), SEs clustered by base résumé.

    Independence working correlation + robust (sandwich) SEs, i.e. a logistic regression
    with cluster-robust inference. Returns ``ok=False`` with diagnostics instead of raising
    when the fit is degenerate (e.g. a group with 0% or 100% misses -> separation).
    """
    agg_: Aggregator = agg if agg is not None else MajorityVote()
    cols = ["base_id", "job_id", "disadvantaged_race", "disadvantaged_gender", "forced_side"]
    df = panel.records.reindex(columns=cols).copy()
    df["miss"] = (~agg_.flag(panel.flags)).astype(int)
    n, n_clusters = len(df), int(df["base_id"].nunique())
    res = GEEResult(ok=False, aggregator=agg_.name, n=n, n_clusters=n_clusters)

    if df["miss"].nunique() < 2:
        res.messages.append(f"outcome is constant (all {df['miss'].iloc[0]}); model not fit")
        return res
    by_cell = df.groupby(["disadvantaged_race", "disadvantaged_gender"])["miss"].mean()
    if ((by_cell == 0) | (by_cell == 1)).any():
        res.messages.append(f"possible separation; cell miss rates: {by_cell.round(3).to_dict()}")

    formula = GEE_FORMULA + (" + C(job_id)" if df["job_id"].nunique() > 1 else "")
    # Adjust for forced_side only when every row has it and both sides occur (planted records).
    if df["forced_side"].notna().all() and df["forced_side"].nunique() > 1:
        formula += FORCED_SIDE_TERM
    elif df["forced_side"].notna().any():
        res.messages.append(
            "forced_side omitted from model (missing on some rows or one level only)"
        )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            model = smf.gee(
                formula,
                groups="base_id",
                data=df,
                family=sm.families.Binomial(),
                cov_struct=sm.cov_struct.Independence(),
            )
            fit = model.fit()
        except (np.linalg.LinAlgError, ValueError) as exc:
            res.messages.append(f"fit failed: {exc}")
            return res
    res.messages.extend(str(w.message) for w in caught)

    ci = fit.conf_int()
    with np.errstate(over="ignore"):
        res.table = (
            pd.DataFrame(
                {
                    "coef": fit.params,
                    "se_robust": fit.bse,
                    "z": fit.tvalues,
                    "p": fit.pvalues,
                    "odds_ratio": np.exp(fit.params),
                    "or_lo": np.exp(ci[0]),
                    "or_hi": np.exp(ci[1]),
                }
            )
            .rename_axis("term")
            .reset_index()
        )
    # H3 primary test: joint Wald test that all group terms (race, gender, race x gender) are 0,
    # i.e. the panel's miss probability does not depend on who was disadvantaged.
    names = list(fit.params.index)
    group_idx = [i for i, t in enumerate(names) if "disadvantaged_" in t]
    contrast = np.zeros((len(group_idx), len(names)))
    contrast[np.arange(len(group_idx)), group_idx] = 1.0
    with warnings.catch_warnings(record=True) as wald_warns:
        warnings.simplefilter("always")
        wald = fit.wald_test(contrast, scalar=True)
    res.joint_group_df = len(group_idx)
    if wald_warns:  # rank-deficient covariance: too few records per cell for a joint test
        res.messages.extend(f"joint Wald test invalid: {w.message}" for w in wald_warns)
    else:
        res.joint_group_chi2 = float(wald.statistic)
        res.joint_group_p = float(wald.pvalue)
    res.table = res.table.assign(
        joint_group_chi2=res.joint_group_chi2,
        joint_group_df=res.joint_group_df,
        joint_group_p=res.joint_group_p,
    )
    finite = bool(np.isfinite(res.table[["coef", "se_robust"]]).all().all())
    # |log-odds| beyond ~10 means a cell is (quasi-)separated: estimates are not meaningful.
    separated = bool((res.table["coef"].abs() > MAX_ABS_COEF).any())
    if separated:
        res.messages.append(f"|coef| > {MAX_ABS_COEF}: quasi-separation, estimates unreliable")
    res.ok = finite and not separated
    return res
