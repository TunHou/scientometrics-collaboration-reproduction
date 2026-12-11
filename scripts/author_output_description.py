"""论文—作者首轮描述：年度集中度、合作范围与原始团队规模。"""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]


def concentration(values):
    x=np.sort(np.asarray(values,dtype=float))
    if not len(x) or (x<0).any() or not np.isfinite(x).all() or x.sum()<=0:
        raise ValueError('集中度需要非负有限值且总量大于零')
    k=int(np.ceil(len(x)*.1))
    gini=float(2*np.dot(np.arange(1,len(x)+1),x)/(len(x)*x.sum())-(len(x)+1)/len(x))
    return float(x[-k:].sum()/x.sum()),gini,k


def prepare_panel(edges,papers,network):
    missing_work_ids=int(papers.work_id.isna().sum())
    papers=papers[papers.work_id.notna()].copy()
    if papers.work_id.duplicated().any() or network.duplicated(['author_entity_id','year','view']).any():
        raise ValueError('论文键或网络年度键重复')
    if edges[['paper_id','author_entity_id']].isna().any().any():
        raise ValueError('论文作者键缺失')
    unique=edges[['paper_id','author_entity_id']].drop_duplicates()
    info={'unkeyed_source_work_rows_not_joined':missing_work_ids,'source_signature_rows':len(edges),'duplicate_author_paper_rows':len(edges)-len(unique),
          'unique_papers':unique.paper_id.nunique(),'unique_authors':unique.author_entity_id.nunique()}
    joined=unique.merge(papers[['work_id','publication_year']],left_on='paper_id',right_on='work_id',how='left',validate='many_to_one')
    if joined.publication_year.isna().any() or not joined.publication_year.between(2018,2024).all():
        raise ValueError('论文年份缺失或超出2018—2024；先明确范围')
    joined['team_size']=joined.groupby('paper_id').author_entity_id.transform('size')
    joined['fraction']=1/joined.team_size
    author=joined.groupby(['author_entity_id','publication_year'],as_index=False).agg(
        source_papers=('paper_id','size'),fractional_papers=('fraction','sum'),
        mean_team_size=('team_size','mean'),max_team_size=('team_size','max'))
    author=author.rename(columns={'publication_year':'year'})
    panel=network.merge(author,on=['author_entity_id','year'],how='outer',indicator=True,validate='many_to_one')
    if panel['_merge'].ne('both').any():
        raise ValueError('网络和论文作者年度覆盖不一致')
    info['delivered_paper_count_mismatch_rows']=int(panel.paper_count.ne(panel.source_papers).sum())
    panel=panel.rename(columns={'paper_count':'delivered_paper_count','degree':'delivered_degree'})
    degrees={}
    for view,g in panel.groupby('view'):
        retained=joined.merge(g[['author_entity_id','year']],left_on=['author_entity_id','publication_year'],
                              right_on=['author_entity_id','year'],validate='many_to_one')
        neighbors={(a,int(y)):set() for a,y in zip(g.author_entity_id,g.year)}
        for (year,paper),team in retained.groupby(['year','paper_id']):
            members=set(team.author_entity_id)
            for a in members: neighbors[(a,int(year))].update(members-{a})
        degrees.update({(view,a,y):len(v) for (a,y),v in neighbors.items()})
    panel['degree']=[degrees[(r.view,r.author_entity_id,int(r.year))] for r in panel.itertuples()]
    info['delivered_degree_mismatch_rows']=int(panel.degree.ne(panel.delivered_degree).sum())
    panel=panel.drop(columns='_merge')
    full=panel[panel['view'].eq('full')]
    if not np.isclose(full.fractional_papers.sum(),unique.paper_id.nunique()):
        raise ValueError('完整视图份额不守恒')
    panel['output_group']=np.where(panel.source_papers.ge(2),'当年≥2篇','当年1篇')
    panel['team_band']=pd.cut(panel.mean_team_size,[0,5,10,20,np.inf],labels=['≤5','(5,10]','(10,20]','>20'])
    info['year_papers']={str(int(y)):int(g.paper_id.nunique()) for y,g in joined.groupby('publication_year')}
    info['year_paper_team_median']={str(int(y)):float(g.drop_duplicates('paper_id').team_size.median()) for y,g in joined.groupby('publication_year')}
    return panel,info


def describe(panel,info):
    annual=[]
    for (view,year),g in panel.groupby(['view','year']):
        frac,fgini,k=concentration(g.fractional_papers)
        whole,wgini,_=concentration(g.source_papers)
        annual.append(dict(view=view,year=int(year),active_authors=len(g),
            source_papers=info['year_papers'][str(int(year))],
            fractional_mass=g.fractional_papers.sum(),top10_fractional_share=frac,
            fractional_gini=fgini,top10_participation_share=whole,participation_gini=wgini,
            top10_count=k,one_paper_share=g.source_papers.eq(1).mean(),
            rho_papers_degree=g.source_papers.rank().corr(g.degree.rank()),
            rho_team_degree=g.mean_team_size.rank().corr(g.degree.rank())))
    annual=pd.DataFrame(annual)
    groups=panel.groupby(['view','year','output_group'],observed=True).agg(
        n=('author_entity_id','size'),median_degree=('degree','median'),
        median_team=('mean_team_size','median')).reset_index()
    strata=panel.groupby(['view','year','team_band','output_group'],observed=True).agg(
        n=('author_entity_id','size'),median_degree=('degree','median')).reset_index()
    return annual,groups,strata


def figures(annual,groups,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    styles=[('full','完整','#0072B2','o','-'),('conservative','保守','#D55E00','s','--')]
    with plt.rc_context({'font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],
                        'axes.unicode_minus':False,'pdf.fonttype':42,'font.size':10,
                        'axes.spines.top':False,'axes.spines.right':False}):
        fig,axs=plt.subplots(1,2,figsize=(11,4.2),layout='constrained')
        f=annual[annual['view'].eq('full')]
        axs[0].plot(f.year,f.source_papers,'o-',color='#0072B2',label='原论文集')
        axs[0].set(title='本批论文数量',ylabel='篇')
        for view,label,color,marker,line in styles:
            d=annual[annual['view'].eq(view)]
            axs[1].plot(d.year,d.active_authors,color=color,marker=marker,ls=line,label=label)
        axs[1].set(title='当年有论文的候选作者',ylabel='人')
        for ax in axs: ax.set(xlabel='年份',ylim=(0,None));ax.legend()
        fig.suptitle('样本覆盖变化，不代表整个领域增长')
        for ext in ['png','pdf']: fig.savefig(out/f'01_annual_scale.{ext}',dpi=200,facecolor='white')
        plt.close(fig)
        fig,axs=plt.subplots(1,2,figsize=(11,4.2),layout='constrained')
        for view,label,color,marker,line in styles:
            d=annual[annual['view'].eq(view)]
            axs[0].plot(d.year,100*d.top10_fractional_share,color=color,marker=marker,ls=line,label=label)
            axs[1].plot(d.year,d.fractional_gini,color=color,marker=marker,ls=line,label=label)
        axs[0].set(title='前10%作者占论文份额',ylabel='占本视图保留份额的百分比',ylim=(0,100))
        axs[1].set(title='论文份额的基尼系数',ylabel='0=均等，越大越集中',ylim=(0,1))
        for ax in axs: ax.set(xlabel='年份');ax.legend()
        fig.suptitle('每篇论文按完整作者人数均分；仅比较当年活跃作者')
        for ext in ['png','pdf']: fig.savefig(out/f'02_concentration.{ext}',dpi=200,facecolor='white')
        plt.close(fig)
        fig,axs=plt.subplots(1,2,figsize=(11,4.6),layout='constrained')
        for view,label,color,marker,line in styles:
            for group,mark in [('当年1篇','o'),('当年≥2篇','^')]:
                d=groups[groups['view'].eq(view)&groups.output_group.eq(group)]
                for ax,field in zip(axs,['median_degree','median_team']):
                    style=('-' if group=='当年≥2篇' else ':') if view=='full' else ('--' if group=='当年≥2篇' else '-.')
                    ax.plot(d.year,d[field],color=color,marker=mark,ls=style,markerfacecolor=color if view=='full' else 'white',
                            label=f'{label}：{group}',alpha=1 if view=='full' else .8)
        axs[0].set(title='不同参与产出组的合作范围',ylabel='当年合作者数量中位数')
        axs[1].set(title='不同参与产出组的团队规模',ylabel='作者平均论文团队人数的组内中位数')
        for ax in axs: ax.set(xlabel='年份',ylim=(0,None));ax.legend(fontsize=8)
        fig.suptitle('同年描述性比较；多篇组不是固定前10%，不是因果效应')
        for ext in ['png','pdf']: fig.savefig(out/f'03_output_network_team.{ext}',dpi=200,facecolor='white')
        plt.close(fig)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir',type=Path,required=True)
    args=p.parse_args()
    if args.output_dir.exists(): raise ValueError('请使用新的输出目录')
    netdir=ROOT/'work/imported/collaborator-network-v1-20260901'
    panel,info=prepare_panel(pd.read_parquet(netdir/'paper_author_institution.parquet'),
        pd.read_parquet(ROOT/'data/processed/20260810T083824Z/works.parquet'),
        pd.read_parquet(netdir/'author_year_network_metrics.parquet'))
    annual,groups,strata=describe(panel,info)
    out=args.output_dir;out.mkdir(parents=True)
    panel.to_parquet(out/'author_year_source.parquet',index=False)
    for name,data in [('annual_summary',annual),('output_groups',groups),('team_strata',strata)]:
        data.to_csv(out/f'{name}.csv',index=False,encoding='utf-8-sig')
    (out/'quality_checks.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    figures(annual,groups,out)
    print(json.dumps(info,ensure_ascii=False))
    print(annual.to_string(index=False))
    print(groups.to_string(index=False))


if __name__=='__main__': main()
