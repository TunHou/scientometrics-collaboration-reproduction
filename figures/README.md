# Figures and plotting inputs

The paths in the table refer to the [final figure archive](final_archive/). The artwork represents the accepted APA manuscript snapshot. The figure scripts write to `regenerated/` inside the copy described in the [reproduction guide](../REPRODUCE.md).

| Figure | Archived artwork | Script under `scripts/` | Actual inputs and frozen comparison |
| --- | --- | --- | --- |
| Fig. 1 | [PDF](final_archive/final/Fig1.pdf) · [SVG](final_archive/final/Fig1.svg) | make_fig1.py | Nine embedded sample-flow counts, cross-checked against the archived counts and main comparison. |
| Fig. 2 | [PDF](final_archive/final/Fig2.pdf) · [SVG](final_archive/final/Fig2.svg) | plot_fig2_redesign.py | `source/annual_credit_schemes.csv`, schemes A and B. Cross-checked against S1 and the main concentration table. |
| Fig. 3 | [PDF](final_archive/final/Fig3.pdf) · [SVG](final_archive/final/Fig3.svg) | plot_fig3_v3.py | `source/fig3_means_source.csv`, `source/fig3_main_source.csv`, and `source/figS2_fixed_source.csv` (historical filename for the Fig. 3d input). Cross-checked against the main comparison and S2. |
| Fig. 4 | [PDF](final_archive/final/Fig4.pdf) · [SVG](final_archive/final/Fig4.svg) | plot_fig4_v2.py | `source/fig4_source_data.csv` and 12 embedded means. Cross-checked against the NIH ±1-year comparison. The first row of panel d corresponds to the weighted credit contrast in panel c. |
| Fig. S1 | [PDF](final_archive/final/FigS1.pdf) · [SVG](final_archive/final/FigS1.svg) | plot_fig2_redesign.py | `source/annual_credit_schemes.csv`, annual B−C and D−A contrasts. Top-decile share differences are in percentage points. |

The [outer source files](source/) are the frozen reconciliation extracts. See the [supplement map](../config/supplement.tsv) for S1–S5 tables. [Fig. S2](S2/README.md) uses the S6 threshold and fixed-sample summaries. Its separate directory preserves the original five-figure archive.
