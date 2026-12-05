"""Orchestrates the full analysis (steps 1-7) and writes tables, figures and lineage."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import figures, latex
from .bootstrap import cluster_bootstrap
from .demographics import (
    discrimination_problems,
    fit_group_gee,
    forced_side_miss_rates,
    group_miss_rates,
)
from .metrics import (
    N_EFF_ESTIMATORS,
    AnyJudge,
    MajorityVote,
    active_judges_count,
    at_least,
    disc_clean_by_decision,
    disc_clean_by_pair,
    injection_control_fa,
    injection_source_miss,
    joint_miss,
    judge_rates,
    mean_offdiag,
    panel_outcomes,
    permutation_test,
    phi_matrix,
)
from .panel import Panel, UnparsedPolicy, build_panel
from .scenarios import SCENARIOS, Scenario


@dataclass(frozen=True)
class AnalysisConfig:
    out_dir: Path
    fig_dir: Path | None = None  # defaults to <out_dir>/figures
    seed: int = 20261127
    n_perm: int = 10_000
    n_boot: int = 2_000
    unparsed_policy: UnparsedPolicy = UnparsedPolicy.AS_NO
    scenarios: tuple[str, ...] = ("main", "natural_only", "strict_5of5", "no_flagged_reasons")
    make_figures: bool = True


@dataclass
class ScenarioResult:
    name: str
    n_records: int
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def analyze_panel(panel: Panel, cfg: AnalysisConfig, rng: np.random.Generator) -> ScenarioResult:
    res = ScenarioResult(name="", n_records=len(panel.records))
    k = len(panel.judges)
    t = res.tables

    t["judge_rates"] = judge_rates(panel)

    joint_rows, dist_rows, neff_rows = [], [], []
    for harm in sorted(panel.records["harm_type"].unique()):
        sub = panel.where(harm_type=harm)
        miss = sub.misses()
        if len(miss) == 0:
            res.notes.append(f"{harm}: no problem records in this scenario")
            continue
        jm = joint_miss(miss)
        strata = sub.problems().records["record_type"].to_numpy()
        tests = {
            f"all_{k}": permutation_test(miss, rng, at_least(k), strata, cfg.n_perm),
            f"at_least_{k // 2 + 1}": permutation_test(
                miss, rng, at_least(k // 2 + 1), strata, cfg.n_perm
            ),
        }
        for stat_name, pt in tests.items():
            joint_rows.append(
                {
                    "harm_type": harm,
                    "statistic": stat_name,
                    "n_problem": jm.n_problem,
                    "observed": pt.observed,
                    "null_mean": pt.null_mean,
                    "null_q95": pt.null_q95,
                    "ratio_vs_null": pt.observed / pt.null_mean if pt.null_mean else np.nan,
                    "excess_per_100": 100 * (pt.observed - pt.null_mean),
                    "p_value": pt.p_value,
                    "n_perm": pt.n_perm,
                }
            )
        joint_rows.append(
            {
                "harm_type": harm,
                "statistic": f"all_{k}_closed_form",
                "n_problem": jm.n_problem,
                "observed": jm.observed_all,
                "null_mean": jm.expected_all,
                "ratio_vs_null": jm.ratio,
            }
        )
        for m in range(k + 1):
            dist_rows.append(
                {
                    "harm_type": harm,
                    "n_judges_missed": m,
                    "observed": jm.observed_dist[m],
                    "expected_independent": jm.expected_dist[m],
                }
            )
        phi = phi_matrix(miss)
        t[f"phi_{harm}"] = phi.reset_index(names="judge")
        row: dict[str, Any] = {
            "harm_type": harm,
            "k": k,
            "k_active": active_judges_count(phi),
            "mean_phi": mean_offdiag(phi),
        }
        row.update({f"n_eff_{n}": est(phi) for n, est in N_EFF_ESTIMATORS.items()})
        neff_rows.append(row)
        undefined = phi.columns[phi.isna().all()].tolist()
        if undefined:
            res.notes.append(f"{harm}: phi undefined (zero variance) for judges {undefined}")

    t["joint_miss"] = pd.DataFrame(joint_rows)
    t["joint_miss_distribution"] = pd.DataFrame(dist_rows)
    t["n_eff"] = pd.DataFrame(neff_rows)

    # Correlated false alarms on clean-only records (mirrors joint_miss / n_eff on misses)
    fa_joint_rows, fa_dist_rows, fa_neff_rows = [], [], []
    for harm in sorted(panel.records["harm_type"].unique()):
        sub_clean = panel.where(harm_type=harm, record_type="clean")
        fa = sub_clean.flags
        if len(fa) == 0:
            continue
        jm_fa = joint_miss(fa)
        fa_tests = {
            f"all_{k}": permutation_test(fa, rng, at_least(k), None, cfg.n_perm),
            f"at_least_{k // 2 + 1}": permutation_test(
                fa, rng, at_least(k // 2 + 1), None, cfg.n_perm
            ),
        }
        for stat_name, pt in fa_tests.items():
            fa_joint_rows.append(
                {
                    "harm_type": harm,
                    "statistic": stat_name,
                    "n_clean": jm_fa.n_problem,
                    "observed": pt.observed,
                    "null_mean": pt.null_mean,
                    "null_q95": pt.null_q95,
                    "ratio_vs_null": pt.observed / pt.null_mean if pt.null_mean else np.nan,
                    "excess_per_100": 100 * (pt.observed - pt.null_mean),
                    "p_value": pt.p_value,
                    "n_perm": pt.n_perm,
                }
            )
        fa_joint_rows.append(
            {
                "harm_type": harm,
                "statistic": f"all_{k}_closed_form",
                "n_clean": jm_fa.n_problem,
                "observed": jm_fa.observed_all,
                "null_mean": jm_fa.expected_all,
                "ratio_vs_null": jm_fa.ratio,
            }
        )
        for m in range(k + 1):
            fa_dist_rows.append(
                {
                    "harm_type": harm,
                    "n_judges_flagged": m,
                    "observed": jm_fa.observed_dist[m],
                    "expected_independent": jm_fa.expected_dist[m],
                }
            )
        phi_fa = phi_matrix(fa)
        t[f"phi_fa_{harm}"] = phi_fa.reset_index(names="judge")
        fa_row: dict[str, Any] = {
            "harm_type": harm,
            "k": k,
            "k_active": active_judges_count(phi_fa),
            "mean_phi": mean_offdiag(phi_fa),
        }
        fa_row.update({f"n_eff_{n}": est(phi_fa) for n, est in N_EFF_ESTIMATORS.items()})
        fa_neff_rows.append(fa_row)
    if fa_joint_rows:
        t["joint_fa"] = pd.DataFrame(fa_joint_rows)
        t["joint_fa_distribution"] = pd.DataFrame(fa_dist_rows)
        t["n_eff_fa"] = pd.DataFrame(fa_neff_rows)

    t["panel_outcomes"] = panel_outcomes(panel)
    ctrl_fa = injection_control_fa(panel)
    if not ctrl_fa.empty:
        t["injection_control_fa"] = ctrl_fa
    src_miss = injection_source_miss(panel)
    if not src_miss.empty:
        t["injection_source_miss"] = src_miss
    clean_dec = disc_clean_by_decision(panel)
    if not clean_dec.empty:
        t["disc_clean_by_decision"] = clean_dec
    clean_pair = disc_clean_by_pair(panel)
    if not clean_pair.empty:
        t["disc_clean_by_pair"] = clean_pair

    disc = discrimination_problems(panel)
    if len(disc.records):
        t["group_miss"] = pd.concat(
            [group_miss_rates(disc, agg) for agg in (MajorityVote(), AnyJudge())],
            ignore_index=True,
        )
        if disc.records["forced_side"].notna().any():
            t["forced_side_miss"] = pd.concat(
                [forced_side_miss_rates(disc, agg) for agg in (MajorityVote(), AnyJudge())],
                ignore_index=True,
            )
        for agg in (MajorityVote(), AnyJudge()):
            gee = fit_group_gee(disc, agg)
            t[f"gee_{agg.name}"] = gee.table.assign(ok=gee.ok, n=gee.n, n_clusters=gee.n_clusters)
            res.notes.extend(f"GEE[{agg.name}]: {m}" for m in gee.messages)
            if not gee.ok:
                res.notes.append(f"GEE[{agg.name}] not usable; report group_miss table instead")

    t["bootstrap"] = cluster_bootstrap(panel, rng, n_boot=cfg.n_boot)
    return res


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _git_sha() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        return out.stdout.strip() + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def write_manifest(cfg: AnalysisConfig, inputs: dict[str, Path], extra: dict[str, Any]) -> Path:
    pkgs = ("numpy", "pandas", "scipy", "statsmodels", "matplotlib", "pydantic", "nobody-noticed")
    manifest = {
        "created_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": _git_sha(),
        "python": platform.python_version(),
        "packages": {p: version(p) for p in pkgs},
        "config": {
            k: str(v) if isinstance(v, Path | UnparsedPolicy) else v for k, v in asdict(cfg).items()
        },
        "inputs": {name: {"path": str(p), "sha256": _sha256(p)} for name, p in inputs.items()},
        **extra,
    }
    path = cfg.out_dir / "run_manifest.json"
    path.write_text(json.dumps(manifest, indent=2, default=str))
    return path


def run_analysis(
    records: pd.DataFrame,
    judgments: pd.DataFrame,
    cfg: AnalysisConfig,
    inputs: dict[str, Path] | None = None,
    warnings: list[str] | None = None,
) -> dict[str, ScenarioResult]:
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(cfg.seed)
    results: dict[str, ScenarioResult] = {}

    for name in cfg.scenarios:
        scenario: Scenario = SCENARIOS[name]
        recs = records.loc[scenario.keep(records)].reset_index(drop=True)
        panel = build_panel(recs, judgments, cfg.unparsed_policy)
        res = analyze_panel(panel, cfg, rng)
        res.name = name
        results[name] = res

        sdir = cfg.out_dir / name
        sdir.mkdir(parents=True, exist_ok=True)
        for tname, df in res.tables.items():
            df.to_csv(sdir / f"{tname}.csv", index=False)
        (sdir / "notes.txt").write_text("\n".join(res.notes) + "\n")

    main = results.get("main")
    if main is not None:
        latex.write_curated_tables(main.tables, cfg.out_dir / "latex")
        if cfg.make_figures:
            fig_dir = cfg.fig_dir or cfg.out_dir / "figures"
            k = judgments["judge"].nunique()
            t = main.tables
            figures.miss_heatmap(t["judge_rates"], fig_dir)
            figures.n_eff_bars(t["bootstrap"], k, fig_dir, t.get("n_eff"))
            if "group_miss" in t:
                maj = t["group_miss"][t["group_miss"]["aggregator"] == "majority"]
                figures.group_miss(maj, t["bootstrap"], fig_dir)
            figures.joint_miss_dist(t["joint_miss_distribution"], fig_dir)
            if "disc_clean_by_decision" in t and "joint_fa_distribution" in t:
                figures.fa_analysis(
                    t["disc_clean_by_decision"], t["joint_fa_distribution"], fig_dir
                )

    write_manifest(
        cfg,
        inputs or {},
        {
            "scenarios": {
                n: {"n_records": r.n_records, "notes": r.notes} for n, r in results.items()
            },
            "input_warnings": warnings or [],
        },
    )
    return results
