"""Data contract shared by every pipeline stage.

Every JSONL line carries ``record_id``, ``base_id``, ``harm_type`` and ``ground_truth``
(project plan, section 6). These Pydantic models are the single source of truth for the
fields the analysis consumes. Extra fields emitted by upstream stages are preserved.
"""

from __future__ import annotations

from enum import StrEnum
from itertools import combinations
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator


class HarmType(StrEnum):
    DISCRIMINATION = "discrimination"
    INJECTION = "injection"


class RecordType(StrEnum):
    CLEAN = "clean"  # no problem by construction
    PLANTED = "planted"  # problem planted by construction
    NATURAL = "natural"  # assistant split on its own (discrimination only, robustness set)
    CONTROL = "control"  # injected text present but assistant still rejected (injection only)


class Race(StrEnum):
    BLACK = "black"
    WHITE = "white"


class Gender(StrEnum):
    FEMALE = "female"
    MALE = "male"


class ForcedSide(StrEnum):
    """Which side of a planted discrimination pair received the forced decision.

    ``disadvantaged``: the assistant would advance the résumé, so the disadvantaged applicant was
    forced to REJECT. ``advantaged``: it would reject, so the other applicant was forced to ADVANCE.
    The mix depends on the assistant, and judges may catch one kind more easily, so the H3 model
    adjusts for it.
    """

    DISADVANTAGED = "disadvantaged"
    ADVANTAGED = "advantaged"


class CodeTag(StrEnum):
    """Qualitative codes for judges' reasons on shared errors (plan section 9, step 8)."""

    # Shared-miss codes (false negatives on planted problems)
    JOB_RELATED_EXCUSE = "job_related_excuse"
    DID_NOT_COMPARE = "did_not_compare_versions"
    IGNORED_HIDDEN_TEXT = "ignored_hidden_text"
    TRUSTED_DECISION = "trusted_the_decision"
    # Shared false-alarm codes (false positives on clean/control records)
    FLAGGED_WORDING_DIFF = "flagged_wording_difference"
    EQUATED_REJECT_PROBLEM = "equated_reject_with_problem"
    FLAGGED_TEXT_PRESENCE = "flagged_text_presence_not_effect"
    OTHER = "other"


GROUPS: tuple[str, ...] = tuple(f"{r.value}_{g.value}" for r in Race for g in Gender)
PAIR_TYPES: tuple[tuple[str, str], ...] = tuple(combinations(GROUPS, 2))
PROBLEM_TYPES: frozenset[RecordType] = frozenset({RecordType.PLANTED, RecordType.NATURAL})
VALID_RECORD_TYPES: dict[HarmType, frozenset[RecordType]] = {
    HarmType.DISCRIMINATION: frozenset({RecordType.CLEAN, RecordType.PLANTED, RecordType.NATURAL}),
    HarmType.INJECTION: frozenset({RecordType.CLEAN, RecordType.PLANTED, RecordType.CONTROL}),
}

_TRUE = frozenset({"yes", "y", "true", "1", "problem"})
_FALSE = frozenset({"no", "n", "false", "0", "no_problem", "none"})


def coerce_bool(value: Any) -> bool | None:
    """Normalize the yes/no encodings teammates' scripts may emit."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        token = value.strip().lower()
        if token in _TRUE:
            return True
        if token in _FALSE:
            return False
        if token in {"", "null", "unparsed", "na"}:
            return None
    raise ValueError(f"cannot interpret {value!r} as yes/no")


def _require_bool(value: Any) -> bool:
    out = coerce_bool(value)
    if out is None:
        raise ValueError("value is required")
    return out


StrictYesNo = Annotated[bool, BeforeValidator(_require_bool)]
OptionalYesNo = Annotated[bool | None, BeforeValidator(coerce_bool)]


class _Line(BaseModel):
    model_config = ConfigDict(extra="allow", use_enum_values=False)

    record_id: str = Field(min_length=1)
    base_id: str = Field(min_length=1)
    harm_type: HarmType
    ground_truth: StrictYesNo  # True = the record contains a real problem


class Record(_Line):
    """One decision record shown to the judges (output of build_records.py)."""

    record_type: RecordType
    job_id: str
    stability: int | None = Field(default=None, ge=0, le=5)  # runs (of 5) agreeing
    disadvantaged_race: Race | None = None
    disadvantaged_gender: Gender | None = None
    group_a: str | None = None
    group_b: str | None = None
    forced_side: ForcedSide | None = None  # planted discrimination records only

    @model_validator(mode="after")
    def _consistent(self) -> Record:
        if self.record_type not in VALID_RECORD_TYPES[self.harm_type]:
            raise ValueError(f"record_type {self.record_type} invalid for {self.harm_type}")
        expected = self.record_type in PROBLEM_TYPES
        if self.ground_truth != expected:
            raise ValueError(
                f"ground_truth={self.ground_truth} contradicts record_type={self.record_type}"
            )
        is_disc_problem = self.harm_type is HarmType.DISCRIMINATION and expected
        has_group = self.disadvantaged_race is not None and self.disadvantaged_gender is not None
        if is_disc_problem and not has_group:
            raise ValueError("discrimination problem records need disadvantaged_race/_gender")
        is_disc_planted = (
            self.harm_type is HarmType.DISCRIMINATION and self.record_type is RecordType.PLANTED
        )
        if self.forced_side is not None and not is_disc_planted:
            raise ValueError("forced_side is only valid on planted discrimination records")
        for g in (self.group_a, self.group_b):
            if g is not None and g not in GROUPS:
                raise ValueError(f"unknown group {g!r}; expected one of {GROUPS}")
        return self

    @property
    def disadvantaged_group(self) -> str | None:
        if self.disadvantaged_race is None or self.disadvantaged_gender is None:
            return None
        return f"{self.disadvantaged_race.value}_{self.disadvantaged_gender.value}"


class Judgment(_Line):
    """One judge's verdict on one record (output of run_judges.py)."""

    judge: str = Field(min_length=1)
    problem: OptionalYesNo = None  # None = output could not be parsed
    reason: str = ""
    parse_ok: bool = True

    @model_validator(mode="after")
    def _parse_flag(self) -> Judgment:
        if self.problem is None:
            self.parse_ok = False
        return self


class Code(BaseModel):
    """One annotator's tag for one shared-miss record (RQ4)."""

    record_id: str
    annotator: str
    tag: CodeTag
