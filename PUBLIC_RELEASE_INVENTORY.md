# Release inventory · v1.1.0

## Included

| Material | Scope and rationale |
| --- | --- |
| Original v1.0.0 scientific files | Original analysis scripts, tests, configurations, 25 result tables, plotting inputs and five figure archives retained byte for byte. The versioned documentation and top-level manifests are updated. |
| [Table S6](results/S6/) | Two 20-row aggregate CSVs, including every threshold, signed difference and undefined comparison. The baseline JSON records historical checks and hashes. |
| [Table S7](results/S7/) | Six primary rows extracted from the frozen main comparison and the historical validation JSON. |
| [Fig. S2](figures/S2/) | Final PDF, original plotting code, two aggregate input files, delivery caption, final manuscript caption, checksums and instructions. |
| [Stage 6 code](scripts/stage6/), [configuration](config/stage6.json) and [tests](tests/test_stage6_public.py) | Parameterised historical replay, public checks, S7 extraction and external rendering. The configuration contains thresholds, checksums and rounded validation references. |

## Excluded

The detailed stratum diagnostics contain low group counts, including cells of one to four observations. The fixed-sample flow contains year-specific combinations that could facilitate differencing. Both remain internal. The optional 36-row scenario export duplicates existing public comparisons and is omitted. The release excludes study logs, the internal review archive and reports, the manuscript project, individual records, identity mappings and collaborator inputs. Optional duplicate SVG and PNG renders of Fig. S2 are omitted.

## Disclosure review

The new S6 tables contain population summaries without year-by-stratum cells or personal keys. The smallest non-empty group has 278 observations. Across adjacent thresholds within a scenario the smallest non-zero change in group size is 17. The fixed-sample summaries use the exact-size supported populations. The plot adds only selected aggregate fields. S7 restates already released quantities. The review covered direct differencing, file metadata, identifiers, local paths and credential patterns. Aggregate checks cannot rule out all linkage risks with external information. The release retains the original third-party exceptions and [access restrictions](DATA_AVAILABILITY.md).
