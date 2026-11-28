"""The judge panel as a records x judges boolean matrix.

``flags[r, j]`` is True when judge ``j`` said there is a problem with record ``r``.
A *miss* is ``~flags`` on a ground-truth problem record; a *false alarm* is ``flags`` on a
clean record (plan section 9).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
import numpy.typing as npt
import pandas as pd


class UnparsedPolicy(StrEnum):
    """How to treat a judge output that could not be parsed (or is missing).

    AS_NO: the audit never received a flag, so it counts as "no problem" (a miss on problem
    records). This mirrors what a deployed audit pipeline would report.
    DROP_RECORD: drop every record with any unparsed verdict (robustness check).
    """

    AS_NO = "as_no"
    DROP_RECORD = "drop_record"


@dataclass(frozen=True)
class Panel:
    records: pd.DataFrame  # one row per record, positional alignment with ``flags``
    flags: pd.DataFrame  # bool, same row order as ``records``, columns = judges
    n_unparsed: pd.Series  # per judge, before applying the policy

    def __post_init__(self) -> None:
        if len(self.records) != len(self.flags):
            raise ValueError("records and flags must be row-aligned")

    @property
    def judges(self) -> list[str]:
        return [str(c) for c in self.flags.columns]

    @property
    def truth(self) -> npt.NDArray[np.bool_]:
        return self.records["ground_truth"].to_numpy(dtype=bool)

    def take(self, mask_or_positions: npt.NDArray[np.bool_] | npt.NDArray[np.intp]) -> Panel:
        """Row subset by boolean mask or positional indices (duplicates allowed)."""
        arr = np.asarray(mask_or_positions)
        idx: npt.NDArray[np.intp] = (
            np.flatnonzero(arr) if arr.dtype == bool else arr.astype(np.intp, copy=False)
        )
        return Panel(
            records=self.records.iloc[idx].reset_index(drop=True),
            flags=self.flags.iloc[idx].reset_index(drop=True),
            n_unparsed=self.n_unparsed,
        )

    def where(self, **equals: str) -> Panel:
        mask = np.ones(len(self.records), dtype=bool)
        for col, val in equals.items():
            mask &= (self.records[col] == val).to_numpy()
        return self.take(mask)

    def problems(self) -> Panel:
        return self.take(self.truth)

    def cleans(self) -> Panel:
        return self.take(~self.truth)

    def misses(self) -> pd.DataFrame:
        """Boolean miss matrix over problem records only."""
        return ~self.problems().flags

    def false_alarms(self) -> pd.DataFrame:
        return self.cleans().flags


def build_panel(
    records: pd.DataFrame,
    judgments: pd.DataFrame,
    policy: UnparsedPolicy = UnparsedPolicy.AS_NO,
    judges: Sequence[str] | None = None,
) -> Panel:
    wide = judgments.pivot(index="record_id", columns="judge", values="problem")
    if judges is not None:
        wide = wide.reindex(columns=list(judges))
    wide = wide.reindex(records["record_id"])  # records without verdicts -> all missing
    wide = wide.astype("boolean")
    n_unparsed = wide.isna().sum()

    recs = records.reset_index(drop=True)
    if policy is UnparsedPolicy.DROP_RECORD:
        keep = ~wide.isna().any(axis=1).to_numpy()
        recs = recs.loc[keep].reset_index(drop=True)
        wide = wide.loc[keep]
    flags = wide.fillna(False).astype(bool).reset_index(drop=True)
    flags.columns.name = None
    return Panel(records=recs, flags=flags, n_unparsed=n_unparsed)
