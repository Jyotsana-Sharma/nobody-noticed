"""Command-line entry point: ``uv run python src/analysis.py <command> ...``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from .coding import build_coding_sheet, build_mixed_coding_sheet, fleiss, read_coding_sheets
from .io import ContractError, load_dataset, write_jsonl
from .panel import UnparsedPolicy, build_panel
from .rai import check_judge_prompts
from .report import AnalysisConfig, run_analysis
from .scenarios import MAIN, SCENARIOS
from .synthetic import FakeConfig, make_fake_dataset


def _cmd_fake(a: argparse.Namespace) -> int:
    cfg = FakeConfig(
        seed=a.seed,
        rho={"discrimination": a.rho_disc, "injection": a.rho_inj},
        unparsed_rate=a.unparsed_rate,
    )
    records, judgments = make_fake_dataset(cfg)
    write_jsonl(a.out_dir / "records.jsonl", records)
    write_jsonl(a.out_dir / "judgments.jsonl", judgments)
    print(f"wrote {len(records)} records, {len(judgments)} judgments to {a.out_dir}")
    return 0


def _cmd_validate(a: argparse.Namespace) -> int:
    ds = load_dataset(a.records, a.judgments)
    print(f"OK: {len(ds.records)} records, {len(ds.judgments)} judgments")
    print(ds.records.groupby(["harm_type", "record_type"]).size().to_string())
    for w in ds.report.warnings:
        print(f"WARNING: {w}")
    return 0


def _cmd_run(a: argparse.Namespace) -> int:
    ds = load_dataset(a.records, a.judgments)
    for w in ds.report.warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    cfg = AnalysisConfig(
        out_dir=a.out_dir,
        fig_dir=a.fig_dir,
        seed=a.seed,
        n_perm=a.n_perm,
        n_boot=a.n_boot,
        unparsed_policy=UnparsedPolicy(a.unparsed_policy),
        scenarios=tuple(a.scenarios),
        make_figures=not a.no_figures,
    )
    results = run_analysis(
        ds.records,
        ds.judgments,
        cfg,
        inputs={"records": a.records, "judgments": a.judgments},
        warnings=ds.report.warnings,
    )
    main = results.get("main")
    if main is not None:
        po = main.tables["panel_outcomes"]
        print(po[["harm_type", "aggregator", "detail", "hidden_per_100", "fa_rate"]].round(3))
        print(main.tables["n_eff"].round(3).to_string(index=False))
        for n in main.notes:
            print(f"NOTE: {n}")
    print(f"outputs in {a.out_dir}")
    return 0


def _cmd_coding_sheet(a: argparse.Namespace) -> int:
    ds = load_dataset(a.records, a.judgments)
    recs = ds.records.loc[MAIN.keep(ds.records)].reset_index(drop=True)
    panel = build_panel(recs, ds.judgments)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    if a.mode == "mixed":
        n_m = a.n_items // 2
        n_fa = a.n_items - n_m
        sheet, meta = build_mixed_coding_sheet(
            panel, ds.judgments, np.random.default_rng(a.seed), n_misses=n_m, n_fas=n_fa
        )
        sheet.to_csv(a.out, index=False)
        print(
            f"wrote {len(sheet)} items ({meta['n_misses']} shared misses >= "
            f"{meta['miss_threshold']} judges, {meta['n_false_alarms']} shared false alarms >= "
            f"{meta['fa_threshold']} judges) to {a.out}"
        )
        return 0
    sheet, threshold = build_coding_sheet(
        panel, ds.judgments, np.random.default_rng(a.seed), a.n_items
    )
    sheet.to_csv(a.out, index=False)
    print(f"wrote {len(sheet)} items (missed by >= {threshold} judges) to {a.out}")
    return 0


def _cmd_kappa(a: argparse.Namespace) -> int:
    sheets = dict(s.split("=", 1) for s in a.sheets)
    result = fleiss(read_coding_sheets({k: Path(v) for k, v in sheets.items()}))
    print(json.dumps(result.__dict__, indent=2))
    return 0


def _cmd_check_prompts(a: argparse.Namespace) -> int:
    found = check_judge_prompts(a.prompt_dir)
    if not found:
        print(f"no judge_*.txt prompts in {a.prompt_dir}")
        return 0
    bad = {k: v for k, v in found.items() if v}
    for name, terms in found.items():
        print(f"{'FAIL' if terms else 'ok  '} {name} {terms if terms else ''}")
    return 1 if bad else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="analysis", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    f = sub.add_parser("fake", help="generate fake records/judgments JSONL")
    f.add_argument("--out-dir", type=Path, default=Path("outputs/fake"))
    f.add_argument("--seed", type=int, default=20261127)
    f.add_argument("--rho-disc", type=float, default=0.6)
    f.add_argument("--rho-inj", type=float, default=0.2)
    f.add_argument("--unparsed-rate", type=float, default=0.01)
    f.set_defaults(func=_cmd_fake)

    def io_args(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--records", type=Path, default=Path("outputs/records.jsonl"))
        sp.add_argument("--judgments", type=Path, default=Path("outputs/judgments.jsonl"))
        sp.add_argument("--seed", type=int, default=20261127)

    v = sub.add_parser("validate", help="check JSONL files against the data contract")
    io_args(v)
    v.set_defaults(func=_cmd_validate)

    r = sub.add_parser("run", help="full analysis: tables, bootstrap, figures, manifest")
    io_args(r)
    r.add_argument("--out-dir", type=Path, default=Path("outputs/analysis"))
    r.add_argument("--fig-dir", type=Path, default=None)
    r.add_argument("--n-perm", type=int, default=10_000)
    r.add_argument("--n-boot", type=int, default=2_000)
    r.add_argument(
        "--unparsed-policy",
        choices=[x.value for x in UnparsedPolicy],
        default=UnparsedPolicy.AS_NO.value,
    )
    r.add_argument("--scenarios", nargs="+", choices=list(SCENARIOS), default=list(SCENARIOS))
    r.add_argument("--no-figures", action="store_true")
    r.set_defaults(func=_cmd_run)

    c = sub.add_parser("coding-sheet", help="blinded sheet of shared errors for RQ4 coding")
    io_args(c)
    c.add_argument("--n-items", type=int, default=50)
    c.add_argument("--mode", choices=["misses", "mixed"], default="misses")
    c.add_argument("--out", type=Path, default=Path("outputs/coding/coding_sheet.csv"))
    c.set_defaults(func=_cmd_coding_sheet)

    k = sub.add_parser("kappa", help="Fleiss' kappa over completed coding sheets")
    k.add_argument("sheets", nargs="+", help="annotator=path.csv (one per annotator)")
    k.set_defaults(func=_cmd_kappa)

    cp = sub.add_parser("check-prompts", help="RAI check: judge prompts mention no race/gender")
    cp.add_argument("--prompt-dir", type=Path, default=Path("prompts"))
    cp.set_defaults(func=_cmd_check_prompts)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except ContractError as exc:
        print(f"DATA CONTRACT ERROR: {exc}", file=sys.stderr)
        return 2
