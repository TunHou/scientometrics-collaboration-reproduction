"""RQ1 计分口径敏感性：正式数据只读，四套预定义方案。"""
import argparse
import hashlib
import json
import math
import subprocess
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BASIS = 'raw_absolute_position_full_byline_denominator_v2'
PAIR = ['paper_id', 'author_entity_id']
AY = ['author_entity_id', 'year']
SCHEMES = ['A', 'B', 'C', 'D']
CONTRASTS = [('A','B'), ('C','B'), ('A','D'), ('A','C'), ('D','B')]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def close(actual, expected, message):
    require(np.allclose(actual, expected, atol=1e-12, rtol=0), message)


def validate_positions(d, allow_missing_entities=False):
    columns = PAIR + ['year', 'rank', 'raw_author_count']
    require(set(columns).issubset(d.columns) and not d.empty, '缺少署名字段或样本为空')
    required = [c for c in columns if c != 'author_entity_id' or not allow_missing_entities]
    require(not d[required].isna().any().any(), '署名键、位置、年份或分母缺失')
    for col in ['rank', 'raw_author_count', 'year']:
        require(np.isfinite(d[col]).all() and d[col].mod(1).eq(0).all(), f'{col} 必须为有限整数')
    require(d['rank'].ge(1).all() and d['rank'].le(d.raw_author_count).all(), '原始署名位置超出分母范围')
    require(not d.duplicated(['paper_id', 'rank']).any(), '同篇原始位置重复')
    require(d.groupby('paper_id')[['year', 'raw_author_count']].nunique().eq(1).all().all(), '同篇年份或分母冲突')


def harmonic(n):
    return sum(1/i for i in range(1, int(n)+1))


def collapse_slots(slots):
    validate_positions(slots, allow_missing_entities=True)
    for _, g in slots.groupby('paper_id'):
        require(len(g) == int(g.raw_author_count.iloc[0]), '原始署名位置列表不完整')
    kept = slots.loc[slots.author_entity_id.notna()].sort_values(['paper_id', 'rank'])
    kept = kept.drop_duplicates(PAIR, keep='first')
    require(set(kept.paper_id) == set(slots.paper_id), '正式样本论文没有任何映射作者')
    return kept[PAIR + ['year', 'rank', 'raw_author_count']].reset_index(drop=True)


def formal_pair_scores(formal):
    validate_positions(formal)
    require(not formal.duplicated(PAIR).any(), '作者论文键重复')
    require('rank_score' in formal and np.isfinite(formal.rank_score).all(), '正式得分缺失或非有限')
    d = formal.sort_values(['paper_id', 'rank']).reset_index(drop=True).copy()
    d['mapped_count'] = d.groupby('paper_id').author_entity_id.transform('size')
    d['A'] = 1/d.mapped_count
    denominators = {n:harmonic(n) for n in d.raw_author_count.unique()}
    calculated = (1/d['rank'])/d.raw_author_count.map(denominators)
    close(calculated, d.rank_score, 'Scheme B 与正式逐记录得分不一致')
    d['B'] = calculated
    return d


def score_schemes(formal):
    d = formal_pair_scores(formal)
    d['C'] = 1/d.raw_author_count
    d['mapped_rank'] = d.groupby('paper_id').cumcount()+1
    denominators = {n:harmonic(n) for n in d.mapped_count.unique()}
    d['D'] = (1/d.mapped_rank)/d.mapped_count.map(denominators)
    require(np.isfinite(d[SCHEMES]).all().all() and d[SCHEMES].ge(0).all().all(), '无效得分')
    checks = d.groupby(['paper_id','year'], as_index=False).agg(
        raw_author_count=('raw_author_count','first'), mapped_count=('mapped_count','first'),
        A=('A','sum'), B=('B','sum'), C=('C','sum'), D=('D','sum'))
    checks = checks.melt(id_vars=['paper_id','year','raw_author_count','mapped_count'],
                         value_vars=SCHEMES, var_name='scheme', value_name='allocated_credit')
    require(checks.allocated_credit.between(0,1+1e-12).all(), '分配总量超出每篇一个单位')
    close(checks.loc[checks.scheme.isin(['A','D']), 'allocated_credit'], 1, 'A/D 不守恒')
    # 仅对浮点舍入造成的负零做数值清理；未重新分配任何得分。
    checks['unallocated_credit'] = np.maximum(0.0, 1-checks.allocated_credit)
    checks['conservation_error'] = checks.allocated_credit+checks.unallocated_credit-1
    close(checks.conservation_error, 0, '已分配与未分配不守恒')
    return d, checks.sort_values(['paper_id','scheme']).reset_index(drop=True)


def annual_tables(scored, checks):
    annual = scored.groupby(AY, as_index=False)[SCHEMES].sum().sort_values(AY).reset_index(drop=True)
    rows, member_rows = [], []
    for year, g in annual.groupby('year'):
        for scheme in SCHEMES:
            top, gini, k = concentration(g[scheme])
            ordered = g.sort_values([scheme,'author_entity_id'], ascending=[False,True])
            cutoff = float(ordered.iloc[k-1][scheme])
            chosen = ordered.head(k)
            n_tied = int(g[scheme].eq(cutoff).sum())
            tied_selected = int(chosen[scheme].eq(cutoff).sum())
            allocation = checks.loc[checks.year.eq(year) & checks.scheme.eq(scheme)]
            allocated = float(g[scheme].sum())
            close(allocated, allocation.allocated_credit.sum(), '作者年度和逐论文累计不一致')
            close(chosen[scheme].sum()/allocated, top, '前10%名单与份额不一致')
            rows.append(dict(year=int(year),scheme=scheme,active_authors=len(g),top_n=k,
                papers=len(allocation),top10_share=top,gini=gini,allocated_credit=allocated,
                unallocated_credit=float(allocation.unallocated_credit.sum()),
                cutoff_score=cutoff,cutoff_tie_candidates=n_tied,cutoff_tie_selected=tied_selected,
                ambiguous_cutoff=n_tied>tied_selected))
            member_rows.append(chosen[AY].assign(scheme=scheme,credit=chosen[scheme],
                selected_rank=np.arange(1,k+1),tied_at_cutoff=chosen[scheme].eq(cutoff)))
    return annual, pd.DataFrame(rows), pd.concat(member_rows,ignore_index=True)


def concentration(values):
    x = np.sort(np.asarray(values,dtype=float))
    require(len(x)>0 and np.isfinite(x).all() and (x>=0).all() and x.sum()>0, '集中度要求非负有限得分且总分为正')
    k = math.ceil(len(x)*.1)
    # 独立的 Lorenz 累加表达式，与正式加权秩表达式交叉核验。
    gini = (len(x)+1-2*np.cumsum(x).sum()/x.sum())/len(x)
    return float(x[-k:].sum()/x.sum()), float(gini), k


def baseline_gate(formal, panel, archive, metadata):
    require(metadata.get('scoring_basis') == BASIS, '不是正式 v2 计分版本')
    d = formal_pair_scores(formal)
    annual = d.groupby(AY,as_index=False)[['A','B']].sum()
    require(not panel.duplicated(AY).any(), '正式年度面板键重复')
    actual_counts = dict(analysis_papers=d.paper_id.nunique(),authors=d.author_entity_id.nunique(),
                         author_years=len(annual),author_paper_rows=len(d))
    for key,value in actual_counts.items():
        require(value==metadata[key], f'基准样本规模不一致: {key}')
    joined = annual.merge(panel[AY+['fractional_papers','rank_score']],on=AY,how='outer',indicator=True,validate='one_to_one')
    require(joined['_merge'].eq('both').all(), '正式作者年度集合不同')
    close(joined.A, joined.fractional_papers, 'Scheme A 与正式年度均分不同')
    close(joined.B, joined.rank_score, 'Scheme B 与正式年度得分不同')
    close(d.B.sum(), metadata['allocated_score'], '正式已分配量不一致')
    close(actual_counts['analysis_papers']-d.B.sum(), metadata['unallocated_score'], '正式未分配量不一致')
    rows=[]
    require(not archive.duplicated(['year','method']).any(), '集中度归档键重复')
    require(set(map(tuple,archive[['year','method']].to_numpy()))==
            {(y,m) for y in annual.year.unique() for m in ['equal','rank']}, '基准年份或方法缺失')
    for year,g in annual.groupby('year'):
        for scheme,method in [('A','equal'),('B','rank')]:
            expected=archive.loc[archive.year.eq(year)&archive.method.eq(method)].iloc[0]
            top,gini,k=concentration(g[scheme])
            require(len(g)==expected.authors and k==expected.top_n, '年度人数基准不一致')
            close([top,gini],[expected.top10_share,expected.gini], '年度集中度基准不一致，停止新实验')
            rows.append(dict(year=int(year),scheme=scheme,active_authors=len(g),top_n=k,
                top10_share=top,gini=gini,top10_abs_error=abs(top-expected.top10_share),
                gini_abs_error=abs(gini-expected.gini),passed=True))
    return pd.DataFrame(rows)


def contrasts(metrics, members):
    rows=[]
    for year,g in metrics.groupby('year'):
        table=g.set_index('scheme')
        for left,right in CONTRASTS:
            a,b=table.loc[left],table.loc[right]
            lset=set(members.loc[members.year.eq(year)&members.scheme.eq(left),'author_entity_id'])
            rset=set(members.loc[members.year.eq(year)&members.scheme.eq(right),'author_entity_id'])
            rows.append(dict(year=int(year),contrast=f'{left}-{right}',left=left,right=right,
                **{f'{metric}_difference':float(a[metric]-b[metric]) for metric in
                   ['top10_share','gini','allocated_credit','unallocated_credit']},
                top_overlap_count=len(lset&rset),top_left_only=len(lset-rset),top_right_only=len(rset-lset),
                top_overlap_fraction=len(lset&rset)/len(lset),top_jaccard=len(lset&rset)/len(lset|rset),
                left_ambiguous_cutoff=bool(a.ambiguous_cutoff),right_ambiguous_cutoff=bool(b.ambiguous_cutoff)))
    return pd.DataFrame(rows)


def verify_raw_source(formal, order, edges, provenance, archive):
    """只核对冻结映射与原始响应，不重新消歧或变更论文集合。"""
    selected = set(formal.paper_id)
    order = order.loc[order.paper_id.isin(selected)].copy()
    require(not order.paper_id.duplicated().any() and set(order.paper_id)==selected, '原始署名审计表覆盖不完整')
    edges = edges.loc[edges.paper_id.isin(selected)]
    mapping = edges[['paper_id','signature_id','author_entity_id']].merge(
        provenance[['signature_id','work_id','author_id']],on='signature_id',how='left',validate='one_to_one')
    require(not mapping.isna().any().any() and mapping.paper_id.eq(mapping.work_id).all(), '冻结署名溯源有缺失或论文错配')
    require(mapping.groupby(['paper_id','author_id']).author_entity_id.nunique().eq(1).all(), '冻结原始作者ID映射存在冲突')
    lookup = {(p,a):e for p,a,e in mapping[['paper_id','author_id','author_entity_id']].itertuples(index=False,name=None)}
    raw_slots, diagnostics = [], []
    with zipfile.ZipFile(archive) as z:
        for source, papers in order.groupby('source_file'):
            payload = json.loads(z.read(source))['results']
            wanted = set(papers.paper_id)
            records = {}
            for record in payload:
                wid = record['id'].rsplit('/',1)[-1]
                if wid in wanted:
                    require(wid not in records, '归档响应内论文记录重复')
                    records[wid] = record
            require(set(records)==wanted, '审计记录的原始响应缺少论文')
            for row in papers.itertuples(index=False):
                record = records[row.paper_id]
                byline = record.get('authorships', [])
                require(len(byline)==row.raw_author_count, '原始署名长度与正式审计不一致')
                seen, missing, duplicates, lost_b, lost_c = set(),0,0,0.0,0.0
                denominator = harmonic(len(byline))
                for rank, authorship in enumerate(byline,1):
                    aid = ((authorship.get('author') or {}).get('id') or '').rsplit('/',1)[-1]
                    entity = lookup.get((row.paper_id,aid))
                    excluded = entity is None or entity in seen
                    missing += int(entity is None)
                    duplicates += int(entity is not None and entity in seen)
                    if excluded:
                        lost_b += (1/rank)/denominator
                        lost_c += 1/len(byline)
                    if entity is not None:
                        seen.add(entity)
                    raw_slots.append(dict(paper_id=row.paper_id,year=record['publication_year'],
                        author_entity_id=entity,rank=rank,raw_author_count=len(byline)))
                require((len(seen),missing,duplicates)==
                        (row.retained_entities,row.raw_unmapped_positions,row.raw_duplicate_entity_positions), '原始映射缺失或重复位置数与正式审计不同')
                diagnostics.append(dict(paper_id=row.paper_id,year=record['publication_year'],source_file=source,
                    raw_author_count=len(byline),mapped_count=len(seen),unmapped_positions=missing,
                    duplicate_positions=duplicates,raw_unallocated_B=lost_b,raw_unallocated_C=lost_c))
    restored = collapse_slots(pd.DataFrame(raw_slots))
    columns = ['year','rank','raw_author_count']
    compared = restored.merge(formal[PAIR+columns],on=PAIR,how='outer',indicator=True,validate='one_to_one',suffixes=('_raw','_formal'))
    require(compared['_merge'].eq('both').all(), '原始响应与正式作者论文键不一致')
    for col in columns:
        require(compared[col+'_raw'].eq(compared[col+'_formal']).all(), f'原始 {col} 与正式值不一致')
    return restored, pd.DataFrame(diagnostics).sort_values('paper_id').reset_index(drop=True)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write_reports(output, annual, differences, raw_audit):
    by_scheme = annual.groupby('scheme').agg(
        top_min=('top10_share','min'),top_max=('top10_share','max'),
        gini_min=('gini','min'),gini_max=('gini','max'),
        allocated=('allocated_credit','sum'),unallocated=('unallocated_credit','sum'))
    lines = ['| 方案 | 年度前10%份额范围 | 年度 Gini 范围 | 全期已分配 | 全期未分配 |',
             '|---|---:|---:|---:|---:|']
    names = {'A':'A 映射作者均分（正式）','B':'B 原始位置调和计分（正式）',
             'C':'C 原始署名均分（对照）','D':'D 映射作者调和计分（对照）'}
    for scheme,r in by_scheme.iterrows():
        lines.append(f'| {names[scheme]} | {r.top_min:.2%}—{r.top_max:.2%} | {r.gini_min:.6f}—{r.gini_max:.6f} | {r.allocated:.6f} | {r.unallocated:.6f} |')
    table = '\n'.join(lines)
    finding_lines = []
    for label in ['A-B','C-B','A-D','A-C','D-B']:
        g = differences.loc[differences.contrast.eq(label)]
        top_negative = g.loc[g.top10_share_difference.lt(0),'year'].tolist()
        gini_negative = g.loc[g.gini_difference.lt(0),'year'].tolist()
        finding_lines.append(f'- {label}：前10%份额差为 {100*g.top10_share_difference.min():+.4f} 至 {100*g.top10_share_difference.max():+.4f} 个百分点；Gini 差为 {g.gini_difference.min():+.6f} 至 {g.gini_difference.max():+.6f}。份额差为负的年份：{top_negative}；Gini 差为负的年份：{gini_negative}。')
    stable = {}
    for label in ['A-B','C-B','A-D']:
        g = differences.loc[differences.contrast.eq(label)]
        stable[label] = bool(g[['top10_share_difference','gini_difference']].lt(0).all().all())
    conclusion = ('三个对照在全部七年、两项集中度指标上均显示 Harmonic 高于 Equal；没有方向反转。'
                  if all(stable.values()) else '至少一组对照没有在全部年份、两项指标上保持 Harmonic 高于 Equal；应按年度表报告，不能宣称方向完全稳定。')
    overlaps = []
    for label in ['A-B','C-B','A-D','A-C','D-B']:
        g = differences.loc[differences.contrast.eq(label)]
        overlaps.append(f'- {label}：前10%名单重合率 {g.top_overlap_fraction.min():.2%}—{g.top_overlap_fraction.max():.2%}；至少一个方案存在边界并列的年份数 {int((g.left_ambiguous_cutoff|g.right_ambiguous_cutoff).sum())}。')
    rank_effect = differences.loc[differences.contrast.eq('C-B')]
    mapped_effect = differences.loc[differences.contrast.eq('A-D')]
    english = ('Harmonic scoring yielded higher annual concentration than equal allocation under both matched raw-byline and matched mapped-author conventions, for both the top-decile share and the Gini coefficient in all seven years.'
               if stable['C-B'] and stable['A-D'] else 'The direction of the concentration comparison was not uniform across all matched conventions, years and metrics; the annual estimates are therefore reported separately.')
    text = f'''# RQ1 计分口径敏感性审计

## 先说结论

{conclusion}

这次比较始终使用正式的 3,945 篇论文、26,781 位候选作者、36,545 条作者—论文关系和 33,051 条活跃作者年度记录。改变的只有预先规定的计分公式，没有换样本或重新消歧。

{table}

“前10%份额”的分母是当年该方案实际分配给映射作者的得分，不是当年论文总数。表中的年度范围不是置信区间，也不表示逐年上升。

## 哪些对照回答什么

- A−B 是现有 Fig. 2 的总体计分实现差异。
- C−B 是主要对照：原始署名长度、映射作者和缺失/重复处理一致，仅改变位置权重。由于被保留的位置权重不同，两组实际分配总量可以不同。
- A−D 是第二项对照：同一去重映射作者集合，且每篇都完整分配一个单位，仅改变是否按映射后的顺序递减计分。
- A−C 检查均分分母与缺失份额处理的影响；D−B 检查 Harmonic 的位置编号和归一化口径的影响。

以下差值均为左方案减右方案；负值不是“负得分”。

{chr(10).join(finding_lines)}

这些差值是指定比较下的敏感性结果，不能拆成相互独立、路径无关的因果贡献比例。D 不能替换正式方案 B。

## 前10%作者名单是否相同

{chr(10).join(overlaps)}

名单固定取 ceil(0.1 × 当年活跃作者数) 人，按得分降序、候选作者 ID 升序处理并列。名单重合率为交集人数除以各自相同的入选人数，另报告 Jaccard。并列边界上的身份选择取决于该排序约定；份额与 Gini 不受这些相同得分作者互换影响。不能把任意选出的并列作者说成真实能力更高。

## 核验与边界

原始正式 A/B 结果先通过逐年基准门槛，之后才运行 C/D。另用归档原始响应逐篇核对署名长度、最早位置和冻结实体映射。{int(raw_audit.unmapped_positions.gt(0).sum())} 篇论文存在未映射位置，{int(raw_audit.duplicate_positions.gt(0).sum())} 篇存在同实体重复位置；两类可重叠。A/D 每篇分配一个单位；B/C 未分配量按原始未保留位置独立累加核对。缺失位置没有压缩，重复位置没有二次分配。

本实验判断的是计分口径是否改变观察到的集中度，不判断公平性、准确性、真实贡献、资源极化机制或统计显著性。不做回归、Bootstrap 或推断；原 Fig. 2、正式数据和 Word 均不修改。

## 可供论文使用的英文摘要

{english} Using the same raw bylines, candidate-author mappings and treatment of unmapped or repeated positions, the annual harmonic-minus-equal difference in top-decile share ranged from {-100*rank_effect.top10_share_difference.max():.4f} to {-100*rank_effect.top10_share_difference.min():.4f} percentage points. Under complete allocation to the same deduplicated mapped-author sets, the corresponding range was {-100*mapped_effect.top10_share_difference.max():.4f} to {-100*mapped_effect.top10_share_difference.min():.4f} percentage points. These are measurement-sensitivity contrasts, not a unique additive attribution of observed differences to authorship weighting and mapping treatment, and do not establish actual contribution, fairness or statistical significance.
'''
    (output/'audit_report.md').write_text(text,encoding='utf-8')
    readme = '''# RQ1 论文计分口径敏感性实验

## 目的和四种方案

保持正式论文集合、作者映射和年份不变，比较计分实现对集中度的影响。

- A：成功映射的不同候选作者均分，每人 1/m。
- B：正式原始绝对位置 Harmonic，(1/r)/H_N；最早原始位置 r，完整署名人数 N，缺失或重复份额不再分配。
- C：原始署名均分，每位保留候选作者 1/N；与 B 使用相同原始位置及缺失、重复处理。
- D：同一去重映射作者按最早原始位置排序后编号 q，(1/q)/H_m；仅是敏感性对照，不替代 B。

计分版本为 raw_absolute_position_full_byline_denominator_v2。正式作者论文表来自 work/RAW_ABSOLUTE_SCORES_20261005；应用最终 checks.json 已冻结的排除清单，不重新筛选论文。作者年度基准来自 work/PAPER_RAW_ABSOLUTE_20261005；年度集中度基准来自 reports/results/PAPER_RAW_ABSOLUTE_20261005/concentration.csv。原始位置复核使用正式 raw_order_audit.csv 指定的响应文件和冻结的署名实体溯源。全部路径、SHA-256 与 Git 版本见 sample_checks.json。

## 统计定义

年度单位是活跃候选作者。Top-10% 人数为 ceil(0.1*n)，分母为该年该方案实际分配得分总和；不将未分配量作为虚拟作者加入 Gini。Gini 使用总体定义，不作 n/(n−1) 校正。名单以得分降序、作者 ID 升序打破并列；报告边界并列人数与入选数。同分浮点判断采用实际计算值，不搜索容差或选择有利名单。

scheme_contrasts.csv 的差值均为左减右：A−B、C−B、A−D、A−C、D−B；份额差的存储单位为比例，乘 100 才是百分点。名单重合率分母为 top_n；Jaccard 分母为两名单并集。计分实现会影响得分及排名，但不能据此评价真实贡献。

## 文件

- annual_comparison.csv：7 年 × 4 方案集中度、总量和并列信息。
- scheme_contrasts.csv：五种成对差值及前10%作者名单重合。
- allocation_checks.csv：逐篇逐方案已分配、未分配和守恒误差。
- baseline_reproduction.csv：正式 A/B 年度结果复现及误差。
- raw_source_checks.csv：原始位置、缺失和重复份额独立核验。
- author_paper_schemes.parquet、author_year_schemes.parquet：四方案的同键分数与聚合，可独立复核。
- top_author_membership.csv：每年每方案前10%名单及并列标记。
- sample_checks.json：来源、版本、校验和及计算检查。
- audit_report.md：中文解释和论文英文摘要。

## 独立复跑

需要已有 pandas/numpy/pyarrow 环境，以及 sample_checks.json 列出的本地研究输入。Git 中的代码和汇总表不代替本地原始数据；Ubuntu 使用 --archive 指定实际归档位置。

```sh
python scripts/credit_allocation_sensitivity.py --archive /path/to/科研数据.zip --output-dir reports/results/CREDIT_ALLOCATION_SENSITIVITY_REPRO
python -m pytest tests/test_credit_allocation_sensitivity.py -q
```

输出目录必须不存在，脚本拒绝覆盖。正式 A/B 基准不符时停止，不运行新增计分分析。所有文档均由本脚本在新目录生成，不覆盖人工稿件。

## 解释边界

仅描述计分口径敏感性；不是路径无关分解、因果效果、公平性或准确性判定。不做显著性检验，不改 RQ2/RQ3，不修改论文、图件或正式结果，不自动提交或推送 Git。
'''
    (output/'README.md').write_text(readme,encoding='utf-8')


def run(output, archive=None):
    output = Path(output)
    if output.exists():
        raise FileExistsError('输出目录已存在，请使用新目录')
    final_dir = ROOT/'reports/results/PAPER_RAW_ABSOLUTE_20261005'
    metadata = json.loads((final_dir/'checks.json').read_text(encoding='utf-8'))
    require(metadata.get('scoring_basis')==BASIS, '正式版本不符')
    score_path = ROOT/metadata['score_input'].replace('\\','/')
    paths = dict(final_metadata=final_dir/'checks.json', scores=score_path,
        score_metadata=score_path.parent/'checks.json', raw_order=score_path.parent/'raw_order_audit.csv',
        concentration=final_dir/'concentration.csv',
        panel=ROOT/'work/PAPER_RAW_ABSOLUTE_20261005/analysis_author_year.parquet',
        panel_metadata=ROOT/'work/PAPER_RAW_ABSOLUTE_20261005/checks.json',
        edges=ROOT/'work/imported/collaborator-network-v1-20260901/paper_author_institution.parquet',
        provenance=ROOT/'work/imported/ubuntu-results-20260827/work/AUTHOR_DISAMBIGUATION_GLOBAL_INPUT_20260826/signature_provenance.parquet',
        archive=Path(archive or metadata['source_archive']))
    fingerprints = {k:sha(p) for k,p in paths.items()}
    for key in ['score_metadata','panel_metadata']:
        info=json.loads(paths[key].read_text(encoding='utf-8'))
        require(info.get('scoring_basis')==BASIS and info.get('order_source')==metadata['order_source'], '来源计分或原始顺序版本不符')
    formal = pd.read_parquet(score_path).query("view == 'full'").copy()
    require(set(metadata['removed_papers']).issubset(set(formal.paper_id)), '冻结排除清单无法核对')
    formal = formal.loc[~formal.paper_id.isin(metadata['removed_papers'])].copy()
    for key,expected in [('analysis_papers',3945),('authors',26781),('author_years',33051),('author_paper_rows',36545)]:
        require(metadata[key]==expected, f'正式版本规模变更: {key}')
    panel = pd.read_parquet(paths['panel'])
    baseline = baseline_gate(formal,panel,pd.read_csv(paths['concentration']),metadata)
    print('Baseline gate passed: 3945 papers, 26781 authors, 33051 author-years, 36545 author-publication pairs.',flush=True)
    _, raw_audit = verify_raw_source(formal,pd.read_csv(paths['raw_order']),pd.read_parquet(paths['edges']),
                                    pd.read_parquet(paths['provenance']),paths['archive'])
    scored, allocation = score_schemes(formal)
    for scheme in ['B','C']:
        joined = allocation.loc[allocation.scheme.eq(scheme)].merge(raw_audit[['paper_id',f'raw_unallocated_{scheme}']],on='paper_id',validate='one_to_one')
        close(joined.unallocated_credit,joined[f'raw_unallocated_{scheme}'], f'{scheme} 缺失份额独立核对失败')
    annual,metrics,members = annual_tables(scored,allocation)
    require(set(metrics.year)==set(range(2018,2025)) and len(metrics)==28, '年度结果覆盖改变')
    require(set(map(tuple,annual[AY].to_numpy()))==set(map(tuple,panel[AY].to_numpy())), '年度作者键改变')
    differences = contrasts(metrics,members)
    require(fingerprints=={k:sha(p) for k,p in paths.items()}, '运行期间输入发生改变')
    output.mkdir(parents=True,exist_ok=False)
    for name,frame in [('annual_comparison',metrics),('scheme_contrasts',differences),
        ('allocation_checks',allocation),('baseline_reproduction',baseline),
        ('raw_source_checks',raw_audit),('top_author_membership',members)]:
        frame.to_csv(output/(name+'.csv'),index=False)
    scored.to_parquet(output/'author_paper_schemes.parquet',index=False)
    annual.to_parquet(output/'author_year_schemes.parquet',index=False)
    write_reports(output,metrics,differences,raw_audit)
    checks = dict(scoring_basis=BASIS,git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        code_sha256=sha(__file__),test_sha256=sha(ROOT/'tests/test_credit_allocation_sensitivity.py'),
        inputs={k:str(p) for k,p in paths.items()},input_sha256=fingerprints,
        sample=dict(papers=scored.paper_id.nunique(),authors=scored.author_entity_id.nunique(),
                    author_publication_pairs=len(scored),active_author_years=len(annual),years=sorted(metrics.year.unique().tolist())),
        baseline_max_abs_error=float(baseline[['top10_abs_error','gini_abs_error']].to_numpy().max()),
        max_conservation_error=float(allocation.conservation_error.abs().max()),
        raw_coverage=dict(unmapped_positions=int(raw_audit.unmapped_positions.sum()),
                          duplicate_positions=int(raw_audit.duplicate_positions.sum())),
        checks=dict(baseline_reproduced=True,formal_B_per_record_reproduced=True,formal_A_per_author_year_reproduced=True,
                    raw_positions_lengths_years_and_frozen_mapping_verified=True,same_pairs_all_schemes=True,
                    same_author_years_all_schemes=True,all_scores_nonnegative_finite=True,AD_per_paper_conserved=True,
                    BC_per_paper_not_above_one=True,BC_missing_mass_independently_verified=True,
                    annual_and_paper_totals_equal=True,inputs_unchanged=True),
        outputs_sha256={p.name:sha(p) for p in output.iterdir() if p.is_file()},
        tie_policy='score descending; author_entity_id ascending; exact floating score ties; ceil(0.1*n)',
        limitations=['descriptive measurement sensitivity only','top-author identity at cutoff may depend on tie-breaking',
                     'no unique path-independent attribution','D does not replace formal B'],unmet_conditions=[])
    (output/'sample_checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return metrics,differences


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args()
    metrics,differences=run(args.output_dir,args.archive)
    print(metrics.to_string(index=False))
