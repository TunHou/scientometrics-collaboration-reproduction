"""Verify S6 and S7 using only public aggregate files."""
import argparse
from pathlib import Path

import pandas as pd

from run import CFG, RELEASE, SCENARIOS, check, close, counting, read_csv

FIGURE = RELEASE / "figures/S2"


def verify_thresholds(a, b):
    thresholds = CFG["thresholds"]
    scenarios = ["partners/full/" + name for name in SCENARIOS]
    methods = ["direct", "coarse", "fine", "exact"]
    for frame, key, labels in [(a, "scenario", scenarios), (b, "method", methods)]:
        expected = pd.MultiIndex.from_product([thresholds, labels])
        actual = pd.MultiIndex.from_frame(frame[["threshold", key]])
        check(actual.is_unique and set(actual) == set(expected), "incomplete design")
    old = read_csv("main/comparison.csv").query("metric == 'rank_score'").set_index("scenario")
    diagnostics = read_csv("S2/support_diagnostics.csv").query("stage == 'initial_support'")
    for scenario, group in a.groupby("scenario"):
        check(group.sort_values("threshold").retained_rows.is_monotonic_decreasing, "support increased")
        source = old.loc[scenario]
        for r in group.itertuples():
            close([r.input_rows, r.original_direct_mixed_mean, r.original_direct_new_only_mean],
                  [source.input_rows, source.raw_e, source.raw_u])
            close(r.original_direct_difference, source.raw_e - source.raw_u)
            close(r.retained_mixed + r.retained_new_only, r.retained_rows)
            close(r.retained_fraction, r.retained_rows / r.input_rows)
            if scenario != scenarios[0]:
                method = SCENARIOS[scenario.split("/")[-1]]
                good = diagnostics.loc[(diagnostics.method == method) &
                                       (diagnostics.n_mixed >= r.threshold) &
                                       (diagnostics.n_new_only >= r.threshold)]
                close([r.retained_mixed, r.retained_new_only, r.retained_strata],
                      [good.n_mixed.sum(), good.n_new_only.sum(), len(good)])
            else:
                close(r.retained_rows, source.retained_rows)
                close(r.standardized_difference, source.difference)
            if r.threshold == 20:
                close([r.retained_rows, r.retained_unique_authors, r.retained_mixed, r.retained_new_only,
                       r.retained_strata, r.retained_direct_mixed_mean, r.retained_direct_new_only_mean,
                       r.standardized_mixed_mean, r.standardized_new_only_mean, r.standardized_difference,
                       r.positive_strata],
                      [source.retained_rows, source.retained_authors, source.retained_e, source.retained_u,
                       source.layers, source.retained_raw_e, source.retained_raw_u, source.standardized_e,
                       source.standardized_u, source.difference, source.positive_layers])
    empty = (a.threshold == 30) & (a.scenario == scenarios[-1])
    check(a.status.eq("NO_COMMON_SUPPORT").equals(empty) and a.status.eq("OK").equals(~empty), "S6 status")
    check(a.loc[empty, "retained_direct_mixed_mean":"total_change"].isna().all().all(), "undefined S6")
    check(a.loc[empty, "retained_unique_authors"].eq(0).all(), "empty authors")
    d = a.loc[~empty]
    close(d.retained_direct_difference, d.retained_direct_mixed_mean - d.retained_direct_new_only_mean)
    close(d.standardized_difference, d.standardized_mixed_mean - d.standardized_new_only_mean)
    close(d.population_change_component, d.retained_direct_difference - d.original_direct_difference)
    close(d.reweighting_component, d.standardized_difference - d.retained_direct_difference)
    close(d.total_change, d.standardized_difference - d.original_direct_difference)
    close(d.total_change, d.population_change_component + d.reweighting_component)
    for t, group in b.groupby("threshold"):
        exact = a.loc[(a.threshold == t) & (a.scenario == scenarios[-1])].iloc[0]
        for field, value in [("fixed_sample_size", exact.retained_rows),
                             ("unique_authors", exact.retained_unique_authors),
                             ("mixed_count", exact.retained_mixed), ("new_only_count", exact.retained_new_only)]:
            close(group[field], value)
        if t == 30:
            check(group.status.eq("NO_COMMON_SUPPORT").all() and group.retained_strata.eq(0).all()
                  and group.loc[:, "direct_mixed":"difference"].isna().all().all(), "undefined fixed")
            continue
        check(group.status.eq("OK").all(), "fixed status")
        close(group.direct_mixed, exact.retained_direct_mixed_mean)
        close(group.direct_new_only, exact.retained_direct_new_only_mean)
        close(group.difference, group.standardized_mixed - group.standardized_new_only)
        close(group.set_index("method").loc[["direct","exact"], "difference"],
              [exact.retained_direct_difference, exact.standardized_difference])
    old_fixed = read_csv("S2/comparison.csv").set_index("method")
    new_fixed = b.loc[b.threshold == 20].set_index("method")
    pd.testing.assert_frame_equal(new_fixed.loc[old_fixed.index, old_fixed.columns], old_fixed,
                                  rtol=0, atol=CFG["atol"])


def verify_plot(a, b):
    for name, table, key in [("threshold", a, "scenario"), ("fixed_sample", b, "method")]:
        plot = pd.read_csv(FIGURE / (name + "_plot_data.csv"), float_precision="round_trip")
        keys = ["threshold", key]
        pd.testing.assert_frame_equal(plot.set_index(keys).sort_index(),
                                      table[plot.columns].set_index(keys).sort_index(),
                                      rtol=0, atol=CFG["atol"])


def extract():
    main, _, audit = counting(read_csv("main/comparison.csv"))
    expected = read_csv("S7/unified_counting_comparison.csv")
    pd.testing.assert_frame_equal(main.reset_index(drop=True), expected, rtol=0, atol=CFG["atol"])
    check(audit["source_commit"] == CFG["release"], "source revision")
    return main


def verify():
    a = read_csv("S6/threshold_sensitivity.csv")
    b = read_csv("S6/fixed_sample_threshold_sensitivity.csv")
    verify_thresholds(a, b)
    verify_plot(a, b)
    main = extract()
    print("Verified 20 S6 scenarios, 20 fixed comparisons, 40 plotting rows and 6 S7 rows.")
    return main


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", type=Path, help="Write S7 to a new CSV outside this checkout.")
    args = parser.parse_args()
    rows = verify()
    if args.extract:
        check(not args.extract.resolve().is_relative_to(RELEASE), "Choose an external path")
        rows.to_csv(args.extract, mode="x", index=False, lineterminator="\n")
