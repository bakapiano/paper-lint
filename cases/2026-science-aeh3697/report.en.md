# Technical Data Verification Note: `10.1126/science.aeh3697`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** Giant tunneling electroresistance in sliding ferroelectrics
- **Journal:** *Science*, Vol. 393, Issue 6816, pp. 1139–1144
- **Publication Date:** 2026-09-10
- **Article DOI:** [`10.1126/science.aeh3697`](https://doi.org/10.1126/science.aeh3697)
- **Public Data Repository (Zenodo):** [`10.5281/zenodo.20725435`](https://doi.org/10.5281/zenodo.20725435) ([Zenodo Record Page](https://zenodo.org/records/20725435))
- **Provenance Manifest:** [`provenance.json`](provenance.json)

### Public Dataset Inventory

| Filename | Public Source URL | Size (Bytes) | SHA-256 Checksum | Workbook Layout |
| :--- | :--- | :---: | :--- | :--- |
| `data.xlsx` | `https://zenodo.org/api/records/20725435/files/data.xlsx/content` | `720346` | `c9e6dddd2d25d4ed3e73977fe4be731c8413a69a13cf0b939c7012c20135ad14` | `5` visible sheets, `0` formula cells |

### Inspection Scope & Method
All cell coordinates, column headers, and numerical strings reported below were extracted directly from raw Office Open XML (OOXML) `<v>` and `<f>` elements inside the unmodified `.xlsx` ZIP archive and cross-checked with `openpyxl` via the standalone script [`verify.py`](verify.py). Across all `5` visible worksheets (`Fig. 1`: `1,026 × 21`, `19,362` raw cells; `Fig. 2`: `403 × 81`, `27,779` raw cells; `Fig. 3`: `579 × 38`, `8,436` raw cells; `Fig. 4`: `1,003 × 17`, `3,453` raw cells; `SI`: `2,050 × 91`, `35,200` raw cells), `0` Excel formulas are present; all entries are stored as static numeric or string literals.

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from the publicly downloadable Source Data workbook associated with the publication listed above. It documents verifiable cell-level correspondences for scientific clarification and data verification only, and makes no claim or inference regarding data-generation motives, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

### Observation 1: Opposite-Direction Constant Scaling (`0.1×` OFF, `5.0×` ON) Between `Fig. 2` (`Fig. 2D`, `F3:H203`) and `SI` (`S10`, `BD3:BF203`)

Both `Fig. 2!F3:H203` (labeled `F1 = 'Fig. 2D'`, `F2 = 'Voltage(V)'`, `G2 = 'current (A)'`, `H2 = 'current (A)'`) and `SI!BD3:BF203` (under section `AT1 = 'S10'`, headers `BD2 = 'Voltage (V）'`, `BE2 = 'current (A)'`, `BF2 = 'current (A)'`) contain `201` rows spanning `V = -1.00` to `+1.00 V` with `0` formulas:

- **Voltage Axis (`Fig. 2!F3:F203` vs `SI!BD3:BD203`):** All `201 / 201` rows are numerically identical (`max |F - BD| = 0.000e+00`).
- **OFF-State Current (`Fig. 2!G3:G203` vs `SI!BE3:BE203`):** `Fig. 2!G = 0.1 × SI!BE` (`SI!BE / Fig. 2!G = 10.0×`) on `201 / 201` rows to IEEE-754 double precision (`max rel err = 1.776e-16`).
- **ON-State Current (`Fig. 2!H3:H203` vs `SI!BF3:BF203`):** `Fig. 2!H = 5.0 × SI!BF` exactly on `190 / 201` rows, and `Fig. 2!H == round_6sig_half_up(5 × SI!BF)` on **`201 / 201` rows**. On the `11` rows where `5 × SI!BF` ends in a 7th significant digit of `5` (`R85`, `R86`, `R87`, `R89`, `R91`, `R120`, `R122`, `R123`, `R125`, `R126`, `R128`), rounding `5 × SI!BF` half-up to `6` significant figures matches `Fig. 2!H` on `201 / 201` rows, whereas the reverse mapping `round_6sig_half_up(0.2 × Fig. 2!H) == SI!BF` holds on only `190 / 201` rows.
- **Resulting ON/OFF Current Ratio (`n = 200` non-zero voltages):** Scaling OFF current by `0.1×` and ON current by `5.0×` changes the ON/OFF ratio by a factor between `50.000000×` and `50.000217×` across all `200` non-zero voltage points:
  - Median ON/OFF ratio: `6.6610e+04` (`SI S10`) vs `3.3305e+06` (`Fig. 2D`).
  - ON/OFF ratio at `V = +0.50 V` (`R153`): `3.7380e+05` (`SI S10`) vs `1.8690e+07` (`Fig. 2D`; factor `50.00×`).
  - ON/OFF ratio at `V = +1.00 V` (`R203`): `5.2594e+04` (`SI S10`) vs `2.6297e+06` (`Fig. 2D`; factor `50.00×`).
  - Maximum ON/OFF ratio: `1.0182e+07` (`SI S10`) vs `5.0908e+08` (`Fig. 2D`).

#### Table 2.1 — Representative Raw OOXML `<v>` Values (`Fig. 2!F:H` vs `SI!BD:BF`)

| Row | Raw `<v>` `V` (`F` / `BD`) | Raw `<v>` `SI!BE` (OFF, A) | Raw `<v>` `Fig. 2!G` (OFF, A) | Raw `<v>` `SI!BF` (ON, A) | Raw `<v>` `Fig. 2!H` (ON, A) |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `R3` | `-1` | `1.6604799999999999E-10` | `1.6604800000000001E-11` | `2.5749000000000001E-6` | `1.28745E-5` |
| `R85` | `-0.18` | `1.1399999999999999E-13` | `1.1400000000000001E-14` | `7.8926300000000004E-8` | `3.9463199999999998E-7` |
| `R103` | `0` | `6.0399999999999995E-13` | `6.04E-14` | `2.8599999999999999E-12` | `1.43E-11` |
| `R153` | `0.5` | `3.6719999999999997E-12` | `3.6719999999999999E-13` | `1.3726E-6` | `6.8630000000000002E-6` |
| `R203` | `1` | `1.7033200000000001E-10` | `1.7033200000000001E-11` | `8.9584000000000005E-6` | `4.4792000000000001E-5` |

#### Table 2.2 — All `11` Half-Up `6`-Significant-Figure Rounding Rows (`5 × SI!BF → Fig. 2!H`)

| Row | Raw `<v>` `V` (`Fig. 2!F`) | Raw `<v>` `SI!BF` (A) | Exact `5 × SI!BF` | Raw `<v>` `Fig. 2!H` (A) |
| :---: | :--- | :--- | :--- | :--- |
| `R85` | `-0.18` | `7.8926300000000004E-8` | `3.9463150E-7` | `3.9463199999999998E-7` |
| `R86` | `-0.17` | `6.4754100000000004E-8` | `3.2377050E-7` | `3.2377100000000002E-7` |
| `R87` | `-0.16` | `5.8853100000000003E-8` | `2.9426550E-7` | `2.94266E-7` |
| `R89` | `-0.14000000000000001` | `4.1611500000000002E-8` | `2.0805750E-7` | `2.08058E-7` |
| `R91` | `-0.12` | `3.1455099999999998E-8` | `1.5727550E-7` | `1.5727600000000001E-7` |
| `R120` | `0.17` | `2.3093500000000001E-8` | `1.1546750E-7` | `1.15468E-7` |
| `R122` | `0.19` | `3.6176300000000002E-8` | `1.8088150E-7` | `1.8088199999999999E-7` |
| `R123` | `0.2` | `4.0790100000000002E-8` | `2.0395050E-7` | `2.03951E-7` |
| `R125` | `0.22` | `5.8255299999999998E-8` | `2.9127650E-7` | `2.9127700000000002E-7` |
| `R126` | `0.23` | `7.02361E-8` | `3.5118050E-7` | `3.5118100000000003E-7` |
| `R128` | `0.25` | `9.8024900000000001E-8` | `4.9012450E-7` | `4.9012500000000003E-7` |

---

### Observation 2: Piecewise Opposite-Direction Scaling (`0.1×` OFF, `8.0×` ON/Reset) Between `Fig. 2` (`Fig. 2E`, `J3:K50`) and `SI` (`S10`, `BH3:BI45`)

Both `Fig. 2!J3:K50` (`48` rows, max `V = 7 V`, labeled `J1 = 'Fig. 2E'`, `J2 = 'Voltage(V)'`, `K2 = 'current (A)'`) and `SI!BH3:BI45` (`43` rows, max `V = 6 V`, headers `BH2 = 'Voltage (V）'`, `BI2 = 'current (A)'`) store single hysteresis loops with `0` formulas. Across `39 / 43` points of `SI!BH3:BI45`, exact voltage-aligned points in `Fig. 2!J3:K50` satisfy two opposite-direction constant ratios:

- **Forward OFF Branch (`V = -5` to `+4 V`, `R3:R20`, `18` rows) + Final Return OFF Point (`V = -5 V`, `Fig. 2!K50` vs `SI!BI45`):** `Fig. 2!K = 0.1 × SI!BI` (`SI!BI / Fig. 2!K = 10.0×`) exactly on `18 / 18` forward rows and on the final return point (`19 / 19` OFF points total).
- **Voltage-Aligned Return ON & Reset Branch (`V = +5.5` down to `-4.5 V`, `Fig. 2!J30:K49` vs `SI!BH25:BI44`, `20` rows):** `Fig. 2!K / SI!BI = 8.0×` exactly on `14 / 20` rows and within `4.797e-06` maximum relative rounding difference across all `20 / 20` rows.
- **Switching Apex:** Only the positive-voltage transition apex differs (`Fig. 2!J21:K29` sweeps up to `7 V`; `SI!BH21:BI24` sweeps up to `6 V`).
- **Resulting Median ON/OFF Ratio (`ON` `V = +5.5` to `-3.5 V` vs `OFF` `V = -5` to `+4 V`):** `6.8656e+04` (`SI S10`) vs `5.4925e+06` (`Fig. 2E`; factor `79.9998×`).

#### Table 2.3 — Representative Raw OOXML `<v>` Values (`Fig. 2!J:K` vs `SI!BH:BI`)

| Branch Segment | `Fig. 2` Row (`V`) | Raw `<v>` `Fig. 2!K` (A) | `SI` Row (`V`) | Raw `<v>` `SI!BI` (A) | Ratio `K / BI` |
| :--- | :---: | :--- | :---: | :--- | :---: |
| Forward OFF | `R3` (`-5`) | `2.3546000000000001E-12` | `R3` (`-5`) | `2.3546E-11` | `0.100000` |
| Forward OFF | `R10` (`-1.5`) | `2.65521E-12` | `R10` (`-1.5`) | `2.6552099999999999E-11` | `0.100000` |
| Forward OFF | `R20` (`4`) | `1.9899999999999998E-12` | `R20` (`4`) | `1.99E-11` | `0.100000` |
| Return ON | `R30` (`5.5`) | `1.15464E-5` | `R25` (`5.5`) | `1.4433E-6` | `8.000000` |
| Return ON | `R32` (`4.5`) | `9.1589400000000008E-6` | `R27` (`4.5`) | `1.1448700000000001E-6` | `7.999983` |
| Return ON | `R40` (`0.5`) | `1.41145E-5` | `R35` (`0.5`) | `1.7643100000000001E-6` | `8.000011` |
| Return reset | `R49` (`-4.5`) | `2.90753E-8` | `R44` (`-4.5`) | `3.6344100000000001E-9` | `8.000006` |
| Final OFF | `R50` (`-5`) | `2.3546000000000001E-12` | `R45` (`-5`) | `2.3546E-11` | `0.100000` |

---

### Observation 3: Synchronized Tail-Block Repetitions in Three Curves of `SI` (`S11`, `BN3:BP22` and `BN383:BP404`)

In worksheet **`SI`**, section **`S11`** (`BK1 = 'S11'`, `BK2 = 'Voltage (V）'`, `BL2 = 'current (A)'`, `BK3:BP404`, `402` rows spanning `-5 V → +5 V → -5 V`), three of the five current columns (`BN`, `BO`, `BP`) contain verbatim raw OOXML `<v>` block repetitions at both ends of the voltage sweep, totaling **`63` repeated cells** (`max |diff| = 0.000e+00`), whereas sibling columns `BL` and `BM` in the same block exhibit `0 / 10` top matches and `0 / 11` bottom matches:

- **Top Tail (`10` rows × `3` columns = `30` cells):** `R3:R12` (`V = -5.00` to `-4.55 V`) is bit-for-bit identical to `R13:R22` (`V = -4.50` to `-4.05 V`) in `SI!BN`, `SI!BO`, and `SI!BP` (`10 / 10` exact raw `<v>` matches in each column).
- **Bottom Tail (`11` rows × `3` columns = `33` cells):** `R383:R393` (`V = -3.95` to `-4.45 V`) is bit-for-bit identical to `R394:R404` (`V = -4.50` to `-5.00 V`) in `SI!BN`, `SI!BO`, and `SI!BP` (`11 / 11` exact raw `<v>` matches in each column).

#### Table 2.4 — Representative Raw OOXML `<v>` Values in `SI` (`S11`, `BK`, `BN:BP`)

| Row | Raw `<v>` `SI!BK` (`V`) | Raw `<v>` `SI!BN` (A) | Raw `<v>` `SI!BO` (A) | Raw `<v>` `SI!BP` (A) | Paired Block Row |
| :---: | :--- | :--- | :--- | :--- | :---: |
| `R3` | `-5` | `1.2270899999999999E-7` | `7.5855899999999996E-8` | `7.5092899999999994E-9` | Matches `R13` (`V = -4.5`) |
| `R4` | `-4.95` | `1.3885300000000001E-7` | `4.73946E-8` | `6.9818199999999998E-9` | Matches `R14` (`V = -4.45`) |
| `R5` | `-4.9000000000000004` | `1.15934E-7` | `4.0663099999999997E-8` | `5.57837E-9` | Matches `R15` (`V = -4.4000000000000004`) |
| `R383` | `-3.95` | `3.1522399999999999E-7` | `1.1395800000000001E-8` | `3.3263800000000002E-8` | Matches `R394` (`V = -4.5`) |
| `R384` | `-4` | `8.6723500000000002E-8` | `1.45624E-8` | `3.2498999999999999E-8` | Matches `R395` (`V = -4.55`) |

---

### Observation 4: Localized Tabular Assembly Discrepancies (`SI!H:I`, `SI!AQ:AR`, `Fig. 2!N`)

Three additional localized tabular discrepancies appear in `data.xlsx`:

1. **Column Shift in `SI` (`S1`, `H3:I1026`) vs `Fig. 1` (`Fig. 1D`, `A3:A1026`, `E3:E1026`):** `SI!H3:H1026` (header `'Intensity'`) matches `Fig. 1!A3:A1026` (header `'Raman shift (cm-1)'`) on `1,024 / 1,024` rows, while `SI!I3:I1026` (header `'Raman shift (cm-1)'`) matches `Fig. 1!E3:E1026` (header `'Intensity'`) on `1,020 / 1,020` numeric rows plus `4` `'--'` markers.
2. **Orphaned Trailing Repeat in `SI` (`S7`, `AQ204:AR228`):** `SI!AR204:AR228` is a verbatim `25`-row repeat of `SI!AR179:AR203` (`max |diff| = 0.000e+00`) while the corresponding voltage cells `SI!AQ204:AQ228` are completely blank.
3. **Constant Tail Segment in `Fig. 2` (`Fig. 2G` Curve 1, `N385:N403`):** `19` consecutive rows (`V = -4.1` to `-5.0 V`) contain the single constant raw `<v>` string `3.0599999999999998E-10` (`3.06 × 10⁻¹⁰ A`).

---

## 3. Plausible Procedural / Benign Explanations

Before drawing conclusions regarding how these correspondences arose, several realistic procedural or workflow causes should be considered:

1. **Unit-Scaling, Normalization, or Plotting-Software Export Conversions:** Exporting processed curves from analysis or plotting software (e.g., Origin, MATLAB, Python) with differing pre-multipliers, current-density area normalizations, or axis scale factors can generate exact constant-ratio relationships between workbook panels. However, a single global unit or device-area conversion scales ON and OFF currents in the same direction by the same multiplier, whereas Observations 1 and 2 exhibit opposite-direction factors (`0.1×` on OFF vs `5.0×` or `8.0×` on ON) under identical `'current (A)'` column headers.
2. **Spreadsheet Copy-Paste, Drag-Fill, and Column-Alignment Errors:** Manual assembly of multi-panel supplementary workbooks frequently introduces shifted pastes, orphaned trailing paste blocks, or constant drag-fill extensions—mechanisms that directly account for the `1`-column shift in `SI!H:I`, the `25`-row blank-X trailing repeat in `SI!AR204:AR228`, and the `19`-row constant tail in `Fig. 2!N385:N403` (Observation 4). Manual range-extension pasting during plot preparation could also produce repeated end segments such as `SI!BN:BP` (Observation 3).
3. **Workbook Template Reuse or Intermediate Version Upload:** Reusing an existing I–V workbook layout when assembling `Fig. 2` and `SI`, or uploading an intermediate working spreadsheet rather than the final archived measurement export, could leave rescaled working columns or placeholder tail segments in the published file.
4. **Measurement Re-Scaling for Display Overlays or Different Device Geometries:** If `Fig. 2D`/`Fig. 2E` and `SI S10` represent two different display representations (for instance, applying separate illustrative scaling factors or separate normalization constants to different branches), documenting those scaling transformations in the workbook metadata or figure caption would reconcile the numerical ratios.

---

## 4. Open Technical Questions

The numerical observations in Section 2 leave the following open technical questions that cannot be resolved from the published `data.xlsx` file alone:

1. **Opposite-direction scaling between `Fig. 2D` and `SI S10`:** How `Fig. 2!F3:H203` and `SI!BD3:BF203`—both labeled `'current (A)'` over identical voltage sweeps—came to differ by `0.1×` on the OFF branch (`201 / 201` rows) and `5.0×` (with `11 / 11` half-up `6`-significant-figure rounding cases from `SI!BF` to `Fig. 2!H`) on the ON branch, producing a `50.00×` higher ON/OFF ratio in `Fig. 2D`, remains an open technical question resolvable from raw source-measure unit (SMU) exports.
2. **Piecewise opposite-direction scaling and apex difference between `Fig. 2E` and `SI S10`:** Why `39 / 43` points of `SI!BH3:BI45` correspond to `Fig. 2!J3:K50` via `0.1×` on the `19` OFF points and `8.0×` on the `20` return ON/reset points (resulting in a `79.9998×` higher median ON/OFF ratio in `Fig. 2E`) alongside a shifted positive switching apex (`7 V` vs `6 V`) cannot be determined from the static workbook alone.
3. **Synchronized end-segment repetitions in `SI S11` (`BN:BP`):** Whether the synchronized `10`-row top-tail (`R3:R12 == R13:R22`) and `11`-row bottom-tail (`R383:R393 == R394:R404`) verbatim repeats across `SI!BN`, `SI!BO`, and `SI!BP` (while `SI!BL` and `SI!BM` show `0` repeats) reflect a range-padding assembly step or an instrument-export artifact warrants verification against raw measurement logs.
4. **Reconciliation of localized assembly discrepancies:** Whether the `1`-column header/data shift in `SI!H3:I1026`, the `25`-row orphaned tail in `SI!AR204:AR228`, and the `19`-row constant tail `3.0599999999999998E-10` in `Fig. 2!N385:N403` represent isolated table-compilation artifacts absent from the plotted figures remains verifiable from original data-plotting files.

---

## Reproducibility

All checksums, coordinates, raw OOXML `<v>` strings, rounding checks, and ratio comparisons reported above can be reproduced independently using Python 3.10+, `openpyxl`, and `numpy` on the unmodified `data.xlsx` file downloaded from Zenodo ([`10.5281/zenodo.20725435`](https://doi.org/10.5281/zenodo.20725435)):

```bash
python verify.py --file data.xlsx
```

*(Alternatively, pass `--dir <folder>` pointing to the directory containing `data.xlsx`.)*
