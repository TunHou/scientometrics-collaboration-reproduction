# Frozen inputs for authorised replay

This directory contains the input inventory. The paths below are relative to an external replay directory. Obtain permission to use any required files and verify their original SHA-256 values against the historical freeze inventory before replay.

| Scope | Frozen inputs |
| --- | --- |
| Main analysis and S1 | Score tables, `checks.json`, and `raw_order_audit.csv` from `work/RAW_ABSOLUTE_SCORES_20261005/`, plus the original research ZIP supplied explicitly. The main analysis also uses the Ubuntu publication table, NIH coverage ZIP, corrected funding panel, and historical comparison baseline. |
| S1–S5 | Annual tables and checks under `work/PAPER_RAW_ABSOLUTE_20261005/`, plus frozen checks and baseline tables under `reports/results/PAPER_RAW_ABSOLUTE_20261005/`. |
| S1 and S4 | Historical publication–signature–institution relations, Ubuntu signature provenance, risk flags, and member mappings. S4 uses `work/AUTHOR_PAPER_DYNAMICS_20260915/author_year.parquet` and the disambiguation risk cohort. |
| Main analysis and S3 | NIH coverage and annual award-amount deliveries historically stored under `work/imported/funding-delivery-20260918/`. Missing observed links cannot establish absence of funding. |
| S5 | Frozen audit parameters, plotting inputs, tests, source metadata, and the original audit inputs. See the [replay instructions](../REPRODUCE.md). |

See [DATA_AVAILABILITY.md](../DATA_AVAILABILITY.md) for the scope of the package and access status.
