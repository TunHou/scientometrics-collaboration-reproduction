import pandas as pd
import pytest

from scripts import final_inference_closure_audit as audit


def fixture():
    ap = pd.DataFrame([
        ('p1', 'a', 2020), ('p1', 'b', 2020),
        ('p2', 'a', 2021), ('p2', 'c', 2021), ('p3', 'd', 2020),
    ], columns=['paper_id', 'author_entity_id', 'year'])
    p = ap[['author_entity_id', 'year']].drop_duplicates()
    p['eligible'] = True
    p['has_prior_coauthor'] = True
    p['pattern'] = ['mixed', 'new_only', 'new_only', 'mixed', 'new_only']
    p['has_same_year_project'] = [True, False, False, True, False]
    p['has_within_1_year_project'] = p.has_same_year_project
    return ap, p


def test_repeat_and_component_counts():
    ap, p = fixture()
    out = audit.diagnose(ap, p)
    authors = out['author_repeat_distribution'].set_index('years_observed')
    assert authors.loc[1, 'authors'] == 3
    assert authors.loc[2, 'authors'] == 1
    comp = out['components'].sort_values('authors', ascending=False)
    assert list(comp.authors) == [3, 1]
    assert list(comp.papers) == [2, 1]
    assert list(comp.author_years) == [4, 1]


def test_shared_paper_and_switching_are_different_units():
    ap, p = fixture()
    out = audit.diagnose(ap, p)
    s = out['shared_publications'].query("scope == 'RQ2' ")
    assert int(s.both_groups.sum()) == 2
    groups = out['group_repeat_summary'].query("scope == 'RQ2'")
    assert set(groups.switching_authors) == {1}
    assert set(groups.author_denominator) == {2, 3}


@pytest.mark.parametrize('kind', ['duplicate_pair', 'duplicate_annual', 'paper_year_conflict', 'missing_year'])
def test_invalid_membership_stops(kind):
    ap, p = fixture()
    if kind == 'duplicate_pair': ap = pd.concat([ap, ap.iloc[:1]])
    if kind == 'duplicate_annual': p = pd.concat([p, p.iloc[:1]])
    if kind == 'paper_year_conflict': ap.loc[1, 'year'] = 2021
    if kind == 'missing_year': p = p.iloc[1:]
    with pytest.raises(ValueError): audit.diagnose(ap, p)


def test_size_concentration_is_not_effective_sample_size():
    assert audit.size_concentration([4, 1]) == pytest.approx(25/17)
    assert audit.size_concentration([1, 1]) == 2
    with pytest.raises(ValueError): audit.size_concentration([])


def test_weights_use_columns_not_pandas_ne_method():
    d = pd.DataFrame({'w': [.5,.5], 'ne': [2,2], 'nu': [5,5], 'exposed': [True,False]})
    assert list(audit.record_weights(d)) == [.25,.1]
