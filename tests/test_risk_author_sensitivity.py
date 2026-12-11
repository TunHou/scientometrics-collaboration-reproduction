import pandas as pd
import pytest

from scripts.risk_author_sensitivity import evaluate


def panel():
    return pd.DataFrame([dict(author_entity_id=f'a{i}', year=2020,
        papers=1, paper_count=1, degree=2+i, fractional_papers=.2,
        rank_score=.1+i*.01, position_difference=-.1+i*.01,
        mean_team_size=5, fine='small', coarse='small', team_band='small',
        eligible=True, has_prior_coauthor=True,
        pattern='mixed' if i < 3 else 'new_only',
        has_within_1_year_project=i < 3) for i in range(6)])


def test_no_risks_reproduces_full_comparisons():
    summary, _, flow = evaluate(panel(), set(), min_n=2)
    full = summary.query("scope == 'full'").reset_index(drop=True)
    filtered = summary.query("scope == 'risk_excluded'").reset_index(drop=True)
    pd.testing.assert_frame_equal(full.drop(columns='scope'), filtered.drop(columns='scope'))
    assert flow.removed_risk_rows.eq(0).all()
    assert full.loc[full.metric.eq('degree'), 'difference'].eq(-3).all()


def test_excludes_focal_rows_without_recomputing_scores():
    data = panel()
    original = data.copy(deep=True)
    summary, _, flow = evaluate(data, {'a0'}, min_n=2)
    filtered = summary.query("scope == 'risk_excluded' and metric == 'degree'")
    assert filtered.difference.eq(-2.5).all()
    assert flow.query("scope == 'risk_excluded'").removed_risk_rows.eq(1).all()
    pd.testing.assert_frame_equal(data, original)


def test_insufficient_support_is_unavailable_not_zero():
    summary, _, flow = evaluate(panel(), {'a0', 'a1'}, min_n=2)
    assert set(summary.scope) == {'full'}
    assert flow.query("scope == 'risk_excluded'").status.eq('no_common_support').all()


def test_duplicate_author_year_rejected():
    data = panel()
    with pytest.raises(ValueError, match='重复'):
        evaluate(pd.concat([data, data.iloc[:1]]), set(), min_n=2)
