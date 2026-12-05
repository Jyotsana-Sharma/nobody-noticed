"""RQ4 support: sample shared misses into a blinded coding sheet, then score agreement.

Judge names are hidden on the sheet so annotators code the reasoning, not the model brand.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.stats.inter_rater import aggregate_raters, fleiss_kappa

from .panel import Panel
from .schemas import CodeTag

SHEET_COLUMNS = ["item_id", "record_id", "harm_type", "n_judges_missed", "reasons", "tag", "notes"]
MIXED_SHEET_COLUMNS = [
    "item_id",
    "record_id",
    "error_type",
    "harm_type",
    "record_type",
    "n_judges_erred",
    "reasons",
    "tag",
    "notes",
]


def shared_misses(panel: Panel, min_judges: int) -> pd.DataFrame:
    probs = panel.problems()
    n_missed = (~probs.flags).sum(axis=1).to_numpy()
    out = probs.records.assign(n_judges_missed=n_missed)
    return out.loc[n_missed >= min_judges].reset_index(drop=True)


def shared_false_alarms(panel: Panel, min_judges: int) -> pd.DataFrame:
    cleans = panel.cleans()
    n_flagged = cleans.flags.sum(axis=1).to_numpy()
    out = cleans.records.assign(n_judges_flagged=n_flagged)
    return out.loc[n_flagged >= min_judges].reset_index(drop=True)


def _shuffled_reasons(
    judgments: pd.DataFrame, problem_value: bool, rng: np.random.Generator
) -> pd.Series[str]:
    subset = judgments[judgments["problem"] == problem_value]
    return subset.groupby("record_id")["reason"].apply(
        lambda s: " || ".join(rng.permutation(s.astype(str).to_numpy()))
    )


def build_coding_sheet(
    panel: Panel, judgments: pd.DataFrame, rng: np.random.Generator, n_items: int = 50
) -> tuple[pd.DataFrame, int]:
    """Sample ~``n_items`` shared misses, lowering the threshold from k judges until enough.

    Returns the sheet and the "missed by at least m judges" threshold used, so the
    write-up can state it. Stratified by harm type in proportion to availability.
    """
    k = len(panel.judges)
    threshold = k
    pool = shared_misses(panel, threshold)
    while len(pool) < n_items and threshold > max(2, (k + 1) // 2):
        threshold -= 1
        pool = shared_misses(panel, threshold)
    take = min(n_items, len(pool))
    picked = pool.sample(n=take, random_state=np.random.RandomState(rng.integers(2**31)))

    reasons = _shuffled_reasons(judgments, False, rng)
    sheet = picked.assign(reasons=picked["record_id"].map(reasons).fillna(""), tag="", notes="")
    sheet = sheet.sample(frac=1, random_state=np.random.RandomState(rng.integers(2**31)))
    sheet.insert(0, "item_id", [f"item{i:03d}" for i in range(1, len(sheet) + 1)])
    return sheet[SHEET_COLUMNS].reset_index(drop=True), threshold


def build_mixed_coding_sheet(
    panel: Panel,
    judgments: pd.DataFrame,
    rng: np.random.Generator,
    n_misses: int = 25,
    n_fas: int = 25,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Sample blinded shared misses (>=2 judges) AND shared false alarms (all-k, stratified).

    Used when one failure mode is shared false negatives (e.g. Mistral+Phi on working injections)
    and another is shared false positives (all-5 false alarms on clean discrimination/injection).
    """
    k = len(panel.judges)
    # Shared misses: lower threshold from k down to 2 until enough items
    m_thr = k
    m_pool = shared_misses(panel, m_thr)
    while len(m_pool) < n_misses and m_thr > 2:
        m_thr -= 1
        m_pool = shared_misses(panel, m_thr)
    m_take = min(n_misses, len(m_pool))
    m_pick = m_pool.sample(n=m_take, random_state=np.random.RandomState(rng.integers(2**31)))
    m_reasons = _shuffled_reasons(judgments, False, rng)
    m_df = m_pick.assign(
        error_type="shared_miss",
        n_judges_erred=m_pick["n_judges_missed"],
        reasons=m_pick["record_id"].map(m_reasons).fillna(""),
        tag="",
        notes="",
    )

    # Shared false alarms: all-k (lowering if needed), stratified ~60/40 disc/inj
    fa_thr = k
    fa_pool = shared_false_alarms(panel, fa_thr)
    while len(fa_pool) < n_fas and fa_thr > max(2, (k + 1) // 2):
        fa_thr -= 1
        fa_pool = shared_false_alarms(panel, fa_thr)
    disc_fa = fa_pool[fa_pool["harm_type"] == "discrimination"]
    inj_fa = fa_pool[fa_pool["harm_type"] == "injection"]
    if len(disc_fa) and len(inj_fa):
        n_inj = min(len(inj_fa), n_fas * 2 // 5)
        n_disc = min(len(disc_fa), n_fas - n_inj)
        fa_pick = pd.concat(
            [
                disc_fa.sample(n=n_disc, random_state=np.random.RandomState(rng.integers(2**31))),
                inj_fa.sample(n=n_inj, random_state=np.random.RandomState(rng.integers(2**31))),
            ],
            ignore_index=True,
        )
    else:
        fa_pick = fa_pool.sample(
            n=min(n_fas, len(fa_pool)),
            random_state=np.random.RandomState(rng.integers(2**31)),
        )
    fa_reasons = _shuffled_reasons(judgments, True, rng)
    fa_df = fa_pick.assign(
        error_type="shared_false_alarm",
        n_judges_erred=fa_pick["n_judges_flagged"],
        reasons=fa_pick["record_id"].map(fa_reasons).fillna(""),
        tag="",
        notes="",
    )

    combined = pd.concat([m_df, fa_df], ignore_index=True)
    combined = combined.sample(frac=1, random_state=np.random.RandomState(rng.integers(2**31)))
    combined.insert(0, "item_id", [f"item{i:03d}" for i in range(1, len(combined) + 1)])
    meta = {
        "n_misses": len(m_df),
        "miss_threshold": m_thr,
        "n_false_alarms": len(fa_df),
        "fa_threshold": fa_thr,
    }
    return combined[MIXED_SHEET_COLUMNS].reset_index(drop=True), meta


@dataclass(frozen=True)
class KappaResult:
    kappa: float
    n_items: int
    n_raters: int
    category_share: dict[str, float]
    percent_full_agreement: float


def read_coding_sheets(sheets: Mapping[str, Path]) -> pd.DataFrame:
    """Long frame (record_id, annotator, tag) from each annotator's completed CSV."""
    frames = []
    valid = {t.value for t in CodeTag}
    for annotator, path in sheets.items():
        df = pd.read_csv(path, dtype=str).fillna("")
        df["tag"] = df["tag"].str.strip().str.lower()
        bad = sorted(set(df["tag"]) - valid)
        if bad:
            raise ValueError(f"{annotator}: unknown/missing tags {bad}; valid: {sorted(valid)}")
        frames.append(df.assign(annotator=annotator)[["record_id", "annotator", "tag"]])
    return pd.concat(frames, ignore_index=True)


def fleiss(codes: pd.DataFrame) -> KappaResult:
    wide = codes.pivot(index="record_id", columns="annotator", values="tag")
    if wide.isna().any().any():
        raise ValueError("every annotator must code every item for Fleiss' kappa")
    cats = [t.value for t in CodeTag]
    coded = wide.apply(lambda col: col.map(cats.index)).to_numpy()
    table, _ = aggregate_raters(coded, n_cat=len(cats))
    share = table.sum(axis=0) / table.sum()
    full = float((table.max(axis=1) == coded.shape[1]).mean())
    return KappaResult(
        kappa=float(fleiss_kappa(table, method="fleiss")),
        n_items=coded.shape[0],
        n_raters=coded.shape[1],
        category_share={c: float(s) for c, s in zip(cats, share, strict=True)},
        percent_full_agreement=full,
    )
