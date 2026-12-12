"""Public checks use the released tables and plotting inputs only."""
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/stage6"))
import run
import verify
import render


@pytest.fixture
def tables():
    return run.read_csv("S6/threshold_sensitivity.csv"), run.read_csv("S6/fixed_sample_threshold_sensitivity.csv")


def test_stage6_public():
    main = verify.verify()
    assert len(main) == 6
    assert main.groupby("research_question").sign_reversal.sum().to_dict() == {"RQ2": 2, "RQ3": 2}


@pytest.mark.parametrize("field", ["retained_rows", "original_direct_difference",
                                    "standardized_difference", "population_change_component",
                                    "reweighting_component", "total_change"])
def test_inconsistent_scenario_rejected(tables, field):
    a, b = tables
    a.loc[0, field] += 1
    with pytest.raises((ValueError, AssertionError)):
        verify.verify_thresholds(a, b)


def test_exact_na_is_not_zero(tables):
    a, b = tables
    a.loc[a.status == "NO_COMMON_SUPPORT", "standardized_difference"] = 0
    with pytest.raises(ValueError, match="undefined S6"):
        verify.verify_thresholds(a, b)


def test_fixed_na_is_not_zero(tables):
    a, b = tables
    b.loc[b.threshold == 30, "difference"] = 0
    with pytest.raises(ValueError, match="undefined fixed"):
        verify.verify_thresholds(a, b)


def test_plot_data_alignment(tables):
    a, b = tables
    verify.verify_plot(a.iloc[::-1], b.iloc[::-1])
    b.loc[0, "difference"] += 0.01
    with pytest.raises(AssertionError):
        verify.verify_plot(a, b)


def test_archive_safe():
    with pytest.raises(ValueError, match="external"):
        render.render(verify.FIGURE)


def test_replay_requires_frozen_panel(tmp_path):
    with pytest.raises(FileNotFoundError):
        run.replay(tmp_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_replay_output_adapter(tmp_path, tables, monkeypatch):
    # Exercise packaging without performing a historical analysis.
    a, b = tables
    monkeypatch.setattr(run.s2, "sha", lambda p: run.CFG["panel_sha256"])
    monkeypatch.setattr(run, "threshold_analysis", lambda archive, root: (a, b, None, None, {}))
    out = tmp_path / "out"
    run.replay(tmp_path, out)
    assert sorted(p.name for p in out.iterdir()) == [
        "fixed_sample_threshold_sensitivity.csv", "threshold_sensitivity.csv"]
    with pytest.raises(ValueError, match="new output"):
        run.replay(tmp_path, out)
