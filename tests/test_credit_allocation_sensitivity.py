"""RQ1 四种计分的手算、原始位置、守恒与正式基准门槛。"""
import numpy as np
import pandas as pd
import pytest
import json
import zipfile

from scripts import credit_allocation_sensitivity as audit


def slots():
    # 第2位没有映射，第4位再次映射到 a；只保留 a 的第1位。
    return pd.DataFrame(dict(paper_id=['p']*4, year=[2020]*4,
        rank=[1,2,3,4], raw_author_count=[4]*4,
        author_entity_id=['a',None,'b','a']))


def formal():
    d=audit.collapse_slots(slots())
    d['rank_score']=[12/25,4/25]
    return d


def test_hand_calculated_four_schemes_and_missing_mass():
    d=formal(); original=d.copy(deep=True)
    scored,checks=audit.score_schemes(d)
    pd.testing.assert_frame_equal(d,original)
    np.testing.assert_allclose(scored[['A','B','C','D']],[[.5,.48,.25,2/3],[.5,.16,.25,1/3]],rtol=0,atol=1e-14)
    allocated=checks.set_index('scheme').allocated_credit
    unallocated=checks.set_index('scheme').unallocated_credit
    np.testing.assert_allclose(allocated.loc[['A','B','C','D']],[1,.64,.5,1])
    np.testing.assert_allclose(unallocated.loc[['A','B','C','D']],[0,.36,.5,0])
    assert scored[['paper_id','author_entity_id']].values.tolist()==[['p','a'],['p','b']]


def test_missing_middle_and_repeated_entity_preserve_earliest_raw_position():
    d=audit.collapse_slots(slots())
    assert d['rank'].tolist()==[1,3]
    assert d.raw_author_count.tolist()==[4,4]
    assert d.author_entity_id.tolist()==['a','b']


@pytest.mark.parametrize('n',[1,1000])
def test_single_author_and_large_complete_team(n):
    d=pd.DataFrame(dict(paper_id=['p']*n,year=[2020]*n,rank=range(1,n+1),
        raw_author_count=[n]*n,author_entity_id=[f'a{i:04}' for i in range(n)]))
    d['rank_score']=1/d['rank']/sum(1/i for i in range(1,n+1))
    scored,checks=audit.score_schemes(d)
    np.testing.assert_allclose(scored.A,scored.C,atol=1e-14)
    np.testing.assert_allclose(scored.B,scored.D,atol=1e-14)
    np.testing.assert_allclose(checks.allocated_credit,1,atol=1e-12,rtol=0)


@pytest.mark.parametrize('col,value',[('rank',0),('rank',5),('rank',1.5),
    ('raw_author_count',np.nan),('raw_author_count',2),('rank_score',np.inf),('rank_score',.7)])
def test_invalid_positions_denominators_or_formal_scores_rejected(col,value):
    d=formal().astype({col:float})
    d.loc[0,col]=value
    with pytest.raises(ValueError):audit.score_schemes(d)


def test_duplicate_keys_and_conflicting_positions_rejected():
    d=formal()
    with pytest.raises(ValueError):audit.score_schemes(pd.concat([d,d.iloc[:1]]))
    d.loc[1,'rank']=1
    with pytest.raises(ValueError):audit.score_schemes(d)
    with pytest.raises(ValueError):audit.collapse_slots(pd.concat([slots(),slots().iloc[:1]]))
    with pytest.raises(ValueError):audit.collapse_slots(slots().iloc[:-1])


def test_annual_aggregation_and_concentration_hand_values():
    d=formal(); other=d.copy();other['paper_id']='p2'
    scored,checks=audit.score_schemes(pd.concat([d,other],ignore_index=True))
    annual,metrics,members=audit.annual_tables(scored,checks)
    np.testing.assert_allclose(annual[['A','B','C','D']],[[1,.96,.5,4/3],[1,.32,.5,2/3]])
    m=metrics.set_index('scheme')
    assert m.loc['B','top10_share']==pytest.approx(.75)
    assert m.loc['B','gini']==pytest.approx(.25)
    assert m.loc['A','top10_share']==pytest.approx(.5)
    assert m.loc['A','gini']==pytest.approx(0)
    assert m.top_n.eq(1).all()
    assert m.active_authors.eq(2).all()
    assert members.loc[members.scheme.eq('A'),'author_entity_id'].tolist()==['a']
    assert m.loc['A','cutoff_tie_candidates']==2


def test_concentration_matches_formal_definition_and_ceil_top_count():
    from scripts.author_output_description import concentration
    values=[0,1,1,2,3,5,8,13,21,34,55]
    np.testing.assert_allclose(audit.concentration(values),concentration(values),atol=1e-12,rtol=0)
    assert audit.concentration(values)[2]==2
    for invalid in [[],[0,0],[-1,2],[np.nan,1]]:
        with pytest.raises(ValueError):audit.concentration(invalid)


def test_order_invariance():
    a,_=audit.score_schemes(formal())
    b,_=audit.score_schemes(formal().sample(frac=1,random_state=1))
    pd.testing.assert_frame_equal(a,b)
    pd.testing.assert_frame_equal(audit.collapse_slots(slots()),audit.collapse_slots(slots().sample(frac=1,random_state=5)))


def test_baseline_gate_exact_values_and_rejects_changed_archive():
    d=formal()
    panel=pd.DataFrame(dict(author_entity_id=['a','b'],year=[2020,2020],rank_score=[.48,.16],fractional_papers=[.5,.5]))
    archive=pd.DataFrame(dict(year=[2020,2020],method=['equal','rank'],authors=[2,2],
                             top10_share=[.5,.75],gini=[0,.25],top_n=[1,1]))
    metadata=dict(scoring_basis=audit.BASIS,analysis_papers=1,authors=2,author_years=2,
                  author_paper_rows=2,allocated_score=.64,unallocated_score=.36)
    result=audit.baseline_gate(d,panel,archive,metadata)
    assert result.passed.all()
    archive.loc[0,'gini']=.01
    with pytest.raises(ValueError):audit.baseline_gate(d,panel,archive,metadata)
    with pytest.raises(ValueError):audit.baseline_gate(d,panel,archive,dict(metadata,scoring_basis='old'))


def test_contrast_sign_and_top_identity_overlap():
    scored,checks=audit.score_schemes(formal())
    _,metrics,members=audit.annual_tables(scored,checks)
    contrasts=audit.contrasts(metrics,members)
    row=contrasts.loc[contrasts.contrast.eq('C-B')].iloc[0]
    assert row.top10_share_difference==pytest.approx(-.25)
    assert row.gini_difference==pytest.approx(-.25)
    assert row.top_overlap_count==1
    assert row.top_jaccard==1


def test_existing_output_refused_without_reading_inputs(tmp_path):
    with pytest.raises(FileExistsError):audit.run(tmp_path)


def test_original_archive_mapping_and_byline_audit(tmp_path):
    path=tmp_path/'raw.zip'
    record=dict(id='https://openalex.org/p',publication_year=2020,
                authorships=[{'author':{'id':x}} for x in ['A1',None,'A2','A3']])
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('source.json',json.dumps({'results':[record]}))
    order=pd.DataFrame(dict(paper_id=['p'],source_file=['source.json'],raw_author_count=[4],
                            retained_entities=[2],raw_unmapped_positions=[1],raw_duplicate_entity_positions=[1]))
    edges=pd.DataFrame(dict(paper_id=['p']*3,signature_id=['s1','s2','s3'],author_entity_id=['a','b','a']))
    provenance=pd.DataFrame(dict(signature_id=['s1','s2','s3'],author_id=['A1','A2','A3'],work_id=['p']*3))
    restored,diag=audit.verify_raw_source(formal(),order,edges,provenance,path)
    assert restored['rank'].tolist()==[1,3]
    assert diag.unmapped_positions.sum()==1
    assert diag.duplicate_positions.sum()==1
    assert diag.raw_unallocated_B.sum()==pytest.approx(.36)
    assert diag.raw_unallocated_C.sum()==pytest.approx(.5)
    changed=formal();changed.loc[1,'rank']=2
    with pytest.raises(ValueError):audit.verify_raw_source(changed,order,edges,provenance,path)
