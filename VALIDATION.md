# Validation record

## Accepted source candidate, 11 December 2026

The package was exported from `39b25550b8f8a691e9593ba8f60ea8d8f47e7ba8`. The study freeze is `bd981ae8ba5ce86d692a69d648d7af4fd24adc06` and the preparation snapshot is `c220300049f19a92b8d91c16d31bb6f5f144c796`.

| Check | Recorded result |
| --- | --- |
| Archive and package | `python -B verify_snapshot.py` verified 29 files. The original package check verified all payload SHA-256 values. |
| Key numbers and aggregate calculations | `acceptance.py numbers` verified 43 values, with maximum difference `4.9245227079e-7` from recorded values that include rounded manuscript numbers. S2 reweighting across four methods had maximum difference `1.214564161151e-17`. Fig. 2–4 reconciliation covered 14, 8, and 12 rows. |
| Dependencies and tests | CPython 3.13.14 on Windows x64 passed dependency installation and `pip check`. Linux x86-64 wheel resolution was tested by dry run. `python -X utf8 -B -m pytest -p no:cacheprovider -q` passed 63 tests, including 59 synthetic-input tests and four package tests. Two pandas FutureWarnings were recorded. |
| Frozen replay | All six analysis entry points exited successfully in an isolated study-side environment. All 64 source freeze checks passed before and after replay. S5 independently checked the 64 entries, matched 34 outputs byte for byte, and passed 55 tests with two pandas FutureWarnings. |
| Replay against aggregate archive | `acceptance.py compare` matched all 25 tables with zero numeric difference, identical order and nonnumeric content. Main, S1, S2, S3, S4 risk exclusion and S5 contributed 3, 3, 5, 9, 1 and 4 tables. |

The study-side environment reused the frozen inputs, selected sample and disambiguation. Execution logs and the row-level inventory remain with the original study. S4 validation uses the coarse risk groupings in the frozen archive. The archive comparison history supplies the evidence for full replay.

## Accepted final artwork

- The delivery ZIP SHA-256 is `07cfbcb30382dae16ec9a79eb85231fae646cd31c48ba6a00054b49b65f4ad1e`. ZIP CRC and all 26 delivery manifest entries passed before release editing.
- Frozen values were checked against 281 plotting inputs and embedded values using decimal arithmetic. The maximum difference was approximately `1.55e-14` against a tolerance of `1e-12`.
- Four portable scripts regenerated five PDFs with Python 3.13.14, NumPy 2.5.2, pandas 2.3.3 and Matplotlib 3.10.8. Poppler 26.11.0 rendered the archived and regenerated PDFs with `pdftoppm -r 144 -singlefile -png`. Pillow counted zero differing RGB pixels for each pair. Fig. 1–4 and Fig. S1 measured 1425×850, 1040×516, 1655×1143, 1664×1115 and 1040×555 pixels. This comparison used the full PDFs before LaTeX clipping and establishes raster equality in that environment.
- Prior metadata checks found no author metadata, annotations, forms or executable actions in the PDFs and no executable SVG content or external references. Fig. 2–4 retain their original C2PA provenance credentials. The signature trust chain was outside the prior check.

The release checkout checks are separate from these recorded study-side runs.

## Independent release checkout, 11 December 2026

The checks below ran from a fresh Git clone on Windows using an external CPython 3.13.14 virtual environment.

| Command or inspection | Observed result |
| --- | --- |
| `python -m pip install -r requirements.txt` and `python -m pip check` | Pinned environment installed with no broken requirements. |
| `python -B scripts/acceptance.py package` and `git fsck --full --strict` | 86 manifest entries and the Git object database verified. |
| `python -B scripts/acceptance.py archive` | 29 files matched their frozen Git blobs. |
| `python -B scripts/acceptance.py numbers` | 43 key values passed. S2 reweighting matched across all four methods within `1.214564161151e-17`. The outer source tables reconciled for Figs. 2–4. |
| `python -B scripts/acceptance.py figures` | 25 unedited delivery entries matched, including all 10 final artwork files and all five archived input CSVs. The repository manifest covers the revised figure guide. |
| `python -B -m pytest -p no:cacheprovider -q` | 63 passed with two pandas FutureWarnings in the frozen S2 tests. |
| Documentation path check | All 45 local Markdown links resolved. Every command in the README was exercised. |
| Four plotting commands in the reproduction guide, then `pdftoppm -r 144 -singlefile -png` and Pillow | Five regenerated PDFs matched the archived renders pixel for pixel. Regeneration left all ten final files in the copy byte-identical. |
| Tracked-file inventory, text pattern scan, aggregate header review, pypdf and SVG XML inspection | All files are regular Git entries. The scan found no common credential patterns, personal paths or direct identifier fields in the aggregate CSVs. Original tracing scripts contain generic `/mnt/data` paths. PDFs showed no author field, annotations, form or action indicators in the inspected locations. SVG checks found no scripts or external element references. C2PA attachments were retained byte for byte. |

The scientific replay and historical upstream processing were outside this release checkout run.

## v1.1.0 release verification

The public checks ran in a clean export using an external CPython 3.13.14 environment on Windows. All 76 public tests passed (63 existing and 13 new), with two existing pandas FutureWarnings and no skips. The original 11 internal Stage 6 tests also passed separately. They depend in part on withheld diagnostics. The earlier academic review recorded a subset of nine tests.

- The 25 original result tables, scientific scripts, earlier tests, configurations, plotting inputs and five original figure archives matched v1.0.0 byte for byte. The original acceptance commands verified 29 frozen Git blobs, 43 key values and 25 original figure delivery files.
- Public checks covered all 20 scenario rows, 20 fixed-sample rows, six primary S7 rows and 40 plotting rows. The threshold-20 results matched the archived main and S2 values within 1e-12. At 30 the exact-size and fixed-sample contrasts were undefined. S7 was re-extracted from the archive. Ten-decimal references use a rounding tolerance of 5e-11.
- Independent comparison with the frozen supplementary source matched 160 S6 cells and 42 S7 cells at printed precision. All six archived PDFs matched the manuscript project byte for byte.
- Fig. S2 SHA-256 is `828c671a7afd3648ae0bf357452fe4fab26612d114352fe79294c582e0a1d436`. Its original script ran in a new external directory with NumPy 2.5.2, pandas 2.3.3, Matplotlib 3.10.8, Agg and DejaVu Sans. Poppler 26.11.0 rendered the archived and regenerated PDFs at 144 dpi. Pillow 12.3.0 and NumPy found zero differing RGB pixels across 1040 × 905 pixels. Rendering equality is specific to this environment.

The S6 baseline JSON records the earlier study-side analysis. In that record, `release_files` counts entries in the v1.0.0 manifest. This release check used aggregate outputs and tested the replay adapter separately. Historical row-level replay and regeneration of Figs. 1–4 and S1 were outside this run.
