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


def shared_misses(panel: Panel, min_judges: int) -> pd.DataFrame:
    probs = panel.problems()
    n_missed = (~probs.flags).sum(axis=1).to_numpy()
    out = probs.records.assign(n_judges_missed=n_missed)
    return out.loc[n_missed >= min_judges].reset_index(drop=True)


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

    missing = judgments[judgments["problem"] == False]  # noqa: E712 (None means unparsed)
    reasons = missing.groupby("record_id")["reason"].apply(
        lambda s: " || ".join(rng.permutation(s.astype(str).to_numpy()))
    )
    sheet = picked.assign(reasons=picked["record_id"].map(reasons).fillna(""), tag="", notes="")
    sheet = sheet.sample(frac=1, random_state=np.random.RandomState(rng.integers(2**31)))
    sheet.insert(0, "item_id", [f"item{i:03d}" for i in range(1, len(sheet) + 1)])
    return sheet[SHEET_COLUMNS].reset_index(drop=True), threshold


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
