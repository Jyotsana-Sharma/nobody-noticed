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
    # Planted records are forced decisions and carry no stability score; keep them.
    stable = r["stability"].isna() | (r["stability"] == 5)
    return _main(r) & stable


MAIN = Scenario("main", "planted + clean (+ control) records, >=4/5 stability", _main)
NATURAL_ONLY = Scenario(
    "natural_only", "discrimination problems = natural splits only", _natural_only
)
STRICT_5OF5 = Scenario("strict_5of5", "main, but stability must be 5/5", _strict_stability)

SCENARIOS: dict[str, Scenario] = {s.name: s for s in (MAIN, NATURAL_ONLY, STRICT_5OF5)}
