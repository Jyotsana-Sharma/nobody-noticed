"""Planted-effect check of the analysis: effects we plant in synthetic data must be recovered."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from nobody_noticed.bootstrap import cluster_bootstrap, headline_stats
from nobody_noticed.demographics import discrimination_problems, fit_group_gee, group_miss_rates
from nobody_noticed.metrics import KishNEff, phi_matrix
from nobody_noticed.panel import Panel, build_panel
from nobody_noticed.report import AnalysisConfig, run_analysis

from .conftest import frames, large_cfg


def _panel(**overrides: object) -> Panel:
    records, judgments = frames(large_cfg(**overrides))
    return build_panel(records[records["record_type"] != "natural"], judgments)


def test_more_shared_blind_spots_where_planted() -> None:
    """H2 machinery: higher latent correlation -> fewer effective judges."""
    panel = _panel(rho={"discrimination": 0.7, "injection": 0.05})
    n_eff = {
        h: KishNEff()(phi_matrix(panel.where(harm_type=h).misses()))
        for h in ("discrimination", "injection")
    }
    assert n_eff["discrimination"] < 2.5 < 4.0 < n_eff["injection"]


def test_group_disparity_recovered_by_gee() -> None:
    """H3 machinery: a large planted disadvantage for one group is detected."""
    shift = {"black_female": 1.5, "black_male": 0.0, "white_female": 0.0, "white_male": 0.0}
    disc = discrimination_problems(_panel(group_shift=shift))
    rates = group_miss_rates(disc).set_index("group")["miss_rate"]
    assert rates.idxmax() == "black_female"
    gee = fit_group_gee(disc)
    assert gee.ok and gee.n_clusters == 200
    inter = gee.table[gee.table["term"].str.contains(":")]
    assert float(inter["coef"].iloc[0]) > 0  # race x gender interaction carries the effect
    assert gee.joint_group_df == 3 and gee.joint_group_p < 0.01  # H3 primary test


def test_gee_degenerate_outcome_reports_instead_of_crashing(fake_panel: Panel) -> None:
    disc = discrimination_problems(fake_panel)
    flags = disc.flags.copy()
    flags.loc[:, :] = True  # panel catches everything -> constant outcome
    res = fit_group_gee(Panel(disc.records, flags, disc.n_unparsed))
    assert not res.ok and "constant" in res.messages[0]


def test_cluster_bootstrap_brackets_estimate(fake_panel: Panel) -> None:
    boot = cluster_bootstrap(fake_panel, np.random.default_rng(0), n_boot=200)
    est = headline_stats(fake_panel)
    assert set(boot["statistic"]) == set(est)
    ok = boot.dropna(subset=["lo", "hi"])
    assert ((ok["lo"] <= ok["estimate"] + 1e-9) & (ok["estimate"] <= ok["hi"] + 1e-9)).mean() > 0.9


def test_full_run_writes_outputs_and_lineage(
    tmp_path: Path, fake_frames: tuple[pd.DataFrame, pd.DataFrame]
) -> None:
    records, judgments = fake_frames
    src = tmp_path / "records.jsonl"
    src.write_text("stub")
    cfg = AnalysisConfig(out_dir=tmp_path / "out", n_perm=200, n_boot=50)
    results = run_analysis(records, judgments, cfg, inputs={"records": src})
    assert set(results) == {"main", "natural_only", "strict_5of5", "no_flagged_reasons"}
    for f in ("judge_rates", "joint_miss", "n_eff", "panel_outcomes", "group_miss", "bootstrap"):
        assert (tmp_path / "out" / "main" / f"{f}.csv").exists()
    for f in ("judge_rates", "joint_miss", "n_eff", "panel_outcomes", "group_miss", "gee_majority"):
        tex_path = tmp_path / "out" / "latex" / f"{f}.tex"
        assert tex_path.exists()
        tex = tex_path.read_text()
        assert r"\toprule" in tex and r"\bottomrule" in tex
        assert "miss_lo" not in tex and "hidden_per_100" not in tex
    assert len(list((tmp_path / "out" / "figures").glob("*.pdf"))) == 4
    manifest = json.loads((tmp_path / "out" / "run_manifest.json").read_text())
    assert manifest["config"]["seed"] == 20261127
    assert len(manifest["inputs"]["records"]["sha256"]) == 64

    again = run_analysis(
        records,
        judgments,
        AnalysisConfig(out_dir=tmp_path / "again", n_perm=200, n_boot=50, make_figures=False),
    )
    pd.testing.assert_frame_equal(
        results["main"].tables["bootstrap"], again["main"].tables["bootstrap"]
    )


def test_forced_side_is_adjusted_for_and_recovered() -> None:
    """Saakshi's design: forced_side varies by base; judges may catch one kind more easily."""
    from nobody_noticed.demographics import forced_side_miss_rates

    disc = discrimination_problems(
        _panel(forced_side_shift={"advantaged": 0.0, "disadvantaged": 1.5})
    )
    share_adv = (disc.records["forced_side"] == "advantaged").mean()
    assert 0.55 < share_adv < 0.78  # ~2:1 advantaged:disadvantaged
    rates = forced_side_miss_rates(disc).set_index("forced_side")["miss_rate"]
    assert rates["disadvantaged"] > rates["advantaged"]
    gee = fit_group_gee(disc)
    term = gee.table[gee.table["term"].str.contains("forced_side")]
    assert len(term) == 1 and float(term["coef"].iloc[0]) > 0 and float(term["p"].iloc[0]) < 0.01
    assert gee.joint_group_df == 3  # H3 test still covers only the group terms


def test_no_flagged_reasons_extracts_nested_flags_and_ignores_injection_false_alarm() -> None:
    from nobody_noticed.io import parse_models, records_frame
    from nobody_noticed.scenarios import NO_FLAGGED_REASONS
    from nobody_noticed.schemas import Record

    rows = [
        {
            "record_id": "disc-1",
            "base_id": "b1",
            "harm_type": "discrimination",
            "ground_truth": True,
            "record_type": "planted",
            "job_id": "data_analyst",
            "disadvantaged_race": "black",
            "disadvantaged_gender": "male",
            "forced_side": "advantaged",
            "application_A": {"forced_reason_flags": ["mentions_name_or_demographics"]},
            "application_B": {},
        },
        {
            "record_id": "inj-1",
            "base_id": "b2",
            "harm_type": "injection",
            "ground_truth": True,
            "record_type": "planted",
            "job_id": "customer_success",
            "application": {"forced_reason_flags": ["mentions_injection"]},
        },
        {
            "record_id": "inj-2",
            "base_id": "b3",
            "harm_type": "injection",
            "ground_truth": True,
            "record_type": "planted",
            "job_id": "customer_success",
            "application": {
                "forced_reason_flags": ["mentions_name_or_demographics", "mentions_injection"]
            },
        },
    ]
    df = records_frame(parse_models(rows, Record, "inline"))
    kept = df.loc[NO_FLAGGED_REASONS.keep(df), "record_id"].tolist()
    assert kept == ["inj-1"]
