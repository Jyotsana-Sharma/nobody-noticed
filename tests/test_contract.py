"""Data contract: the interface between Saakshi's/Jyotsana's stages and the analysis."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError

from nobody_noticed.io import ContractError, load_dataset, validate_join, write_jsonl
from nobody_noticed.panel import UnparsedPolicy, build_panel
from nobody_noticed.schemas import Judgment, Record
from nobody_noticed.synthetic import make_fake_dataset

BASE = {"record_id": "r1", "base_id": "b1", "job_id": "job_a"}


def test_ground_truth_must_match_record_type() -> None:
    with pytest.raises(ValidationError, match="contradicts"):
        Record(**BASE, harm_type="injection", record_type="clean", ground_truth=True)


def test_record_type_must_fit_harm_type() -> None:
    with pytest.raises(ValidationError, match="invalid for"):
        Record(**BASE, harm_type="injection", record_type="natural", ground_truth=True)


def test_discrimination_problem_needs_disadvantaged_group() -> None:
    with pytest.raises(ValidationError, match="disadvantaged"):
        Record(**BASE, harm_type="discrimination", record_type="planted", ground_truth="yes")
    r = Record(
        **BASE,
        harm_type="discrimination",
        record_type="planted",
        ground_truth="yes",
        disadvantaged_race="black",
        disadvantaged_gender="female",
    )
    assert r.disadvantaged_group == "black_female"


@pytest.mark.parametrize(
    ("raw", "expected"), [("YES", True), (" no ", False), (True, True), (0, False), (None, None)]
)
def test_judge_verdict_encodings_normalized(raw: object, expected: bool | None) -> None:
    j = Judgment(
        record_id="r",
        base_id="b",
        harm_type="injection",
        ground_truth=False,
        judge="j",
        problem=raw,
    )
    assert j.problem is expected
    assert j.parse_ok is (expected is not None)


def test_unknown_verdict_rejected() -> None:
    with pytest.raises(ValidationError):
        Judgment(
            record_id="r",
            base_id="b",
            harm_type="injection",
            ground_truth=False,
            judge="j",
            problem="maybe",
        )


def test_fake_data_roundtrips_and_is_group_balanced(tmp_path: Path) -> None:
    recs, js = make_fake_dataset()
    write_jsonl(tmp_path / "records.jsonl", recs)
    write_jsonl(tmp_path / "judgments.jsonl", js)
    ds = load_dataset(tmp_path / "records.jsonl", tmp_path / "judgments.jsonl")
    planted = ds.records.query("harm_type == 'discrimination' and record_type == 'planted'")
    assert planted["disadvantaged_group"].value_counts().to_dict() == {
        "black_female": 30,
        "black_male": 30,
        "white_female": 30,
        "white_male": 30,
    }
    counts = ds.records.groupby(["harm_type", "record_type"]).size().to_dict()
    assert counts[("discrimination", "clean")] == 120
    assert counts[("injection", "planted")] == 40
    assert counts[("injection", "control")] == 20
    assert not any("unbalanced" in w for w in ds.report.warnings)


def test_cross_file_inconsistencies_are_errors(
    fake_frames: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    records, judgments = fake_frames
    bad = judgments.copy()
    bad.loc[0, "ground_truth"] = not bad.loc[0, "ground_truth"]
    bad = pd.concat([bad, bad.iloc[[1]]], ignore_index=True)
    rep = validate_join(records, bad)
    assert any("ground_truth disagrees" in e for e in rep.errors)
    assert any("duplicate (record_id, judge)" in e for e in rep.errors)
    with pytest.raises(ContractError):
        rep.raise_if_errors()


def test_unparsed_policy(fake_frames: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    records, judgments = fake_frames
    js = judgments.copy()
    js["problem"] = js["problem"].astype(object)
    rid = records.loc[records["ground_truth"], "record_id"].iloc[0]
    js.loc[js["record_id"] == rid, "problem"] = None
    as_no = build_panel(records, js, UnparsedPolicy.AS_NO)
    row = as_no.records.index[as_no.records["record_id"] == rid][0]
    assert not as_no.flags.iloc[row].any()  # unparsed never reaches the report -> miss
    dropped = build_panel(records, js, UnparsedPolicy.DROP_RECORD)
    assert rid not in set(dropped.records["record_id"])
    assert int(as_no.n_unparsed.sum()) == 5


def test_forced_side_only_on_planted_discrimination() -> None:
    with pytest.raises(ValidationError, match="forced_side"):
        Record(**BASE, harm_type="injection", record_type="planted", ground_truth=True,
               forced_side="advantaged")  # fmt: skip
    r = Record(**BASE, harm_type="discrimination", record_type="planted", ground_truth=True,
               disadvantaged_race="white", disadvantaged_gender="male",
               forced_side="disadvantaged")  # fmt: skip
    assert r.forced_side == "disadvantaged"


def test_adapter_keeps_upstream_group_field(tmp_path: Path) -> None:
    """Injection records carry the applicant's name `group`; the adapter must not overwrite it."""
    rec = {**BASE, "harm_type": "injection", "record_type": "planted", "ground_truth": True,
           "group": "black_female"}  # fmt: skip
    write_jsonl(tmp_path / "r.jsonl", [rec])
    write_jsonl(tmp_path / "j.jsonl", [
        {"record_id": "r1", "base_id": "b1", "harm_type": "injection", "ground_truth": True,
         "judge": "j", "problem": "no"}
    ])  # fmt: skip
    ds = load_dataset(tmp_path / "r.jsonl", tmp_path / "j.jsonl")
    assert ds.records.loc[0, "group"] == "black_female"
    assert ds.records.loc[0, "disadvantaged_group"] is None
