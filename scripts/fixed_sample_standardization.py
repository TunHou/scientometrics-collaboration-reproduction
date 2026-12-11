"""RQ2 固定样本标准化敏感性；只读取最终样本，拒绝覆盖输出。"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BASIS = 'raw_absolute_position_full_byline_denominator_v2'
KEYS = ['author_entity_id', 'year']
IDENTITY = KEYS + ['pattern', 'rank_score']
METHODS = ['coarse', 'fine', 'exact']


def validate_version(metadata):
    if metadata.get('scoring_basis') != BASIS:
        raise ValueError('必须使用最终原始绝对署名位置计分版本')


def prepare(source):
    d = source.copy(deep=True)
    required = KEYS + ['paper_count', 'mean_team_size', 'rank_score',
                       'eligible', 'has_prior_coauthor', 'pattern']
    if not set(required).issubset(d.columns) or d[required].isna().any().any():
        raise ValueError('缺失必要字段或值')
    if d.duplicated(KEYS).any():
        raise ValueError('重复作者年度键')
    for col in ['rank_score', 'mean_team_size', 'paper_count', 'year']:
        if not np.isfinite(d[col]).all():
            raise ValueError('非有限数值')
    if (d.mean_team_size <= 0).any() or (d.paper_count <= 0).any():
        raise ValueError('团队人数和论文数必须为正')
    for col in ['eligible', 'has_prior_coauthor']:
        if not d[col].isin([True, False]).all():
            raise ValueError('资格字段必须是布尔值')
    d['exposed'] = d.pattern.eq('mixed')
    # 最终年度表中的 coarse 是 NIH 分档，不能直接沿用。
    d['coarse'] = pd.cut(d.mean_team_size, [0, 10, 20, np.inf]).astype(str)
    d['fine'] = pd.cut(d.mean_team_size, [0, 5, 10, 15, 20, 30, 50, np.inf]).astype(str)
    d['exact'] = d.mean_team_size
    return d


def support(d, method, min_n=20):
    counts = d.groupby(['year', method, 'exposed'], observed=True).size().unstack('exposed', fill_value=0)
    counts = counts.reindex(columns=[False, True], fill_value=0)
    detail = counts.rename(columns={False: 'n_new_only', True: 'n_mixed'}).reset_index()
    detail['supported'] = (detail.n_mixed >= min_n) & (detail.n_new_only >= min_n)
    good = pd.MultiIndex.from_frame(detail.loc[detail.supported, ['year', method]])
    mask = pd.Series(pd.MultiIndex.from_frame(d[['year', method]]).isin(good), index=d.index)
    return mask, detail.rename(columns={method: 'stratum'}).assign(method=method)


def flow_row(d, stage, denominator, round_no=0, removed=0):
    return dict(stage=stage, round=round_no, rows=len(d), mixed=int(d.exposed.sum()),
                new_only=int((~d.exposed).sum()), unique_authors=d.author_entity_id.nunique(),
                fraction_initial_single=len(d)/denominator if denominator else 0,
                removed_rows=removed, year_counts=json.dumps(d.groupby('year').size().to_dict()),
                **{f'{m}_strata': len(d[['year', m]].drop_duplicates()) for m in METHODS})


def fixed_sample(d, min_n=20):
    if not d.paper_count.eq(1).all() or not np.equal(d.mean_team_size, np.floor(d.mean_team_size)).all():
        raise ValueError('固定样本必须是单篇且团队规模为整数')
    flow, diagnostics = [], []
    masks = []
    for m in METHODS:
        mask, diag = support(d, m, min_n)
        masks.append(mask)
        diagnostics.append(diag.assign(stage='initial_support', round=0))
        flow.append(flow_row(d.loc[mask], f'{m}_support', len(d)))
    current = d.loc[masks[0] & masks[1] & masks[2]].copy()
    flow.append(flow_row(current, 'intersection', len(d)))
    round_no = 0
    while not current.empty:
        round_no += 1
        keep = pd.Series(True, index=current.index)
        for m in METHODS:
            mask, diag = support(current, m, min_n)
            diagnostics.append(diag.assign(stage='intersection_check', round=round_no))
            keep &= mask
        if keep.all():
            break
        removed = int((~keep).sum())
        current = current.loc[keep].copy()
        flow.append(flow_row(current, 'simultaneous_support_pruning', len(d), round_no, removed))
    flow.append(flow_row(current, 'fixed', len(d), round_no))
    return current, flow, pd.concat(diagnostics, ignore_index=True)


def estimate(d, method, min_n=20):
    if d.empty:
        raise ValueError('没有共同样本，不生成估计')
    if d.duplicated(KEYS).any() or not np.isfinite(d.rank_score).all():
        raise ValueError('无效样本')
    if not d.pattern.isin(['mixed', 'new_only']).all() or not d.exposed.eq(d.pattern.eq('mixed')).all():
        raise ValueError('分组标签不一致')
    records = d.copy()
    if method == 'direct':
        records['_stratum'] = 'all'
        strata = ['_stratum']
    elif method in METHODS:
        mask, _ = support(d, method, min_n)
        if not mask.all():
            raise ValueError('固定样本存在支持不足，禁止静默删除')
        strata = ['year', method]
    else:
        raise ValueError('未知方案')
    counts = records.groupby(strata + ['exposed'], observed=True).size().unstack('exposed', fill_value=0)
    counts = counts.reindex(columns=[False, True], fill_value=0)
    if not counts.ge(min_n).all().all():
        raise ValueError('组人数不足')
    means = records.groupby(strata + ['exposed'], observed=True).rank_score.mean().unstack('exposed').reindex(counts.index)
    detail = counts.rename(columns={True: 'n_mixed', False: 'n_new_only'})
    detail['weight'] = counts.sum(axis=1)/len(records)
    detail['mean_mixed'] = means[True]
    detail['mean_new_only'] = means[False]
    # 同一列 weight 供两组使用；独立记录级核算，不改变输入行顺序。
    weight_lookup = detail.reset_index()
    records['_order'] = np.arange(len(records))
    records = records.merge(weight_lookup[strata + ['weight', 'n_mixed', 'n_new_only']], on=strata, validate='many_to_one').sort_values('_order')
    records['record_weight'] = records.weight/np.where(records.exposed, records.n_mixed, records.n_new_only)
    e = float((detail.weight*detail.mean_mixed).sum())
    u = float((detail.weight*detail.mean_new_only).sum())
    np.testing.assert_allclose(detail.weight.sum(), 1, atol=1e-12, rtol=0)
    for group, mean in [(True, e), (False, u)]:
        part = records.loc[records.exposed.eq(group)]
        np.testing.assert_allclose(part.record_weight.sum(), 1, atol=1e-12, rtol=0)
        np.testing.assert_allclose((part.rank_score*part.record_weight).sum(), mean, atol=1e-12, rtol=0)
    pd.testing.assert_frame_equal(d[IDENTITY].reset_index(drop=True), records[IDENTITY].reset_index(drop=True))
    row = dict(method=method, input_sample='S_fixed', fixed_sample_size=len(d),
               unique_authors=d.author_entity_id.nunique(), mixed_count=int(d.exposed.sum()),
               new_only_count=int((~d.exposed).sum()), retained_strata=len(detail),
               direct_mixed=d.loc[d.exposed, 'rank_score'].mean(),
               direct_new_only=d.loc[~d.exposed, 'rank_score'].mean(),
               standardized_mixed=e, standardized_new_only=u, difference=e-u)
    return row, detail.reset_index().assign(method=method), records


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def reproduce(d, archive):
    try:
        from scripts.paper_closure_checks import summarize
    except ModuleNotFoundError:
        from paper_closure_checks import summarize
    rows = []
    for name, method in [('coarse', 'coarse'), ('one_coarse', 'coarse'), ('one_fine', 'fine'), ('one_exact', 'exact')]:
        source = d.loc[d.paper_count.eq(1)] if name.startswith('one_') else d
        label = 'partners/full/' + name
        result, _, retained = summarize(source, ['year', method], label)
        actual = result.loc[result.metric.eq('rank_score')].iloc[0]
        expected = archive.loc[archive.scenario.eq(label) & archive.metric.eq('rank_score')]
        if len(expected) != 1:
            raise ValueError('归档基准缺失或重复')
        expected = expected.iloc[0]
        columns = ['input_rows', 'retained_rows', 'retained_e', 'retained_u', 'layers',
                   'retained_authors', 'raw_e', 'raw_u', 'retained_raw_e', 'retained_raw_u',
                   'standardized_e', 'standardized_u', 'difference']
        for col in columns:
            np.testing.assert_allclose(actual[col], expected[col], atol=1e-12, rtol=0,
                                       err_msg=f'{label}/{col}: 旧结果不一致，停止实验')
        independent, _, _ = estimate(retained, method)
        np.testing.assert_allclose(independent['difference'], expected.difference, atol=1e-12, rtol=0)
        rows.append(actual.to_dict() | {'max_abs_error': max(abs(actual[c]-expected[c]) for c in columns), 'passed': True})
    return pd.DataFrame(rows)


def run(output):
    output = Path(output)
    if output.exists():
        raise FileExistsError('输出目录已存在；请指定新目录')
    paths = dict(panel=ROOT/'work/PAPER_RAW_ABSOLUTE_20261005/analysis_author_year.parquet',
                 metadata=ROOT/'work/PAPER_RAW_ABSOLUTE_20261005/checks.json',
                 archived_metadata=ROOT/'reports/results/PAPER_RAW_ABSOLUTE_20261005/checks.json',
                 baseline=ROOT/'reports/results/PAPER_RAW_ABSOLUTE_20261005/comparison.csv')
    fingerprints = {k: sha(p) for k,p in paths.items()}
    metadata = json.loads(paths['metadata'].read_text(encoding='utf-8'))
    validate_version(metadata)
    validate_version(json.loads(paths['archived_metadata'].read_text(encoding='utf-8')))
    original = pd.read_parquet(paths['panel'])
    d = prepare(original)
    np.testing.assert_array_equal(d.paper_count, d.papers)
    d = d.loc[d.eligible & d.has_prior_coauthor & d.pattern.isin(['mixed', 'new_only'])].copy()
    baseline = reproduce(d, pd.read_csv(paths['baseline']))
    one = d.loc[d.paper_count.eq(1)].copy()
    fixed, flow, diagnostics = fixed_sample(one)
    flow = [flow_row(d, 'rq2', len(one)), flow_row(one, 'single_publication', len(one))] + flow
    results, details, record_tables = [], [], []
    for method in ['direct'] + METHODS if not fixed.empty else []:
        result, detail, records = estimate(fixed, method)
        results.append(result); details.append(detail)
        record_tables.append(records[IDENTITY + ['record_weight']].assign(method=method))
    # 准备阶段只读；基准复现与所有计算完成后才新建输出目录。
    pd.testing.assert_frame_equal(original, pd.read_parquet(paths['panel']))
    assert fingerprints == {k: sha(p) for k,p in paths.items()}
    output.mkdir(parents=True, exist_ok=False)
    comparison = pd.DataFrame(results)
    comparison.to_csv(output/'comparison.csv', index=False)
    baseline.to_csv(output/'baseline_reproduction.csv', index=False)
    pd.DataFrame(flow).to_csv(output/'sample_flow.csv', index=False)
    diagnostics.to_csv(output/'support_diagnostics.csv', index=False)
    fixed[IDENTITY + ['paper_count', 'mean_team_size']].to_csv(output/'fixed_keys.csv', index=False)
    if details:
        pd.concat(details, ignore_index=True).to_csv(output/'stratum_weights.csv', index=False)
        pd.concat(record_tables, ignore_index=True).to_csv(output/'record_weights.csv', index=False)
    checks = dict(scoring_basis=BASIS, analysis_unit='author-year',
                  inputs={k:str(p.relative_to(ROOT)) for k,p in paths.items()}, input_sha256=fingerprints,
                  git_head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                  code_sha256=sha(__file__), test_sha256=sha(ROOT/'tests/test_fixed_sample_standardization.py'),
                  min_group_per_stratum=20, coarse_edges=[0,10,20,'inf'], fine_edges=[0,5,10,15,20,30,50,'inf'],
                  checks=dict(baseline_reproduced=True, inputs_unchanged=True, unique_keys=True,
                              finite_scores=True, fixed_keys_labels_scores_identical=bool(results),
                              common_weights_sum_one=bool(results), record_weight_crosscheck=bool(results),
                              single_publication=True, integer_team_size=True,
                              support_rechecked=True, no_inference_performed=True),
                  analysis_available=bool(results), unmet_conditions=[] if results else ['No fixed common support'],
                  outputs_sha256={p.name:sha(p) for p in output.glob('*.csv')})
    (output/'checks.json').write_text(json.dumps(checks, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    lines = ['| Method | N | Mixed mean | New-only mean | Difference | Strata |', '|---|---:|---:|---:|---:|---:|']
    for r in results:
        lines.append(f"| {r['method']} | {r['fixed_sample_size']} | {r['standardized_mixed']:.9f} | {r['standardized_new_only']:.9f} | {r['difference']:+.9f} | {r['retained_strata']} |")
    table = '\n'.join(lines)
    retention = len(fixed)/len(one) if len(one) else 0
    methods_text = ', '.join(f"{r['method']} {r['difference']:+.9f}" for r in results)
    audit = f'''# 固定样本补充实验 / Fixed-sample sensitivity

四组既有结果已按未舍入归档值复现，绝对误差不超过 1e-12。
固定样本共 {len(fixed)} 条作者年度记录（不是同等数量的独立作者），涉及 {fixed.author_entity_id.nunique()} 位作者；Mixed {int(fixed.exposed.sum())} 条，New-only {int((~fixed.exposed).sum())} 条。
原始单篇候选样本 {len(one)} 条，最终仅保留 {retention:.2%}。因此结论不能推广到全部作者或全部单篇样本。

{table}

正值表示 Mixed 的描述性均值较高，负值表示 New-only 较高。所有行严格使用同一批记录、同一标签及原有得分。
具体方向以表为准：{methods_text}。直接比较与三种共同分层标准化的差别只涉及比较方式，不涉及作者重新分类或重新计分。
原 Fig. 3 同时改变样本与分层方法，本补充在固定样本上隔离比较标准化方案；它不取代原图，也不能把原图所有变化归因于团队规模。
各方案单独保留样本与固定样本的差别可结合 baseline_reproduction.csv 阅读；这是样本选择诊断，不是另一套总体估计。

不能写成合作模式提高产出、独立因果贡献、真实贡献差异或统计显著性。本轮未做显著性检验、回归或置信区间。
'''
    (output/'audit_report.md').write_text(audit, encoding='utf-8')
    readme = f'''# Fixed-sample standardization sensitivity (RQ2)

Purpose: compare Harmonic authorship score for Mixed vs Newly observed only, holding author-year keys, labels and scores fixed. This is descriptive sensitivity, not causal inference.

Data version: `{BASIS}` from the final PAPER_RAW_ABSOLUTE_20261005 annual panel. Eligibility and partner labels are reused unchanged; no NIH analysis or scoring recomputation.

Construction: begin with eligible prior-observed authors having prior partners and a mixed/new_only label; restrict to paper_count=1. Compute each rule's support on the full single-publication candidate sample, then intersect. Recheck every rule after intersection; if needed remove the union of unsupported records simultaneously and repeat until stable. Every support check and pruning round is logged. Empty support yields no estimates.

Rules: year × coarse (0,10], (10,20], (20,infinity); year × fine (0,5], (5,10], (10,15], (15,20], (20,30], (30,50], (50,infinity); year × exact integer mapped team size. Minimum 20 records per group per stratum. Pooled weight w=(n_mixed+n_new_only)/N is identical for both groups. The direct comparison uses no year/team standardization.

Results: {len(fixed)} / {len(one)} single-publication records retained ({retention:.2%}).

{table}

Limits: retained analytical population only; author-years are not independent authors. Different standardized values on identical records indicate method sensitivity, not an independent effect of team size or a statistically significant collaboration advantage.

Files: comparison.csv (four same-sample comparisons); baseline_reproduction.csv (four archived comparisons); sample_flow.csv (counts, unique authors, year counts and strata); support_diagnostics.csv (all strata, pass/fail and rounds); fixed_keys.csv (keys, labels and original scores); stratum_weights.csv and record_weights.csv (independent audit); checks.json (versions and checksums); audit_report.md (interpretation).

Reproduce from repository root, in the pandas/numpy environment (choose a NEW output directory):

```sh
python scripts/fixed_sample_standardization.py --output-dir reports/results/FIXED_SAMPLE_STANDARDIZATION_REPRO
python -m pytest tests/test_fixed_sample_standardization.py -q
```

Existing outputs are never overwritten. No Word documents or figures are changed. No Git commit or push is performed.
'''
    (output/'README.md').write_text(readme, encoding='utf-8')
    return checks, results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    _, result = run(args.output_dir)
    print(json.dumps(result, ensure_ascii=True, indent=2))
