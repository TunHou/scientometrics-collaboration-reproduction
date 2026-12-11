"""局部修正NIH交付面板，不改变原始链接、金额和网络指标。"""
import argparse
import io
import json
from pathlib import Path
import zipfile

import pandas as pd

KEYS = ['author_entity_id', 'year', 'view']
WINDOWS = ['same_year', 'within_1_year', 'within_2_years']
ROOT = Path(__file__).resolve().parents[1]


def repair(panel, scores, authors, links):
    for frame in [panel, scores]:
        if frame[KEYS].isna().any().any() or frame.duplicated(KEYS).any():
            raise ValueError('作者年度视图键缺失或重复')
    out = panel.merge(scores[KEYS+['papers','rank_score']], on=KEYS,
                      how='left', validate='one_to_one', sort=False)
    if out[['papers','rank_score']].isna().any().any():
        raise ValueError('署名得分或年度论文数未完整匹配')
    if out.observed_paper_count.ne(out.papers).any():
        raise ValueError('交付的实际年度论文数与已修正基准不一致')
    unique = authors[['paper_id','author_entity_id','publication_year']].drop_duplicates()
    actual = unique.groupby(['author_entity_id','publication_year']).size().rename('actual').reset_index().rename(columns={'publication_year':'year'})
    check = out.merge(actual,on=['author_entity_id','year'],how='left',validate='many_to_one')
    if check.actual.isna().any() or check.actual.ne(check.papers).any():
        raise ValueError('独立论文关系重计数不一致')
    out['paper_count_delivery_legacy'] = out.paper_count
    out['paper_count'] = out.papers.astype(int)
    out = out.drop(columns='papers')
    counts = []
    for window in WINDOWS:
        if links[window].isna().any() or not links[window].isin([True,False]).all():
            raise ValueError('时间窗标记必须为布尔值')
        papers = set(links.loc[links.evidence_tier.eq('high') & links[window], 'paper_id'])
        if not papers.issubset(set(unique.paper_id)):
            raise ValueError('high论文缺少作者关系')
        high = unique[unique.paper_id.isin(papers)][['author_entity_id','publication_year']].drop_duplicates().rename(columns={'publication_year':'year'})
        column = 'high_'+window
        out = out.merge(high.assign(**{column:True}),on=['author_entity_id','year'],how='left',validate='many_to_one',sort=False)
        out[column] = out[column].eq(True)
        for view,g in out.groupby('view'):
            exposed = g[g[column]]
            counts.append(dict(view=view,window=window,total_author_year_rows=len(g),
                               author_year_rows=len(exposed),unique_authors=exposed.author_entity_id.nunique()))
    return out, pd.DataFrame(counts)


def read_table(archive, basename):
    names=[n for n in archive.namelist() if Path(n).name==basename]
    if len(names)!=1:
        raise ValueError('压缩包内目标表缺失或重名: '+basename)
    return pd.read_parquet(io.BytesIO(archive.read(names[0])))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-zip',type=Path,required=True)
    parser.add_argument('--scores',type=Path,required=True,help='原始署名顺序修复输出中的 author_year_scores.parquet')
    parser.add_argument('--output-dir',type=Path,required=True)
    args=parser.parse_args()
    if args.output_dir.exists():
        raise ValueError('输出目录已存在，拒绝覆盖')
    score_info=json.loads((args.scores.parent/'checks.json').read_text(encoding='utf8'))
    if score_info.get('order_source') != 'raw_OpenAlex_array_mapped_through_signature_provenance':
        raise ValueError('署名分数必须来自已验证的原始顺序，不接受旧适配位置')
    if score_info.get('scoring_basis') != 'raw_absolute_position_full_byline_denominator_v2':
        raise ValueError('必须保留原始绝对位置和全署名分母，不接受缺人后重新排序的分数')
    with zipfile.ZipFile(args.audit_zip) as z:
        panel=read_table(z,'author_year_network_funding_panel.parquet')
        authors=read_table(z,'paper_author_funding_exposure.parquet')
        links=read_table(z,'paper_project_window_links.parquet')
    fixed,counts=repair(panel,pd.read_parquet(args.scores),authors,links)
    pd.testing.assert_frame_equal(fixed[panel.columns.drop('paper_count')].reset_index(drop=True),
                                  panel.drop(columns='paper_count').reset_index(drop=True))
    changed=int(fixed.paper_count.ne(fixed.paper_count_delivery_legacy).sum())
    checks=dict(input_archive=args.audit_zip.name,score_source=str(args.scores),
                order_source=score_info['order_source'],
                scoring_basis=score_info['scoring_basis'],
                rows=len(fixed),corrected_paper_count_rows=changed,
                missing_rank_scores=int(fixed.rank_score.isna().sum()),
                duplicate_keys=int(fixed.duplicated(KEYS).sum()),
                unchanged_original_columns_except_paper_count=True,
                high_count_rule='Separate view counts; never add full and conservative.',
                scope='Local correction only; no new identity matching, funding allocation or causal analysis.')
    args.output_dir.mkdir(parents=True)
    fixed.to_parquet(args.output_dir/'author_year_network_funding_panel_corrected.parquet',index=False)
    counts.to_csv(args.output_dir/'high_exposure_sample_counts.csv',index=False,encoding='utf-8-sig')
    (args.output_dir/'checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(checks,ensure_ascii=False))
    print(counts.to_string(index=False))


if __name__=='__main__':
    main()
