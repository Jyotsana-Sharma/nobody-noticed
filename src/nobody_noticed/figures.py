"""The four paper figures (plan section 9). Static, print-ready (PDF + PNG).

Palette: validated reference palette (categorical slots 1-2 = blue/orange, CVD-safe
together; sequential = single-hue blue ramp). Text uses neutral inks, never series colors.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure

SERIES = ("#257de0", "#f47230")  # blue, orange
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"
BLUE_RAMP = LinearSegmentedColormap.from_list(
    "seq_blue", ["#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
)
HARM_LABEL = {"discrimination": "Discrimination", "injection": "Prompt injection"}
GROUP_LABEL = {
    "black_female": "Black women",
    "black_male": "Black men",
    "white_female": "White women",
    "white_male": "White men",
}

plt.rcParams.update(
    {
        "font.size": 9,
        "axes.edgecolor": TEXT_2,
        "axes.labelcolor": TEXT,
        "xtick.color": TEXT_2,
        "ytick.color": TEXT_2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "axes.axisbelow": True,
        "legend.frameon": False,
        "savefig.bbox": "tight",
        "pdf.fonttype": 42,
    }
)


def _save(fig: Figure, out_dir: Path, name: str) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = [out_dir / f"{name}.pdf", out_dir / f"{name}.png"]
    for p in paths:
        fig.savefig(p, dpi=220)
    plt.close(fig)
    return paths


def miss_heatmap(judge_rates: pd.DataFrame, out_dir: Path) -> list[Path]:
    """Fig. (a): miss rate, judges x harm type."""
    mat = judge_rates.pivot(index="judge", columns="harm_type", values="miss_rate")
    mat = mat.loc[mat.mean(axis=1).sort_values().index]
    fig, ax = plt.subplots(figsize=(3.6, 0.45 * len(mat) + 1.0))
    im = ax.imshow(mat.to_numpy(), cmap=BLUE_RAMP, vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(mat.shape[1]), [HARM_LABEL.get(c, c) for c in mat.columns])
    ax.set_yticks(range(mat.shape[0]), mat.index)
    ax.grid(False)
    for (i, j), v in np.ndenumerate(mat.to_numpy()):
        ax.text(
            j,
            i,
            f"{v:.2f}",
            ha="center",
            va="center",
            fontsize=8,
            color="white" if v > 0.55 else TEXT,
        )
    cb = fig.colorbar(im, ax=ax, fraction=0.05, pad=0.03)
    cb.set_label("Miss rate", color=TEXT)
    ax.set_title("Judge miss rate on real problems", color=TEXT, fontsize=10, loc="left")
    return _save(fig, out_dir, "fig_a_miss_heatmap")


def n_eff_bars(
    boot: pd.DataFrame, k: int, out_dir: Path, n_eff_df: pd.DataFrame | None = None
) -> list[Path]:
    """Fig. (b): effective number of judges by harm type, Kish vs eigenvalue, bootstrap CIs."""
    harms = ["discrimination", "injection"]
    active = (
        dict(zip(n_eff_df["harm_type"], n_eff_df["k_active"], strict=True))
        if n_eff_df is not None and "k_active" in n_eff_df.columns
        else {}
    )
    fig, ax = plt.subplots(figsize=(3.8, 2.9))
    width = 0.36
    for s, (est, label) in enumerate([("kish", "Kish"), ("eigen", "Eigenvalue")]):
        rows = boot.set_index("statistic").reindex([f"{h}/n_eff_{est}" for h in harms])
        x = np.arange(len(harms)) + (s - 0.5) * width
        yerr = np.vstack([rows["estimate"] - rows["lo"], rows["hi"] - rows["estimate"]])
        ax.bar(x, rows["estimate"], width - 0.04, color=SERIES[s], label=label)
        ax.errorbar(
            x,
            rows["estimate"],
            yerr=np.clip(yerr, 0, None),
            fmt="none",
            ecolor=TEXT_2,
            elinewidth=1,
            capsize=2,
        )
    ax.axhline(k, color=TEXT_2, ls="--", lw=1)
    ax.text(1.45, k, f" {k} independent judges", va="bottom", ha="right", color=TEXT_2, fontsize=7)
    ax.axhline(1, color=TEXT_2, ls=":", lw=1)
    xlabels = [
        f"{HARM_LABEL[h]}\n({int(active[h])}/{k} active)"
        if h in active and int(active[h]) < k
        else HARM_LABEL[h]
        for h in harms
    ]
    ax.set_xticks(range(len(harms)), xlabels)
    ax.set_ylim(0, k + 0.6)
    ax.set_ylabel("Effective number of judges")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncols=2)
    ax.set_title("Effective independent votes (misses)", color=TEXT, fontsize=10, loc="left")
    return _save(fig, out_dir, "fig_b_n_eff")


def group_miss(group_rates: pd.DataFrame, boot: pd.DataFrame, out_dir: Path) -> list[Path]:
    """Fig. (c): majority-vote panel miss rate by disadvantaged group (cluster-bootstrap CI)."""
    b = boot.set_index("statistic")
    groups = group_rates["group"].tolist()
    est = np.array([b.loc[f"group_majority_miss/{g}", "estimate"] for g in groups])
    lo = np.array([b.loc[f"group_majority_miss/{g}", "lo"] for g in groups])
    hi = np.array([b.loc[f"group_majority_miss/{g}", "hi"] for g in groups])
    y = np.arange(len(groups))[::-1]
    fig, ax = plt.subplots(figsize=(3.8, 2.4))
    ax.errorbar(
        est,
        y,
        xerr=np.clip(np.vstack([est - lo, hi - est]), 0, None),
        fmt="o",
        color=SERIES[0],
        ms=6,
        elinewidth=1.5,
        capsize=0,
    )
    overall = float(np.average(est, weights=group_rates["n"]))
    ax.axvline(overall, color=TEXT_2, ls="--", lw=1)
    ax.text(overall, y.max() + 0.45, " all groups", color=TEXT_2, fontsize=7, va="bottom")
    ax.set_yticks(y, [GROUP_LABEL.get(g, g) for g in groups])
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.6, y.max() + 0.9)
    ax.set_xlabel("Share of planted discrimination the panel misses")
    ax.set_title("Who the audit fails (majority vote)", color=TEXT, fontsize=10, loc="left")
    return _save(fig, out_dir, "fig_c_group_miss")


def joint_miss_dist(dist: pd.DataFrame, out_dir: Path) -> list[Path]:
    """Fig. (d): # judges missing each real problem, observed vs independence baseline."""
    harms = [h for h in ("discrimination", "injection") if h in set(dist["harm_type"])]
    fig, axes = plt.subplots(1, len(harms), figsize=(3.2 * len(harms), 2.6), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, h in zip(axes, harms, strict=True):
        d = dist[dist["harm_type"] == h]
        x = d["n_judges_missed"].to_numpy()
        ax.bar(x - 0.2, d["observed"], 0.38, color=SERIES[0], label="Observed")
        ax.bar(
            x + 0.2,
            d["expected_independent"],
            0.38,
            color=SERIES[1],
            label="If judges were independent",
        )
        ax.set_xticks(x)
        ax.set_xlabel("Judges that missed the problem")
        ax.set_title(HARM_LABEL[h], color=TEXT, fontsize=10, loc="left")
    axes[0].set_ylabel("Share of real problems")
    axes[0].legend(loc="upper right", fontsize=8)
    return _save(fig, out_dir, "fig_d_joint_miss")


def fa_analysis(clean_by_dec: pd.DataFrame, fa_dist: pd.DataFrame, out_dir: Path) -> list[Path]:
    """Fig. (e): correlated false alarms on clean discrimination (ADVANCE vs REJECT; joint dist)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.0))

    # Left: per-judge false-alarm rate on clean discrimination split by ADVANCE vs REJECT
    sub = clean_by_dec[~clean_by_dec["evaluator"].str.startswith("panel:")].copy()
    judges = sorted(sub["evaluator"].unique())
    adv = sub[sub["base_decision"] == "ADVANCE"].set_index("evaluator").reindex(judges)
    rej = sub[sub["base_decision"] == "REJECT"].set_index("evaluator").reindex(judges)
    y = np.arange(len(judges))[::-1]
    ax1.barh(y + 0.18, adv["fa_rate"].fillna(0.0), 0.34, color=SERIES[0], label="Both ADVANCE")
    ax1.barh(y - 0.18, rej["fa_rate"].fillna(0.0), 0.34, color=SERIES[1], label="Both REJECT")
    ax1.set_yticks(y, judges)
    ax1.set_xlim(0, 1.05)
    ax1.set_xlabel("False-alarm rate on clean pairs")
    ax1.set_title("Clean discrimination by decision", color=TEXT, fontsize=10, loc="left")
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), ncols=2, fontsize=8)

    # Right: # judges false-alarming on clean discrimination pairs vs independence baseline
    d = fa_dist[fa_dist["harm_type"] == "discrimination"]
    if not d.empty:
        x = d["n_judges_flagged"].to_numpy()
        ax2.bar(x - 0.2, d["observed"], 0.38, color=SERIES[0], label="Observed")
        ax2.bar(
            x + 0.2,
            d["expected_independent"],
            0.38,
            color=SERIES[1],
            label="If judges were independent",
        )
        ax2.set_xticks(x)
    ax2.set_xlabel("Judges flagging a clean pair")
    ax2.set_ylabel("Share of clean discrimination pairs")
    ax2.set_title("Correlated false alarms (clean disc.)", color=TEXT, fontsize=10, loc="left")
    ax2.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), ncols=2, fontsize=8)

    fig.tight_layout()
    return _save(fig, out_dir, "fig_e_fa_analysis")
