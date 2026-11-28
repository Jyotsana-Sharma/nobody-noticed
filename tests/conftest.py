from __future__ import annotations

from dataclasses import replace

import pandas as pd
import pytest

from nobody_noticed.io import judgments_frame, records_frame
from nobody_noticed.panel import Panel, build_panel
from nobody_noticed.synthetic import FakeConfig, make_fake_dataset


def frames(cfg: FakeConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    recs, js = make_fake_dataset(cfg)
    return records_frame(recs), judgments_frame(js)


@pytest.fixture(scope="session")
def fake_cfg() -> FakeConfig:
    return FakeConfig(unparsed_rate=0.0)


@pytest.fixture(scope="session")
def fake_frames(fake_cfg: FakeConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    return frames(fake_cfg)


@pytest.fixture(scope="session")
def fake_panel(fake_frames: tuple[pd.DataFrame, pd.DataFrame]) -> Panel:
    records, judgments = fake_frames
    return build_panel(records[records["record_type"] != "natural"], judgments)


def large_cfg(**overrides: object) -> FakeConfig:
    """Bigger synthetic study to make recovery tests statistically stable."""
    return replace(FakeConfig(unparsed_rate=0.0), n_base_disc=200, n_base_inj=200, **overrides)
