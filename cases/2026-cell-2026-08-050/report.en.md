# Technical Data Verification Note: `10.1016/j.cell.2026.08.050`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** Microbial signaling coordinates group oviposition and predator defense in migratory locusts
- **Journal:** *Cell*, PII `S0092-8674(26)01061-5`
- **Publication Date:** 2026-09
- **Article DOI:** [`10.1016/j.cell.2026.08.050`](https://doi.org/10.1016/j.cell.2026.08.050) (PMID: `42777705`)
- **Public Supplemental Files:** Cell / Elsevier Supplemental Data ([`provenance.json`](provenance.json))

### Public Dataset Inventory
File provenance metadata is recorded in [`provenance.json`](provenance.json). The observations below pertain to two public supplemental Excel workbooks:

| Filename | Public Source URL | Size (Bytes) | SHA-256 Checksum | Workbook Layout |
| :--- | :--- | :---: | :--- | :--- |
| `1-s2.0-S0092867426010615-mmc3.xlsx` | `https://ars.els-cdn.com/content/image/1-s2.0-S0092867426010615-mmc3.xlsx` | `433631` | `08c82b05bac2ec68640904e79ab6055e10586802004de5f1ead83827d45476df` | `10` visible sheets, `0` formula cells |
| `1-s2.0-S0092867426010615-mmc4.xlsx` | `https://ars.els-cdn.com/content/image/1-s2.0-S0092867426010615-mmc4.xlsx` | `19897` | `59bd952cd1bb5966d6d22f09075443c1fccb7de264d9cc46724d414ed841ec76` | `1` visible sheet (`p vaule`), `0` formula cells |

### Inspection Scope & Method
All cell coordinates, condition labels, raw Office Open XML (OOXML) `<v>` and `<f>` strings, and statistical checks reported below were extracted directly from the unmodified `.xlsx` ZIP archives and cross-checked with `openpyxl`, `numpy`, and `scipy` via the standalone script [`verify.py`](verify.py). Across both inspected workbooks (`11` visible worksheets total), `0` Excel formulas and `0` hidden worksheets are present; all numeric entries are stored as static literals.

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from publicly downloadable supplemental workbooks associated with the publication listed above. It documents verifiable cell-level correspondences and numerical sensitivity checks for scientific clarification only, and makes no claim or inference regarding data-generation motives, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

### Observation 1: Identical GC-MS Chromatogram Across Three Conditions in `Figure 3` (Panels E, I, and K) with Four Differing Terminal Scans (`1-s2.0-S0092867426010615-mmc3.xlsx`)

In worksheet `Figure 3` of `1-s2.0-S0092867426010615-mmc3.xlsx`:
- All `453/453` raw OOXML `<v>` entries in Panel E `E. roggenkampii` (`Figure 3!O3:O455`) match Panel I `E. roggenkampii + 10mg Lys` (`Figure 3!U3:U455`) verbatim, with peak raw `<v> = '9269345'` (`9269345.0`) at row `331` (`RT = '16.725919999999999' min`). Within Panel I, a separate column labeled `E. roggenkampii` (`S3:S455`) records a distinct baseline trace peaking at `'7448895'` (`7448895.0`, row `337`).
- Comparing `Figure 3!O3:O414` (Panel E) against Panel K `L-Lysine-12C6,14N2` (`Figure 3!AL5:AL416`, `412` scans), the first `408/412` consecutive cells (`O3:O410` vs `AL5:AL412`) match verbatim in raw OOXML `<v>` strings, while the final `4` cells differ as follows:

| Panel E Cell | Panel E Raw OOXML `<v>` | Panel K Cell | Panel K Raw OOXML `<v>` | Numeric Delta (`K - E`) |
| :--- | :--- | :--- | :--- | :---: |
| `Figure 3!O411` | `136252.29999999999` | `Figure 3!AL413` | `389326.1` | `+253073.8` |
| `Figure 3!O412` | `127153.3` | `Figure 3!AL414` | `364221.5` | `+237068.2` |
| `Figure 3!O413` | `123195.3` | `Figure 3!AL415` | `268919.59999999998` | `+145724.3` |
| `Figure 3!O414` | `123338.1` | `Figure 3!AL416` | `338842.9` | `+215504.8` |

---

### Observation 2: Identical Multi-Hundred-Scan GC-MS Chromatograms Under Distinct Condition Labels (`Figure 1`, `Figure 3`, `Figure S3`)

Across worksheets `Figure 1`, `Figure 3`, and `Figure S3` of `1-s2.0-S0092867426010615-mmc3.xlsx`, six chromatogram pairs labeled with distinct biological or treatment conditions match verbatim across `183` to `229` consecutive scans in raw OOXML `<v>` strings:

| Source Range & Condition Label | Target Range & Condition Label | Exact Raw `<v>` Matches | First & Last Shared Raw `<v>` |
| :--- | :--- | :---: | :--- |
| `Figure 1!AB410:AB638` (`G-eggs`, Panel J) | `Figure S3!Q3:Q231` (`S-female`, Panel D) | `229 / 229` | `62008.89`, `71927.839999999997` |
| `Figure 1!AF410:AF638` (`soil`, Panel J) | `Figure S3!V3:V231` (`S-Germ-depleted pod foam`, Panel D) | `229 / 229` | `34997.49`, `41171.910000000003` |
| `Figure 1!AF410:AF638` (`soil`, Panel J) | `Figure S3!AO3:AO231` (`S-Germ-depleted pod foam`, Panel M) | `229 / 229` | `34997.49`, `41171.910000000003` |
| `Figure 3!E3:E185` (`sterilized G-pod foams`, Panel B) | `Figure S3!E94:E276` (`sterilized G-pod foams/UV`, Panel B) | `183 / 183` | `106688.6`, `24128.14` |
| `Figure S3!E48:E276` (`sterilized G-pod foams/UV`, Panel B) | `Figure S3!T3:T231` (`S-Germ-depleted female`, Panel D) | `229 / 229` | `43662.86`, `24128.14` |
| `Figure S3!E48:E276` (`sterilized G-pod foams/UV`, Panel B) | `Figure S3!AM3:AM231` (`S-Germ-depleted female`, Panel M) | `229 / 229` | `43662.86`, `24128.14` |

---

### Observation 3: High Cell-Level Overlap and Directional Differences Between `10-6 246-TMP` and `10-5 246-TMP` in `Figure 4` Panel G

In `Figure 4` Panel G (`1-s2.0-S0092867426010615-mmc3.xlsx`, `6` replicates × `13` timepoints from `0 h` to `24 h`, `78` cells per dose block):
- Comparing `10-6 246-TMP` (`BK3:BP15`) with `10-5 246-TMP` (`BQ3:BV15`), `55/78` (`70.5%`) cells are identical, whereas every other pairwise combination among the five dose blocks (`sugar_water` `BE3:BJ15`, `10-6` `BK3:BP15`, `10-5` `BQ3:BV15`, `10-4` `BW3:CB15`, and `10-3` `CC3:CH15`) shares between `12/78` (`15.4%`) and `20/78` (`25.6%`) exact cells.
- Per-replicate raw `<v>` match counts between `BK3:BP15` and `BQ3:BV15` are: Replicate 1 (`BK` vs `BQ`): `4/13`; Replicate 2 (`BL` vs `BR`): `12/13`; Replicate 3 (`BM` vs `BS`): `6/13`; Replicate 4 (`BN` vs `BT`): `13/13`; Replicate 5 (`BO` vs `BU`): `13/13`; Replicate 6 (`BP` vs `BV`): `7/13`.
- Across the `23/78` differing cells, `10-5` is strictly lower than `10-6` in `21/23` cells and strictly higher in `2/23` cells (two-sided exact binomial `p = 6.60419e-05`). At `24 h` (row `15`), mean ± SD survival is `0.8833 ± 0.0557` for `10-6` versus `0.8433 ± 0.0774` for `10-5`.

---

### Observation 4: Identical `8/8` Egg Preference Replicates Accompanied by `3/8` Differing Paired Egg-Pod Preference Cells (`Figure 1` Panel O vs `Figure 2` Panel J)

Comparing `Figure 1` Panel O (`10-3 2,4,6-TMP`) with `Figure 2` Panel J (`WT`) in `1-s2.0-S0092867426010615-mmc3.xlsx` and the reported summary *p*-values in `1-s2.0-S0092867426010615-mmc4.xlsx` (`p vaule`):
- All `8/8` egg oviposition preference cells (`Figure 1!AZ4:AZ11` vs `Figure 2!F92:F99`) match verbatim in raw OOXML `<v>` strings, and `mmc4.xlsx` lists the same *p*-value (`p=0.01415`) at both `C42` (`egg (10-3)`) and `G58` (`eggs (WT)`).
- In the paired egg-pod preference columns (`Figure 1!AU4:AU11` vs `Figure 2!A92:A99`), `5/8` cells match verbatim while `3/8` cells (Replicates `3`, `6`, and `7`) differ:

| Replicate | `Figure 1` Pods (`AU4:AU11`) | `Figure 2` Pods (`A92:A99`) | Pod Delta (`Fig 2 - Fig 1`) | Paired Identical Eggs (`AZ4:AZ11 == F92:F99`) |
| :---: | :--- | :--- | :---: | :--- |
| 1 | `1` (`AU4`) | `1` (`A92`) | `0` | `1` |
| 2 | `1` (`AU5`) | `1` (`A93`) | `0` | `1` |
| 3 | `0` (`AU6`) | `0.33333000000000002` (`A94`) | `+0.33333` | `0.5` |
| 4 | `0` (`AU7`) | `0` (`A95`) | `0` | `6.9769999999999999E-2` |
| 5 | `0.33333000000000002` (`AU8`) | `0.33333000000000002` (`A96`) | `0` | `0.26761000000000001` |
| 6 | `0.33333000000000002` (`AU9`) | `0.2` (`A97`) | `-0.13333` | `0.18643999999999999` |
| 7 | `0.33333000000000002` (`AU10`) | `0.5` (`A98`) | `+0.16667` | `0.46834999999999999` |
| 8 | `0.33333000000000002` (`AU11`) | `0.33333000000000002` (`A99`) | `0` | `0.26316000000000001` |

The egg-pod preference mean ± SD shifts from `0.41667 ± 0.38832` (`Figure 1!AU4:AU11`) to `0.46250 ± 0.36097` (`Figure 2!A92:A99`, delta `+0.04583`). In `1-s2.0-S0092867426010615-mmc4.xlsx`, reported one-sample *p*-values are `p=0.03054` (`C37`, `egg pods (10-3)`) versus `p=0.0213` (`G53`, `egg pods (WT)`). Statistical sensitivity across the two versions is summarized below:

| Comparison | Using `Figure 1!AU4:AU11` | Using `Figure 2!A92:A99` |
| :--- | :--- | :--- |
| One-sample Wilcoxon signed-rank vs `0` | `p = 0.031250` | `p = 0.015625` |
| Two-sided Mann-Whitney U vs `LmOR36-/-` (`Figure 2!C92:C99`) | `p = 0.07384` | `p = 0.03274` |
| Two-sided Student *t*-test vs `LmOR36-/-` (`Figure 2!C92:C99`) | `p = 0.04988` | `p = 0.02860` |

---

### Observation 5: Identical `19/19` Replicate Column in `Figure 4` Panel B (`Solitarious-eggs (%)`)

In `Figure 4` Panel B (`Solitarious-eggs (%)`), Replicate 1 (`N3:N21`) and Replicate 6 (`S3:S21`) share `19/19` identical raw `<v>` entries (`100` for rows 3–5, `90` for rows 6–8, `80` for rows 9–15, `60` for rows 16–21). Because values are quantized in `10%` steps with three monotonic transitions, coincidental agreement between discrete survival trajectories cannot be excluded from the table alone.

---

## 3. Plausible Procedural / Benign Explanations

Several procedural or workflow mechanisms should be evaluated alongside the observations in Section 2:

1. **Chromatogram Export Labeling or Column-Paste Mix-Ups:** Exporting multiple GC-MS total-ion or extracted-ion chromatograms from instrument software (such as Agilent ChemStation or MassHunter) into a multi-panel publication workbook can lead to mislabeled or duplicated columns across `Figure 1`, `Figure 3`, and `Figure S3` (Observations 1 and 2). Confirming why `Figure 3!AL5:AL416` aligns with `Figure 3!O3:O410` for `408` scans before diverging on the last `4` points (`AL413:AL416`) would require inspecting the original GC-MS export CSV/AIA files.
2. **Template Reuse and Partial Overwriting in Multi-Dose Spreadsheets:** Reusing the `10-6 246-TMP` survival block (`BK3:BP15`) as a template for `10-5 246-TMP` (`BQ3:BV15`) and overwriting only some replicate columns could explain why Replicates `4` and `5` match `13/13` cells (Observation 3), although clarifying why `21/23` differing cells shift downward (`p = 6.60419e-05`) and why Replicate `2` differs only at row `15` would benefit from raw survival score sheets.
3. **Shared Wild-Type Reference Group With Revised Scoring or Intermediate Version Upload:** Reusing the `10-3 2,4,6-TMP` wild-type assay from `Figure 1` Panel O as the `WT` control in `Figure 2` Panel J would naturally yield `8/8` identical egg preference values (Observation 4). A subsequent recount or rounding update applied to egg-pod counts in `Figure 2` (or uploading an earlier version of `Figure 1`) could produce the three differing pod cells (`Replicates 3, 6, 7`), though resolving which set matches the primary count logs requires original assay sheets.
4. **Coarse Quantization in Discrete Count Assays:** In Observation 5 (`Figure 4` Panel B), measuring survival in `10%` increments across three step changes allows identical trajectories to occur by chance as well as by column duplication.

---

## 4. Open Technical Questions

The cell-level observations in Section 2 raise the following open technical questions that cannot be resolved from the published supplemental workbooks alone:

1. **Origin of the shared GC-MS trace across `Figure 3` Panels E, I, and K:** Whether `Figure 3!O3:O455` (`E. roggenkampii`, Panel E), `Figure 3!U3:U455` (`E. roggenkampii + 10mg Lys`, Panel I—alongside a separate `E. roggenkampii` trace at `S3:S455`), and `Figure 3!AL5:AL416` (`L-Lysine-12C6,14N2`, Panel K, matching `408/412` scans before diverging at `AL413:AL416`) derive from separate GC-MS injections or a single source export remains an open technical question resolvable via raw instrument files.
2. **Origin of cross-panel identical GC-MS traces under distinct condition labels (`Figure 1`, `Figure 3`, `Figure S3`):** How the six verbatim `183`- to `229`-scan matches across differently labeled biological conditions (`G-eggs` vs `S-female`; `soil` vs `S-Germ-depleted pod foam` in Panels D and M; `sterilized G-pod foams` vs `sterilized G-pod foams/UV` vs `S-Germ-depleted female` in Panels D and M) arose during data compilation warrants verification against original GC-MS run logs.
3. **Origin of `55/78` identical cells and `21/23` downward differences between `10-6` and `10-5` in `Figure 4` Panel G:** Whether `Figure 4!BK3:BP15` (`10-6 246-TMP`) and `BQ3:BV15` (`10-5 246-TMP`)—which share `70.5%` exact cells including `13/13` in Replicates `4` and `5` and `12/13` in Replicate `2`, with `21/23` differing cells lower in `10-5` (`p = 6.60419e-05`)—reflect independent survival experiments or partial template carryover cannot be determined from the workbook alone.
4. **Reconciliation of paired egg-pod counts between `Figure 1` Panel O and `Figure 2` Panel J:** Given that `Figure 1!AZ4:AZ11` and `Figure 2!F92:F99` share `8/8` verbatim egg preference values and identical reported `p = 0.01415` in `mmc4.xlsx`, why `3/8` paired egg-pod preference cells (`AU6`/`A94`, `AU9`/`A97`, `AU10`/`A98`) differ—shifting the two-sided Mann-Whitney U comparison against `LmOR36-/-` from `p = 0.07384` to `p = 0.03274`—remains an open point verifiable from raw oviposition count records.

---

## Reproducibility

All SHA-256 checksums, worksheet dimensions, raw OOXML `<v>` strings, chromatogram comparisons, survival-rate overlaps, and statistical sensitivity checks reported above can be reproduced independently using Python 3.10+, `openpyxl`, `numpy`, and `scipy` on the unmodified supplemental workbooks (`1-s2.0-S0092867426010615-mmc3.xlsx` and `1-s2.0-S0092867426010615-mmc4.xlsx`; see [`provenance.json`](provenance.json)):

```bash
python verify.py --dir <path_to_downloaded_elsevier_files>
```
