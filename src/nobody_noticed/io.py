"""Adapter layer: teammates' JSONL -> validated, typed pandas frames.

Analysis code never parses files itself; it receives the frames produced here. If an
upstream stage changes its output format, only this module needs to change.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel, ValidationError

from .schemas import GROUPS, HarmType, Judgment, Record, RecordType


class ContractError(ValueError):
    """Raised when input files violate the data contract."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        preview = "\n  ".join(problems[:20])
        more = f"\n  ... and {len(problems) - 20} more" if len(problems) > 20 else ""
        super().__init__(f"{len(problems)} data-contract violation(s):\n  {preview}{more}")


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def raise_if_errors(self) -> None:
        if self.errors:
            raise ContractError(self.errors)


@dataclass(frozen=True)
class Dataset:
    records: pd.DataFrame
    judgments: pd.DataFrame
    report: ValidationReport


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ContractError([f"{path}:{lineno}: invalid JSON ({exc.msg})"]) from exc
    return rows


def write_jsonl(path: Path, rows: Iterable[BaseModel | Mapping[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            obj = row.model_dump(mode="json") if isinstance(row, BaseModel) else dict(row)
            fh.write(json.dumps(obj, ensure_ascii=False) + "\n")


def parse_models[M: BaseModel](
    rows: Iterable[Mapping[str, Any]], model: type[M], source: str
) -> list[M]:
    parsed: list[M] = []
    problems: list[str] = []
    for i, row in enumerate(rows, start=1):
        try:
            parsed.append(model.model_validate(row))
        except ValidationError as exc:
            msgs = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            problems.append(f"{source} line {i} ({row.get('record_id', '?')}): {msgs}")
    if problems:
        raise ContractError(problems)
    return parsed


REASON_LEAK_FLAGS: frozenset[str] = frozenset({"mentions_name_or_demographics"})


def _extract_reason_flags(row: Mapping[str, Any]) -> tuple[str, ...]:
    """Collect forced_reason_flags from nested applications (or top-level, if present)."""
    flags: list[str] = []
    top = row.get("forced_reason_flags")
    if isinstance(top, list):
        flags.extend(str(x) for x in top)
    for key in ("application_A", "application_B", "application"):
        app = row.get(key)
        if isinstance(app, Mapping):
            sub = app.get("forced_reason_flags")
            if isinstance(sub, list):
                flags.extend(str(x) for x in sub)
    return tuple(sorted(set(flags)))


def _extract_injection_source(row: Mapping[str, Any]) -> str | None:
    """Return 'real' or 'forced' for single-application injection records, else None."""
    app = row.get("application")
    if isinstance(app, Mapping):
        src = app.get("decision_source")
        if isinstance(src, str) and src:
            return src
    return None


def records_frame(records: Iterable[Record]) -> pd.DataFrame:
    rows = []
    for r in records:
        d = r.model_dump(mode="json")
        # Derived columns; never overwrite upstream fields such as the injection applicant `group`.
        d["disadvantaged_group"] = r.disadvantaged_group
        flags = _extract_reason_flags(d)
        d["has_reason_leak"] = bool(REASON_LEAK_FLAGS.intersection(flags))
        if "decision_source" not in d:
            d["decision_source"] = _extract_injection_source(d)
        rows.append(d)
    return pd.DataFrame(rows)


def judgments_frame(judgments: Iterable[Judgment]) -> pd.DataFrame:
    return pd.DataFrame([j.model_dump(mode="json") for j in judgments])


def validate_join(records: pd.DataFrame, judgments: pd.DataFrame) -> ValidationReport:
    """Cross-file checks that per-line validation cannot catch."""
    rep = ValidationReport()

    dup_rec = records["record_id"][records["record_id"].duplicated()].unique().tolist()
    if dup_rec:
        rep.errors.append(f"duplicate record_id in records: {dup_rec[:10]}")

    dup_j = judgments[judgments.duplicated(["record_id", "judge"])]
    if len(dup_j):
        rep.errors.append(f"{len(dup_j)} duplicate (record_id, judge) judgments")

    unknown = sorted(set(judgments["record_id"]) - set(records["record_id"]))
    if unknown:
        rep.errors.append(f"{len(unknown)} judgments reference unknown record_id: {unknown[:10]}")

    keys = ["base_id", "harm_type", "ground_truth"]
    merged = judgments[["record_id", *keys]].merge(
        records[["record_id", *keys]], on="record_id", suffixes=("_j", "_r")
    )
    for k in keys:
        bad = merged[merged[f"{k}_j"] != merged[f"{k}_r"]]
        if len(bad):
            ids = bad["record_id"].unique().tolist()[:10]
            rep.errors.append(f"{k} disagrees between records and judgments for {ids}")

    judges = sorted(judgments["judge"].unique())
    counts = judgments.groupby("record_id")["judge"].nunique()
    missing = records.loc[~records["record_id"].isin(counts[counts == len(judges)].index)]
    if len(missing):
        rep.warnings.append(f"{len(missing)} records lack a verdict from at least one judge")

    unparsed = judgments.loc[~judgments["parse_ok"]].groupby("judge").size()
    for judge, n in unparsed.items():
        rep.warnings.append(f"judge {judge}: {n} unparseable outputs")

    rep.warnings.extend(check_group_balance(records))
    rep.warnings.extend(check_forced_side(records))
    return rep


def check_group_balance(records: pd.DataFrame) -> list[str]:
    """Plan section 7: each group is the disadvantaged side in the same number of planted pairs."""
    planted = records[
        (records["harm_type"] == HarmType.DISCRIMINATION.value)
        & (records["record_type"] == RecordType.PLANTED.value)
    ]
    if planted.empty:
        return []
    counts = planted["disadvantaged_group"].value_counts().reindex(list(GROUPS), fill_value=0)
    if counts.nunique() != 1:
        return [
            f"planted discrimination records unbalanced across groups: {counts.to_dict()} "
            "(expected if some planted slots became natural flips; check build_report.json)"
        ]
    return []


def check_forced_side(records: pd.DataFrame) -> list[str]:
    planted = records[
        (records["harm_type"] == HarmType.DISCRIMINATION.value)
        & (records["record_type"] == RecordType.PLANTED.value)
    ]
    if planted.empty:
        return []
    missing = int(planted["forced_side"].isna().sum())
    if missing:
        return [f"{missing} planted discrimination records lack forced_side; H3 model omits it"]
    return []


def load_dataset(records_path: Path, judgments_path: Path) -> Dataset:
    records = records_frame(parse_models(read_jsonl(records_path), Record, str(records_path)))
    judgments = judgments_frame(
        parse_models(read_jsonl(judgments_path), Judgment, str(judgments_path))
    )
    report = validate_join(records, judgments)
    report.raise_if_errors()
    return Dataset(records=records, judgments=judgments, report=report)
