# Fig. S2 — Minimum within-stratum group size

[FigS2.pdf](FigS2.pdf) is the archived manuscript figure. The [final caption](manuscript_caption.tex) comes from the frozen supplementary source. [CAPTION.md](CAPTION.md) preserves the longer plotting-package caption.

The two plotting CSVs select fields from the [Table S6 aggregates](../../results/S6/) produced at study revision `e78b811e020243806eca25233581f7590fb080f5`. The [manifest](MANIFEST.sha256) retains the delivery hashes of the five original files included here. The repository manifest covers the complete directory.

Run the external-directory wrapper in the [reproduction guide](../../REPRODUCE.md). The unmodified source script writes beside its inputs and must be run only in a separate copy. The wrapper copies the two CSVs and script into a new directory and creates PDF, SVG and PNG files there. The dashed line marks 20. At 30 the exact-size retained count is zero and the corresponding contrasts are undefined. Panel c holds membership fixed within each threshold.
