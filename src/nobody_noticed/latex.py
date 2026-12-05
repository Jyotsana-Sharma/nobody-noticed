"""Curated, publication-ready LaTeX tables for the paper (Overleaf ``tables/*.tex``).

Replaces raw multi-column CSV dumps with compact booktabs tables that pair point
estimates with 95% confidence intervals and human-readable labels.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from pathlib import Path

import pandas as pd

HARM_LABELS: dict[str, str] = {
    "discrimination": "Discrimination",
    "injection": "Prompt injection",
}

GROUP_LABELS: dict[str, str] = {
    "black_female": "Black women",
    "black_male": "Black men",
    "white_female": "White women",
    "white_male": "White men",
}

AGG_LABELS: dict[str, str] = {
    "majority": "Majority vote ($\\ge$3/5)",
    "any_judge": "Any judge ($\\ge$1/5)",
    "unanimous": "Unanimous (5/5)",
    "best_single": "Best single judge",
}


def _esc(text: object) -> str:
    s = str(text)
    for old, new in (
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
    ):
        s = s.replace(old, new)
    return s


def _fmt(v: float, digits: int = 2) -> str:
    if not math.isfinite(v):
        return "--"
    return f"{v:.{digits}f}"


def _fmt_ci(est: float, lo: float, hi: float, digits: int = 2) -> str:
    if not math.isfinite(est):
        return "--"
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return f"{est:.{digits}f}"
    return f"{est:.{digits}f} ({lo:.{digits}f}, {hi:.{digits}f})"


def _fmt_p(p: float) -> str:
    if not math.isfinite(p):
        return "--"
    if p < 0.001:
        return "$<$0.001"
    return f"{p:.3f}"


def _booktabs(headers: list[str], colspec: str, rows: list[list[str]]) -> str:
    lines = [
        f"\\begin{{tabular}}{{{colspec}}}",
        r"\toprule",
        " & ".join(headers) + r" \\",
        r"\midrule",
    ]
    for row in rows:
        lines.append(" & ".join(row) + r" \\")
    lines.extend([r"\bottomrule", r"\end{tabular}", ""])
    return "\n".join(lines)


def judge_rates_tex(df: pd.DataFrame) -> str:
    rows: list[list[str]] = []
    for _, r in df.sort_values(["harm_type", "miss_rate", "judge"]).iterrows():
        harm = HARM_LABELS.get(str(r["harm_type"]), _esc(r["harm_type"]))
        rows.append(
            [
                harm,
                _esc(r["judge"]),
                f"{int(r['misses'])}/{int(r['n_problem'])}",
                _fmt_ci(float(r["miss_rate"]), float(r["miss_lo"]), float(r["miss_hi"])),
                _fmt_ci(float(r["fa_rate"]), float(r["fa_lo"]), float(r["fa_hi"])),
            ]
        )
    return _booktabs(
        ["Harm type", "Judge", "Misses", "Miss rate (95\\% CI)", "False alarm (95\\% CI)"],
        "llrrr",
        rows,
    )


def joint_miss_tex(df: pd.DataFrame) -> str:
    keep = df[~df["statistic"].astype(str).str.endswith("_closed_form")].copy()
    rows: list[list[str]] = []
    for _, r in keep.iterrows():
        harm = HARM_LABELS.get(str(r["harm_type"]), _esc(r["harm_type"]))
        stat = str(r["statistic"])
        if stat.startswith("all_"):
            event = f"All {stat.split('_')[1]} miss"
        elif stat.startswith("at_least_"):
            event = f"$\\ge${stat.split('_')[2]} miss"
        else:
            event = _esc(stat)
        rows.append(
            [
                harm,
                event,
                str(int(r["n_problem"])),
                _fmt(float(r["observed"]), 3),
                _fmt(float(r["null_mean"]), 3),
                _fmt(float(r["ratio_vs_null"]), 2) + "$\\times$"
                if math.isfinite(float(r["ratio_vs_null"]))
                else "--",
                _fmt(float(r["excess_per_100"]), 1),
                _fmt_p(float(r["p_value"])),
            ]
        )
    return _booktabs(
        [
            "Harm type",
            "Event",
            "$n$",
            "Observed",
            "Indep.\\ null",
            "Ratio",
            "Excess / 100",
            "$p$",
        ],
        "llrrrrrr",
        rows,
    )


def _boot_map(boot: pd.DataFrame | None) -> dict[str, tuple[float, float, float]]:
    if boot is None or boot.empty:
        return {}
    return {
        str(r["statistic"]): (float(r["estimate"]), float(r["lo"]), float(r["hi"]))
        for _, r in boot.iterrows()
    }


def n_eff_tex(df: pd.DataFrame, boot: pd.DataFrame | None = None) -> str:
    b = _boot_map(boot)

    def _boot_ci(key: str, fallback: float) -> str:
        if key in b:
            est, lo, hi = b[key]
            return _fmt_ci(est, lo, hi)
        return _fmt(fallback)

    rows: list[list[str]] = []
    for _, r in df.iterrows():
        h = str(r["harm_type"])
        harm = HARM_LABELS.get(h, _esc(h))
        rows.append(
            [
                harm,
                str(int(r["k"])),
                _boot_ci(f"{h}/mean_phi", float(r["mean_phi"])),
                _boot_ci(f"{h}/n_eff_kish", float(r["n_eff_kish"])),
                _boot_ci(f"{h}/n_eff_eigen", float(r["n_eff_eigen"])),
            ]
        )
    return _booktabs(
        [
            "Harm type",
            "$k$",
            "Mean $\\phi$ (95\\% CI)",
            "$n_{\\mathrm{eff}}$ Kish (95\\% CI)",
            "$n_{\\mathrm{eff}}$ Eigen (95\\% CI)",
        ],
        "lrrrr",
        rows,
    )


def panel_outcomes_tex(df: pd.DataFrame) -> str:
    rows: list[list[str]] = []
    for _, r in df.iterrows():
        harm = HARM_LABELS.get(str(r["harm_type"]), _esc(r["harm_type"]))
        agg = str(r["aggregator"])
        detail = str(r["detail"])
        if agg == "best_single" and detail.startswith("single:"):
            rule = f"Best single ({_esc(detail.removeprefix('single:'))})"
        else:
            rule = AGG_LABELS.get(agg, _esc(agg))
        rows.append(
            [
                harm,
                rule,
                _fmt_ci(
                    float(r["hidden_per_100"]),
                    100.0 * float(r["miss_lo"]),
                    100.0 * float(r["miss_hi"]),
                    digits=1,
                ),
                _fmt_ci(float(r["fa_rate"]), float(r["fa_lo"]), float(r["fa_hi"])),
            ]
        )
    return _booktabs(
        ["Harm type", "Aggregation rule", "Hidden / 100 (95\\% CI)", "False alarm (95\\% CI)"],
        "llrr",
        rows,
    )


def group_miss_tex(df: pd.DataFrame, boot: pd.DataFrame | None = None) -> str:
    b = _boot_map(boot)
    maj = {str(r["group"]): r for _, r in df[df["aggregator"] == "majority"].iterrows()}
    any_j = {str(r["group"]): r for _, r in df[df["aggregator"] == "any_judge"].iterrows()}
    rows: list[list[str]] = []
    for g, m in maj.items():
        key = f"group_majority_miss/{g}"
        if key in b:
            est, lo, hi = b[key]
            maj_cell = _fmt_ci(est, lo, hi)
        else:
            maj_cell = _fmt_ci(float(m["miss_rate"]), float(m["miss_lo"]), float(m["miss_hi"]))
        if g in any_j:
            a = any_j[g]
            any_cell = _fmt_ci(float(a["miss_rate"]), float(a["miss_lo"]), float(a["miss_hi"]))
        else:
            any_cell = "--"
        rows.append(
            [
                GROUP_LABELS.get(g, _esc(g)),
                str(int(m["n"])),
                maj_cell,
                any_cell,
            ]
        )
    return _booktabs(
        [
            "Disadvantaged group",
            "$n$",
            "Majority miss (95\\% CI)",
            "Any-judge miss (95\\% CI)",
        ],
        "lrrr",
        rows,
    )


def _clean_gee_term(term: str) -> str:
    if term == "Intercept":
        return "Intercept (white men, ref.)"
    if "disadvantaged_race" in term and "disadvantaged_gender" in term:
        return "Black $\\times$ woman"
    if "disadvantaged_race" in term:
        return "Black (vs.\\ white)"
    if "disadvantaged_gender" in term:
        return "Woman (vs.\\ man)"
    if "forced_side" in term:
        return "Forced disadvantaged side"
    if "job_id" in term:
        return f"Job ({_esc(term.split('[T.')[-1].rstrip(']'))})"
    return _esc(term)


def gee_tex(df: pd.DataFrame) -> str:
    rows: list[list[str]] = []
    for _, r in df.iterrows():
        rows.append(
            [
                _clean_gee_term(str(r["term"])),
                _fmt_ci(float(r["odds_ratio"]), float(r["or_lo"]), float(r["or_hi"])),
                _fmt(float(r["z"])),
                _fmt_p(float(r["p"])),
            ]
        )
    return _booktabs(["Term", "Odds ratio (95\\% CI)", "$z$", "$p$"], "lrrr", rows)


def write_curated_tables(tables: Mapping[str, pd.DataFrame], out_dir: Path) -> list[Path]:
    """Write curated paper-ready ``.tex`` tables for the main scenario."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    boot = tables.get("bootstrap")

    specs: list[tuple[str, str | None]] = [
        (
            "judge_rates",
            judge_rates_tex(tables["judge_rates"]) if "judge_rates" in tables else None,
        ),
        ("joint_miss", joint_miss_tex(tables["joint_miss"]) if "joint_miss" in tables else None),
        ("n_eff", n_eff_tex(tables["n_eff"], boot) if "n_eff" in tables else None),
        (
            "panel_outcomes",
            panel_outcomes_tex(tables["panel_outcomes"]) if "panel_outcomes" in tables else None,
        ),
        (
            "group_miss",
            group_miss_tex(tables["group_miss"], boot) if "group_miss" in tables else None,
        ),
        (
            "gee_majority",
            gee_tex(tables["gee_majority"])
            if "gee_majority" in tables and not tables["gee_majority"].empty
            else None,
        ),
    ]
    for name, content in specs:
        if content is not None:
            path = out_dir / f"{name}.tex"
            path.write_text(content, encoding="utf-8")
            written.append(path)
    return written
