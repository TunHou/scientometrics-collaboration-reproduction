"""新旧伙伴论文构成：冻结年前历史、焦点作者视角、仅描述不推断因果。"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = ['old_only', 'new_only', 'mixed', 'solo']
PATTERNS = ['mixed', 'separate', 'old_only', 'new_only', 'solo']
LABELS = {'old_only':'仅旧伙伴', 'new_only':'仅新观察伙伴', 'mixed':'新旧同篇混合',
          'solo':'独著', 'separate':'新旧分篇合作'}
BANDS = ['<=10', '(10,20]', '>20']
KEYS = ['author_entity_id', 'year']


def classify(mapping):
    m = mapping[['paper_id', 'year', 'author_entity_id']].drop_duplicates().copy()
    if m.empty or m.isna().any().any():
        raise ValueError('映射为空或键/年份缺失')
    if not m.year.between(2018,2024).all() or m.year.mod(1).ne(0).any():
        raise ValueError('年份必须为2018—2024的整数')
    if m.groupby('paper_id').year.nunique().gt(1).any():
        raise ValueError('同篇论文存在冲突年份')
    m['year'] = m.year.astype(int)
    history = defaultdict(set)
    seen = set()
    rows, annual = [], []
    for year, g in m.groupby('year', sort=True):
        current = defaultdict(set)
        year_rows = []
        for paper, team in g.groupby('paper_id', sort=True):
            members = set(team.author_entity_id)
            for a in sorted(members):
                peers = members - {a}
                old = peers & history[a]
                new = peers - history[a]
                cat = 'solo' if not peers else ('mixed' if old and new else ('old_only' if old else 'new_only'))
                year_rows.append(dict(paper_id=paper, year=year, author_entity_id=a,
                    category=cat, team_size=len(members), fraction=1/len(members),
                    eligible=a in seen, has_prior_coauthor=bool(history[a]),
                    old_partner_count=len(old), new_partner_count=len(new)))
                current[a].update(peers)
        yr = pd.DataFrame(year_rows)
        for a, ag in yr.groupby('author_entity_id', sort=True):
            counts = ag.category.value_counts().reindex(CATEGORIES, fill_value=0).to_dict()
            pattern = ('mixed' if counts['mixed'] else ('separate' if counts['old_only'] and counts['new_only']
                       else ('old_only' if counts['old_only'] else ('new_only' if counts['new_only'] else 'solo'))))
            annual.append(dict(author_entity_id=a,year=year,papers=len(ag),fractional_papers=ag.fraction.sum(),
                mean_team_size=ag.team_size.mean(),eligible=a in seen,has_prior_coauthor=bool(history[a]),
                pattern=pattern,old_partners=len(current[a]&history[a]),new_partners=len(current[a]-history[a]),**counts))
        rows.extend(year_rows)
        for a, peers in current.items(): history[a].update(peers)
        seen.update(current)
    records, ay = pd.DataFrame(rows), pd.DataFrame(annual)
    ay['team_band'] = pd.cut(ay.mean_team_size,[0,10,20,np.inf],labels=BANDS).astype(str)
    if not np.allclose(records.groupby('paper_id').fraction.sum(),1):
        raise ValueError('完整作者份额不守恒')
    if not ay[CATEGORIES].sum(axis=1).eq(ay.papers).all():
        raise ValueError('论文类别数量不守恒')
    return records, ay


def summarize(records, annual, membership):
    n = membership[KEYS+['view']].copy()
    if n.isna().any().any() or n.duplicated(KEYS+['view']).any():
        raise ValueError('年度成员键重复或缺失')
    expected = set(map(tuple,annual[KEYS].to_numpy()))
    full = set(map(tuple,n[n.view.eq('full')][KEYS].to_numpy()))
    if expected != full or not set(map(tuple,n[KEYS].to_numpy())).issubset(expected):
        raise ValueError('未知或缺失的作者年度成员键')
    composition, comparisons, coverage = [], [], []
    for scope, view in [('full','full'),('risk_excluded','conservative')]:
        keep = n[n.view.eq(view)][KEYS]
        a = annual.merge(keep,on=KEYS,validate='one_to_one')
        r = records.merge(keep,on=KEYS,validate='many_to_one')
        for year in range(2019,2025):
            all_a = a[a.year.eq(year)]
            aa = all_a[all_a.eligible]
            rr = r[r.year.eq(year)&r.eligible]
            coverage.append(dict(scope=scope,year=year,active_authors=len(all_a),eligible_authors=len(aa),
                first_observed_excluded=int((~all_a.eligible).sum()),prior_coauthor_authors=int(aa.has_prior_coauthor.sum()),
                records=len(rr),unique_papers=rr.paper_id.nunique(),fraction=rr.fraction.sum()))
            for cat in CATEGORIES:
                d=rr[rr.category.eq(cat)]
                composition.append(dict(scope=scope,year=year,category=cat,records=len(d),fraction=d.fraction.sum(),
                    record_share=len(d)/len(rr) if len(rr) else np.nan,
                    fraction_share=d.fraction.sum()/rr.fraction.sum() if len(rr) else np.nan))
            for band in BANDS:
                for prior in [True,False]:
                    for pattern in PATTERNS:
                        d=aa[aa.team_band.eq(band)&aa.has_prior_coauthor.eq(prior)&aa.pattern.eq(pattern)]
                        enough=len(d)>=20
                        comparisons.append(dict(scope=scope,year=year,team_band=band,has_prior_coauthor=prior,pattern=pattern,
                            n=len(d),unique_authors=d.author_entity_id.nunique(),display_output=enough,
                            mean_papers=d.papers.mean() if enough else np.nan,
                            median_papers=d.papers.median() if enough else np.nan,
                            mean_fraction=d.fractional_papers.mean() if enough else np.nan,
                            median_fraction=d.fractional_papers.median() if enough else np.nan))
    return pd.DataFrame(composition),pd.DataFrame(comparisons),pd.DataFrame(coverage)


def figures(composition, comparisons, coverage, out, score_label='均分论文份额'):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    colors=['#0072B2','#D55E00','#009E73','#666666']
    with plt.rc_context({'font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],
                         'axes.unicode_minus':False,'pdf.fonttype':42,'font.size':9,
                         'axes.spines.top':False,'axes.spines.right':False}):
        fig,axs=plt.subplots(2,2,figsize=(12,8),layout='constrained')
        for i,(scope,label) in enumerate([('full','完整焦点作者'),('risk_excluded','剔除风险焦点作者')]):
            cov=coverage[coverage.scope.eq(scope)].set_index('year')
            for j,(field,title) in enumerate([('record_share','作者—论文记录构成'),('fraction_share',f'{score_label}构成')]):
                ax=axs[i,j]; bottom=np.zeros(6)
                for cat,color,hatch in zip(CATEGORIES,colors,['','//','..','xx']):
                    d=composition[composition.scope.eq(scope)&composition.category.eq(cat)].set_index('year').reindex(range(2019,2025))
                    vals=d[field].to_numpy()*100
                    ax.bar(range(6),vals,bottom=bottom,color=color,label=LABELS[cat],hatch=hatch,edgecolor='white',linewidth=.5)
                    bottom+=np.nan_to_num(vals)
                ax.set(ylim=(0,100),ylabel='占纳入样本的百分比',title=f'{label}：{title}',xticks=range(6))
                ax.set_xticklabels([f'{y}\n{int(cov.loc[y,"eligible_authors"])}人\n{int(cov.loc[y,"records"])}记录' for y in range(2019,2025)])
        handles,labels=axs[0,0].get_legend_handles_labels()
        fig.legend(handles,labels,loc='outside upper center',ncol=4)
        for ext in ['png','pdf']: fig.savefig(out/f'01_composition.{ext}',dpi=200,facecolor='white')
        plt.close(fig)
        fig,axs=plt.subplots(2,3,figsize=(13,7),layout='constrained',sharey='row')
        pattern_colors=['#009E73','#CC79A7','#0072B2','#D55E00','#666666']
        for col,band in enumerate(BANDS):
            for row,field in enumerate(['mean_papers','mean_fraction']):
                ax=axs[row,col]
                for pattern,color,marker in zip(PATTERNS,pattern_colors,['o','s','^','D','x']):
                    d=comparisons[comparisons.scope.eq('full')&comparisons.has_prior_coauthor&comparisons.team_band.eq(band)&comparisons.pattern.eq(pattern)]
                    ax.plot(d.year,d[field],marker=marker,color=color,label=LABELS[pattern])
                ax.set(title=f'平均团队人数 {band}',xlabel='年份',ylabel='参与论文数均值' if row==0 else f'{score_label}均值',ylim=(0,None))
                if not comparisons.loc[(comparisons.scope.eq('full'))&comparisons.has_prior_coauthor&comparisons.team_band.eq(band),'display_output'].any():
                    ax.text(.5,.5,'没有人数达到20的组',ha='center',transform=ax.transAxes)
        for row,field in enumerate(['mean_papers','mean_fraction']):
            visible=comparisons.loc[comparisons.scope.eq('full')&comparisons.has_prior_coauthor,field].dropna()
            axs[row,0].set_ylim(0, float(visible.max())*1.08 if len(visible) else 1)
        handles,labels=axs[0,0].get_legend_handles_labels()
        fig.legend(handles,labels,loc='outside lower center',ncol=5)
        fig.suptitle('辅助描述：完整焦点作者且有既往合作者；每组不足20人留空\n同年组合与产出有构造依赖，不能据此排名合作策略；组人数见附表',fontsize=10)
        for ext in ['png','pdf']: fig.savefig(out/f'02_output_by_pattern.{ext}',dpi=200,facecolor='white')
        plt.close(fig)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir',type=Path,default=ROOT/'work/AUTHOR_PAPER_DYNAMICS_20260915')
    parser.add_argument('--output-dir',type=Path,required=True)
    args=parser.parse_args()
    if args.output_dir.exists(): raise ValueError('输出目录已存在，请使用新目录')
    mapping=pd.read_parquet(args.input_dir/'paper_author_year.parquet')
    membership=pd.read_parquet(args.input_dir/'author_year.parquet')
    r,a=classify(mapping[mapping.view.eq('full')])
    c,t,cov=summarize(r,a,membership)
    # Independently reconcile corrected annual output with the previous stage.
    prior=membership[membership.view.eq('full')][KEYS+['papers']]
    check=a.merge(prior,on=KEYS,validate='one_to_one',suffixes=('','_prior'))
    if len(check)!=len(a) or check.papers.ne(check.papers_prior).any(): raise ValueError('前轮年度论文数对不上')
    out=args.output_dir; out.mkdir(parents=True)
    r.to_parquet(out/'author_paper_categories.parquet',index=False)
    a.to_parquet(out/'author_year_patterns.parquet',index=False)
    for name,table in [('composition',c),('comparison',t),('coverage',cov)]:
        table.to_csv(out/f'{name}.csv',index=False,encoding='utf-8-sig')
    info=dict(input_dir=str(args.input_dir),input_papers=r.paper_id.nunique(),input_authors=r.author_entity_id.nunique(),
              eligible_unique_authors=a.loc[a.eligible,'author_entity_id'].nunique(),eligible_author_years=int(a.eligible.sum()),
              classified_records=len(r),eligible_records=int(r.eligible.sum()),annual_output_mismatches=0,
              interpretation='sample_descriptive_not_causal',risk_rule='exclude_focal_author_year_only_keep_full_teams')
    (out/'checks.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    figures(c,t,cov,out)
    print(json.dumps(info,ensure_ascii=False))
    print(cov.to_string(index=False))
    print(c[c.scope.eq('full')].to_string(index=False))


if __name__=='__main__': main()
