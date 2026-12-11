"""RQ3 NIH 论文项目关联只读审计，不修改正式标签。"""
import argparse
import hashlib
import io
import itertools
import json
import platform
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from .paper_closure_checks import summarize
else:
    from paper_closure_checks import summarize

ROOT = Path(__file__).resolve().parents[1]
BASIS = 'raw_absolute_position_full_byline_denominator_v2'
PAIR = ['paper_id','core_project_num']
TRIPLE = PAIR+['fiscal_year']
AY = ['author_entity_id','year']
WINDOWS = {'same_year':0,'within_1_year':1}
SOURCES = ['PubMed_GrantList','Crossref_funding_acknowledgement','NIH_RePORTER_publication_link']


def require(condition,message):
    if not condition:
        raise ValueError(message)


def equal(actual,expected,message):
    require(np.allclose(actual,expected,atol=1e-12,rtol=0),message)


def recover_links(full, unresolved):
    columns=['paper_id','publication_year','nih_identifier_key','normalized_project_id',
             'nih_id_status','reporter_query_mode','sources','evidence_row_count','raw_project_ids']
    rows=[]
    for frame in [full,unresolved]:
        require(set(columns).issubset(frame.columns),'合并证据字段缺失')
        rows.append(frame[columns].copy())
    all_rows=pd.concat(rows,ignore_index=True)
    key=['paper_id','nih_identifier_key']
    require(not all_rows[key].isna().any().any(),'证据身份键缺失')
    require(all_rows.groupby(key,dropna=False)[columns[1:]].nunique(dropna=False).le(1).all().all(),
            '同一合并证据在年度展开行中字段冲突')
    links=all_rows.drop_duplicates(key).sort_values(key).reset_index(drop=True)
    links['evidence_row_count']=pd.to_numeric(links.evidence_row_count,errors='raise')
    require(links.evidence_row_count.ge(1).all(),'归档证据计数无效')
    # 只复用已经接纳的规范化值及模式；不编写新的项目号规范化规则。
    links['exact_core_scope']=links.reporter_query_mode.eq('exact_core') & links.nih_id_status.eq('full_core_project') & links.normalized_project_id.fillna('').ne('')
    return links


def evaluate_rows(rows):
    d=rows.copy(deep=True)
    numeric=['fiscal_year','publication_year','annual_award_amount','parent_application_count',
             'parent_applications_with_amount','parent_applications_missing_amount','subproject_record_count']
    required=TRIPLE+numeric+['normalized_project_id','nih_id_status','reporter_query_mode','amount_status']
    require(set(required).issubset(d.columns),'项目年度必要字段缺失')
    require(not d[TRIPLE].isna().any().any() and not d.duplicated(TRIPLE).any(),'论文项目年度键缺失或重复')
    for col in numeric:
        d[col]=pd.to_numeric(d[col],errors='raise')
        present=d[col].dropna()
        require(np.isfinite(present).all(),'项目年度存在非有限数值')
        if col!='annual_award_amount':
            require(d[col].notna().all() and d[col].mod(1).eq(0).all(),'项目年度必要整数无效')
    require(d[numeric[3:]].ge(0).all().all(),'申请数量不能为负')
    require((d.parent_applications_with_amount+d.parent_applications_missing_amount).eq(d.parent_application_count).all(),'父级申请金额计数不守恒')
    d['exact_core_scope']=d.reporter_query_mode.eq('exact_core') & d.nih_id_status.eq('full_core_project') & d.normalized_project_id.fillna('').ne('')
    d['exact_match']=d.exact_core_scope & d.normalized_project_id.eq(d.core_project_num)
    d['non_amount_eligible']=d.exact_match & d.fiscal_year.between(2018,2024) & d.parent_application_count.gt(0)
    d['amount_complete']=d.amount_status.eq('complete') & d.annual_award_amount.notna()
    d['formal_eligible']=d.non_amount_eligible & d.amount_complete
    d['amount_only_excluded']=d.non_amount_eligible & ~d.amount_complete
    for name,gap in WINDOWS.items():
        d['window_'+name]=(d.publication_year-d.fiscal_year).abs().le(gap)
    return d.sort_values(TRIPLE).reset_index(drop=True)


def make_labels(rows, authors, window, relax):
    require(window in WINDOWS,'未知时间窗')
    keys=['paper_id','author_entity_id']
    require(set(keys+['year']).issubset(authors.columns) and not authors[keys+['year']].isna().any().any(),'作者论文字段缺失')
    require(not authors.duplicated(keys).any(),'作者论文键重复')
    require(authors.groupby('paper_id').year.nunique().eq(1).all(),'同篇年份冲突')
    require(set(rows.paper_id).issubset(set(authors.paper_id)),'关联论文不在固定论文集合中')
    joined=rows[['paper_id','publication_year']].drop_duplicates().merge(authors[['paper_id','year']].drop_duplicates(),on='paper_id',validate='one_to_one')
    require(joined.publication_year.eq(joined.year).all(),'论文发表年份不一致')
    eligible=rows.non_amount_eligible if relax else rows.formal_eligible
    matched=rows.loc[eligible & rows['window_'+window]]
    paper=authors[['paper_id','year']].drop_duplicates().sort_values('paper_id').reset_index(drop=True)
    paper['linked']=paper.paper_id.isin(set(matched.paper_id))
    ap=authors.merge(paper[['paper_id','linked']],on='paper_id',validate='many_to_one')
    annual=ap.groupby(AY,as_index=False).linked.max().sort_values(AY).reset_index(drop=True)
    return paper,annual


def transitions(formal, diagnostic, keys):
    for d in [formal,diagnostic]:
        require(not d.duplicated(keys).any() and d.linked.notna().all() and d.linked.isin([True,False]).all(),'标签键或布尔值无效')
    joined=formal[keys+['linked']].merge(diagnostic[keys+['linked']],on=keys,how='outer',indicator=True,validate='one_to_one',suffixes=('_formal','_diagnostic'))
    require(joined['_merge'].eq('both').all(),'正式与诊断样本不一致')
    require(not (joined.linked_formal & ~joined.linked_diagnostic).any(),'放宽条件出现1到0，标签实现不一致')
    return pd.DataFrame([dict(formal=int(f),diagnostic=int(d),count=int((joined.linked_formal.eq(f)&joined.linked_diagnostic.eq(d)).sum()),
        denominator=len(joined),fraction=float((joined.linked_formal.eq(f)&joined.linked_diagnostic.eq(d)).mean()))
        for f,d in itertools.product([False,True],repeat=2)])


def baseline(panel,reference):
    require(not panel.duplicated(AY).any(),'最终年度键重复')
    outputs=[]
    for window,expected in [('same_year',4489),('within_1_year',4579)]:
        d=panel.copy();d['exposed']=d['has_'+window+'_project']
        require(len(d)==33051 and int(d.exposed.sum())==expected,'正式标签数量不符')
        for mode,col in [('coarse','coarse'),('fine','fine'),('one_fine','fine'),('one_exact','exact')]:
            data=d.loc[d.paper_count.eq(1)] if mode.startswith('one_') else d
            result,_,_=summarize(data,['year',col],f'funding/full/{window}/{mode}')
            for r in result.itertuples(index=False):
                match=reference.loc[reference.scenario.eq(r.scenario)&reference.metric.eq(r.metric)]
                require(len(match)==1,'正式比较归档缺失或重复')
                columns=['input_rows','retained_rows','retained_e','retained_u','retained_authors','layers',
                         'raw_e','raw_u','retained_raw_e','retained_raw_u','standardized_e','standardized_u','difference']
                actual=np.array([getattr(r,c) for c in columns],dtype=float)
                archived=match.iloc[0][columns].to_numpy(dtype=float)
                equal(actual,archived,'正式RQ3比较不一致，停止敏感性分析')
                outputs.append(r._asdict()|dict(max_abs_error=float(np.abs(actual-archived).max()),passed=True))
    return pd.DataFrame(outputs)


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def read_member(z,stem,inventory):
    names=[n for n in z.namelist() if Path(n).name==stem+'.parquet']
    require(len(names)==1,'归档成员缺失或重名: '+stem)
    raw=z.read(names[0]);d=pd.read_parquet(io.BytesIO(raw))
    inventory.append(dict(archive=str(z.filename),member=names[0],rows=len(d),columns=list(d.columns),sha256=hashlib.sha256(raw).hexdigest()))
    return d


def source_tables(links):
    rows=[]
    memberships={s:links.sources.map(lambda v:s in str(v).split(' | ')) for s in SOURCES}
    for source,mask in memberships.items():
        d=links.loc[mask];valid=d.normalized_project_id.fillna('').ne('')
        rows.append(dict(source=source,unit='merged_link_record',records=len(d),
            publications=d.paper_id.nunique(),normalized_pairs=len(d.loc[valid,['paper_id','normalized_project_id']].drop_duplicates()),
            raw_evidence_rows=np.nan,within_source_duplicate_rows=np.nan,
            distinct_saved_raw_identifier_strings=d.raw_project_ids.nunique(),
            denominator=len(links),coverage_fraction=len(d)/len(links),status='raw_source_counts_unresolved'))
    rows.append(dict(source='all_merged_links',unit='merged_link_record',records=len(links),publications=links.paper_id.nunique(),
        normalized_pairs=len(links.loc[links.normalized_project_id.fillna('').ne(''),['paper_id','normalized_project_id']].drop_duplicates()),
        raw_evidence_rows=np.nan,within_source_duplicate_rows=np.nan,denominator=len(links),coverage_fraction=1,
        saved_evidence_row_count_sum=int(links.evidence_row_count.sum()),status='saved_aggregate_not_raw_reverified'))
    overlap=[]
    for left,right in itertools.combinations(SOURCES,2):
        d=links.loc[memberships[left]&memberships[right]]
        overlap.append(dict(left=left,right=right,unit='merged_link_record',count=len(d),
                            publications=d.paper_id.nunique(),denominator=len(links)))
    return pd.DataFrame(rows),pd.DataFrame(overlap)


def describe_comparisons(panel,labels,window):
    outputs=[]
    for kind in ['formal','diagnostic']:
        d=panel.merge(labels[AY+[kind]],on=AY,validate='one_to_one').copy()
        d['exposed']=d[kind]
        for mode,col in [('coarse','coarse'),('one_fine','fine')]:
            data=d.loc[d.paper_count.eq(1)] if mode.startswith('one_') else d
            result,_,_=summarize(data,['year',col],f'funding/full/{window}/{mode}')
            outputs.append(result.loc[result.metric.isin(['paper_count','degree','rank_score'])].assign(window=window,label_definition=kind,condition=mode))
    result=pd.concat(outputs,ignore_index=True)
    f=result.loc[result.label_definition.eq('formal')]
    d=result.loc[result.label_definition.eq('diagnostic')]
    joined=d.merge(f,on=['window','condition','metric'],suffixes=('_diagnostic','_formal'),validate='one_to_one')
    delta=joined[['window','condition','metric']].copy()
    for col in ['retained_rows','retained_e','retained_u','layers','difference']:
        delta[col+'_change']=joined[col+'_diagnostic']-joined[col+'_formal']
    delta['ordering_reversal']=joined.difference_diagnostic*joined.difference_formal<0
    return result,delta


def output_reports(output,counts,source,amount,transitions_table,deltas,unresolved):
    missing=amount.loc[amount.amount_only_excluded]
    lines=[]
    for w in WINDOWS:
        t=transitions_table.loc[transitions_table.window.eq(w)&transitions_table.unit.eq('author_year')]
        gain=int(t.loc[t.formal.eq(0)&t.diagnostic.eq(1),'count'].item())
        linked=int(t.loc[t.formal.eq(1),'count'].sum())
        lines.append(f'- {w}：正式关联 {linked:,} 条作者年度记录，放宽金额限制后新增 {gain} 条；1→0 为 0。')
    all_same=bool(deltas.difference_change.abs().le(1e-12).all())
    impact=('两种窗口、两个指定场景、三个指标的标准化差值均不变。Fig. 4 的原比较无需因这一项金额限制诊断而重算。'
            if all_same else '指定描述性比较有变化，具体差值与排序反转见 comparison_sensitivity.csv 和 comparison_changes.csv；不得把变化单独解释为金额条件的独立效应。')
    report=f'''# RQ3 NIH 论文—项目覆盖与筛选审计

## 结论先说

**金额完整性诊断及正式基准核验已完成；最上游原始证据审计仍为部分完成。**

{chr(10).join(lines)}

{impact}

这只说明“金额完整性这一个条件对本批样本的标签影响”，不能说明 NIH 覆盖完整，也不能把关联作者叫作基金获得者。

## 能核对的证据链

交付包中的展开表与未解决表可以恢复 {counts['merged_links']:,} 条合并证据链接，涉及 {counts['evidence_papers']} 篇正式入选论文。它们不是同等数量的原始来源证据，也不是全部论文的资助全集。

- 归档 `evidence_row_count` 合计 {int(source.loc[source.source.eq('all_merged_links'),'saved_evidence_row_count_sum'].item())}，只是保存的聚合计数，未取得原始行逐条核验。
- 原有 exact_core 范围内 {counts['exact_links']:,} 条；{counts['not_exact']} 条不在精确标识范围，不能启用来扩大诊断样本。
- 可连接项目财政年度的 {counts['joined_pairs']:,} 对论文—项目；另有 {counts['no_year']} 条没有交付可用项目年度：其中 {counts['no_records']} 条归档标记观察期无记录，{counts['no_parent']} 条归档标记没有父级记录。
- 连接展开为 {counts['expanded_rows']:,} 条论文—项目—年度记录，而不是新的独立论文—项目关联。
- 完整金额保留 {counts['complete_rows']:,} 条展开记录，覆盖 {counts['complete_pairs']:,} 对论文—项目；项目年度事实去重后 {counts['complete_project_years']:,} 条。

在能够恢复的论文—项目层级流程中，“没有可用项目年度表行”的 {counts['no_year']} 条损失大于“不在精确标识范围”的 {counts['not_exact']} 条和“失去全部完整金额年度”的 {counts['amount_lost_pairs']} 对。但原始取数、规范化和合并阶段的损失未知，因此不能称它为整个数据采集流程的最大损失。

## 金额限制具体排除了什么

金额限制排除 {counts['missing_expanded']} 条论文—项目—年度记录，对应 {len(missing)} 个不同项目—财政年度、{missing.core_project_num.nunique()} 个项目、{counts['amount_affected_pairs']} 对论文—项目和 {counts['amount_affected_papers']} 篇论文。金额缺失没有填为零；金额为零仍视为已观察金额。

记录级影响见 amount_exposure_records.csv 与 amount_loss_summary.csv。关联条数减少不等于标签变为 0：同一篇论文可以有其他合格项目，同一作者年度也可以有其他合格论文。本轮按这两层 OR 关系重新核对。

这里所谓“完整金额”，依据随包代码，是项目—年度汇总值 `amount_status == complete` 且 `annual_award_amount` 非空。说明文档规定汇总不同 parent appl_id、排除 subproject，不是在全项目所有年份一刀切。诊断仅对已有精确项目年度行撤销该金额要求；没有父级记录或没有有效年度的 unresolved 链接不会自动纳入。

父级金额累加所需原始 application 行与上游聚合代码未交付。金额来源规则可依据随包说明与计数字段核对，但不能声称已独立验证每笔原始金额、appl_id 去重和 parent/subproject 原始归类。

## 对当前 RQ3 的解释

正式样本仍是 3,945 篇论文、26,781 位候选作者、33,051 条活跃作者年度。两种时间窗的原始标签、八个场景的正式比较均复现。±1 年包含发表后一年，不等于只使用发表前基金。诊断不重新匹配、不增加弱证据、不加入新年份、不分配个人经费。

来源未覆盖、标识不能解析、项目无年度记录、缺少父级信息，都可能使真实有关联的论文留在 No observed qualifying NIH link 组。没有观察到合格关联不等于没有科研资助。比较仍是描述性的，不能解释为资助因果效果。

## 尚未解决的输入缺口

{chr(10).join('- '+x['detail'] for x in unresolved)}

需要协作者补交原始三来源 evidence 明细、合并前后的逐行对应、标准化代码、精确项目年度与路由表、父级/子项目原始申请记录及聚合代码，才能完成最上游逐阶段审计。本轮不重新抓取，也不以旧 PI—作者链接分析代替。

## Suggested Methods

We audited the archived publication–project linkage workflow while retaining the final publication set, candidate-author identities and publication years. Exact-core linkage and fiscal-year records were evaluated under the existing same-year and ±1-year windows. A diagnostic label removed only the requirement for complete parent-award amounts from otherwise eligible archived project–fiscal-year records. Missing amounts were not imputed as zero; unresolved links without qualifying project-year information remained excluded. Author-year linkage was defined by at least one qualifying linked publication, not by individual receipt of an award.

## Suggested Results

The archived merged outputs contained {counts['merged_links']} evidence-link records, of which {counts['joined_pairs']} publication–project associations expanded to {counts['expanded_rows']} publication–project–fiscal-year rows. The complete-amount subset retained {counts['complete_rows']} rows. Removing the amount-completeness condition restored {counts['missing_expanded']} rows, affecting {counts['amount_affected_pairs']} publication–project associations across {counts['amount_affected_papers']} publications. {'No publication or author-year linkage labels changed under either temporal window, and the prespecified descriptive comparisons were unchanged.' if all_same and counts['new_publications']==0 and counts['new_author_years']==0 else 'Label transitions and changes in descriptive comparisons are reported separately for each temporal window.'}

## Suggested Limitations

This diagnostic addresses a single eligibility condition within the available archived linkage data and does not establish comprehensive NIH coverage. Raw source-level evidence and upstream normalization and parent-award aggregation inputs were not supplied, preventing independent reconstruction of source-specific evidence counts, duplicate removal and all upstream matching losses. No observed qualifying NIH link must not be interpreted as absence of research funding, and NIH-linked author-years do not identify individual award recipients. Any change under alternative labels reflects altered group membership and is not an independent causal effect of amount completeness.
'''
    (output/'audit_report.md').write_text(report,encoding='utf-8')
    (output/'README.md').write_text('''# NIH publication–project linkage coverage audit / RQ3

本目录为新的只读审计副本，正式数据、Fig. 4、Word、RQ1/RQ2 未修改。整体状态为 partial：正式基准、归档下游流程、金额限制诊断可核验；最上游原始取数和标准化审计缺少输入。

## 实际可恢复的数据流

随交付包 build_paper_nih_annual_amount_subset.py：先读合并 paper_nih_project_links，再按 reporter_query_mode=exact_core 进入核心项目号的精确连接；没有年度表行的进入 unresolved；其余链接连接该项目全部已有财政年度（本归档仅2018—2024）；再以 amount_status=complete 且金额非空形成 reliable 子集。金额筛选之后，下游按发表年和财政年度的绝对差构造 same_year 与 within_1_year，再由论文到作者论文、作者年度聚合任意合格关联。

归档未包含规范化与精确查询上游实现，不能声称自行复现其字符串处理。本审计严格复用规范化键、full_core_project 和 exact_core 标记；不去空格、补位、模糊匹配或新增证据。下游重建的逐论文窗口和作者年度标签必须与正式交付一致。NIH 窗口构造源代码未交付，其实现以归档各窗口值逐记录核验，而非声称源代码完全可追溯。

## 分析单位及分母

source_coverage.csv 的来源量是具有该来源标记的 merged_link_record，不是 raw evidence record。多来源可重叠，来源计数不能直接相加。source_overlap.csv 给出来源交集。原始来源行数、来源内重复数量不可验证，留空而非填零。evidence_row_count 是合并记录保存的聚合计数，只列总和。

record_evidence_links.csv 包含所有恢复的合并链接；规范化ID非空者才能称为 publication–project pair，缺失ID的记录用原 nih_identifier_key 保留。record_project_year_links.csv 是论文—项目—年度展开粒度；amount_completeness_audit.csv 按项目—年度去重。作者论文固定为36,545条，不因多项目重复扩增。author_year_labels.csv 是33,051条作者年度 × 2窗口；linked表示至少一篇论文有合格关联。

linkage_flow.csv 每行明确 unit、denominator、denominator_description 和分支，跨单位不能相除作为同一漏斗保留率。exclusion_reasons.csv 区分实际筛选分支、边际失败原因、重叠及组合；边际排除不能相加。amount_loss_summary.csv 区分受影响记录和真正标签新增。label_transition.csv 按论文与作者年度分别给出完整2×2表；1→0为错误。

author_year_coverage.csv 按年度及正式 coarse 团队规模分组，分母为同组全部固定作者年度；新关联作者年度和唯一作者数分别报告。comparison_sensitivity.csv 仅包含 broad 全样本、narrow 单篇子样本，两窗口，paper_count/degree/rank_score，使用已有 summarize；共同层内两组均≥20，合并层人数权重两组相同。替代标签可能改变分组及支持样本，不是纯权重实验。

## 独立复跑

需要现有 pandas/numpy/pyarrow/matplotlib 环境及 checks.json 列出的本地输入。以下命令在仓库根目录运行；输出路径必须不存在。

```sh
python scripts/nih_linkage_coverage_audit.py --output-dir reports/results/NIH_LINKAGE_COVERAGE_AUDIT_REPRO
python -m pytest tests/test_nih_linkage_coverage_audit.py -q
python scripts/plot_nih_linkage_coverage.py --input-dir reports/results/NIH_LINKAGE_COVERAGE_AUDIT_REPRO
```

图表采用英文、白底和不同单位的分支结构，所有节点从 figure_source.csv 读取；不把项目年度展开、论文关联和作者年度混成单一漏斗。PNG/PDF/SVG 与图注均为独立补充图候选，不替代正式图。

自动文档仅在新目录生成，verification.md 为后续验收说明。无统计推断、无数据采集、无个人金额构造，不自动 Git 提交或推送。
''',encoding='utf-8')


def run(output):
    output=Path(output)
    if output.exists():
        raise FileExistsError
    imported=ROOT/'work/imported/funding-delivery-20260918'
    paths=dict(delivery=imported/'论文_NIH基金网络整合交付包_20260918.zip',
        coverage=imported/'funding_network_coverage_audit_20260918.zip',
        panel=ROOT/'work/PAPER_RAW_ABSOLUTE_20261005/analysis_author_year.parquet',
        metadata=ROOT/'reports/results/PAPER_RAW_ABSOLUTE_20261005/checks.json',
        comparison=ROOT/'reports/results/PAPER_RAW_ABSOLUTE_20261005/comparison.csv',
        scores=ROOT/'work/RAW_ABSOLUTE_SCORES_20261005/author_paper_scores.parquet')
    hashes={k:sha(p) for k,p in paths.items()}
    metadata=json.loads(paths['metadata'].read_text(encoding='utf-8'))
    require(metadata['scoring_basis']==BASIS,'计分版本不符')
    panel=pd.read_parquet(paths['panel'])
    ap=pd.read_parquet(paths['scores']).query("view=='full'").copy()
    ap=ap.loc[~ap.paper_id.isin(metadata['removed_papers'])].copy()
    require((ap.paper_id.nunique(),ap.author_entity_id.nunique(),len(ap),len(panel))==(3945,26781,36545,33051),'正式样本范围不符')
    baseline_rows=baseline(panel,pd.read_csv(paths['comparison']))
    print('Formal RQ3 baseline reproduced: both windows, eight conditions.',flush=True)
    inventory=[]
    with zipfile.ZipFile(paths['delivery']) as z:
        full=read_member(z,'paper_nih_project_year_amounts',inventory)
        reliable=read_member(z,'reliable_paper_nih_project_year_amounts',inventory)
        unresolved_links=read_member(z,'unresolved_paper_nih_links',inventory)
        script_name=next(n for n in z.namelist() if n.endswith('/build_paper_nih_annual_amount_subset.py'))
        inventory.append(dict(archive=str(paths['delivery']),member=script_name,sha256=hashlib.sha256(z.read(script_name)).hexdigest(),unit='source_code'))
    with zipfile.ZipFile(paths['coverage']) as z:
        window_links=read_member(z,'paper_project_window_links',inventory)
        exposure=read_member(z,'paper_author_funding_exposure',inventory)
        facts=read_member(z,'deduplicated_project_year_facts',inventory)
    merged_all=recover_links(full,unresolved_links)
    selected=set(ap.paper_id)
    merged_all['in_final_paper_set']=merged_all.paper_id.isin(selected)
    links=merged_all.loc[merged_all.in_final_paper_set].copy()
    full=full.loc[full.paper_id.isin(selected)].copy()
    reliable=reliable.loc[reliable.paper_id.isin(selected)].copy()
    unresolved_links=unresolved_links.loc[unresolved_links.paper_id.isin(selected)].copy()
    rows=evaluate_rows(full)
    require(set(map(tuple,rows.loc[rows.formal_eligible,TRIPLE].to_numpy()))==set(map(tuple,reliable[TRIPLE].to_numpy())),'完整金额子集与交付可靠子集不一致')
    complete=rows.loc[rows.formal_eligible]
    year_cols=['core_project_num','fiscal_year','annual_award_amount','amount_status','parent_application_count',
        'parent_applications_with_amount','parent_applications_missing_amount','subproject_record_count',
        'non_amount_eligible','amount_complete','formal_eligible','amount_only_excluded']
    require(rows.groupby(['core_project_num','fiscal_year'])[year_cols[2:]].nunique(dropna=False).le(1).all().all(),'重复项目年度事实存在冲突')
    amount=rows[year_cols].drop_duplicates(['core_project_num','fiscal_year']).sort_values(['core_project_num','fiscal_year'])
    fact_check=amount.loc[amount.formal_eligible,['core_project_num','fiscal_year','annual_award_amount']].merge(
        facts[['core_project_num','fiscal_year','annual_award_amount']],on=['core_project_num','fiscal_year'],how='outer',indicator=True,suffixes=('_rebuilt','_archived'),validate='one_to_one')
    require(fact_check['_merge'].eq('both').all(),'项目年度事实覆盖不符')
    equal(fact_check.annual_award_amount_rebuilt,fact_check.annual_award_amount_archived,'项目年度金额值不符')
    window_links=window_links.loc[window_links.paper_id.isin(selected)].copy()
    require(not window_links.duplicated(PAIR).any(),'窗口关联键重复')
    pairs=complete[PAIR].drop_duplicates()
    require(set(map(tuple,pairs.to_numpy()))==set(map(tuple,window_links[PAIR].to_numpy())),'正式窗口关联集合不符')
    for window in WINDOWS:
        truth=complete.groupby(PAIR)['window_'+window].max().rename('rebuilt').reset_index()
        check=window_links.merge(truth,on=PAIR,validate='one_to_one')
        require(check[window].eq(check.rebuilt).all(),'正式逐对窗口标记不一致')
    source,overlap=source_tables(links)
    label_rows=[];paper_rows=[];transition_rows=[];coverage_rows=[];comparison_rows=[];changes=[];loss=[];affected_records=[]
    missing=rows.loc[rows.amount_only_excluded]
    for window in WINDOWS:
        f_p,f_a=make_labels(rows,ap[['paper_id']+AY],window,False)
        d_p,d_a=make_labels(rows,ap[['paper_id']+AY],window,True)
        for unit,f,d,key in [('publication',f_p,d_p,['paper_id']),('author_year',f_a,d_a,AY)]:
            transition_rows.append(transitions(f,d,key).assign(unit=unit,window=window))
        lab=f_a.rename(columns={'linked':'formal'}).merge(d_a.rename(columns={'linked':'diagnostic'}),on=AY,validate='one_to_one')
        lab['changed']=lab.formal.ne(lab.diagnostic)
        label_rows.append(lab.assign(window=window))
        pub=f_p.rename(columns={'linked':'formal'}).merge(d_p[['paper_id','linked']].rename(columns={'linked':'diagnostic'}),on='paper_id',validate='one_to_one')
        pub['changed']=pub.formal.ne(pub.diagnostic)
        paper_rows.append(pub.assign(window=window))
        original=panel.merge(lab,on=AY,validate='one_to_one')
        require(original.formal.eq(original['has_'+window+'_project']).all(),'重建标签与最终正式面板不符')
        # 第二条归档路径：原交付作者署名表的论文标签。
        flag='has_'+window+'_project'
        old=exposure.loc[exposure.paper_id.isin(selected),['paper_id',flag]].drop_duplicates()
        require(not old.paper_id.duplicated().any(),'旧交付同篇标签冲突')
        verify=pub.merge(old,on='paper_id',how='outer',indicator=True,validate='one_to_one')
        require(verify['_merge'].eq('both').all() and verify.formal.eq(verify[flag]).all(),'旧交付论文标签不一致')
        result,delta=describe_comparisons(panel,lab,window)
        comparison_rows.append(result);changes.append(delta)
        for level,keys in [('year',['year']),('year_team_size',['year','coarse'])]:
            for key,g in original.groupby(keys,observed=True):
                kval=key if isinstance(key,tuple) else (key,)
                coverage_rows.append(dict(window=window,level=level,year=int(kval[0]),team_band=kval[1] if len(kval)>1 else 'all',
                    unit='author_year',denominator=len(g),formal_linked=int(g.formal.sum()),diagnostic_linked=int(g.diagnostic.sum()),
                    newly_linked=int(g.changed.sum()),changed_unique_authors=g.loc[g.changed,'author_entity_id'].nunique(),
                    formal_fraction=float(g.formal.mean()),diagnostic_fraction=float(g.diagnostic.mean()),changed_fraction=float(g.changed.mean())))
        affected=missing.loc[missing['window_'+window]]
        affected_ap=ap.loc[ap.paper_id.isin(affected.paper_id),['paper_id']+AY].merge(lab,on=AY,validate='many_to_one')
        affected_records.append(affected_ap.assign(window=window))
        loss.append(dict(window=window,excluded_publication_project_year_rows=len(affected),
            excluded_project_years=len(affected[['core_project_num','fiscal_year']].drop_duplicates()),
            affected_projects=affected.core_project_num.nunique(),affected_pairs=len(affected[PAIR].drop_duplicates()),
            affected_publications=affected.paper_id.nunique(),affected_author_publication_pairs=len(affected_ap),
            affected_author_years=len(affected_ap[AY].drop_duplicates()),new_publications=int(pub.changed.sum()),
            new_author_years=int(lab.changed.sum()),changed_unique_authors=lab.loc[lab.changed,'author_entity_id'].nunique(),
            author_year_denominator=len(lab),new_author_year_fraction=float(lab.changed.mean()),
            publication_denominator=len(pub),new_publication_fraction=float(pub.changed.mean())))
    transition_table=pd.concat(transition_rows,ignore_index=True)
    comparisons=pd.concat(comparison_rows,ignore_index=True);deltas=pd.concat(changes,ignore_index=True)
    counts=dict(merged_links=len(links),evidence_papers=links.paper_id.nunique(),exact_links=int(links.exact_core_scope.sum()),
        not_exact=int((~links.exact_core_scope).sum()),joined_pairs=len(rows[PAIR].drop_duplicates()),
        no_year=int(unresolved_links.reporter_query_mode.eq('exact_core').sum()),
        no_records=int(unresolved_links.coverage_status.eq('no_award_record_in_2018_2024').sum()),
        no_parent=int(unresolved_links.coverage_status.eq('manual_review_no_parent_record').sum()),
        expanded_rows=len(rows),complete_rows=len(complete),complete_pairs=len(complete[PAIR].drop_duplicates()),
        complete_project_years=int(amount.formal_eligible.sum()),missing_expanded=len(missing),
        amount_affected_pairs=len(missing[PAIR].drop_duplicates()),amount_affected_papers=missing.paper_id.nunique(),
        amount_lost_pairs=len(rows[PAIR].drop_duplicates())-len(complete[PAIR].drop_duplicates()),
        new_publications=sum(r['new_publications'] for r in loss),new_author_years=sum(r['new_author_years'] for r in loss))
    flow=[]
    def stage(name,unit,count,denominator,denominator_description,branch):
        flow.append(dict(stage=name,unit=unit,count=int(count),denominator=int(denominator),
            fraction=count/denominator if denominator else np.nan,denominator_description=denominator_description,branch=branch))
    stage('final_publications','publication',3945,3945,'final selected publications','sample')
    stage('merged_evidence_links','merged_link_record',len(links),len(links),'delivered merged links in final sample','evidence')
    stage('exact_core_scope','publication_project_pair',counts['exact_links'],len(links),'merged link records; exact scope subset','evidence')
    stage('has_project_fiscal_year_rows','publication_project_pair',counts['joined_pairs'],counts['exact_links'],'exact-core publication-project pairs','evidence')
    stage('project_year_expansion','publication_project_year',len(rows),len(rows),'available joined publication-project-year rows','fiscal_year')
    stage('complete_parent_amount','publication_project_year',len(complete),len(rows),'available joined publication-project-year rows','fiscal_year')
    stage('complete_amount_pairs','publication_project_pair',counts['complete_pairs'],counts['joined_pairs'],'pairs with any project-year rows','amount')
    stage('all_project_year_facts','project_fiscal_year',len(amount),len(amount),'deduplicated joined project-year facts','facts')
    stage('complete_project_year_facts','project_fiscal_year',int(amount.formal_eligible.sum()),len(amount),'deduplicated joined project-year facts','facts')
    stage('fixed_author_publication_pairs','author_publication_pair',len(ap),len(ap),'fixed deduplicated author-publication pairs','sample')
    for window in WINDOWS:
        for definition,mask in [('formal',rows.formal_eligible),('diagnostic',rows.non_amount_eligible)]:
            retained=rows.loc[mask&rows['window_'+window]]
            stage(window+'_'+definition+'_rows','publication_project_year',len(retained),int(mask.sum()),definition+' eligible project-year expanded rows',window)
            stage(window+'_'+definition+'_pairs','publication_project_pair',len(retained[PAIR].drop_duplicates()),len(rows.loc[mask,PAIR].drop_duplicates()),definition+' eligible publication-project pairs',window)
            papers,author_years=make_labels(rows,ap[['paper_id']+AY],window,definition=='diagnostic')
            stage(window+'_'+definition+'_publications','publication',int(papers.linked.sum()),len(papers),'all final publications',window)
            stage(window+'_'+definition+'_author_years','author_year',int(author_years.linked.sum()),len(author_years),'all active author-years',window)
    exclusions=[]
    for reason,g in unresolved_links.groupby('coverage_status'):
        exclusions.append(dict(window='pre_window',kind='actual_branch',unit='merged_link_record',reason=reason,count=len(g),denominator=len(links)))
    for w in WINDOWS:
        failures=pd.DataFrame({'non_amount_ineligible':~rows.non_amount_eligible,
                               'amount_incomplete':~rows.amount_complete,'outside_window':~rows['window_'+w]})
        for col in failures:
            exclusions.append(dict(window=w,kind='marginal_not_additive',unit='publication_project_year',reason=col,count=int(failures[col].sum()),denominator=len(rows)))
        for left,right in itertools.combinations(failures.columns,2):
            exclusions.append(dict(window=w,kind='overlap',unit='publication_project_year',reason=left+'&'+right,count=int((failures[left]&failures[right]).sum()),denominator=len(rows)))
        codes=failures.apply(lambda r:' & '.join(r.index[r]) or 'retained',axis=1)
        rows['exclusion_combination_'+w]=codes
        for reason,count in codes.value_counts().items():
            exclusions.append(dict(window=w,kind='exclusive_combination',unit='publication_project_year',reason=reason,count=int(count),denominator=len(rows)))
        exclusions.append(dict(window=w,kind='actual_after_amount',unit='publication_project_year',reason='outside_window_after_complete_amount',count=int((rows.formal_eligible & ~rows['window_'+w]).sum()),denominator=len(complete)))
    unresolved=[
        dict(stage='source_evidence',detail='原始 PubMed GrantList、Crossref funding、NIH RePORTER publication-link 行及来源内部去重日志未交付；source_coverage 中原始行数留空，不能由多来源聚合计数反推。'),
        dict(stage='normalization',detail='paper_nih_project_links.csv 原文件和生成它的规范化/合并代码缺失；可从展开表及 unresolved 恢复合并链接字段，但不能重演原始字符串解析、合并与查询损失。'),
        dict(stage='parent_aggregation',detail='exact_core_year_amounts.csv、exact_project_amount_routes.csv 原文件、父级/子项目申请明细及金额聚合代码未交付；已连接年度部分可恢复，未被论文关联的项目年度覆盖不可核验。'),
        dict(stage='window_build',detail='生成 funding_network_coverage_audit 的上游窗口脚本未交付；已按归档字段定义重建并逐对、逐论文、逐作者年度复现，不能宣称原始构建代码已审计。')]
    require(hashes=={k:sha(p) for k,p in paths.items()},'输入在运行期间改变')
    output.mkdir(parents=True,exist_ok=False)
    tables=dict(source_coverage=source,source_overlap=overlap,linkage_flow=pd.DataFrame(flow),exclusion_reasons=pd.DataFrame(exclusions),
        amount_completeness_audit=amount,label_transition=transition_table,author_year_coverage=pd.DataFrame(coverage_rows),
        comparison_sensitivity=comparisons,comparison_changes=deltas,baseline_reproduction=baseline_rows,
        record_evidence_links=merged_all,record_project_year_links=rows,record_unresolved_links=unresolved_links,
        author_year_labels=pd.concat(label_rows,ignore_index=True),publication_labels=pd.concat(paper_rows,ignore_index=True),
        amount_loss_summary=pd.DataFrame(loss),amount_exposure_records=pd.concat(affected_records,ignore_index=True))
    for name,frame in tables.items():frame.to_csv(output/(name+'.csv'),index=False)
    # 保留固定的作者论文键，用于独立还原不同单位计数与标签。
    ap[['paper_id']+AY].to_parquet(output/'fixed_author_publication_keys.parquet',index=False)
    figure_values=dict(counts,final_publications=3945,final_author_years=33051,
        same_year_papers=int(pd.concat(paper_rows).query("window=='same_year'").formal.sum()),
        within_1_year_papers=int(pd.concat(paper_rows).query("window=='within_1_year'").formal.sum()),
        same_year_author_years=int(pd.concat(label_rows).query("window=='same_year'").formal.sum()),
        within_1_year_author_years=int(pd.concat(label_rows).query("window=='within_1_year'").formal.sum()))
    pd.DataFrame([dict(key=k,value=v) for k,v in figure_values.items()]).to_csv(output/'figure_source.csv',index=False)
    output_reports(output,counts,source,amount,transition_table,deltas,unresolved)
    key_rules={'paper_nih_project_year_amounts':TRIPLE,'reliable_paper_nih_project_year_amounts':TRIPLE,
               'unresolved_paper_nih_links':['paper_id','nih_identifier_key'],
               'paper_project_window_links':PAIR,'paper_author_funding_exposure':['signature_id'],
               'deduplicated_project_year_facts':['core_project_num','fiscal_year']}
    for item in inventory:
        if item['member'].endswith('.parquet'):item['primary_key']=key_rules[Path(item['member']).stem]
    checks=dict(status='partial',scoring_basis=BASIS,
        git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        inputs={k:dict(path=str(p),sha256=hashes[k]) for k,p in paths.items()},archive_members=inventory,
        local_table_details=dict(panel=dict(rows=len(panel),primary_key=AY),scores=dict(rows=len(ap),primary_key=['paper_id','author_entity_id'],scope='final full selected subset')),
        environment=dict(python=sys.version,pandas=pd.__version__,numpy=np.__version__,platform=platform.platform()),
        code_sha256=sha(__file__),tests=dict(status='pending_final_verification',test_file='tests/test_nih_linkage_coverage_audit.py'),
        counts=counts,checks=dict(formal_baseline_reproduced=True,raw_amount_subset_reproduced=True,
        archived_window_flags_reproduced=True,formal_author_year_labels_reproduced=True,monotone_diagnostic_labels=True,
        original_inputs_unchanged=True,no_new_sources_or_matching_rules=True,record_level_diagnostics_exported=True),
        unresolved=unresolved,outputs_sha256={p.name:sha(p) for p in output.iterdir() if p.is_file()})
    (output/'checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return checks


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',required=True,type=Path)
    args=parser.parse_args()
    checks=run(args.output_dir)
    print(json.dumps(checks['counts'],ensure_ascii=True,indent=2))
