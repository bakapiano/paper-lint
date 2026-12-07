# Technical Data Verification Note: `10.1038/s41586-026-10869-x`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** Perovskite–organic tandem solar cells with a photo-transformable stabilizer
- **Journal:** *Nature*, Vol. 656, Issue 8128, pp. 616–623
- **Publication Date:** 2026-07-13
- **Article DOI:** [`10.1038/s41586-026-10869-x`](https://doi.org/10.1038/s41586-026-10869-x) (PMID: `42443504`)
- **Publisher Source Data Page:** [Nature Article Source Data](https://www.nature.com/articles/s41586-026-10869-x) (metadata recorded in [`provenance.json`](provenance.json))

### Public Dataset Inventory

| Filename | Public Source URL | Size (Bytes) | SHA-256 Checksum | Workbook Layout |
| :--- | :--- | :---: | :--- | :--- |
| `41586_2026_10869_MOESM6_ESM.xlsx` (`Source Data Fig. 3`) | `https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-10869-x/MediaObjects/41586_2026_10869_MOESM6_ESM.xlsx` | `93358` | `ebf8386e5a269c0bc4184ed78d306b5ebeb475c45736e1c884756653def045ac` | `3` visible sheets, `0` formula cells |

### Inspection Scope & Method
All cell coordinates, headers, raw numerical strings, divisibility counts, greatest common divisors (GCDs), and summary comparisons reported below were extracted directly from raw Office Open XML (OOXML) `<v>` and `<f>` elements inside the unmodified `.xlsx` ZIP archive and cross-checked with `openpyxl` and `numpy` via the standalone script [`verify.py`](verify.py). Across all `3` visible worksheets (`Fig.3d`, `Fig.3e`, and `Fig.3f`), `0` Excel formulas are present. File metadata record `created=2026-05-23 02:52:20 UTC` and `modified=2026-07-25 10:14:34 UTC`.

All observations below occur in worksheet **`Fig.3f`** (`564` rows × `11` columns; `3,662` populated cells, `0` formulas). Row 1 labels `Target` (`B1`) and `Control` (`H1`), and Row 2 stores identical column headers `('Time (h)', 'Voc (V)', 'FF (%)', 'Jsc (mA cm^-2)', 'PCE (%)')` in `A2:E2` and `G2:K2`. The `Target` block occupies `A3:E564` (`n = 562` time points, `t = 0` to `1122 h`), and the `Control` block occupies `G3:K170` (`n = 168` time points, `672` numeric photovoltaic cells in `H3:K170`, `t = 0` to `334 h`).

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from the publicly downloadable Source Data workbook associated with the publication listed above. It documents verifiable cell-level algebraic relationships for scientific clarification and data verification only, and makes no claim or inference regarding data-generation motives, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

### Observation 1: Precision and Divisibility Baseline in the Adjacent `Target` Block (`A3:E564`)

In `Fig.3f`, the `Target` operational stability block (`A3:E564`, `n = 562`) stores `Voc`, `FF`, and `Jsc` strictly on a `5`-decimal grid, with unit integer GCDs across `round(value * 1e5)` and exact internal photovoltaic self-consistency (`PCE == Voc * FF * Jsc / 100`):

| Parameter (`Target`, `n = 562`) | Range (`A1`) | `5`-dp Grid Max Residual | Rows Exceeding `5` Decimals | Integer GCD (`value * 1e5`) | Baseline Divisibility / Recovery Check |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `Voc (V)` | `B3:B564` | `0.000e+00` | `0/562` | `1` | `(Voc * 1e7) % 104 == 0`: `24/562` |
| `FF (%)` | `C3:C564` | `9.313e-10` | `0/562` | `1` | `(FF * 1e6) % 11 == 0`: `44/562` |
| `Jsc (mA cm^-2)` | `D3:D564` | `2.328e-10` | — | `1` | `Jsc / (1.27 / 1.144)` on `5`-dp grid: `0/562` |
| `PCE (%)` | `E3:E564` | — | — | — | `max|PCE - Voc * FF * Jsc / 100| = 0.000e+00` |

---

### Observation 2: Coupled Multi-Factor Exact Scaling Across All `168/168` Rows of the `Control` Block (`H3:K170`)

By contrast, in the `Control` block (`G3:K170`, `n = 168`, `672` numeric cells across `H3:K170`), `158/168` `Voc` entries and `152/168` `FF` entries exceed `5` decimal places, and all `168/168` rows satisfy three distinct rational scaling factors coupled to produce an exact `1.27x` factor on `PCE` while preserving `max|PCE - Voc * FF * Jsc / 100| = 0.000e+00`:

| Parameter (`Control`, `n = 168`) | Range (`A1`) | Exact Scale Factor | `5`-dp Pre-Image Residual | Exact Row Match Count | Reported Integer GCD | Unscaled Integer GCD (`* 1e5`) |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: |
| `Voc (V)` | `H3:H170` | `1.04` (`+4.00%`) | `1.455e-11` | `(Voc * 1e7) % 104 == 0`: `168/168` | `104` (`* 1e7`) | `1` |
| `FF (%)` | `I3:I170` | `1.10` (`+10.00%`) | `9.313e-10` | `(FF * 1e6) % 11 == 0`: `168/168` | `11` (`* 1e6`) | `1` |
| `Jsc (mA cm^-2)` | `J3:J170` | `1.27 / (1.04 * 1.10) = 1.27 / 1.144` (`1.110139860140`) | `0.000e+00` | `Jsc / (1.27 / 1.144)` on `5`-dp grid: `168/168` | — | `1` |
| `PCE (%)` | `K3:K170` | `1.27` (`+27.00%`) | `min = 1.270000000000`, `max = 1.270000000000` | `168/168` (`max|PCE - Voc*FF*Jsc/100| = 0.000e+00`) | — | — |

Under an independent uniform-residue null model on the `7`-decimal `Voc` grid (`mod 104`) and `6`-decimal `FF` grid (`mod 11`), the exact `log10` probabilities of `168/168` divisibility are `-338.86` for `Voc` alone, `-174.95` for `FF` alone, and `-513.82` combined (`Voc` and `FF`), before additionally accounting for the `168/168` exact `5`-decimal recovery of `Jsc` under division by `1.27 / 1.144`.

---

### Observation 3: Representative Raw OOXML `<v>` Strings and Unscaled `5`-Decimal Pre-Images (`H3:K170`)

Verbatim raw OOXML `<v>` strings from the start (`Rows 3–6`, `t = 0–6 h`) and end (`Rows 169–170`, `t = 332–334 h`) of the `Control` block illustrate the exact `5`-decimal pre-images recovered upon dividing `H`, `I`, `J`, and `K` by `1.04`, `1.10`, `1.27 / 1.144`, and `1.27`, respectively (including repeating decimal tails in `Col J` such as `...181818...` at `J3`):

| Row (`t`) | Raw `Col H` (`Voc`) -> `H/1.04` | Raw `Col I` (`FF`) -> `I/1.10` | Raw `Col J` (`Jsc`) -> `J/(1.27/1.144)` | Raw `Col K` (`PCE`) -> `K/1.27` |
| :---: | :--- | :--- | :--- | :--- |
| `3` (`0 h`) | `1.319448` -> `1.26870` | `82.846522000000007` -> `75.31502` | `15.256019318181817` -> `13.74243` | `16.67661067607229` -> `13.13119` |
| `4` (`2 h`) | `1.3184496000000001` -> `1.26774` | `82.837942000000012` -> `75.30722` | `15.222182255244753` -> `13.71195` | `16.625309965424815` -> `13.09080` |
| `5` (`4 h`) | `1.3172952` -> `1.26663` | `82.395786000000001` -> `74.90526` | `15.188500611888109` -> `13.68161` | `16.485533769700105` -> `12.98074` |
| `6` (`6 h`) | `1.3160263999999999` -> `1.26541` | `82.261905000000013` -> `74.78355` | `15.198780506993005` -> `13.69087` | `16.454023272565056` -> `12.95592` |
| `169` (`332 h`) | `1.3007591999999999` -> `1.25073` | `74.877692999999994` -> `68.07063` | `12.317545716783215` -> `11.09549` | `11.997024460047484` -> `9.44648` |
| `170` (`334 h`) | `1.2996256000000002` -> `1.24964` | `74.668043999999995` -> `67.88004` | `12.305511800699298` -> `11.08465` | `11.941330361611563` -> `9.40262` |

---

### Observation 4: Counterfactual Comparison Between Unscaled Pre-Images and Reported `Control` Values

Comparing the recovered `5`-decimal `Control` pre-image series against the published values in `H3:K170` (alongside `Target` initial PCE at `E3`, raw `'19.270074485603399'`, `19.27007%`):

| Metric (`Fig.3f` `Control`, `n = 168`) | Unscaled Pre-Image | Reported (`H3:K170`) | Difference (`Reported − Unscaled`) | Behavior Under Constant Scaling |
| :--- | :---: | :---: | :---: | :--- |
| Initial `Voc` at `t = 0 h` (`V`) | `1.26870` | `1.319448` | `+0.05075` (`+4.00%`) | Shifted upward by `1.04x` |
| Initial `FF` at `t = 0 h` (`%`) | `75.31502` | `82.846522` | `+7.53150` (`+10.00%`) | Shifted upward by `1.10x` |
| Initial `Jsc` at `t = 0 h` (`mA cm^-2`) | `13.74243` | `15.256019` | `+1.51359` (`+11.01%`) | Shifted upward by `1.27 / 1.144` |
| Initial `PCE` at `t = 0 h` (`%`) | `13.13119` | `16.676611` | `+3.54542` (`+27.00%`) | Shifted upward by `1.27x` |
| Final `PCE` at `t = 334 h` (`%`) | `9.40262` | `11.941330` | `+2.53871` (`+27.00%`) | Shifted upward by `1.27x` |
| Mean `PCE` across `0–334 h` (`%`) | `10.58489` | `13.442807` | `+2.85792` (`+27.00%`) | Shifted upward by `1.27x` |
| Initial `PCE` gap vs `Target` (`19.27007%`) | `6.13888` (`% pts`) | `2.59346` (`% pts`) | `-3.54542` (`% pts`) | Gap narrows by `3.54542` `% pts` |
| Relative `PCE` retention (`t = 334 / t = 0`) | `71.6053%` | `71.6053%` | `0.0000%` | Invariant |
| `T80` (first `t` with `PCE <= 80%` of `t = 0`) | `142 h` | `142 h` | `0 h` | Invariant |

---

## 3. Plausible Procedural / Benign Explanations

Before drawing conclusions regarding the origin of the exact scaling factors in `Fig.3f`, several procedural or calibration-related mechanisms should be considered:

1. **Active-Area, Aperture, or Spectral-Mismatch Calibration Adjustments:** In solar-cell maximum-power-point (MPP) stability tracking, recalibrating active device area ($J_{\mathrm{sc}} = I / A$) or solar-simulator irradiance can introduce a constant multiplicative correction on `Jsc` (and proportionally on `PCE`). However, active-area calibration scales only current density (`Jsc`) and does not ordinarily multiply open-circuit voltage (`Voc`, `1.04x`) or dimensionless fill factor (`FF`, `1.10x`), nor would it independently fix `Jsc` to the exact coupled factor `1.27 / (1.04 * 1.10) = 1.27 / 1.144`.
2. **Channel Normalization or Reference-Cell Matching in Post-Processing:** If stability tracking data recorded on an auxiliary aging rig (e.g., an LED-array aging station operating at a different spectrum or temperature than a calibrated AM1.5G simulator) were normalized to match reference `J–V` values measured on a calibrated solar simulator, constant scaling factors might be applied to `Voc`, `FF`, `Jsc`, and `PCE` before pasting static values into the Source Data sheet. Checking whether such a channel-calibration procedure was performed would require raw aging-rig logs and calibration records.
3. **Spreadsheet Template Reuse or Upload of an Intermediate Normalized Working Table:** Reusing a spreadsheet containing previously defined scaling columns and exporting "Paste Values" (leaving `0` formulas in the published workbook) can embed exact rational multipliers across an entire block.

---

## 4. Open Technical Questions

The numerical relationships documented in Section 2 raise the following open technical questions that cannot be resolved from the published Source Data workbook alone:

1. **Origin of the three coupled scaling factors in `Fig.3f` (`H3:K170`):** Whether the exact multiplicative factors applied across all `168/168` rows of the `Control` block—`1.04` on `Voc` (`H3:H170`), `1.10` on `FF` (`I3:I170`), `1.27 / 1.144` (`1.110139860140`) on `Jsc` (`J3:J170`), and `1.27` on `PCE` (`K3:K170`)—reflect an undocumented channel-to-simulator calibration step, a workbook normalization procedure, or another processing step remains an open technical question resolvable via raw MPP-tracking instrument exports.
2. **Asymmetry between `Target` (`A3:E564`) and `Control` (`G3:K170`) precision:** Why the `Target` series in the same worksheet retains native `5`-decimal precision with unit integer GCDs (`1`, `1`, `1`) across all `562` rows (`0/562` exceeding `5` decimals), whereas `Control` exhibits `158/168` `Voc` cells and `152/168` `FF` cells beyond `5` decimals with exact integer GCDs `104` and `11` and repeating decimal expansions in `Col J`, cannot be determined from the static values in `Fig.3f` alone.
3. **Algebraic coupling of `Jsc` to `1.27 / (1.04 * 1.10)`:** Why the `Jsc` multiplier equals the exact algebraic quotient `1.27 / 1.144` required to yield an exact `1.270000000000` ratio in `PCE` across all `168/168` rows warrants verification against the original data-processing workflow or analysis scripts.
4. **Reconciliation of absolute vs. normalized stability metrics:** Although relative `PCE` retention (`71.6053%` at `334 h`) and `T80` (`142 h`) are invariant under constant scaling, how the unscaled `Control` baseline (`t = 0 h` `PCE = 13.13119%`, `Voc = 1.26870 V`, `FF = 75.31502%`, `Jsc = 13.74243 mA cm^-2`) relates to the reported `Control` stability values (`PCE = 16.676611%`) and to raw device characterization logs remains an open point for verification.

---

## Reproducibility

All checksums, coordinates, raw OOXML `<v>` strings, GCDs, divisibility counts, exact pre-images, and counterfactual comparisons reported above can be reproduced independently using Python 3.10+ with `openpyxl` and `numpy` on the unmodified `Source Data Fig. 3` workbook listed in [`provenance.json`](provenance.json):

```bash
python verify.py --file 41586_2026_10869_MOESM6_ESM.xlsx
```

*(Alternatively, pass `--dir <directory_containing_source_data>`.)*
