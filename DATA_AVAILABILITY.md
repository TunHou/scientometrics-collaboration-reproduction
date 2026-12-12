# Data availability and redistribution

The reproduction package contains frozen aggregate statistics, final figures, plotting inputs, and code. Restricted historical inputs, including row-level analysis data, author identity crosswalks and collaborator archives, are held separately. See the [input inventory](data/README.md) for the dependencies of the recorded replay. No external access route for these historical inputs has been confirmed.

Version 1.1.0 adds the [S6](results/S6/) and [S7](results/S7/) aggregate tables, historical validation summaries and [Fig. S2 materials](figures/S2/README.md). Detailed threshold diagnostics and year-specific sample flows remain internal. See the [inventory](PUBLIC_RELEASE_INVENTORY.md).

## Source records

| Source | Official terms | Recommended handling |
| --- | --- | --- |
| OpenAlex | OpenAlex releases its own data under CC0. Linked content can carry its own terms. [OpenAlex licensing documentation](https://help.openalex.org/data/licenses/) | Cite the source and snapshot. Share cleared metadata fields only. Check rights separately for any third-party content. |
| PubMed | NLM specifies download and reuse conditions. Abstracts can be copyrighted by third parties. [NLM terms and conditions](https://www.nlm.nih.gov/databases/download.html) | Refer readers to the official source. Acknowledge NLM, avoid implying endorsement, and label any redistributed historical extract as such. Check the applicable baseline or update terms and field-level rights. Exclude abstracts without clearance. |
| Crossref | Most bibliographic facts are reusable and Crossref-generated data are CC0. Abstracts can retain publisher or author copyright. [Crossref metadata licensing](https://www.crossref.org/documentation/retrieve-metadata/rest-api/rest-api-metadata-license-information/) | Cite the extraction and keep any abstract or linked full text outside the redistribution scope unless separately cleared. |
| NIH RePORTER | ExPORTER supplies downloadable project and linkage files. NIH distinguishes public-domain government material from third-party material. [ExPORTER](https://reporter.nih.gov/exporter) · [RePORTER API access guidance](https://api.reporter.nih.gov/) · [NIH copyright guidance](https://www.nih.gov/about-nih/frequently-asked-questions) | Cite the specific fiscal-year releases and dates. Verify field-level rights and notices before packaging records, particularly submitted text and identifying fields. |

## Licences and third-party materials

Copyright © 2026 Dunhou Li, Guoqing Yin, Yunhe Zhou, Jing Lin, Fan Yang, and Fei Chen, to the extent of their respective rights.

- **Software.** The [BSD 3-Clause License](LICENSE) applies to author-owned source code in `scripts/`, `tests/` and `figures/final_archive/scripts/`, as well as `figures/S2/plot_figS2.py`, including the original plotting scripts.
- **Results and figures.** The authors license their original 25 aggregate tables and the three S6–S7 aggregate CSVs in `results/`, plotting inputs in `figures/source/` and `figures/final_archive/source/`, artwork in `figures/final_archive/final/`, and the two plotting CSVs and Fig. S2 PDF in `figures/S2/` under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). This grant covers only rights the authors hold. When reusing these materials, credit the authors, identify the work and version, link to the licence and indicate any changes.
- **Third-party exceptions.** Third-party data, code, fonts and other materials remain under their original terms. Retain applicable copyright notices, citations and licence information. The PDFs embed DejaVu Sans font subsets. The [original font notices](LICENSE_DEJAVU.txt) accompany this release. Figures 2–4 retain the original C2PA content credentials. Neither author licence covers third-party credentials or grants rights to third-party source records.
- **Other materials.** The release includes the manuscript captions and provenance records for reference. The two grants above are limited to the specified materials. The historical row-level inputs and collaborator deliveries remain outside the release.

The package supports aggregate verification and figure regeneration. Full analytical replay requires authorised historical inputs and, for the S5 audit, the original audit environment. Current database downloads cannot replace the historical inputs or independently reconstruct the complete upstream workflow.
