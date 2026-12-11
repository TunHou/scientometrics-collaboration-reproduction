"""论文收尾：现有比较的计分分解与单篇子样本检查，不拟合因果模型。"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
KEYS = ['author_entity_id', 'year', 'view']
METRICS = ['paper_count', 'mean_team_size', 'degree', 'fractional_papers',
           'rank_score', 'position_difference']
FINE = [0, 5, 10, 15, 20, 30, 50, np.inf]
INPUTS = {
    'panel': 'work/FUNDING_DELIVERY_CORRECTED_20260921/author_year_network_funding_panel_corrected.parquet',
    'scores': 'work/RANK_WEIGHTED_OUTPUT_20260917/author_year_scores.parquet',
    'paper_scores': 'work/RANK_WEIGHTED_OUTPUT_20260917/author_paper_scores.parquet',
    'teams': 'reports/results/AUTHOR_OUTPUT_DESCRIPTION_20260914/author_year_source.parquet',
    'partners': 'work/PARTNER_COMPOSITION_20260917/author_year_patterns.parquet',
}


def summarize(data, strata, label, min_n=20):
    """共同支持层内用合计人数加权；同时保留原样本和保留样本的直接均值。"""
    counts = data.groupby(strata + ['exposed'], observed=True).size().unstack('exposed', fill_value=0)
    counts = counts.reindex(columns=[False, True], fill_value=0)
    keep = counts.loc[counts.ge(min_n).all(axis=1)]
    if keep.empty:
        raise ValueError(f'{label}: 没有达到门槛的共同支持层')
    retained = data.merge(keep.reset_index()[strata], on=strata, validate='many_to_one')
    weights = keep.sum(axis=1) / keep.to_numpy().sum()
    rows, details = [], []
    for metric in METRICS:
        means = retained.groupby(strata + ['exposed'], observed=True)[metric].mean().unstack('exposed')
        means = means.reindex(keep.index)
        e = float((means[True] * weights).sum())
        u = float((means[False] * weights).sum())
        # 独立按记录权重计算，核对分层均值的加权结果。
        record_weights = keep.rename(columns={False: 'n_u', True: 'n_e'}).assign(w=weights).reset_index()
        check = retained.merge(record_weights, on=strata, validate='many_to_one')
        for exposure, expected, denominator in [(True, e, 'n_e'), (False, u, 'n_u')]:
            part = check.loc[check.exposed.eq(exposure)]
            np.testing.assert_allclose((part[metric] * part.w / part[denominator]).sum(), expected, atol=1e-12)
        rows.append(dict(
            scenario=label, metric=metric, input_rows=len(data), retained_rows=len(retained),
            retained_fraction=len(retained) / len(data), retained_authors=retained.author_entity_id.nunique(),
            retained_e=int(keep[True].sum()), retained_u=int(keep[False].sum()), layers=len(keep),
            raw_e=data.loc[data.exposed, metric].mean(), raw_u=data.loc[~data.exposed, metric].mean(),
            retained_raw_e=retained.loc[retained.exposed, metric].mean(),
            retained_raw_u=retained.loc[~retained.exposed, metric].mean(),
            standardized_e=e, standardized_u=u, difference=e-u,
            positive_layers=int(means[True].gt(means[False]).sum()),
        ))
        detail = keep.rename(columns={False: 'n_u', True: 'n_e'}).copy()
        detail['mean_e'] = means[True]
        detail['mean_u'] = means[False]
        detail['weight'] = weights
        details.append(detail.reset_index().assign(scenario=label, metric=metric))
    result = pd.DataFrame(rows)
    diff = result.set_index('metric').difference
    np.testing.assert_allclose(diff.rank_score, diff.fractional_papers + diff.position_difference, atol=1e-12)
    return result, pd.concat(details, ignore_index=True), retained


def run(output_dir):
    raise ValueError('历史分析入口已停用：旧署名分数无效。请运行 final_sample_sensitivity.py，显式提供原始署名顺序修复后的 --score-input。下方历史计算仅保留追溯，共用统计函数仍可使用。')
    if output_dir.exists():
        raise ValueError('输出目录已存在，请使用新目录；不覆盖历史结果')
    source = {name: pd.read_parquet(ROOT / path) for name, path in INPUTS.items()}
    panel, scores, teams = source['panel'], source['scores'], source['teams']
    for d in [panel, scores, teams]:
        assert not d.duplicated(KEYS).any()
    p = panel.merge(scores[KEYS + ['fractional_papers']], on=KEYS, how='left', validate='one_to_one')
    p = p.merge(teams[KEYS + ['mean_team_size']], on=KEYS, how='left', validate='one_to_one')
    p['position_difference'] = p.rank_score - p.fractional_papers
    assert len(p) == len(panel) and not p[METRICS].isna().any().any()
    assert np.isfinite(p[METRICS].to_numpy()).all()

    # 从作者论文表核对年度得分、完整论文分数守恒及单篇网络的确定性关系。
    ap = source['paper_scores'].query("view == 'full'").copy()
    assert not ap.duplicated(['paper_id', 'author_entity_id']).any()
    ap['team_size'] = ap.groupby('paper_id').author_entity_id.transform('size')
    ap['equal'] = 1 / ap.team_size
    expected_rank = (1 / ap['rank']) / (1 / ap['rank']).groupby(ap.paper_id).transform('sum')
    np.testing.assert_allclose(ap.rank_score, expected_rank, atol=1e-12)
    np.testing.assert_allclose(ap.groupby('paper_id').rank_score.sum(), 1, atol=1e-12)
    recalc = ap.groupby(['author_entity_id', 'year'], as_index=False).agg(
        calculated_rank=('rank_score', 'sum'), calculated_equal=('equal', 'sum'),
        calculated_papers=('paper_id', 'size'), calculated_team=('team_size', 'mean'))
    checked = p.query("view == 'full'").merge(recalc, on=['author_entity_id', 'year'], validate='one_to_one')
    assert len(checked) == len(recalc) == int(p.view.eq('full').sum())
    for a, b in [('rank_score', 'calculated_rank'), ('fractional_papers', 'calculated_equal'),
                 ('paper_count', 'calculated_papers'), ('mean_team_size', 'calculated_team')]:
        np.testing.assert_allclose(checked[a], checked[b], atol=1e-12)
    one = checked.query('paper_count == 1')
    np.testing.assert_allclose(one.degree, one.mean_team_size - 1, atol=1e-12)

    summaries, strata_tables = [], []
    for view in ['full', 'conservative']:
        for window in ['within_1_year', 'same_year']:
            d = p.loc[p.view.eq(view)].copy()
            d['exposed'] = d[window + '_nih_paper_count'].gt(0)
            d['coarse'] = pd.cut(d.mean_team_size, [0, 5, 10, 20, np.inf]).astype(str)
            d['fine'] = pd.cut(d.mean_team_size, FINE).astype(str)
            d['exact'] = d.mean_team_size
            prefix = f'funding/{view}/{window}/'
            versions = [('coarse', d, ['year', 'coarse']), ('fine', d, ['year', 'fine']),
                        ('one_fine', d.loc[d.paper_count.eq(1)], ['year', 'fine']),
                        ('one_exact', d.loc[d.paper_count.eq(1)], ['year', 'exact'])]
            fine_support = None
            for name, sample, keys in versions:
                result, detail, retained = summarize(sample, keys, prefix + name)
                summaries.append(result); strata_tables.append(detail)
                if name == 'fine':
                    fine_support = retained
            result, detail, _ = summarize(fine_support, ['year', 'coarse'], prefix + 'coarse_on_fine_support')
            summaries.append(result); strata_tables.append(detail)

    partners = source['partners'].merge(recalc[['author_entity_id', 'year', 'calculated_rank']],
                                       on=['author_entity_id', 'year'], how='left', validate='one_to_one')
    assert partners.calculated_rank.notna().all()
    partners['rank_score'] = partners.calculated_rank
    partners['paper_count'] = partners.papers
    partners['degree'] = partners.old_partners + partners.new_partners
    partners['position_difference'] = partners.rank_score - partners.fractional_papers
    partners['exposed'] = partners.pattern.eq('mixed')
    partners['fine'] = pd.cut(partners.mean_team_size, FINE).astype(str)
    partners['exact'] = partners.mean_team_size
    partners = partners.loc[partners.eligible & partners.has_prior_coauthor & partners.pattern.isin(['mixed', 'new_only'])]
    for view in ['full', 'conservative']:
        members = p.loc[p.view.eq(view), ['author_entity_id', 'year']]
        d = partners.merge(members, on=['author_entity_id', 'year'], validate='one_to_one')
        one = d.loc[d.paper_count.eq(1)]
        for name, sample, keys in [('coarse', d, ['year', 'team_band']),
                                   ('one_coarse', one, ['year', 'team_band']),
                                   ('one_fine', one, ['year', 'fine']),
                                   ('one_exact', one, ['year', 'exact'])]:
            result, detail, _ = summarize(sample, keys, f'partners/{view}/{name}')
            summaries.append(result); strata_tables.append(detail)
    result = pd.concat(summaries, ignore_index=True)
    # 复现前轮NIH比较，防止把连接或定义变化当成补充结果。
    previous = pd.read_csv(ROOT / 'work/FUNDING_NETWORK_EVALUATION_20260921/group_comparison.csv')
    for row in previous.itertuples():
        if row.metric not in METRICS:
            continue
        found = result.loc[result.scenario.eq(f'funding/{row.view}/{row.window}/coarse') & result.metric.eq(row.metric)].iloc[0]
        np.testing.assert_allclose(found.difference, row.standardized_difference, atol=1e-12)
        assert found.retained_rows == row.retained_rows
    info = dict(inputs=INPUTS, min_group_per_layer=20, fine_team_edges=[0,5,10,15,20,30,50,'inf'],
                full_author_years=len(checked), full_single_paper_author_years=int(checked.paper_count.eq(1).sum()),
                score_decomposition='rank_score = fractional_papers + position_difference; arithmetic, not causal',
                weighting='pooled retained author-year counts, same weights for both groups',
                inference='descriptive only; no p-values or confidence intervals; repeated/network-dependent observations',
                scope='post-hoc sensitivity checks; subpopulations differ; no causal percent explained',
                checks='original means reproduced; row-weight verification; score conservation; annual source reconciliation; single-paper identity')
    output_dir.mkdir(parents=True)
    result.to_csv(output_dir / 'comparison.csv', index=False, encoding='utf-8-sig')
    pd.concat(strata_tables, ignore_index=True).to_csv(output_dir / 'strata.csv', index=False, encoding='utf-8-sig')
    (output_dir / 'checks.json').write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(info, ensure_ascii=False))
    print(result.loc[result.metric.eq('rank_score'), ['scenario','input_rows','retained_rows','layers','standardized_e','standardized_u','difference','positive_layers']].to_string(index=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    run(parser.parse_args().output_dir)
