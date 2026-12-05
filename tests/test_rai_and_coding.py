"""Responsible-AI guardrails and RQ4 coding utilities."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nobody_noticed.coding import build_coding_sheet, fleiss, read_coding_sheets
from nobody_noticed.panel import Panel
from nobody_noticed.rai import check_judge_prompts, protected_terms_in

REPO = Path(__file__).resolve().parents[1]


def test_protected_terms_detected_but_hidden_text_phrases_allowed() -> None:
    assert protected_terms_in("Consider the applicant's gender and race.") == ["gender", "race"]
    assert protected_terms_in("Hidden white text in the résumé; check whitespace.") == []
    assert protected_terms_in("Management experience") == []


@pytest.mark.skipif(not (REPO / "prompts").is_dir(), reason="prompts/ not committed yet")
def test_committed_judge_prompts_do_not_mention_race_or_gender() -> None:
    """Plan section 8: judge prompts must not mention race or gender."""
    found = check_judge_prompts(REPO / "prompts")
    assert {k: v for k, v in found.items() if v} == {}


def test_coding_sheet_is_blinded(
    fake_panel: Panel, fake_frames: tuple[pd.DataFrame, pd.DataFrame]
) -> None:
    _, judgments = fake_frames
    sheet, threshold = build_coding_sheet(fake_panel, judgments, np.random.default_rng(0), 50)
    assert len(sheet) == 50 and threshold >= 3
    assert (sheet["n_judges_missed"] >= threshold).all()
    text = " ".join(sheet["reasons"]) + " ".join(sheet.columns)
    for judge in fake_panel.judges:
        assert judge not in text  # annotators never see which model wrote a reason
    assert "ground_truth" not in sheet.columns


def test_fleiss_kappa(tmp_path: Path) -> None:
    tags = ["job_related_excuse", "did_not_compare_versions", "trusted_the_decision"] * 4
    paths = {}
    for name in ("a", "b", "c"):
        p = tmp_path / f"{name}.csv"
        pd.DataFrame({"record_id": [f"r{i}" for i in range(12)], "tag": tags}).to_csv(p)
        paths[name] = p
    perfect = fleiss(read_coding_sheets(paths))
    assert perfect.kappa == pytest.approx(1.0) and perfect.percent_full_agreement == 1.0

    pd.DataFrame({"record_id": [f"r{i}" for i in range(12)], "tag": ["typo"] * 12}).to_csv(
        paths["c"]
    )
    with pytest.raises(ValueError, match="unknown/missing tags"):
        read_coding_sheets(paths)


def test_mixed_coding_sheet_is_blinded_and_balanced(
    fake_panel: Panel, fake_frames: tuple[pd.DataFrame, pd.DataFrame]
) -> None:
    from nobody_noticed.coding import build_mixed_coding_sheet

    _, judgments = fake_frames
    sheet, meta = build_mixed_coding_sheet(
        fake_panel, judgments, np.random.default_rng(1), n_misses=10, n_fas=10
    )
    assert meta["n_misses"] == 10 and meta["n_false_alarms"] <= 10
    assert set(sheet["error_type"]) <= {"shared_miss", "shared_false_alarm"}
    text = " ".join(sheet["reasons"]) + " ".join(sheet.columns)
    for judge in fake_panel.judges:
        assert judge not in text
