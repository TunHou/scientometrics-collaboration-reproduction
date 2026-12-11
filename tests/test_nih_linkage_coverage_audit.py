"""只读 NIH 关联审计的重复、窗口、金额和分析单位测试。"""
import numpy as np
import pandas as pd
import pytest
from scripts import nih_linkage_coverage_audit as a


def expanded():
    return pd.DataFrame([
        dict(paper_id='p1',publication_year=2020,year='2020',nih_identifier_key='R01CA000001',
             normalized_project_id='R01CA000001',core_project_num='R01CA000001',
             nih_id_status='full_core_project',reporter_query_mode='exact_core',
             sources='PubMed_GrantList | NIH_RePORTER_publication_link',evidence_row_count='3',
             raw_project_ids='R01 CA000001',fiscal_year=2021,annual_award_amount=0.,
             amount_status='complete',parent_application_count='1',parent_applications_with_amount='1',
             parent_applications_missing_amount='0',subproject_record_count='5',coverage_status='project_year_joined'),
        dict(paper_id='p2',publication_year=2020,year='2020',nih_identifier_key='R01CA000002',
             normalized_project_id='R01CA000002',core_project_num='R01CA000002',
             nih_id_status='full_core_project',reporter_query_mode='exact_core',
             sources='Crossref_funding_acknowledgement',evidence_row_count='1',raw_project_ids='R01CA000002',
             fiscal_year=2020,annual_award_amount=np.nan,amount_status='missing_parent_award_amount',
             parent_application_count='1',parent_applications_with_amount='0',
             parent_applications_missing_amount='1',subproject_record_count='0',coverage_status='project_year_joined')])


def authors():
    return pd.DataFrame(dict(paper_id=['p1','p1','p2'],author_entity_id=['a','b','a'],year=[2020]*3))


def test_recover_multisource_dedup_not_projects():
    x=expanded();extra=x.iloc[[0]].copy();extra.fiscal_year=2020
    links=a.recover_links(pd.concat([x,extra],ignore_index=True),x.iloc[:0])
    assert len(links)==2
    row=links.loc[links.paper_id.eq('p1')].iloc[0]
    assert row.evidence_row_count==3
    # 相同论文关联第二个项目不能被按论文键错误合并。
    x.loc[1,'paper_id']='p1'
    assert len(a.recover_links(x,x.iloc[:0]))==2


def test_exact_matching_and_no_new_normalization():
    x=expanded();checked=a.evaluate_rows(x)
    assert checked.non_amount_eligible.all()
    x.loc[0,'normalized_project_id']='CA000001'
    x.loc[0,'nih_id_status']='partial'
    x.loc[0,'reporter_query_mode']='flexible_partial'
    assert not a.evaluate_rows(x).loc[0,'non_amount_eligible']
    x.loc[0,'normalized_project_id']=''
    assert not a.evaluate_rows(x).loc[0,'non_amount_eligible']
    # 不去掉空格、补活动代码或进行模糊匹配。
    x=expanded();x.loc[0,'normalized_project_id']='R01 CA000001'
    assert not a.evaluate_rows(x).loc[0,'non_amount_eligible']


def test_zero_missing_parent_and_subproject_distinct():
    x=a.evaluate_rows(expanded())
    assert x.formal_eligible.tolist()==[True,False]
    assert x.non_amount_eligible.tolist()==[True,True]
    d=expanded();d.loc[1,'parent_application_count']='0';d.loc[1,'parent_applications_missing_amount']='0'
    d.loc[1,'subproject_record_count']='3'
    assert not a.evaluate_rows(d).loc[1,'non_amount_eligible']


def test_future_year_window_and_multiple_papers_per_author():
    x=a.evaluate_rows(expanded())
    same=a.make_labels(x,authors(),'same_year',False)
    wide=a.make_labels(x,authors(),'within_1_year',False)
    assert same[1].linked.sum()==0
    assert wide[1].linked.sum()==2
    relaxed=a.make_labels(x,authors(),'within_1_year',True)
    assert relaxed[1].linked.sum()==2
    assert not relaxed[1].duplicated(['author_entity_id','year']).any()
    assert len(wide[0])==2 and len(wide[1])==2  # 两论文、两作者年度，不是三条作者论文。


def test_label_gains_and_monotonicity():
    x=a.evaluate_rows(expanded())
    f=a.make_labels(x,authors(),'same_year',False)[1]
    d=a.make_labels(x,authors(),'same_year',True)[1]
    transitions=a.transitions(f,d,['author_entity_id','year'])
    assert transitions.query('formal == 0 and diagnostic == 1')['count'].item()==1
    assert transitions['count'].sum()==2
    with pytest.raises(ValueError):a.transitions(d,f,['author_entity_id','year'])


def test_multiple_projects_do_not_imply_label_loss():
    x=expanded();x.loc[0,'fiscal_year']=2020;x.loc[1,'paper_id']='p1'
    ap=authors().query("paper_id == 'p1'")
    evaluated=a.evaluate_rows(x)
    f=a.make_labels(evaluated,ap,'same_year',False)[1]
    d=a.make_labels(evaluated,ap,'same_year',True)[1]
    assert (~evaluated.formal_eligible & evaluated.non_amount_eligible).sum()==1
    assert a.transitions(f,d,['author_entity_id','year']).query('formal==0 and diagnostic==1')['count'].item()==0


def test_project_years_and_amount_partially_missing():
    x=expanded().iloc[[0]].copy();other=x.copy();other.fiscal_year=2020
    other.annual_award_amount=np.nan;other.amount_status='missing_parent_award_amount'
    other.parent_applications_missing_amount='1';other.parent_applications_with_amount='0'
    e=a.evaluate_rows(pd.concat([x,other],ignore_index=True))
    assert len(e)==2 and e.formal_eligible.sum()==1 and e.non_amount_eligible.sum()==2


@pytest.mark.parametrize('column',['fiscal_year','publication_year','parent_application_count','core_project_num'])
def test_missing_required_fields_are_errors(column):
    x=expanded().drop(columns=column)
    with pytest.raises(ValueError):a.evaluate_rows(x)


def test_duplicate_rows_and_nonfinite_amount_rejected():
    x=expanded()
    with pytest.raises(ValueError):a.evaluate_rows(pd.concat([x,x.iloc[[0]]]))
    x.loc[0,'annual_award_amount']=np.inf
    with pytest.raises(ValueError):a.evaluate_rows(x)
    ap=pd.concat([authors(),authors().iloc[[0]]])
    with pytest.raises(ValueError):a.make_labels(a.evaluate_rows(expanded()),ap,'same_year',False)


def test_input_order_invariance_and_unknown_window():
    x=expanded();e=a.evaluate_rows(x);f=a.evaluate_rows(x.sample(frac=1,random_state=3))
    for left,right in zip(a.make_labels(e,authors(),'within_1_year',True),
                          a.make_labels(f,authors().sample(frac=1,random_state=2),'within_1_year',True)):
        pd.testing.assert_frame_equal(left,right)
    with pytest.raises(ValueError):a.make_labels(e,authors(),'wider_new_window',True)


def test_existing_output_refused(tmp_path):
    with pytest.raises(FileExistsError):a.run(tmp_path)


def test_coverage_denominator_and_incompatible_keys():
    f=a.make_labels(a.evaluate_rows(expanded()),authors(),'same_year',False)[1]
    d=a.make_labels(a.evaluate_rows(expanded()),authors(),'same_year',True)[1]
    t=a.transitions(f,d,['author_entity_id','year'])
    assert t.denominator.eq(2).all()
    assert t['fraction'].sum()==pytest.approx(1)
    with pytest.raises(ValueError):a.transitions(f,d.iloc[:1],['author_entity_id','year'])


def test_source_overlap_does_not_invent_raw_counts():
    x=expanded();links=a.recover_links(x,x.iloc[:0])
    coverage,overlap=a.source_tables(links)
    assert coverage.loc[coverage.source.eq('PubMed_GrantList'),'records'].item()==1
    assert coverage.loc[coverage.source.eq('NIH_RePORTER_publication_link'),'records'].item()==1
    assert coverage.raw_evidence_rows.isna().all()
    assert overlap.query("left=='PubMed_GrantList' and right=='NIH_RePORTER_publication_link'")['count'].item()==1
    assert coverage.loc[coverage.source.eq('all_merged_links'),'saved_evidence_row_count_sum'].item()==4


def test_baseline_matches_independently_computed_one_stratum_then_rejects_error():
    n=33051
    p=pd.DataFrame(dict(author_entity_id=[f'a{i}' for i in range(n)],year=2020,
        paper_count=1,papers=1,mean_team_size=5,degree=4,fractional_papers=.2,
        rank_score=np.where(np.arange(n)<1000,.5,.1),coarse='(0,5]',fine='(0,5]',exact=5,
        has_same_year_project=np.arange(n)<4489,has_within_1_year_project=np.arange(n)<4579))
    p['position_difference']=p.rank_score-p.fractional_papers
    ref=[]
    for window,k in [('same_year',4489),('within_1_year',4579)]:
        for mode in ['coarse','fine','one_fine','one_exact']:
            for metric in ['paper_count','mean_team_size','degree','fractional_papers','rank_score','position_difference']:
                e=float(p[metric].iloc[:k].mean());u=float(p[metric].iloc[k:].mean())
                ref.append(dict(scenario=f'funding/full/{window}/{mode}',metric=metric,input_rows=n,
                    retained_rows=n,retained_e=k,retained_u=n-k,retained_authors=n,layers=1,
                    raw_e=e,raw_u=u,retained_raw_e=e,retained_raw_u=u,standardized_e=e,standardized_u=u,difference=e-u))
    reference=pd.DataFrame(ref)
    assert len(a.baseline(p,reference))==48
    reference.loc[0,'difference']+=.1
    with pytest.raises(ValueError):a.baseline(p,reference)


def test_non_amount_exclusions_not_relaxed():
    x=expanded();x.loc[1,'fiscal_year']=2025
    checked=a.evaluate_rows(x)
    assert not checked.loc[1,'non_amount_eligible']
    assert a.make_labels(checked,authors(),'same_year',True)[1].linked.sum()==0
