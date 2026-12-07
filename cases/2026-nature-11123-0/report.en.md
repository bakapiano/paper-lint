# Technical Data Verification Note: `10.1038/s41586-026-11123-0`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** Mechanisms of transcriptional regulation by salicylic acid receptors
- **Journal:** *Nature*, Vol. 659, Issue 8139, pp. 177–185
- **Publication Date:** 2026-09-16
- **Article DOI:** [`10.1038/s41586-026-11123-0`](https://doi.org/10.1038/s41586-026-11123-0)
- **Public Source Data Host:** [Nature Article Page (Electronic Supplementary Material)](https://www.nature.com/articles/s41586-026-11123-0) (full structured metadata in [`provenance.json`](provenance.json))

### Public Dataset Inventory

| Filename | Dataset Label | Public Source URL | Size (Bytes) | SHA-256 Checksum | Workbook Layout |
| :--- | :--- | :--- | :---: | :--- | :--- |
| `41586_2026_11123_MOESM5_ESM.xlsx` | Source Data Fig. 1 | `https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11123-0/MediaObjects/41586_2026_11123_MOESM5_ESM.xlsx` | `17484` | `1f7310c4fb382d5a65e9f51329a1f426a664aff9417395d55b908242675a8b5f` | `5` visible sheets, `0` formula cells |
| `41586_2026_11123_MOESM7_ESM.xlsx` | Source Data Fig. 4 | `https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11123-0/MediaObjects/41586_2026_11123_MOESM7_ESM.xlsx` | `39399` | `7efaae185407aea818a8fd6e090bc763d4b9ea46f2b65d16c820cc3736e56b9c` | `24` visible sheets, `0` formula cells |
| `41586_2026_11123_MOESM12_ESM.xlsx` | Source Data Extended Data Fig. 10 | `https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11123-0/MediaObjects/41586_2026_11123_MOESM12_ESM.xlsx` | `17182` | `cbeb11aae2690e305f985d2ba7b85c6e2bd1682ba2af31112212cff58ff72932` | `8` visible sheets, `0` formula cells |

### Inspection Scope & Method
All cell coordinates, condition labels, raw Office Open XML (OOXML) `<v>` strings, cell type attributes, edit distances, MAD modified *z*-scores, and Welch two-sample *t*-test values reported below were extracted directly from the unmodified Springer Nature `.xlsx` Source Data ZIP archives (`37` visible worksheets across the `3` cited workbooks; `0` hidden worksheets; `0` Excel formula cells) and cross-checked with `openpyxl`, `numpy`, and `scipy` via the standalone script [`verify.py`](verify.py). All three quantitative observations below occur in ChIP-qPCR replicate tables inside `41586_2026_11123_MOESM7_ESM.xlsx`, `41586_2026_11123_MOESM12_ESM.xlsx`, and `41586_2026_11123_MOESM5_ESM.xlsx`.

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from publicly downloadable Source Data files associated with the publication listed above. It documents verifiable cell-level correspondences and sensitivity calculations for scientific clarification only, and makes no claim or inference regarding data-generation intent, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

### Observation 1: Within-Column Integer-Shifted Replicate Pairs Preserving `15` Raw IEEE-754 Decimal Digits (`41586_2026_11123_MOESM7_ESM.xlsx :: Figure 4e`)

In `41586_2026_11123_MOESM7_ESM.xlsx`, worksheet **`Figure 4e`** (`Col-0 H3K27me3`, `B7:B10`), replicates `3` and `4` (`B9`, `B10`) share **`15` identical raw OOXML decimal digits** with replicates `1` and `2` (`B7`, `B8`) while differing by exact integers (`-2.000000000000000` and `-7.000000000000000`):

| Cell A | Raw OOXML `<v>` (Cell A) | Cell B | Raw OOXML `<v>` (Cell B) | Exact Difference (`B − A`) | Edit Distance (`d_lev`) | Shared Raw XML Decimal Tail |
| :---: | :--- | :---: | :--- | :---: | :---: | :---: |
| `Figure 4e!B7` | `22.960065728704599` | `Figure 4e!B9` | `20.960065728704599` | `-2.000000000000000` | `1` | `15` |
| `Figure 4e!B8` | `23.207205174966301` | `Figure 4e!B10` | `16.207205174966301` | `-7.000000000000000` | `2` | `15` |

In the adjacent `Col-0 IgG` column (`A7:A10`), stored decimal precision shifts between rows `7–8` and rows `9–10`: `A7` (`0.76034718174327587`) and `A8` (`1.3151885328702626`) carry `16–17` decimal digits, whereas `A9` (`1.0796330000000001`, clean `1.079633`) and `A10` (`0.92624099999999998`, clean `0.926241`) are `6`-decimal-place numbers. Comparing `Col-0 H3K27me3` (`B7:B10`, `n = 4`, `mean = 20.8336`, `SD = 3.2442`) against `tpl tpr1 tpr4 H3K27me3` (`D7:D10`, `n = 4`, `mean = 9.2071`, `SD = 2.3707`) yields Welch `t = 5.7871`, `p = 0.001580`; restricting `Col-0 H3K27me3` to `B7:B8` (`n = 2`, `mean = 23.0836`, `SD = 0.1748`) against `D7:D10` yields Welch `t = 11.6438`, `p = 0.001231`.

---

### Observation 2: Cross-File Digit-Preserving Integer Differences (`+40`, `+20`, `-20`, `-10`) Across Shared ChIP-qPCR Replicates (`41586_2026_11123_MOESM12_ESM.xlsx` ↔ `41586_2026_11123_MOESM7_ESM.xlsx`)

Twenty-two ChIP-qPCR replicate cells match bit-for-bit (`max |diff| = 0.00e+00`, `22 / 22` exact raw OOXML `<v>` matches) between `41586_2026_11123_MOESM12_ESM.xlsx` (`Extended Data Fig. 10a`, `10e`, `10f`) and `41586_2026_11123_MOESM7_ESM.xlsx` (`Figure 4u`, `4v`):
- **`SARD1 H3K27me3` (`8 / 8` exact):** `Extended Data Fig. 10a` (`A8, A9, B8, B9, C8, C9, D8, D9`) ↔ `Figure 4u` (`B8, B9, F8, F9, D8, D9, H8, H9`).
- **`SARD1 H3ac` (`8 / 8` exact):** `Extended Data Fig. 10e` (`A6, A7, B6, B7, C6, C7, D6, D7`) ↔ `Figure 4v` (`B8, B9, F8, F9, D8, D9, H8, H9`).
- **`WRKY70 H3ac` (`6 / 6` exact):** `Extended Data Fig. 10f` (`A8, A9, B8, C8, C9, D8`) ↔ `Figure 4v` (`B15, B16, F15, D15, D16, H15`).

Within the corresponding `WRKY70` replicate positions, **`4` cell pairs** differ by exact single-digit multiples of `10` (`+40.000000`, `+20.000000`, `-20.000000`, `-10.000000`) while retaining all **`5` trailing decimal digits** (`d_lev = 1`). All `4` entries in `41586_2026_11123_MOESM12_ESM.xlsx` fall well within normal Iglewicz–Hoaglin MAD modified *z*-score bounds (`|M_i| <= 1.743 < 3.5`):

| Locus & Condition | `MOESM12` Cell & Raw `<v>` | `MOESM7` Cell & Raw `<v>` | Exact Difference (`MOESM7 − MOESM12`) | `d_lev` | Shared Decimal Tail | `MOESM12` MAD `M_i` |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `WRKY70 npr4-4D H3K27me3` | `Extended Data Fig. 10b!D8`: `18.974640000000001` (`18.97464`) | `Figure 4u!H15`: `58.974640000000001` (`58.97464`) | `+40.000000` | `1` | `5` | `+0.440` |
| `WRKY70 npr4-4D H3K27me3` | `Extended Data Fig. 10b!D9`: `22.102239999999998` (`22.10224`) | `Figure 4u!H16`: `42.102240000000002` (`42.10224`) | `+20.000000` | `1` | `5` | `+1.205` |
| `WRKY70 Col-0 H3ac` | `Extended Data Fig. 10f!B9`: `97.289540000000002` (`97.28954`) | `Figure 4v!F16`: `77.289540000000002` (`77.28954`) | `-20.000000` | `1` | `5` | `+1.743` |
| `WRKY70 npr4-4D H3ac` | `Extended Data Fig. 10f!D9`: `55.219970000000004` (`55.21997`) | `Figure 4v!H16`: `45.219970000000004` (`45.21997`) | `-10.000000` | `1` | `5` | `+1.083` |

#### Quantitative Sensitivity Comparison
Substituting the corresponding `Extended Data Fig. 10b` (`D8:D9`) and `Extended Data Fig. 10f` (`B9`, `D9`) values into `Figure 4u` and `Figure 4v` alters group standard deviations and shifts three two-sample Welch *t*-tests across the `α = 0.05` threshold (`p < 0.05` in `Figure 4u/4v` vs `p > 0.07` with the `Extended Data Fig. 10b/10f` values):

| Comparison | Dataset Variant | Group 1 Mean ± SD | Group 2 Mean ± SD | SD Ratio (`MOESM7 / MOESM12`) | Welch `t` | Welch `p` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`Figure 4u` `WRKY70 H3K27me3`** (`npr4-4D mock` vs `Col-0 mock`) | `Figure 4u` (`H13:H16` vs `F13:F16`) | `57.9247 ± 10.9643` | `8.1405 ± 1.7132` | `0.4236` | `8.9723` | `0.002415` |
| **`Figure 4u` `WRKY70 H3K27me3`** (`npr4-4D mock` vs `Col-0 mock`) | With `ED Fig. 10b` `D8:D9` | `42.9247 ± 25.8814` | `8.1405 ± 1.7132` | — | `2.6821` | `0.074217` |
| **`Figure 4v` `WRKY70 H3ac`** (`Col-0 mock` vs `npr4-4D mock`) | `Figure 4v` (`F13:F16` vs `H13:H16`) | `61.0003 ± 18.0813` | `32.1573 ± 13.5060` | `0.7124` / `0.7870` | `2.5560` | `0.046230` |
| **`Figure 4v` `WRKY70 H3ac`** (`Col-0 mock` vs `npr4-4D mock`) | With `ED Fig. 10f` `B9`, `D9` | `66.0003 ± 25.3796` | `34.6573 ± 17.1609` | — | `2.0461` | `0.093239` |
| **`Figure 4v` `WRKY70 H3ac`** (`Col-0 SA` vs `Col-0 mock`) | `Figure 4v` (`G13:G16` vs `F13:F16`) | `103.3188 ± 23.9665` | `61.0003 ± 18.0813` | `0.7124` | `2.8192` | `0.032892` |
| **`Figure 4v` `WRKY70 H3ac`** (`Col-0 SA` vs `Col-0 mock`) | With `ED Fig. 10f` `B9` | `103.3188 ± 23.9665` | `66.0003 ± 25.3796` | — | `2.1381` | `0.076495` |

---

### Observation 3: Within-Row `IgG` / ChIP Correspondences in `Figure 4u` and `Figure 1g` and Text-Stored Cell in `Figure 4h`

1. **`41586_2026_11123_MOESM7_ESM.xlsx :: Figure 4u` (`C13` vs `G13`):** In the `WRKY70` table, row `13` records `C13` (`Col-0 SA IgG`, raw OOXML `<v>` = `1.356479`) and `G13` (`Col-0 SA H3K27me3`, raw OOXML `<v>` = `2.3564790000000002`), differing by exactly **`+1.000000`** while preserving all **`6` trailing decimal digits** (`.356479`, `d_lev = 1`).
2. **`41586_2026_11123_MOESM5_ESM.xlsx :: Figure 1g` (`D10` vs `J10`):** Cell `D10` (`IgG npr1-1+SA`, raw OOXML `<v>` = `0.658057`) and cell `J10` (`polII npr1-1+SA`, raw OOXML `<v>` = `0.658057`) are identical (`diff = 0.00e+00`, raw XML exact `True`), whereas all remaining replicate cells in columns `D` (`D7:D9`) and `J` (`J7:J9`) are distinct.
3. **`41586_2026_11123_MOESM7_ESM.xlsx :: Figure 4h` (`A7`):** Cell `A7` (`Col-0 IgG`) is stored as a shared text string (`t="s"`, `'1.000000'`) rather than a numeric cell (`t="n"`), whereas the other `15` data cells in `A7:D10` (`15 / 16`) are stored as numeric floats.

---

## 3. Plausible Procedural / Benign Explanations

Before drawing conclusions about how these cell-level differences originated, several realistic procedural or technical causes merit consideration:

1. **Manual Transcription, Copy-Paste, or Keyboard Entry Errors:** During manual transfer of qPCR Ct-derived enrichment values between analysis spreadsheets, GraphPad Prism tables, and separate figure Source Data files, a single-cell copy-paste can place an `IgG` value into an adjacent ChIP column (`Figure 1g!D10` ↔ `J10`), and keyboard re-entry or drag-fill/auto-increment behavior in Excel can leave leading digits shifted by an integer (`+1` in `Figure 4u!C13` ↔ `G13`) or store a formatted numeric string as text (`Figure 4h!A7`).
2. **Version-Control Mix-Ups Across Linked Source Data Workbooks:** Because `Extended Data Fig. 10` (`41586_2026_11123_MOESM12_ESM.xlsx`) and `Figure 4u–v` (`41586_2026_11123_MOESM7_ESM.xlsx`) share `22` verbatim ChIP-qPCR replicate entries, uploading different revision snapshots of an underlying master spreadsheet could introduce discrepancies between panels. However, because the `4` differing `WRKY70` entries differ by exact multiples of `10` (`+40`, `+20`, `-20`, `-10`) while preserving `5` identical decimal digits, clarifying which workbook reflects the raw qPCR export requires the uncompiled amplification/Ct logs.
3. **Spreadsheet Template Reuse or Partial Overwriting:** Reusing a two-replicate worksheet block (`B7:B8` in `Figure 4e`) or partially overwriting prior ChIP-qPCR columns when assembling a four-replicate Source Data sheet could account for the abrupt precision shift in `Figure 4e!A7:A10` (`16–17` digits vs `6` digits), though determining why `B9` and `B10` retain `15` identical raw IEEE-754 decimal digits from `B7` and `B8` with exact `-2` and `-7` integer offsets requires original qPCR exports.
4. **Normalization or Formula-Paste Artifacts:** Differences in baseline normalization (e.g., fold-enrichment over `IgG` or input) can shift entire columns uniformly, although the cell-specific offsets observed here (`-2` vs `-7` in `Figure 4e`; `+40` vs `+20` in `Figure 4u`; `0` vs `-20` and `0` vs `-10` in `Figure 4v`) are non-uniform within the same column and therefore cannot be explained by a single column-wide additive or multiplicative constant.

---

## 4. Open Technical Questions

The verifiable numerical observations in Section 2 raise the following open technical questions that cannot be resolved from the published Excel workbooks alone:

1. **Origin of within-column integer offsets in `Figure 4e` (`Col-0 H3K27me3`):** How `Figure 4e!B9` (`20.960065728704599`) and `B10` (`16.207205174966301`) in `41586_2026_11123_MOESM7_ESM.xlsx` came to retain `15` identical raw OOXML decimal digits from `B7` (`22.960065728704599`) and `B8` (`23.207205174966301`) while differing by exact integers (`-2` and `-7`), alongside the precision shift in adjacent `Col-0 IgG` (`A7:A8` vs `A9:A10`), remains an open technical question resolvable via raw qPCR Ct records.
2. **Reconciliation of the four `WRKY70` discrepancies between `Extended Data Fig. 10b/10f` and `Figure 4u/4v`:** Given the `22` verbatim shared replicate cells between `41586_2026_11123_MOESM12_ESM.xlsx` and `41586_2026_11123_MOESM7_ESM.xlsx`, which workbook reflects the primary qPCR measurements for the `4` `WRKY70` cells differing by exact multiples of `10` (`ED Fig. 10b!D8` vs `Fig. 4u!H15`: `+40`; `ED Fig. 10b!D9` vs `Fig. 4u!H16`: `+20`; `ED Fig. 10f!B9` vs `Fig. 4v!F16`: `-20`; `ED Fig. 10f!D9` vs `Fig. 4v!H16`: `-10`), and how those values relate to the three `WRKY70` statistical comparisons summarized in Observation 2, warrants verification against original instrument exports.
3. **Origin of within-row `IgG`/ChIP correspondences in `Figure 4u` and `Figure 1g`:** Whether the exact `+1.000000` difference preserving `6` decimal digits between `Figure 4u!C13` (`1.356479`) and `G13` (`2.3564790000000002`) in `41586_2026_11123_MOESM7_ESM.xlsx`, the exact cell match between `Figure 1g!D10` and `J10` (`0.658057`) in `41586_2026_11123_MOESM5_ESM.xlsx`, and the text-stored entry at `Figure 4h!A7` (`'1.000000'`) reflect spreadsheet-entry or copy-paste artifacts during table compilation remains resolvable via the underlying raw qPCR spreadsheets.

---

## Reproducibility

All SHA-256 checksums, workbook inventories, cell coordinates, raw OOXML `<v>` strings, edit distances, MAD modified *z*-scores, and Welch *t*-test sensitivity statistics reported above can be reproduced independently using Python 3.10+ with `openpyxl`, `numpy`, and `scipy` on a directory containing the three unmodified Springer Nature Source Data `.xlsx` files listed in [`provenance.json`](provenance.json):

```bash
python verify.py --dir <path_to_source_data_directory>
```
