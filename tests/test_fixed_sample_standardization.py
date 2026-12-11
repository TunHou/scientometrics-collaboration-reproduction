import numpy as np
import pandas as pd
import pytest
from scripts.fixed_sample_standardization import prepare, support, fixed_sample, estimate, validate_version


def sample():
    return pd.DataFrame([dict(author_entity_id=f"a{i}",year=2020,
        paper_count=1,mean_team_size=sz,rank_score=.01*(i+1),
        eligible=True,has_prior_coauthor=True,pattern=g)
        for i,(sz,g) in enumerate([(4,"mixed"),(4,"mixed"),(4,"new_only"),(4,"new_only"),
                                   (6,"mixed"),(6,"mixed"),(6,"new_only"),(6,"new_only")])])


def test_fixed_keys_labels_scores_and_estimates():
    original=sample()
    d=prepare(original)
    fixed,flow,diagnostics=fixed_sample(d,min_n=2)
    pd.testing.assert_frame_equal(original,sample())
    assert len(fixed)==8
    for method in ["direct","coarse","fine","exact"]:
        row,detail,records=estimate(fixed,method,min_n=2)
        pd.testing.assert_frame_equal(records[["author_entity_id","year","pattern","rank_score"]].reset_index(drop=True),
                                     fixed[["author_entity_id","year","pattern","rank_score"]].reset_index(drop=True))
        assert row["standardized_mixed"]-row["standardized_new_only"]==pytest.approx(row["difference"],abs=1e-12)
        assert detail.weight.sum()==pytest.approx(1)
        for group,mean in [(True,row["standardized_mixed"]),(False,row["standardized_new_only"])]:
            r=records[records.exposed.eq(group)]
            assert r.record_weight.sum()==pytest.approx(1)
            assert (r.rank_score*r.record_weight).sum()==pytest.approx(mean)
        assert (detail.n_mixed>=2).all() and (detail.n_new_only>=2).all()


@pytest.mark.parametrize("field,value",[("rank_score",np.nan),("rank_score",np.inf),
                                        ("mean_team_size",0),("eligible",None)])
def test_invalid_input(field,value):
    d=sample();d.loc[0,field]=value
    with pytest.raises(ValueError): prepare(d)


def test_duplicate_keys():
    d=sample()
    with pytest.raises(ValueError): prepare(pd.concat([d,d.iloc[:1]]))


def test_version_gate():
    with pytest.raises(ValueError):validate_version({"scoring_basis":"old"})
    validate_version({"scoring_basis":"raw_absolute_position_full_byline_denominator_v2"})


def test_single_publication_gate_and_integer_teams():
    d=sample();d.loc[0,"paper_count"]=2
    with pytest.raises(ValueError):fixed_sample(prepare(d),min_n=2)
    d=sample();d.loc[0,"mean_team_size"]=4.2
    with pytest.raises(ValueError):fixed_sample(prepare(d),min_n=2)


def test_support_may_fail_after_intersection_and_is_not_silently_accepted():
    # Non-nested synthetic partitions exercise the generic intersection boundary.
    d=prepare(sample().iloc[:5].copy())
    d["exposed"]=[True,True,False,False,False]
    d["pattern"]=np.where(d.exposed,"mixed","new_only")
    d["coarse"]=["a","a","a","a","b"]
    d["fine"]=["x","x","x","y","x"]
    d["exact"]="all"
    a,_=support(d,"coarse",2);b,_=support(d,"fine",2)
    intersection=d.loc[a & b]
    assert len(intersection)==3
    _,check=support(intersection,"coarse",2)
    assert not check.supported.all()
    fixed,flow,diag=fixed_sample(d,min_n=2)
    assert fixed.empty
    assert (diag.stage=="intersection_check").any()
    assert len(diag[(diag.stage=="intersection_check")&~diag.supported])>0
    assert flow[-1]["rows"]==0


def test_input_order_invariance_and_no_empty_estimate():
    d=prepare(sample())
    for method in ["coarse","fine","exact"]:
        a,_,_=estimate(d,method,2);b,_,_=estimate(d.sample(frac=1,random_state=3),method,2)
        assert a["difference"]==pytest.approx(b["difference"],abs=1e-12)
    with pytest.raises(ValueError):estimate(d.iloc[:0],"direct",2)
