# Technical Data Verification Note: `10.1126/science.aee6277`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** A sub–10-millisecond neural dynamical system based on phase-change memristors
- **Journal:** *Science*, Vol. 393, Issue 6806, pp. 105–112
- **Publication Date:** 2026-07-02
- **Article DOI:** [`10.1126/science.aee6277`](https://doi.org/10.1126/science.aee6277) (PMID: `42391369`)
- **Public Data Repository (Zenodo):** [`10.5281/zenodo.19162997`](https://doi.org/10.5281/zenodo.19162997) ([Zenodo Record Page](https://zenodo.org/records/19162997))
- **Provenance Manifest:** [`provenance.json`](provenance.json)

### Public Dataset Inventory

| Filename (Archive Member) | Public Source URL | Size (Bytes) | SHA-256 Checksum | Workbook Layout |
| :--- | :--- | :---: | :--- | :--- |
| `Fig3D.xlsx` (`Data/Fig3/D/Fig3D.xlsx`) | `https://zenodo.org/api/records/19162997/files/Data.zip/content` | `38058` | `18858c70879207ae535ce6eca16bfbf6b92ab19418cc27e121ee3ba72913a932` | `1` visible sheet (`Sheet1`, `1,002 × 3`), `0` formula cells |
| `Fig3E.xlsx` (`Data/Fig3/E/Fig3E.xlsx`) | `https://zenodo.org/api/records/19162997/files/Data.zip/content` | `41704` | `26342ba0573c7cf6af0835197ac5951ff8de5ddb1a8a46f84065d5d88a8bf556` | `1` visible sheet (`Sheet1`, `1,001 × 4`), `0` formula cells |

### Inspection Scope & Method
All cell coordinates, column headers, and numerical strings reported below were extracted directly from raw Office Open XML (OOXML) `<v>` and `<f>` elements inside the unmodified `.xlsx` ZIP archives (`Fig3D.xlsx` and `Fig3E.xlsx`, extracted from `Data.zip`) and verified programmatically with `openpyxl`, `numpy`, and `scipy` via the standalone script [`verify.py`](verify.py). Neither workbook contains Excel formulas (`0` formula cells in both files); all values are stored as static numeric or string literals.

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from the publicly downloadable Source Data workbooks associated with the publication listed above. It documents verifiable cell-level correspondences for scientific clarification and data verification only, and makes no claim or inference regarding data-generation motives, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

### Observation 1: Piecewise Constant-Sum Reflection (`Col B + Col C = C_seg`) Across All `42` Segments of `Fig3D.xlsx` (`Sheet1`, `A2:C1002`)

Worksheet **`Sheet1`** of `Fig3D.xlsx` (`A1 = 'Time(s)'`, `B1 = 'Conductance(μS)'`, `C1 = 'Δt'`) contains `1,001` data rows (`R2:R1002`), comprising **`997` numeric rows** in Column `C` and **`4` blank reset rows** (`R208`, `R388`, `R672`, `R822`). Partitioning the `997` numeric rows wherever `Col B + Col C` changes by more than `1e-6` or crosses a blank reset row yields **`42` contiguous segments** satisfying an exact piecewise arithmetic reflection `Col C = C_seg − Col B`:

- **Constant-Sum Identity:** Across all `997` numeric points and `42` segments, `max |(Col B + Col C) − C_seg| = 1.137e-13` (IEEE-754 double-precision rounding limit).
- **Segment Reflection Constants (`C_seg`):** `42` segment-specific constants span `min = 8.000000000000` to `max = 91.948287963867`, including exact integer values at each of the `5` cycle-start segments (`Seg 1`: `24.000000000000`; `Seg 9`: `8.000000000000`; `Seg 18`: `10.000000000000`; `Seg 27`: `8.000000000000`; `Seg 35`: `10.000000000000`) and non-integer constants such as `74.373794555664` (`Seg 26`, `R567:R671`, `n = 105`).
- **Within-Segment Correlation:** Across all `40` segments containing `>= 3` points, Pearson correlation between Column `B` and Column `C` is identically `r = -1.000000000000000` (`min = -1.000000000000000`, `max = -1.000000000000000`).
- **Drift Slope Polarity:** Across all `40` segments containing `>= 10` points, Column `B` (`Conductance(μS)`) exhibits a negative linear slope in **`40 / 40` segments** (`mean = -50.2882 uS/s`), whereas Column `C` (`Δt`) exhibits the exact opposite positive linear slope in **`40 / 40` segments** (`mean = +50.2882 uS/s`).

#### Table 2.1 — Selected Constant-Sum Segments in `Fig3D.xlsx` (`Sheet1`)

| Segment | Row Range (`n`) | Reflection Constant `C_seg` (`B + C`) | Linear Slope `Col B` (`uS/s`) | Linear Slope `Col C` (`uS/s`) |
| :---: | :---: | :---: | :---: | :---: |
| `Seg 1` | `R2:R24` (`23`) | `24.000000000000` | `-22.4181` | `+22.4181` |
| `Seg 9` | `R209:R230` (`22`) | `8.000000000000` | `-8.3351` | `+8.3351` |
| `Seg 18` | `R389:R410` (`22`) | `10.000000000000` | `-9.2097` | `+9.2097` |
| `Seg 26` | `R567:R671` (`105`) | `74.373794555664` | `-36.4931` | `+36.4931` |
| `Seg 27` | `R673:R694` (`22`) | `8.000000000000` | `-7.4317` | `+7.4317` |
| `Seg 35` | `R823:R844` (`22`) | `10.000000000000` | `-13.4055` | `+13.4055` |
| `Seg 42` | `R971:R1002` (`32`) | `75.780876159668` | `-89.1153` | `+89.1153` |

---

### Observation 2: Verbatim Raw OOXML `<v>` Propagation From `Fig3D.xlsx` Column `C` (`Δt`) Into `Fig3E.xlsx` Column `B` (`Conductance(μS)`)

Worksheet **`Sheet1`** of `Fig3E.xlsx` (`A1 = 'Times(s)'`, `B1 = 'Conductance(μS)'`, `C1 = 'Time(s)'`, `D1 = 'Fit Curve'`) contains `98` data points in `A2:B99` alongside a `1,000`-point fitted curve in `C2:D1001`. Direct raw OOXML `<v>` string comparison against `Fig3D.xlsx` Segment 26 (`R568:R665`) shows:

- **`Fig3E.xlsx!A2:A99` (`Times(s)`) vs `Fig3D.xlsx!A568:A665` (`Time(s)`):** **`98 / 98`** raw OOXML `<v>` strings are bit-for-bit identical.
- **`Fig3E.xlsx!B2:B99` (`Conductance(μS)`) vs `Fig3D.xlsx!C568:C665` (`Δt`, reflected series):** **`98 / 98`** raw OOXML `<v>` strings are bit-for-bit identical.
- **`Fig3E.xlsx!B2:B99` (`Conductance(μS)`) vs `Fig3D.xlsx!B568:B665` (`Conductance(μS)`):** **`0 / 98`** raw OOXML `<v>` strings match.

#### Table 2.2 — Representative Raw OOXML `<v>` Comparison (`Fig3D.xlsx!A568:C665` vs `Fig3E.xlsx!A2:B99`)

| `Fig3D` Row → `Fig3E` Row | Raw `<v>` `Time` (`Fig3D!A` = `Fig3E!A`) | Raw `<v>` `Fig3D!B` (`Conductance(μS)`) | Raw `<v>` `Fig3D!C` (`Δt`) | Sum `B + C` (`C_seg26`) | Raw `<v>` `Fig3E!B` (`Conductance(μS)`) |
| :---: | :--- | :--- | :--- | :---: | :--- |
| `R568` → `R2` | `0.84924258802235097` | `35.550651330706998` | `38.823143224957001` | `74.373794555664` | `38.823143224957001` |
| `R569` → `R3` | `0.85024258802235098` | `35.301728432548003` | `39.072066123116002` | `74.373794555664` | `39.072066123116002` |
| `R570` → `R4` | `0.85124258802235098` | `36.387305161798302` | `37.986489393865703` | `74.373794555664` | `37.986489393865703` |
| `R571` → `R5` | `0.85224258802235098` | `35.354128385716997` | `39.019666169947001` | `74.373794555664` | `39.019666169947001` |
| `R665` → `R99` | `0.94624258802235195` | `31.270050542700499` | `43.103744012963503` | `74.373794555664` | `43.103744012963503` |

---

### Observation 3: Kinetic Curve-Fit Sensitivity Comparison on Slice `R568:R665` (`t = 0.8492` to `0.9462 s`, `n = 98`)

Comparing the conductance trajectory in `Fig3D.xlsx!B568:B665` against the reflected trajectory in `Fig3E.xlsx!B2:B99` (`= Fig3D.xlsx!C568:C665`) and evaluating the `1,000`-point fitted curve in `Fig3E.xlsx!C2:D1001` (`Fit Curve`) yields the following quantitative differences:

#### Table 2.3 — Drift & Exponential Fit Comparison (`G(t) = G_inf + A·exp(-t/τ)`)

| Metric | `Fig3D.xlsx` Col `B` (`B568:B665`) | `Fig3E.xlsx` Col `B` (`= Fig3D.xlsx` Col `C`) | Numerical Comparison |
| :--- | :---: | :---: | :--- |
| **Start → End Conductance (`uS`)** | `35.5507` → `31.2701` (`-4.2806`) | `38.8231` → `43.1037` (`+4.2806`) | Opposite direction of change |
| **Linear Drift Slope (`uS/s`)** | `-36.0350` | `+36.0350` | Exact sign inversion |
| **Exponential Asymptote `G_inf` (`uS`)** | `31.6698` | `42.7040` | Difference `+11.0343 uS` (`G_inf_B + G_inf_C = 74.3738`) |
| **Exponential Amplitude `A` (`uS`)** | `+4.1698` | `-4.1698` | Exact sign inversion (`tau = 0.03772 s` identical) |
| **Residual vs `Fig3E.xlsx` Col `D` (`Fit Curve`)** | `RMSE = 8.3265 uS` | `RMSE = 0.6041 uS`, `R² = 0.7584` | `Fit Curve` tracks the rising `Col C` / `Fig3E!B` trace |

---

## 3. Plausible Procedural / Benign Explanations

Before drawing conclusions regarding how these correspondences originated, several realistic technical or workflow causes should be considered:

1. **Differential-Pair or Sign-Convention Transformations in Analysis Scripts:** In neuromorphic and memristor characterization workflows, an analysis script may compute a complementary conductance quantity (`G_reflected = C_seg − G_raw`, such as mapping conductance drift onto a target-level or inverted-polarity coordinate) to visualize or parameterize relaxation kinetics relative to each conductance state. If a derived auxiliary column was exported under the placeholder header `'Δt'` in `Fig3D.xlsx` and subsequently selected as the input column when generating `Fig3E.xlsx`, the exact `98 / 98` XML match and rising fit curve would follow directly.
2. **Column-Selection Error During Workbook Export:** Because `Fig3D.xlsx` and `Fig3E.xlsx` were written without Excel formulas (static values exported from a processing pipeline), selecting Column `C` instead of Column `B` during programmatic export of `Fig3E.xlsx` would propagate all `98` 17-digit IEEE-754 strings verbatim under the `'Conductance(μS)'` header.
3. **Upload of an Intermediate Processing File or Swapped Column Headers:** If `Col B` and `Col C` in `Fig3D.xlsx` represent an intermediate preprocessing step (for example, baseline-mirrored plotting coordinates or reversed resistance-to-conductance mapping) and the header `'Δt'` was left unupdated during export, clarifying the mathematical definition of Column `C` in the analysis pipeline would resolve the relationship between both columns.
4. **Hardware Inversion or Dual-Polarity Device Readout:** While physical differential-pair measurements introduce independent readout noise across devices (which would not cancel to `1.137e-13` with `r = -1.000000000000000`), a software-level mathematical transformation applied to a single recorded trace in post-processing produces zero residual noise.

---

## 4. Open Technical Questions

The numerical observations in Section 2 leave the following open technical questions that cannot be resolved from the published `Fig3D.xlsx` and `Fig3E.xlsx` files alone:

1. **Mathematical definition of Column `C` (`Δt`) in `Fig3D.xlsx`:** How the `42` segment-specific reflection constants `C_seg` (ranging from `8.000000000000` to `91.948287963867`, including exact integer cycle-start values `24.0`, `8.0`, `10.0` and `74.373794555664` for `Seg 26`) were defined and why Column `C`—satisfying `Col B + Col C = C_seg` to `1.137e-13`—carries the header `'Δt'` remains an open technical question resolvable from the underlying data-processing script.
2. **Selection of `Fig3D.xlsx` Column `C` (`C568:C665`) as `Conductance(μS)` in `Fig3E.xlsx`:** Why `Fig3E.xlsx!B2:B99` (`Conductance(μS)`) contains `98 / 98` verbatim raw OOXML `<v>` strings from the reflected Column `C` (`Δt`) of `Fig3D.xlsx` rather than Column `B` (`Conductance(μS)`) cannot be determined from the static workbooks alone.
3. **Physical drift polarity and kinetic fit parameters in `Fig3E.xlsx`:** Whether the underlying device measurement during `t = 0.8492` to `0.9462 s` exhibited downward conductance drift (`-36.0350 uS/s`, `G_inf = 31.6698 uS`, as in `Fig3D.xlsx` Column `B`) or upward conductance drift (`+36.0350 uS/s`, `G_inf = 42.7040 uS`, as in `Fig3E.xlsx` Columns `B` and `D`), and how raw instrument records reconcile the two traces, remains an open point for independent verification.

---

## Reproducibility

All checksums, coordinates, raw OOXML `<v>` strings, segment-level reflection residuals, and kinetic curve-fit parameters reported above can be reproduced independently using Python 3.10+, `openpyxl`, `numpy`, and `scipy` on the unmodified files extracted from Zenodo ([`10.5281/zenodo.19162997`](https://doi.org/10.5281/zenodo.19162997), `Data.zip`):

```bash
python verify.py --dir <extracted_data_dir>
```

*(Supports both a flat folder containing `Fig3D.xlsx` and `Fig3E.xlsx` and the extracted `Data.zip` directory hierarchy; explicit paths may also be passed via `--fig3d` and `--fig3e`.)*
