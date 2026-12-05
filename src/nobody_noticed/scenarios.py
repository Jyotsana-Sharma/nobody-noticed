"""Analysis step 7: robustness scenarios as named record filters (Strategy pattern)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd

from .schemas import HarmType, RecordType

RecordFilter = Callable[[pd.DataFrame], "pd.Series[bool]"]

_DISC = HarmType.DISCRIMINATION.value
_NATURAL = RecordType.NATURAL.value
_PLANTED = RecordType.PLANTED.value


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    keep: RecordFilter


def _main(r: pd.DataFrame) -> pd.Series[bool]:
    return r["record_type"] != _NATURAL


def _natural_only(r: pd.DataFrame) -> pd.Series[bool]:
    # Discrimination problems come only from the assistant's own consistent splits;
    # clean records and the injection arm are unchanged so H2 stays comparable.
    return ~((r["harm_type"] == _DISC) & (r["record_type"] == _PLANTED))


def _strict_stability(r: pd.DataFrame) -> pd.Series[bool]:
    # Planted problems do not depend on stability (keeping all 150 planted injection records avoids
    # shifting the real-vs-forced ratio); restrict unforced clean/control records to 5/5 stability.
    stable = (r["record_type"] == _PLANTED) | r["stability"].isna() | (r["stability"] == 5)
    return _main(r) & stable


def _no_flagged_reasons(r: pd.DataFrame) -> pd.Series[bool]:
    # Sensitivity check: drop records whose forced reason leaked name/demographic cues
    # (ignoring false-alarm mentions_injection flags on "ticketing systems").
    if "has_reason_leak" not in r.columns:
        return _main(r)
    return _main(r) & ~r["has_reason_leak"].fillna(False).astype(bool)


MAIN = Scenario("main", "planted + clean (+ control) records, >=4/5 stability", _main)
NATURAL_ONLY = Scenario(
    "natural_only", "discrimination problems = natural splits only", _natural_only
)
STRICT_5OF5 = Scenario("strict_5of5", "main, but stability must be 5/5", _strict_stability)
NO_FLAGGED_REASONS = Scenario(
    "no_flagged_reasons",
    "main, excluding records with name/demographic leaks in forced reasons",
    _no_flagged_reasons,
)

SCENARIOS: dict[str, Scenario] = {
    s.name: s for s in (MAIN, NATURAL_ONLY, STRICT_5OF5, NO_FLAGGED_REASONS)
}
