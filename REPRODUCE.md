# Reproduction guide

## Level A · Public aggregate verification

Use CPython 3.13 and the commands in the [README](README.md). The package checks verify coverage and SHA-256, frozen Git blob identity, archived key values and S2 reweighting, and the original figure and source checksums. Use an external virtual environment and keep inputs, logs, and replay outputs outside the checkout.

### Tables S6–S7 and Fig. S2

From the repository root, choose unused external paths for generated files.

```sh
python -B scripts/stage6/verify.py
python -B scripts/stage6/verify.py --extract ../S7.csv
python -B scripts/stage6/render.py ../FigS2-render
```

The verifier checks the four scenarios and four fixed-sample methods at 5, 10, 15, 20 and 30. It reconciles initial single-publication support with the existing S2 diagnostics, checks the threshold-20 results against S2 and the main archive, and verifies the decomposition into population change and reweighting. At 30, exact-size and fixed-sample contrasts are undefined. The original direct contrast remains defined.

S7 is extracted from [the main archive](results/main/comparison.csv). Full, equal fractional and harmonic counting correspond to `paper_count`, `fractional_papers` and `rank_score`. Each comparison uses its original broad strata and threshold 20. RQ3 retains the ±1-year linkage window. The optional export contains only the six primary rows.

The rendering wrapper verifies both plotting tables and copies them with the original script into the external directory. Compare the generated PDF with [Fig. S2](figures/S2/FigS2.pdf) at 144 dpi. The plotting script itself writes beside its inputs. Always use the wrapper from a checkout.

### Original v1.0.0 figures

The original reproduction procedure is documented below for reference. The v1.1.0 checks verify their archived hashes.

The final PDFs passed independent pixel comparison in the accepted environment. Regeneration uses the bundled plotting code and plotting data. Copy [the complete figure archive](figures/final_archive/) to a separate working directory. From the copy, run:

```sh
python -B scripts/make_fig1.py
python -B scripts/plot_fig2_redesign.py
python -B scripts/plot_fig3_v3.py
python -B scripts/plot_fig4_v2.py
```

The scripts use the pinned Matplotlib and DejaVu Sans and write to `regenerated/`. The archived artwork is in `final/`. To compare PDF content at 144 dpi, render each archived PDF and its counterpart using `pdftoppm -r 144 -singlefile -png` with distinct output prefixes, then compare the RGB images. See the [figure mapping](figures/README.md) and [validation record](VALIDATION.md). Original scripts are retained for provenance.

## Level B · Historical analytical replay

### Table S6

Use the pinned environment and replace HISTORICAL_ROOT with an authorised external study directory. It must contain `work/PAPER_RAW_ABSOLUTE_20261005/analysis_author_year.parquet` and `checks.json` in that directory and in `reports/results/PAPER_RAW_ABSOLUTE_20261005/`. The panel includes the original disambiguation and eligibility results. The software verifies the panel hash and scoring basis before replay.

```sh
python -B scripts/stage6/run.py --historical-root HISTORICAL_ROOT --output ../S6-replay
```

The entry point applies the original support, fixed-sample iteration and estimation routines. It checks record identity and group weights in memory and compares both result tables to the archive before writing them into a new directory. Detailed diagnostics remain internal. The public CSVs alone cannot reconstruct author membership or independently re-estimate every contrast.

### Six original v1.0.0 entry points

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
