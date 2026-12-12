"""Two Stage 6 comparisons. Write aggregates only, into a new directory."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

RELEASE = Path(__file__).resolve().parents[2]
CFG = json.loads((RELEASE / "config/stage6.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(RELEASE / "scripts"))
import fixed_sample_standardization as s2

SCENARIOS = {"coarse": "coarse", "one_coarse": "coarse", "one_fine": "fine", "one_exact": "exact"}
MAIN = {"RQ2": "partners/full/coarse", "RQ3": "funding/full/within_1_year/coarse"}
RULES = {"paper_count": "Full", "fractional_papers": "Equal fractional", "rank_score": "Harmonic"}
PANEL = Path("work/PAPER_RAW_ABSOLUTE_20261005/analysis_author_year.parquet")
SOURCE = "results/main/comparison.csv"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def close(a, b):
    np.testing.assert_allclose(a, b, atol=CFG["atol"], rtol=0, equal_nan=False)


def read_csv(name):
    return pd.read_csv(RELEASE / "results" / name, float_precision="round_trip")


def population(root):
    for folder in [root / "reports/results/PAPER_RAW_ABSOLUTE_20261005", root / PANEL.parent]:
        s2.validate_version(json.loads((folder / "checks.json").read_text(encoding="utf-8")))
    data = s2.prepare(pd.read_parquet(root / PANEL))
    check(data.paper_count.eq(data.papers).all(), "paper counts")
    d = data.loc[data.eligible & data.has_prior_coauthor & data.pattern.isin(["mixed", "new_only"])]
    check(d.team_band.astype(str).eq(pd.cut(d.mean_team_size, [0, 10, 20, np.inf], labels=["<=10", "(10,20]", ">20"]).astype(str)).all(), "RQ2 bands")
    return d, d.loc[d.paper_count.eq(1)]


def estimate(d, method, threshold):
    row, detail, records = s2.estimate(d, method, threshold)
    pd.testing.assert_frame_equal(d[s2.IDENTITY].reset_index(drop=True),
                                  records[s2.IDENTITY].reset_index(drop=True))
    close(detail.weight, (detail.n_mixed + detail.n_new_only) / len(d))
    close(row["difference"], row["standardized_mixed"] - row["standardized_new_only"])
    return row, detail


def comparison(d, method, threshold, scenario):
    mask, diag = s2.support(d, method, threshold)
    kept = d.loc[mask]
    diag = diag.assign(threshold=threshold, scenario=scenario, stage="initial_support", round=0)
    counts = diag.n_mixed + diag.n_new_only
    diag["weight"] = counts.where(diag.supported) / len(kept) if len(kept) else np.nan
    e, u = d.loc[d.exposed, "rank_score"].mean(), d.loc[~d.exposed, "rank_score"].mean()
    out = dict(threshold=threshold, scenario=scenario, input_rows=len(d), retained_rows=len(kept),
               retained_fraction=len(kept)/len(d), retained_unique_authors=kept.author_entity_id.nunique(),
               retained_mixed=int(kept.exposed.sum()), retained_new_only=int((~kept.exposed).sum()),
               retained_strata=int(diag.supported.sum()), original_direct_mixed_mean=e,
               original_direct_new_only_mean=u, original_direct_difference=e-u)
    if kept.empty:
        return dict(out, status="NO_COMMON_SUPPORT"), diag
    r, detail = estimate(kept, method, threshold)
    direct = r["direct_mixed"] - r["direct_new_only"]
    diff = r["difference"]
    out.update(retained_direct_mixed_mean=r["direct_mixed"], retained_direct_new_only_mean=r["direct_new_only"],
               retained_direct_difference=direct, standardized_mixed_mean=r["standardized_mixed"],
               standardized_new_only_mean=r["standardized_new_only"], standardized_difference=diff,
               positive_strata=int((detail.mean_mixed > detail.mean_new_only).sum()),
               population_change_component=direct-(e-u), reweighting_component=diff-direct,
               total_change=diff-(e-u), status="OK")
    close(out["total_change"], out["population_change_component"] + out["reweighting_component"])
    return out, diag


def threshold_analysis(archive, root):
    all_rows, one = population(root)
    rows, fixed_rows, diagnostics, flows = [], [], [], []
    initial = read_csv("S2/support_diagnostics.csv").query("stage == 'initial_support'")
    for t in CFG["thresholds"]:
        for name, method in SCENARIOS.items():
            source = all_rows if name == "coarse" else one
            row, diag = comparison(source, method, t, "partners/full/" + name)
            rows.append(row)
            diagnostics.append(diag)
            if name != "coarse":
                original = initial.loc[initial.method.eq(method)]
                eligible = original.loc[(original.n_mixed >= t) & (original.n_new_only >= t)]
                close(row["retained_rows"], (eligible.n_mixed + eligible.n_new_only).sum())
        fixed, flow, audit = s2.fixed_sample(one, t)
        flows.extend(dict(item, threshold=t) for item in flow)
        rounds = audit.loc[audit.stage.eq("intersection_check")].copy()
        if not rounds.empty:
            rounds["weight"] = np.nan
            diagnostics.append(rounds.assign(threshold=t, scenario="fixed"))
        for method in ["direct"] + s2.METHODS:
            if fixed.empty:
                result = dict(method=method, input_sample="S_fixed", fixed_sample_size=0, unique_authors=0,
                              mixed_count=0, new_only_count=0, retained_strata=0, status="NO_COMMON_SUPPORT")
            else:
                result, detail = estimate(fixed, method, t)
                result["status"] = "OK"
                if method != "direct":
                    detail = detail.rename(columns={method: "stratum"})
                    diagnostics.append(detail.assign(supported=True, stage="fixed_weights",
                        threshold=t, scenario="fixed", round=flow[-1]["round"]))
            fixed_rows.append(dict(threshold=t, **result))
    a, b = pd.DataFrame(rows), pd.DataFrame(fixed_rows)
    for _, g in a.groupby("scenario"):
        check(g.retained_rows.is_monotonic_decreasing, "support monotonicity")
    base = archive.loc[archive.metric.eq("rank_score")].set_index("scenario")
    cols = dict(input_rows="input_rows", retained_rows="retained_rows", retained_fraction="retained_fraction",
                retained_unique_authors="retained_authors", retained_mixed="retained_e", retained_new_only="retained_u",
                retained_strata="layers", original_direct_mixed_mean="raw_e", original_direct_new_only_mean="raw_u",
                retained_direct_mixed_mean="retained_raw_e", retained_direct_new_only_mean="retained_raw_u",
                standardized_mixed_mean="standardized_e", standardized_new_only_mean="standardized_u",
                standardized_difference="difference", positive_strata="positive_layers")
    observed = a.query("threshold == 20").set_index("scenario")
    errors = {}
    for key, column in cols.items():
        expected = base.loc[observed.index, column]
        close(observed[key], expected)
        errors[key] = float((observed[key]-expected).abs().max())
    frozen = read_csv("S2/comparison.csv").set_index("method").select_dtypes("number")
    calculated = b.query("threshold == 20").set_index("method").loc[frozen.index, frozen.columns]
    close(calculated, frozen)
    flow = pd.DataFrame(flows)
    original_flow = read_csv("S2/sample_flow.csv").iloc[2:].reset_index(drop=True)
    pd.testing.assert_frame_equal(flow.query("threshold == 20")[original_flow.columns].reset_index(drop=True),
                                  original_flow, atol=CFG["atol"], rtol=0)
    validation = dict(atol=CFG["atol"], main_max_errors=errors,
                      fixed_max_error=float((calculated-frozen).abs().max().max()),
                      initial_support_counts_checked=15, baseline_flow_matched=True,
                      same_keys_labels_scores_verified=True, record_weights_checked=True)
    return a, b, pd.concat(diagnostics, ignore_index=True), flow, validation


def counting(archive):
    rows = []
    for scenario, group in archive.loc[archive.metric.isin(RULES)].groupby("scenario"):
        check(set(group.metric) == set(RULES) and len(group) == 3, scenario)
        check(group[["input_rows","retained_rows","retained_authors","retained_e","retained_u","layers"]]
              .nunique().eq(1).all(), "inconsistent archive")
        for metric, rule in RULES.items():
            s = group.loc[group.metric.eq(metric)].iloc[0]
            direct = s.raw_e - s.raw_u
            close(s.standardized_e - s.standardized_u, s.difference)
            close(s.retained_e + s.retained_u, s.retained_rows)
            rows.append(dict(research_question="RQ2" if scenario.startswith("partners/") else "RQ3",
                scenario=scenario, counting_rule=rule, retained_rows=s.retained_rows,
                group_1_count=s.retained_e, group_0_count=s.retained_u,
                direct_group_1_mean=s.raw_e, direct_group_0_mean=s.raw_u, direct_difference=direct,
                retained_direct_difference=s.retained_raw_e-s.retained_raw_u,
                standardized_group_1_mean=s.standardized_e, standardized_group_0_mean=s.standardized_u,
                standardized_difference=s.difference, direct_sign=int(np.sign(direct)),
                standardized_sign=int(np.sign(s.difference)), sign_reversal=direct*s.difference < 0,
                source_file=SOURCE, source_commit=CFG["release"]))
    data = pd.DataFrame(rows)
    main = data.loc[data.scenario.isin(MAIN.values())].sort_values("research_question", kind="stable")
    errors = {}
    for rq, scenario in MAIN.items():
        sub = main.loc[main.scenario.eq(scenario)]
        close(sub.direct_difference, sub.retained_direct_difference)
        actual = sub[["direct_difference","standardized_difference"]].to_numpy()
        error = abs(actual - CFG["rounded_reference_differences"][rq]).max()
        check(error <= 5e-11, "ten-decimal reference mismatch")
        errors[rq] = float(error)
    return main, data, dict(source_commit=CFG["release"], source_sha256=s2.sha(RELEASE/SOURCE),
        reference_max_error=errors, rounded_reference_tolerance=5e-11, archive_atol=CFG["atol"],
        evidence="final_sample_sensitivity.compare_case passes one sample and keys per scenario. "
                 "paper_closure_checks.summarize fixes exposure, support, rows and weights before its metric loop.",
        scope="Source code and frozen aggregate verification. No new row-level RQ3 replay.")


def replay(root, output):
    """Replay S6 only in an authorised environment. Export reviewed aggregate schemas only."""
    check(not output.exists(), "Choose a new output directory")
    check(s2.sha(root / PANEL) == CFG["panel_sha256"], "panel mismatch")
    a, b, _, _, _ = threshold_analysis(read_csv("main/comparison.csv"), root)
    check(s2.sha(root / PANEL) == CFG["panel_sha256"], "panel changed")
    frames = {"threshold_sensitivity": a, "fixed_sample_threshold_sensitivity": b}
    for name, frame in frames.items():
        pd.testing.assert_frame_equal(frame, read_csv(f"S6/{name}.csv"), atol=CFG["atol"], rtol=0)
    output.mkdir(parents=True, exist_ok=False)
    for name, frame in frames.items():
        frame.to_csv(output / (name + ".csv"), index=False, na_rep="NA")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Replay Table S6 with authorised historical inputs.")
    parser.add_argument("--historical-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    replay(args.historical_root, args.output)
