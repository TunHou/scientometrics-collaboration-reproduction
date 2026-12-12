# Reproduction guide

## Aggregate and archive verification

Use CPython 3.13 and the commands in the [README](README.md). The package checks verify coverage and SHA-256, frozen Git blob identity, archived key values and S2 reweighting, and the original figure and source checksums. Use an external virtual environment and keep inputs, logs, and replay outputs outside the checkout.

## Figure regeneration

The final PDFs passed independent pixel comparison in the accepted environment. Regeneration uses the bundled plotting code and plotting data. Copy [the complete figure archive](figures/final_archive/) to a separate working directory. From the copy, run:

```sh
python -B scripts/make_fig1.py
python -B scripts/plot_fig2_redesign.py
python -B scripts/plot_fig3_v3.py
python -B scripts/plot_fig4_v2.py
```

The scripts use the pinned Matplotlib and DejaVu Sans and write to `regenerated/`. The archived artwork is in `final/`. To compare PDF content at 144 dpi, render each archived PDF and its counterpart using `pdftoppm -r 144 -singlefile -png` with distinct output prefixes, then compare the RGB images. See the [figure mapping](figures/README.md) and [validation record](VALIDATION.md). Original scripts are retained for provenance.

## Replay using authorised frozen inputs

The historical inputs for full analytical replay are outside this repository. In a separate working directory, copy the analysis scripts and tests and stage authorised, checksum-verified inputs according to the [input inventory](data/README.md). Use fresh output directories. Substitute the approved local research archive for the example ZIP.

```sh
python -B scripts/final_sample_sensitivity.py --archive permitted-inputs/research.zip --score-input work/RAW_ABSOLUTE_SCORES_20261005/author_paper_scores.parquet --output-dir replay/main
python -B scripts/credit_allocation_sensitivity.py --archive permitted-inputs/research.zip --output-dir replay/S1
python -B scripts/fixed_sample_standardization.py --output-dir replay/S2
python -B scripts/nih_linkage_coverage_audit.py --output-dir replay/S3
python -B scripts/risk_author_sensitivity.py --output-dir replay/S4-risk
python -B scripts/final_inference_closure_audit.py --output-dir replay/S5
```

Preserve the historical input bytes, sample and disambiguation assignments. The study-side replay exposed the original frozen Git revision through a read-only `GIT_DIR` for the credit, S2, S3 and S5 entry points. S5 also requires the original freeze layout, historical inventory (including machine-specific references), tests and research archive. It launches analyses and pytest. That environment is outside the independent checkout.

From this repository, run `python -B scripts/acceptance.py compare REPLAY_CSV FROZEN_CSV` for each of the 25 archived tables. The comparison checks ordering, fields, nonnumeric content and numeric agreement within `1e-12`. The main replay produces the three matching main tables, including leave-one-year-out for S4. Compare the risk replay's `comparison.csv` with `results/main/risk_exclusion.csv`. S1, S2, S3 and S5 tables use matching names under `results/`.

## Upstream reconstruction

The archived analysis depends on historical source selection, disambiguation, and NIH linkage processing. The available documentation cannot independently recover the full sampling frame, joint inclusion probabilities, or the complete NIH upstream workflow.
