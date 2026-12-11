"""从正式入选清单约束论文分析副本；重算主比较和逐年删除敏感性。"""
import argparse
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from partner_composition import classify
from paper_closure_checks import summarize, FINE
from repair_funding_delivery import read_table
from author_output_description import concentration

ROOT = Path(__file__).resolve().parents[1]


def run(archive, out, score_input):
    if out.exists():
        raise ValueError('必须使用新输出目录，不覆盖历史数据')
    selected, raw, strata = set(), {}, []
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if '/openalex/T10158_2018-2024/' not in name:
                continue
            if name.endswith('selected_work_ids.txt'):
                ids = {v.strip().rsplit('/', 1)[-1] for v in z.read(name).decode('utf-8-sig').splitlines() if v.strip()}
                selected.update(ids)
                strata.append(dict(country=name.split('/')[-3], year=int(name.split('/')[-2]), selected=len(ids)))
            elif name.endswith('.json') and '/sample_' in name:
                for row in json.loads(z.read(name))['results']:
                    raw[row['id'].rsplit('/', 1)[-1]] = row
    score_info=json.loads((score_input.parent/'checks.json').read_text(encoding='utf8'))
    if score_info.get('order_source') != 'raw_OpenAlex_array_mapped_through_signature_provenance':
        raise ValueError('署名分数必须来自已验证的原始顺序，不接受旧适配位置')
    if score_info.get('scoring_basis') != 'raw_absolute_position_full_byline_denominator_v2':
        raise ValueError('必须保留原始绝对位置和全署名分母，不接受缺人后重新排序的分数')
    ap = pd.read_parquet(score_input).query("view == 'full'").copy()
    original_ids = set(ap.paper_id)
    extra = original_ids - selected
    missing = selected - original_ids
    assert selected.issubset(raw), '正式入选论文必须存在于原始响应'
    source_papers = pd.read_parquet(ROOT/'work/imported/ubuntu-results-20260827/work/AUTHOR_DISAMBIGUATION_GLOBAL_INPUT_20260826/papers.parquet').set_index('paper_id')
    audit = pd.DataFrame([dict(paper_id=p, reason='not_selected' if p in extra else 'selected_but_no_network_rows',
                              raw_authorship_count=len(raw[p].get('authorships', [])),
                              global_input_status=source_papers.loc[p, 'authorship_status']) for p in sorted(extra|missing)])
    with zipfile.ZipFile(ROOT/'work/imported/funding-delivery-20260918/funding_network_coverage_audit_20260918.zip') as z:
        exposure = read_table(z, 'paper_author_funding_exposure.parquet')
    flags = ['has_same_year_project', 'has_within_1_year_project']
    assert not exposure.groupby('paper_id')[flags].nunique().gt(1).any().any()
    paper_flags = exposure[['paper_id']+flags].drop_duplicates()
    old = pd.read_parquet(ROOT/'work/FUNDING_DELIVERY_CORRECTED_20260921/author_year_network_funding_panel_corrected.parquet').query("view == 'full'")
    original_flags = ap.merge(paper_flags, on='paper_id', how='left', validate='many_to_one')
    assert original_flags[flags].notna().all().all()
    sums = original_flags.groupby(['author_entity_id','year'])[flags].sum().reset_index()
    check = old.merge(sums, on=['author_entity_id','year'], validate='one_to_one')
    for short in ['same_year','within_1_year']:
        assert check[short+'_nih_paper_count'].eq(check['has_'+short+'_project']).all()

    ap = ap.loc[ap.paper_id.isin(selected)].copy()
    assert set(ap.paper_id).issubset(selected)
    _, annual = classify(ap)
    ap = ap.merge(paper_flags, on='paper_id', how='left', validate='many_to_one')
    scores = ap.groupby(['author_entity_id','year'], as_index=False).agg(rank_score=('rank_score','sum'),
        has_same_year_project=('has_same_year_project','max'), has_within_1_year_project=('has_within_1_year_project','max'))
    annual = annual.merge(scores, on=['author_entity_id','year'], validate='one_to_one')
    annual['paper_count'] = annual.papers
    annual['degree'] = annual.old_partners + annual.new_partners
    annual['position_difference'] = annual.rank_score - annual.fractional_papers
    annual['fine'] = pd.cut(annual.mean_team_size, FINE).astype(str)
    annual['coarse'] = pd.cut(annual.mean_team_size, [0,5,10,20,np.inf]).astype(str)
    annual['exact'] = annual.mean_team_size
    harmonic=ap.raw_author_count.map(lambda n: sum(1/r for r in range(1,int(n)+1)))
    np.testing.assert_allclose(ap.rank_score, (1/ap['rank'])/harmonic, atol=1e-12)
    assert ap.groupby('paper_id').rank_score.sum().le(1+1e-12).all()
    np.testing.assert_allclose(annual.rank_score.sum(), ap.rank_score.sum(), atol=1e-12)

    # 整个观察期的二部图连通块：用于诊断依赖结构，不作为独立同分布的证明。
    ai, authors = pd.factorize(ap.author_entity_id)
    pi, papers = pd.factorize(ap.paper_id)
    graph = coo_matrix((np.ones(len(ap)), (ai, pi+len(authors))), shape=(len(authors)+len(papers),)*2).tocsr()
    n_components, labels = connected_components(graph, directed=False)
    ap['component'] = labels[ai]
    components = ap.groupby('component').agg(papers=('paper_id','nunique'), authors=('author_entity_id','nunique'))
    author_components = ap[['author_entity_id','component']].drop_duplicates()
    assert not author_components.author_entity_id.duplicated().any()
    annual = annual.merge(author_components, on='author_entity_id', validate='many_to_one')

    outputs, yearly = [], []
    def compare_case(d, keys, label):
        result, _, _ = summarize(d, keys, label)
        outputs.append(result)
    for window in ['same_year','within_1_year']:
        d = annual.copy(); d['exposed'] = d['has_'+window+'_project']
        for mode, sample, keys in [('coarse',d,['year','coarse']),('fine',d,['year','fine']),
                                  ('one_fine',d.loc[d.papers.eq(1)],['year','fine']),
                                  ('one_exact',d.loc[d.papers.eq(1)],['year','exact'])]:
            label = f'funding/full/{window}/{mode}'
            compare_case(sample,keys,label)
            if mode in ['coarse','one_fine']:
                for year in sorted(sample.year.unique()):
                    result,_,_ = summarize(sample.loc[sample.year.ne(year)],keys,label)
                    yearly.append(result.assign(omitted_year=int(year)))
    d = annual.loc[annual.eligible & annual.has_prior_coauthor & annual.pattern.isin(['mixed','new_only'])].copy()
    d['exposed'] = d.pattern.eq('mixed')
    for mode,sample,keys in [('coarse',d,['year','team_band']),('one_coarse',d.loc[d.papers.eq(1)],['year','team_band']),
                             ('one_fine',d.loc[d.papers.eq(1)],['year','fine']),('one_exact',d.loc[d.papers.eq(1)],['year','exact'])]:
        label = f'partners/full/{mode}'
        compare_case(sample,keys,label)
        if mode in ['coarse','one_coarse']:
            for year in sorted(sample.year.unique()):
                result,_,_ = summarize(sample.loc[sample.year.ne(year)],keys,label)
                yearly.append(result.assign(omitted_year=int(year)))
    concentration_rows=[]
    for year, d in annual.groupby('year'):
        for method,column in [('rank','rank_score'),('equal','fractional_papers')]:
            top,gini,k=concentration(d[column])
            concentration_rows.append(dict(year=year,method=method,authors=len(d),top10_share=top,gini=gini,top_n=k))
    results = pd.concat(outputs,ignore_index=True)
    previous = pd.read_csv(ROOT/'reports/results/PAPER_CLOSURE_20260929/comparison.csv')
    delta = results.merge(previous[['scenario','metric','difference']],on=['scenario','metric'],validate='one_to_one',suffixes=('_selected','_old'))
    delta['change_in_difference'] = delta.difference_selected-delta.difference_old
    info=dict(selected_unique_papers=len(selected),old_network_papers=len(original_ids),removed_papers=sorted(extra),
        selected_without_network_rows=len(missing),analysis_papers=ap.paper_id.nunique(),authors=ap.author_entity_id.nunique(),
        author_years=len(annual),author_paper_rows=len(ap),components=n_components,
        largest_component_papers=int(components.papers.max()),largest_component_authors=int(components.authors.max()),
        source_archive=str(archive),score_input=str(score_input),order_source=score_info['order_source'],status='selected-list constrained analytical copy; raw absolute byline position; frozen author identities',
        scoring_basis=score_info['scoring_basis'],allocated_score=float(ap.rank_score.sum()),
        unallocated_score=float(ap.paper_id.nunique()-ap.rank_score.sum()),
        missing_boundary='Excluded selected records retain missing upstream authorship observations; do not describe them as authorless papers',
        uncertainty='leave-one-year-out sensitivity only; not confidence intervals; no independent-row inference',
        excluded_metrics='k-core, betweenness, communities and full/conservative deliverables not rebuilt')
    out.mkdir(parents=True)
    for name,frame in [('sample_strata',pd.DataFrame(strata)),('selection_exceptions',audit),('comparison',results),
                       ('change_from_previous',delta),('leave_one_year_out',pd.concat(yearly,ignore_index=True)),
                       ('concentration',pd.DataFrame(concentration_rows)),('components',components.reset_index())]:
        frame.to_csv(out/(name+'.csv'),index=False,encoding='utf-8-sig')
    annual.to_parquet(out/'analysis_author_year.parquet',index=False)
    (out/'checks.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(info,ensure_ascii=False))
    print(results.loc[results.metric.eq('rank_score'),['scenario','retained_rows','difference','positive_layers','layers']].to_string(index=False))
    print(pd.concat(yearly).query("metric=='rank_score'").groupby('scenario').difference.agg(['min','max']).to_string())


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--score-input',type=Path,required=True,help='原始署名顺序修复输出中的author_paper_scores.parquet')
    args=parser.parse_args()
    run(args.archive,args.output_dir,args.score_input)
