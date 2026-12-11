"""固定既有面板与分组，只排除风险作者的观察记录。"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from .paper_closure_checks import METRICS, summarize
else:
    from paper_closure_checks import METRICS, summarize

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'work/PAPER_RAW_ABSOLUTE_20261005'
RISK = ROOT / 'work/imported/ubuntu-results-20260827/work/AUTHOR_DISAMBIGUATION_GLOBAL_RESOLUTION_20260826_R2/review_queue.parquet'


def cases(panel):
    funding = panel.assign(exposed=panel.has_within_1_year_project)
    partners = panel.loc[panel.eligible & panel.has_prior_coauthor & panel.pattern.isin(['mixed', 'new_only'])].copy()
    partners['exposed'] = partners.pattern.eq('mixed')
    return [
        ('funding/full/within_1_year/coarse', funding, ['year', 'coarse']),
        ('funding/full/within_1_year/one_fine', funding.loc[funding.papers.eq(1)], ['year', 'fine']),
        ('partners/full/coarse', partners, ['year', 'team_band']),
        ('partners/full/one_coarse', partners.loc[partners.papers.eq(1)], ['year', 'team_band']),
    ]


def evaluate(panel, risk_ids, min_n=20):
    if panel.duplicated(['author_entity_id', 'year']).any():
        raise ValueError('作者年度键重复')
    if panel[METRICS].isna().any().any() or not np.isfinite(panel[METRICS].to_numpy()).all():
        raise ValueError('指标存在缺失或非有限值')
    outputs, details, flows = [], [], []
    for label, original, keys in cases(panel):
        for scope in ['full', 'risk_excluded']:
            data = original if scope == 'full' else original.loc[~original.author_entity_id.isin(risk_ids)]
            flow = dict(scenario=label, scope=scope, original_rows=len(original),
                        input_rows=len(data), removed_risk_rows=len(original)-len(data),
                        input_authors=data.author_entity_id.nunique(),
                        input_e=int(data.exposed.sum()), input_u=int((~data.exposed).sum()))
            counts = data.groupby(keys+['exposed'], observed=True).size().unstack('exposed', fill_value=0).reindex(columns=[False, True], fill_value=0)
            if not counts.ge(min_n).all(axis=1).any():
                flows.append(dict(**flow, status='no_common_support', retained_rows=0,
                                  unsupported_rows=len(data), layers=0))
                continue
            result, detail, retained = summarize(data, keys, label, min_n=min_n)
            outputs.append(result.assign(scope=scope))
            details.append(detail.assign(scope=scope))
            flows.append(dict(**flow, status='ok', retained_rows=len(retained),
                              unsupported_rows=len(data)-len(retained), layers=int(result.layers.iloc[0])))
    return (pd.concat(outputs, ignore_index=True) if outputs else pd.DataFrame(),
            pd.concat(details, ignore_index=True) if details else pd.DataFrame(), pd.DataFrame(flows))


def run(output):
    if output.exists():
        raise ValueError('请使用新目录，不覆盖历史结果')
    info = json.loads((SOURCE/'checks.json').read_text(encoding='utf8'))
    if info.get('scoring_basis') != 'raw_absolute_position_full_byline_denominator_v2':
        raise ValueError('必须使用原始绝对位置及全署名分母')
    panel = pd.read_parquet(SOURCE/'analysis_author_year.parquet')
    risks = set(pd.read_parquet(RISK).author_entity_id)
    membership = pd.read_parquet(ROOT/'work/AUTHOR_PAPER_DYNAMICS_20260915/author_year.parquet')
    expected_risks = set(membership.loc[membership.view.eq('full'), 'author_entity_id']) - set(membership.loc[membership.view.eq('conservative'), 'author_entity_id'])
    assert risks == expected_risks, '风险队列与旧视图作者差集不一致'
    result, strata, flow = evaluate(panel, risks)
    old = pd.read_csv(ROOT/'reports/results/PAPER_RAW_ABSOLUTE_20261005/comparison.csv')
    baseline = result.query("scope == 'full'").merge(old, on=['scenario', 'metric'], suffixes=('_new', '_old'), validate='one_to_one')
    assert len(baseline) == 24
    for field in ['difference', 'standardized_e', 'standardized_u', 'retained_rows', 'layers']:
        np.testing.assert_allclose(baseline[field+'_new'], baseline[field+'_old'], atol=1e-12)
    full = result.query("scope == 'full'")
    filtered = result.query("scope == 'risk_excluded'")
    delta = full.merge(filtered, on=['scenario', 'metric'], suffixes=('_full', '_excluded'), validate='one_to_one', how='left')
    delta['difference_change'] = delta.difference_excluded-delta.difference_full
    def sign(values):
        return np.where(np.abs(values)<1e-12, 0, np.sign(values))
    delta['same_direction'] = sign(delta.difference_full) == sign(delta.difference_excluded)
    checks = dict(scoring_basis=info['scoring_basis'], source=str(SOURCE.relative_to(ROOT)),
                  risk_source=str(RISK.relative_to(ROOT)), global_risk_authors=len(risks),
                  panel_authors=panel.author_entity_id.nunique(), panel_rows=len(panel),
                  removed_authors=len(set(panel.author_entity_id)&risks),
                  removed_rows=int(panel.author_entity_id.isin(risks).sum()),
                  baseline_reproduced=True, risk_sources_agree=True, min_group_per_stratum=20,
                  rule='exclude_focal_author_year_only_keep_full_teams',
                  weight_rule='recompute pooled stratum weights within each scope; support may change',
                  limitation='descriptive sensitivity only; not rebuilt conservative network or causal inference')
    output.mkdir(parents=True)
    for name, frame in [('comparison', result), ('strata', strata), ('sample_flow', flow), ('changes', delta)]:
        frame.to_csv(output/(name+'.csv'), index=False, encoding='utf-8-sig')
    (output/'checks.json').write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(checks, ensure_ascii=False))
    print(delta.loc[delta.metric.isin(['rank_score', 'paper_count', 'degree']), ['scenario','metric','difference_full','difference_excluded','same_direction']].to_string(index=False))
    print(flow.to_string(index=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    run(parser.parse_args().output_dir)
