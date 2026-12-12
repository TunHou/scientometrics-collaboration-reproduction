# Counting rules and comparison populations in collaboration comparisons: evidence from cancer immunotherapy research

## Research overview

This public repository accompanies a manuscript prepared for *Scientometrics*. The study uses a sample of cancer immunotherapy and biomarker publications from 2018–2024 to examine how publication-credit rules and comparison populations affect descriptive contrasts in collaboration research.

Version **v1.1.0** adds [Table S6](results/S6/) on minimum within-stratum group sizes, [Table S7](results/S7/) comparing three counting rules, and [Fig. S2](figures/S2/README.md). See the [release inventory](PUBLIC_RELEASE_INVENTORY.md) for included and withheld materials.

## Research questions

1. How does annual credit concentration vary between harmonic and equal fractional counting?
2. How do comparisons between collaboration groups change under a common comparison population?
3. How do publication–project linkage coverage and comparison-population restrictions affect contrasts in the NIH-linked subset?

## Repository structure

| Path | Contents |
| --- | --- |
| [config/](config/) | Expected key values, frozen Git blob identities, and supplement mapping |
| [data/](data/) | Frozen input inventory and access constraints |
| [scripts/](scripts/) | Analysis entry points and archive verification |
| [results/](results/) | 25 original tables plus S6 and S7 aggregate results and validation records |
| [figures/](figures/) | Final artwork, plotting inputs, scripts, captions, and delivery evidence |
| [tests/](tests/) | Package verification and analysis tests on synthetic inputs |
| [PROVENANCE.tsv](PROVENANCE.tsv) | File-level origin and SHA-256 records |
| [MANIFEST.sha256](MANIFEST.sha256) | Checkout integrity manifest |

## Data sources

The study used bibliographic and project information from OpenAlex, PubMed, Crossref, and NIH RePORTER, together with historical study inputs and collaborator deliveries. This package includes aggregate results and plotting data. See [data availability](DATA_AVAILABILITY.md) for the input and redistribution boundaries.

## Installation

Use CPython 3.13. Activate a virtual environment stored outside the checkout before installing the pinned dependencies from the repository root.

```sh
python -m pip install -r requirements.txt
python -m pip check
```

## Reproduction instructions

Run the following checks from a clean checkout. The four original acceptance commands use the Python standard library. Install the pinned requirements for the extension checks and tests.

```sh
python -B scripts/acceptance.py package
python -B scripts/acceptance.py archive
python -B scripts/acceptance.py numbers
python -B scripts/acceptance.py figures
python -B scripts/stage6/verify.py
python -B -m pytest -p no:cacheprovider -q
```

To extract S7 from the frozen comparison and regenerate Fig. S2, use new paths outside the checkout.

```sh
python -B scripts/stage6/verify.py --extract ../S7.csv
python -B scripts/stage6/render.py ../FigS2-render
```

See [REPRODUCE.md](REPRODUCE.md) for the original six entry points and the S6 replay requiring authorised historical inputs.

## Figure and table mapping

The [figure map](figures/README.md) identifies the final files, plotting inputs, and underlying comparisons for Figs. 1–4 and Fig. S1. The main tables are under [results/main/](results/main/). The [supplement map](config/supplement.tsv) identifies tables S1–S5 and their analysis entry points. The [S6–S7 map](config/stage6_supplement.tsv) extends it. Fig. S2 plots S6 using the [original rendering script](figures/S2/plot_figS2.py) in an external directory.

## Validation results

For v1.0.0, the accepted study-side replay ran all six entry points and matched all 25 archived aggregate tables with zero numeric difference. The original test suite passed 63 tests. Independent rendering of the original five PDFs produced zero differing RGB pixels at 144 dpi in the recorded environment. [VALIDATION.md](VALIDATION.md) records the scope and limitations of these checks.

## Reproducibility limitations

Aggregate verification and figure regeneration can be run from this checkout. The frozen row-level inputs are held separately. Full analysis replay requires authorised historical inputs and, for S5, the historical audit environment. The historical sampling frame, joint inclusion probabilities, and elements of upstream NIH record processing are insufficiently documented for independent reconstruction. Current provider downloads cannot substitute for the historical inputs.

## Licences and attribution

The authors license their analysis, testing and plotting code under the [BSD 3-Clause License](LICENSE). Their aggregate results, plotting data and figures are available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) to the extent that they hold the relevant rights. Third-party components retain their original terms. See the [scope and exceptions](DATA_AVAILABILITY.md#licences-and-third-party-materials) and [DejaVu font notices](LICENSE_DEJAVU.txt).

## Citation information

See [CITATION.cff](CITATION.cff) for the manuscript title and author order. Cite version `v1.1.0` or the Git commit used. The licence field in the citation file describes the software.
