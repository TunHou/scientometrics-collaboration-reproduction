"""最终封版只读核验；不估计置信区间，不修改正式结果。"""
import argparse
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
AY = ['author_entity_id', 'year']
BASIS = 'raw_absolute_position_full_byline_denominator_v2'
RUNS = {'RQ1': 'CREDIT_ALLOCATION_SENSITIVITY_20261113',
        'RQ2': 'FIXED_SAMPLE_STANDARDIZATION_20261113',
        'RQ3': 'NIH_LINKAGE_COVERAGE_AUDIT_20261114'}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''): h.update(block)
    return h.hexdigest()


def require(ok, message):
    if not ok: raise ValueError(message)


def size_concentration(sizes):
    """逆规模份额平方和，仅为规模失衡诊断，不是独立样本数或自由度。"""
    x = np.asarray(sizes, dtype=float)
    require(len(x) > 0 and np.isfinite(x).all() and (x > 0).all(), '无效分量规模')
    return float(x.sum()**2 / (x*x).sum())


def record_weights(data):
    return data['w'] / np.where(data['exposed'], data['ne'], data['nu'])


def scopes(panel):
    rq2 = panel.loc[panel.eligible & panel.has_prior_coauthor & panel.pattern.isin(['mixed','new_only'])].copy()
    return {'RQ2': rq2.assign(group=rq2.pattern),
            **{f'RQ3_{w}': panel.assign(group=np.where(panel['has_'+w+'_project'], 'NIH-linked','No observed link'))
               for w in ['same_year','within_1_year']}}


def diagnose(ap, panel):
    require(not ap.duplicated(['paper_id','author_entity_id']).any(), '重复作者论文键')
    require(not panel.duplicated(AY).any(), '重复作者年度键')
    require(not ap[['paper_id']+AY].isna().any().any() and not panel[AY].isna().any().any(), '空键')
    require(ap.groupby('paper_id').year.nunique().eq(1).all(), '同一论文跨年')
    require(set(map(tuple, ap[AY].to_numpy())) == set(map(tuple, panel[AY].to_numpy())), '年度键不符')
    repeats = panel.groupby('author_entity_id').year.nunique()
    repeat_dist = repeats.value_counts().sort_index().rename_axis('years_observed').reset_index(name='authors')
    repeat_dist['author_years'] = repeat_dist.years_observed * repeat_dist.authors
    ai, authors = pd.factorize(ap.author_entity_id)
    pi, papers = pd.factorize(ap.paper_id)
    graph = coo_matrix((np.ones(len(ap)), (ai, pi+len(authors))), shape=(len(authors)+len(papers),)*2).tocsr()
    _, labels = connected_components(graph, directed=False)
    pairs = ap[['paper_id']+AY].assign(audit_component=labels[ai])
    author_map = pairs[['author_entity_id','audit_component']].drop_duplicates()
    annual = panel.merge(author_map, on='author_entity_id', validate='many_to_one')
    comp = pairs.groupby('audit_component').agg(authors=('author_entity_id','nunique'),papers=('paper_id','nunique'))
    comp['author_years'] = annual.groupby('audit_component').size()
    comp = comp.reset_index().sort_values(['authors','papers'],ascending=False)
    for key in ['authors','papers','author_years']: comp[key+'_share'] = comp[key]/comp[key].sum()
    team = ap.groupby('paper_id').agg(mapped_authors=('author_entity_id','nunique'),year=('year','first'))
    team['author_year_contributions'] = team.mapped_authors
    groups, shared, summaries = [], [], []
    summaries += [dict(scope='all',metric='repeated_authors',value=int(repeats.ge(2).sum()),denominator=len(repeats),unit='authors'),
                  dict(scope='all',metric='author_years_from_repeated_authors',value=int(repeats[repeats.ge(2)].sum()),denominator=len(panel),unit='author-years'),
                  dict(scope='all',metric='multi_author_publications',value=int(team.mapped_authors.gt(1).sum()),denominator=len(team),unit='publications')]
    for scope, d in scopes(panel).items():
        n_years = d.groupby('author_entity_id').year.nunique()
        switch = d.groupby('author_entity_id').group.nunique().gt(1)
        for group, g in d.groupby('group'):
            ids = set(g.author_entity_id)
            rep_global = repeats.reindex(list(ids)).ge(2)
            rep_scope = n_years.reindex(list(ids)).ge(2)
            groups.append(dict(scope=scope,group=group,author_year_denominator=len(g),author_denominator=len(ids),
                globally_repeated_authors=int(rep_global.sum()),repeated_within_scope_authors=int(rep_scope.sum()),
                globally_repeated_author_years=int(g.author_entity_id.isin(rep_global[rep_global].index).sum()),
                switching_authors=int(switch.reindex(list(ids)).sum())))
        linked = ap[['paper_id']+AY].merge(d[AY+['group']],on=AY,validate='many_to_one')
        s = linked.groupby('paper_id').agg(groups=('group','nunique'),author_years=('author_entity_id','size'))
        s['both_groups'] = s.groups.gt(1)
        shared.append(s.reset_index().assign(scope=scope))
        summaries.append(dict(scope=scope,metric='publications_in_both_groups',value=int(s.both_groups.sum()),denominator=len(s),unit='publications represented in eligible scope'))
    for key in ['authors','papers','author_years']:
        summaries.append(dict(scope='all',metric='largest_component_'+key,value=int(comp.iloc[0][key]),denominator=int(comp[key].sum()),unit=key))
        summaries.append(dict(scope='all',metric='inverse_squared_size_shares_'+key,value=size_concentration(comp[key]),denominator=np.nan,unit='size concentration diagnostic; NOT effective independent N'))
    distributions=[]
    for scope, d in [('all',comp),('excluding_largest',comp.iloc[1:])]:
        for col in ['authors','papers','author_years']:
            for stat,v in d[col].describe(percentiles=[.5,.9,.95,.99]).items():
                distributions.append(dict(scope=scope,unit=col,statistic=stat,value=v))
    return {'author_repeat_distribution':repeat_dist,'group_repeat_summary':pd.DataFrame(groups),
            'shared_publications':pd.concat(shared,ignore_index=True),'components':comp,
            'component_size_distribution':pd.DataFrame(distributions), 'publication_team_sizes':team.reset_index(),
            'dependence_diagnostics':pd.DataFrame(summaries),'author_component_membership':author_map}


def sampling_audit(archive, final_ids):
    rows, requests, selected_sets, members = [], [], {}, []
    with zipfile.ZipFile(archive) as z:
        prefix = next(n.rsplit('/',1)[0]+'/' for n in z.namelist() if n.endswith('/T10158_2018-2024/download_queries.csv'))
        query = pd.read_csv(io.BytesIO(z.read(prefix+'download_queries.csv')))
        summary = pd.read_csv(io.BytesIO(z.read(prefix+'stratum_summary.csv')))
        for n in [prefix+'download_queries.csv',prefix+'stratum_summary.csv']:
            members.append(dict(member=n,sha256=hashlib.sha256(z.read(n)).hexdigest()))
        for (country,year),g in query.groupby(['country','year']):
            selected_name=f'{prefix}{country}/{year}/selected_work_ids.txt'
            selected={s.strip().rsplit('/',1)[-1] for s in z.read(selected_name).decode('utf-8-sig').splitlines() if s.strip()}
            selected_sets[country,int(year)]=selected
            seen=set(); raw_count=0
            for r in g.itertuples():
                name=prefix+r.sample_file.replace('\\','/')
                data=z.read(name); d=json.loads(data); ids=[x['id'].rsplit('/',1)[-1] for x in d['results']]
                require(len(ids)==r.returned,'请求日志行数不符')
                x=d['meta'].get('x_query',{}); oq=x.get('oqo',{})
                require(str(oq.get('seed'))==str(r.seed),'种子不符')
                new=set(ids)-seen; seen.update(ids);raw_count+=len(ids)
                requests.append(dict(country=country,year=year,member=name,seed=r.seed,returned=len(ids),
                                     new_unique=len(new),requested_sample=oq.get('sample'),request_url=x.get('url'),
                                     response_meta_count=d['meta'].get('count'),member_sha256=hashlib.sha256(data).hexdigest()))
            expected=summary.loc[summary.country.eq(country)&summary.year.eq(year)].iloc[0]
            require(len(selected)==expected.target and raw_count==expected.raw_rows,'分层数量不符')
            require(selected.issubset(seen),'入选记录不在响应中')
            rows.append(dict(country=country,year=year,quota=int(expected.target),selected=len(selected),
                             raw_rows=raw_count,response_unique=len(seen),response_files=len(g),
                             selected_not_in_final=len(selected-final_ids),unselected_response_unique=len(seen-selected),
                             sampling_frame_size=np.nan,inclusion_probability=np.nan))
            members.append(dict(member=selected_name,sha256=hashlib.sha256(z.read(selected_name)).hexdigest()))
    overlaps=[dict(year=y,both_countries=len(selected_sets['CN',y]&selected_sets['US',y])) for y in range(2018,2025)]
    union=set().union(*selected_sets.values())
    require(len(union)==3965 and len(union-final_ids)==20 and final_ids.issubset(union),'正式抽样集合不符')
    return pd.DataFrame(rows),pd.DataFrame(requests),pd.DataFrame(overlaps),members


def inventory():
    records=[]
    for rq,dirname in RUNS.items():
        folder=ROOT/'reports/results'/dirname
        meta_path=folder/('sample_checks.json' if rq=='RQ1' else 'checks.json')
        c=json.loads(meta_path.read_text(encoding='utf-8'))
        records.append(dict(scope=rq,kind='manifest',path=str(meta_path),expected_sha256=sha(meta_path),archived_git=c['git_head']))
        for k,v in c['inputs'].items():
            path=Path(v['path'] if isinstance(v,dict) else v)
            if not path.is_absolute(): path=ROOT/path
            expected=v['sha256'] if isinstance(v,dict) else c['input_sha256'][k]
            records.append(dict(scope=rq,kind='input',path=str(path),expected_sha256=expected,archived_git=c['git_head']))
        for name,expected in c['outputs_sha256'].items():
            records.append(dict(scope=rq,kind='output',path=str(folder/name),expected_sha256=expected,archived_git=c['git_head']))
        for key,file in [('code_sha256',f'scripts/{ {"RQ1":"credit_allocation_sensitivity","RQ2":"fixed_sample_standardization","RQ3":"nih_linkage_coverage_audit"}[rq]}.py')]:
            records.append(dict(scope=rq,kind='code',path=str(ROOT/file),expected_sha256=c[key],archived_git=c['git_head']))
    df=pd.DataFrame(records)
    cache={p:sha(p) for p in df.path.unique()}
    df['actual_sha256']=df.path.map(cache)
    df['passed']=df.expected_sha256.eq(df.actual_sha256)
    require(df.passed.all(),'输入或归档哈希冲突；停止统计分析')
    return df


def formal_recheck(ap, panel):
    from partner_composition import classify
    from paper_closure_checks import summarize
    _, rebuilt=classify(ap)
    compare=panel.merge(rebuilt,on=AY,validate='one_to_one',suffixes=('_official','_rebuilt'))
    require(len(compare)==len(panel),'重建年度数量不符')
    for col in rebuilt.columns.difference(AY):
        a,b=compare[col+'_official'],compare[col+'_rebuilt']
        if pd.api.types.is_numeric_dtype(a): np.testing.assert_allclose(a,b,atol=1e-12,rtol=0)
        else: require(a.eq(b).all(),f'合作历史不符: {col}')
    reference=pd.read_csv(ROOT/'reports/results/PAPER_RAW_ABSOLUTE_20261005/comparison.csv')
    compared=[]; influence=[]
    for scenario,g in reference.groupby('scenario',sort=False):
        parts=scenario.split('/');mode=parts[-1]
        if parts[0]=='partners':
            d=panel.loc[panel.eligible & panel.has_prior_coauthor & panel.pattern.isin(['mixed','new_only'])].copy()
            d['exposed']=d.pattern.eq('mixed'); band='team_band' if mode.endswith('coarse') else mode.split('_')[-1]
        else:
            d=panel.copy();d['exposed']=d['has_'+parts[2]+'_project'];band=mode.split('_')[-1]
        if mode.startswith('one_'):d=d.loc[d.papers.eq(1)]
        result,_,retained=summarize(d,['year',band],scenario)
        cols=[c for c in reference.columns if c not in ['scenario','metric']]
        got=result.set_index('metric').loc[g.metric,cols].to_numpy(float)
        wanted=g.set_index('metric').loc[g.metric,cols].to_numpy(float)
        np.testing.assert_allclose(got,wanted,atol=1e-12,rtol=0)
        compared.append(dict(scenario=scenario,metric_rows=len(g),max_abs_error=float(np.abs(got-wanted).max()),passed=True))
        # 显式记录权重；无需重抽样或删人，即可诊断每篇论文和每个分量的贡献。
        counts=retained.groupby(['year',band,'exposed'],observed=True).size().unstack('exposed')
        counts['w']=counts.sum(axis=1)/len(retained)
        q=retained.merge(counts.rename(columns={True:'ne',False:'nu'}).reset_index(),on=['year',band],validate='many_to_one')
        q['weight']=record_weights(q)
        q['signed_weight']=q.weight*np.where(q.exposed,1,-1)
        component=q.groupby(['component','exposed']).weight.sum().unstack('exposed',fill_value=0)
        joined=ap.merge(q[AY+['signed_weight','weight','paper_count','exposed']],on=AY,validate='many_to_one')
        joined['credit_contribution']=joined.rank_score*joined.signed_weight
        pc=joined.groupby('paper_id').credit_contribution.sum()
        np.testing.assert_allclose(pc.sum(),result.set_index('metric').loc['rank_score','difference'],atol=1e-12,rtol=0)
        influence.append(dict(scenario=scenario,retained_rows=len(q),retained_components=q.component.nunique(),
            largest_component_row_share=q.component.value_counts().max()/len(q),
            max_component_exposed_weight=component[True].max(),max_component_unexposed_weight=component[False].max(),
            max_abs_paper_signed_credit_contribution=pc.abs().max(),sum_abs_paper_signed_credit_contribution=pc.abs().sum(),
            signed_credit_difference=pc.sum(),shared_papers=int(joined.groupby('paper_id').exposed.nunique().eq(2).sum()),
            represented_papers=joined.paper_id.nunique()))
    return pd.DataFrame(compared),pd.DataFrame(influence)


def reproduce(output):
    rows=[]
    scripts={'RQ1':'credit_allocation_sensitivity.py','RQ2':'fixed_sample_standardization.py','RQ3':'nih_linkage_coverage_audit.py'}
    for rq,script in scripts.items():
        dest=output/'reproductions'/rq
        command=[sys.executable,'-X','utf8',str(ROOT/'scripts'/script),'--output-dir',str(dest)]
        p=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        (output/(rq+'_reproduction.log')).write_text(p.stdout+'\n'+p.stderr,encoding='utf-8')
        require(p.returncode==0,rq+' 复跑失败，见日志')
        original=ROOT/'reports/results'/RUNS[rq]
        for f in sorted(dest.iterdir()):
            if f.suffix not in ['.csv','.parquet']:continue
            old=original/f.name
            require(old.exists(),'归档缺少 '+str(old))
            read=pd.read_parquet if f.suffix=='.parquet' else pd.read_csv
            a,b=read(old),read(f)
            pd.testing.assert_frame_equal(a,b,check_exact=False,rtol=0,atol=1e-12)
            rows.append(dict(scope=rq,file=f.name,rows=len(a),status='reproduced',byte_identical=sha(old)==sha(f)))
    return pd.DataFrame(rows)


def figure_check():
    base=ROOT/'reports/figures'; ref=ROOT/'reports/results/PAPER_RAW_ABSOLUTE_20261005'
    paths=[base/'SAMPLE_FLOW_20261016/source_counts.json',base/'RESULTS_20261020/Fig2_source.csv',
           base/'PARTNER_FIG3_20261025/Fig3_source.csv',base/'NIH_FIG4_20261109/source_data.csv']
    rows=[]
    for i,p in enumerate(paths,1):
        if i==1:
            official=json.loads((ref/'checks.json').read_text(encoding='utf-8'))
            require(all(official[k]==v for k,v in json.loads(p.read_text()).items()),'Fig1源数据冲突')
            n=7
        else:
            a=pd.read_csv(p);b=pd.read_csv(ref/('concentration.csv' if i==2 else 'comparison.csv'))
            keys=['year','method'] if i==2 else ['scenario','metric']
            b=b.set_index(keys).loc[pd.MultiIndex.from_frame(a[keys])].reset_index()
            pd.testing.assert_frame_equal(a,b[a.columns],check_exact=False,atol=1e-12,rtol=0)
            n=len(a)
        rows.append(dict(figure=f'Fig{i}',source=str(p),source_sha256=sha(p),checked_rows=n,
                         status='source_table_verified',limit='不检查或修改Word嵌图；其他旧图副本不代表正式版本'))
    return pd.DataFrame(rows)


def run(output):
    output=Path(output)
    if output.exists():raise FileExistsError('拒绝覆盖已有审计目录')
    inv=inventory()  # 版本门禁；任何冲突在新分析前中止
    panel=pd.read_parquet(ROOT/'work/PAPER_RAW_ABSOLUTE_20261005/analysis_author_year.parquet')
    meta=json.loads((ROOT/'reports/results/PAPER_RAW_ABSOLUTE_20261005/checks.json').read_text(encoding='utf-8'))
    require(meta['scoring_basis']==BASIS,'计分版本不符')
    ap=pd.read_parquet(ROOT/'work/RAW_ABSOLUTE_SCORES_20261005/author_paper_scores.parquet').query("view=='full'")
    ap=ap.loc[~ap.paper_id.isin(meta['removed_papers'])].copy()
    require((ap.paper_id.nunique(),ap.author_entity_id.nunique(),len(ap),len(panel))==(3945,26781,36545,33051),'正式样本不符')
    require(set(panel.year)==set(range(2018,2025)),'正式年份不符')
    diag=diagnose(ap,panel)
    require(len(diag['components'])==1196,'分量数不符')
    require(tuple(diag['components'].iloc[0][['authors','papers']])==(18369,2497),'最大分量不符')
    formal,influence=formal_recheck(ap,panel)
    sampling,requests,overlap,members=sampling_audit(Path(meta['source_archive']),set(ap.paper_id))
    figs=figure_check()
    output.mkdir(parents=True,exist_ok=False)
    frames=diag|{'input_inventory':inv,'formal_comparison_reproduction':formal,'comparison_dependence':influence,
                 'sampling_strata':sampling,'sampling_requests':requests,'sampling_country_overlap':overlap,'figure_source_checks':figs}
    for name,d in frames.items():d.to_csv(output/(name+'.csv'),index=False,encoding='utf-8-sig')
    rep=reproduce(output);rep.to_csv(output/'reproduction_checks.csv',index=False)
    test_files=['tests/test_final_inference_closure_audit.py','tests/test_fixed_sample_standardization.py',
                'tests/test_credit_allocation_sensitivity.py','tests/test_nih_linkage_coverage_audit.py']
    command=[sys.executable,'-m','pytest',*test_files,'-q']
    p=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
    (output/'tests.log').write_text(p.stdout+'\n'+p.stderr,encoding='utf-8')
    require(p.returncode==0,'测试失败')
    require(all(sha(path)==h for path,h in zip(inv.path,inv.actual_sha256)),'输入在核验中改变')
    checks=dict(git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        analysis_version='final_inference_closure_v1',scoring_basis=BASIS,
        official_counts={'papers':3945,'authors':26781,'author_paper_pairs':36545,'author_years':33051},
        inputs=inv.to_dict('records'),archive_members=members,code_sha256=sha(__file__),
        tests={'command':command,'returncode':p.returncode,'output':p.stdout,'test_file_sha256':{f:sha(ROOT/f) for f in test_files}},
        reproduction_status='all three supplemental data outputs and 72 formal comparison rows reproduced',
        old_inputs_unchanged=True,simulation_performed=False,
        simulation_reason='No candidate meets the target, sampling and crossed-dependence gates for these actual estimands; no synthetic coverage claim is made.',
        unresolved=['NIH raw source evidence and upstream normalization/aggregation unavailable',
                    'Per-stratum historical population frames and joint inclusion probabilities unavailable',
                    'Word embedded figure versions not audited; source tables only',
                    'Observed components do not prove independence across components'],
        output_sha256={str(f.relative_to(output)):sha(f) for f in output.rglob('*') if f.is_file()})
    (output/'checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':'quantitative_audit_passed','output':str(output),'tests':p.stdout},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    run(parser.parse_args().output_dir)
