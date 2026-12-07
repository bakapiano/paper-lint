# Technical Data Verification Note: `10.1126/science.aef1620`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** AI-guided design of efficient perovskite solar cells operationally stable at 100°C
- **Journal:** *Science*, Vol. 392, Issue 6799, pp. 724–728
- **Publication Date:** 2026-05-14
- **Article DOI:** [`10.1126/science.aef1620`](https://doi.org/10.1126/science.aef1620)
- **Public Data Repository (Zenodo):** [`10.5281/zenodo.18739088`](https://doi.org/10.5281/zenodo.18739088) ([Zenodo Record Page](https://zenodo.org/records/18739088))

### Public Dataset Inventory
File provenance metadata is recorded in [`provenance.json`](provenance.json). The observations below pertain to three workbooks from the Zenodo deposit containing the multi-temperature operational stability curves and Arrhenius summary tables:

| Filename | Public Source URL | Size (Bytes) | SHA-256 Checksum | Workbook Layout |
| :--- | :--- | :---: | :--- | :--- |
| `Fig4.xlsx` | `https://zenodo.org/api/records/18739088/files/Fig4.xlsx/content` | `17445` | `9d9823c7f69c242d29f26982676a81ab4630478b1bd927e28967c2465ffec70f` | `3` visible sheets, `0` formula cells |
| `FigS35.xlsx` | `https://zenodo.org/api/records/18739088/files/FigS35.xlsx/content` | `23125` | `74781a39f2ed332639a3e49af83148aba5d5498847e622ad4246502c61085f08` | `3` visible sheets, `0` formula cells |
| `FigS36.xlsx` | `https://zenodo.org/api/records/18739088/files/FigS36.xlsx/content` | `8888` | `b0f092956cd66903f166ea4189592e48f507055ea0bc40d2a9df6becb16b5449` | `1` visible sheet, `0` formula cells |

### Inspection Scope & Method
All cell coordinates, raw Office Open XML (OOXML) `<v>` strings, difference-series correlations, power-law fits, and Arrhenius regression checks reported below were computed directly from the unmodified `.xlsx` ZIP archives via the standalone script [`verify.py`](verify.py) using `openpyxl`, `numpy`, and `scipy`. Across all three inspected workbooks (`7` visible worksheets total), `0` Excel formulas and `0` hidden worksheets are present; all numeric entries are stored as static literals.

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from publicly downloadable Source Data files associated with the publication listed above. It documents verifiable time-series correspondences and regression sensitivity checks for scientific clarification only, and makes no claim or inference regarding data-generation motives, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

### Observation 1: Identical Non-Uniform `Time (h)` Grid Across Four Temperature Stability Sheets (`Fig4.xlsx`, `FigS35.xlsx`)

All four multi-temperature operational stability worksheets—`Fig4.xlsx` (`Fig. 4D`, ~100 °C) and `FigS35.xlsx` (`Fig. S35A` ~30 °C, `Fig. S35B` ~65 °C, and `Fig. S35C` ~85 °C)—share the exact same `101`-point non-uniform `Time (h)` column (`A2:A102`), with `101/101` verbatim raw OOXML `<v>` matches and `max_abs_diff = 0.0 h` in every pairwise comparison against `Fig. 4D!A2:A102`. Representative raw `<v>` timestamps include `A2 = '0'`, `A3 = '10.00177'`, `A4 = '20.003550000000001'`, `A5 = '30.00535'`, and `A102 = '1000.0870200000001'`, with a maximum deviation from uniform linear spacing of `0.05682 h`.

---

### Observation 2: High-Frequency Fluctuation Correlations and Power-Law Rescaling Across Three Distinct Stability Curves (`Fig4.xlsx`, `FigS35.xlsx`)

Three normalized power conversion efficiency (PCE) trajectories representing distinct temperatures and/or compositions—`Fig4.xlsx | Fig. 4D!C2:C102` (`Cs8`, ~100 °C), `FigS35.xlsx | Fig. S35A!C2:C102` (`Cs8`, ~30 °C), and `FigS35.xlsx | Fig. S35A!D2:D102` (`Cs12`, ~30 °C)—exhibit markedly different total relative drops from `1.0` to Row 102 (`0.233%` for `Fig. S35A` `Cs8`, `2.86%` for `Fig. 4D` `Cs8`, and `18.24%` for `Fig. S35A` `Cs12`), with `Fig. S35A` `Cs12` rising initially from `D2 = '1'` to `D3 = '1.01336'` at `t = 10.00177 h`. Representative raw OOXML `<v>` entries are shown below:

| Row (`Time (h)`) | `Fig. 4D` `Cs8` (`Col C`) | `Fig. S35A` `Cs8` (`Col C`) | `Fig. S35A` `Cs12` (`Col D`) |
| :--- | :--- | :--- | :--- |
| Row 2 (`0`) | `1` | `1` | `1` |
| Row 3 (`10.00177`) | `0.99873999999999996` | `0.99997000000000003` | `1.01336` |
| Row 4 (`20.003550000000001`) | `0.99797000000000002` | `0.99994000000000005` | `1.0103500000000001` |
| Row 5 (`30.00535`) | `0.99717` | `0.99990000000000001` | `1.0078100000000001` |
| Row 101 (`990.08519000000001`) | `0.97138000000000002` | `0.99768000000000001` | `0.81552999999999998` |
| Row 102 (`1000.0870200000001`) | `0.97140000000000004` | `0.99766999999999995` | `0.81764000000000003` |

Despite differing in overall degradation amplitude by roughly one to two orders of magnitude, first-difference and second-difference fluctuations across these three curves are strongly correlated when aligned at lag `0` (`Fig. 4D` `Cs8` vs `Fig. S35A` `Cs8`) and at lag `+1` row (`Fig. S35A!C2:C101` or `Fig. 4D!C2:C101` vs `Fig. S35A!D3:D102`):

| Series Pair | Alignment | 1st-Diff Pearson `r` (`p`) | 1st-Diff Spearman `rho` (`p`) | 2nd-Diff Pearson `r` (`p`) | 2nd-Diff Spearman `rho` (`p`) | 2nd-Diff Sign Agreement (Exact Binomial `p`) | 2nd-Diff `r` Excl. Top 5 Spikes (`p`) |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- |
| `Fig. 4D!C2:C102` vs `Fig. S35A!C2:C102` | Lag `0` (`n = 101`) | `0.881596` (`1.01e-33`) | `0.859952` (`2.20e-30`) | `0.900822` (`6.41e-37`) | `0.878488` (`7.02e-33`) | `76/87` (`87.36%`, `4.21e-13`) | `0.863892` (`3.79e-29`) |
| `Fig. S35A!C2:C101` vs `Fig. S35A!D3:D102` | Lag `+1` (`n = 100`) | `0.970688` (`7.25e-62`) | `0.964667` (`5.42e-58`) | `0.968065` (`1.75e-59`) | `0.957120` (`1.88e-53`) | `82/87` (`94.25%`, `5.08e-19`) | `0.956479` (`1.83e-50`) |
| `Fig. 4D!C2:C101` vs `Fig. S35A!D3:D102` | Lag `+1` (`n = 100`) | `0.871152` (`1.00e-31`) | `0.871828` (`7.91e-32`) | `0.887458` (`4.63e-34`) | `0.870451` (`2.62e-31`) | `84/97` (`86.60%`, `6.93e-14`) | `0.848552` (`6.82e-27`) |

Fitting a power-law relation between the lag-`+1`-aligned series in `Fig. S35A` yields `S35A_Cs12[i+1] = 1.011507 * S35A_Cs8[i]^92.5008` (`RMSE = 0.001819`), and inversely `S35A_Cs8[i] = 0.999875 * S35A_Cs12[i+1]^0.010797` (`RMSE = 0.000022`).

By contrast, lag-`0` first-difference comparisons among sibling columns recorded within the same sheet (`Fig. S35A` or `Fig. 4D`) do not show positive tracking:

| Same-Sheet Lag-`0` Comparison | 1st-Diff Pearson `r` (`p`) | 2nd-Diff Pearson `r` (`p`) |
| :--- | :--- | :--- |
| `Fig. S35A` `Cs4` vs `Cs8` | `-0.07564` (`4.54e-01`) | `-0.20125` (`4.58e-02`) |
| `Fig. S35A` `Cs4` vs `Cs12` | `+0.18857` (`6.03e-02`) | `+0.14726` (`1.46e-01`) |
| `Fig. S35A` `Cs8` vs `Cs12` | `-0.12417` (`2.18e-01`) | `-0.55513` (`2.48e-09`) |
| `Fig. 4D` `Cs4` vs `Cs8` | `-0.10045` (`3.20e-01`) | `-0.07598` (`4.55e-01`) |
| `Fig. 4D` `Cs8` vs `Cs12` | `+0.06555` (`5.17e-01`) | `-0.02532` (`8.04e-01`) |

---

### Observation 3: Same-Sheet Lag-`0` Difference Correlations Within `Fig. S35C` (`FigS35.xlsx`)

Within `FigS35.xlsx | Fig. S35C` (~85 °C), lag-`0` step-to-step differences of `Cs4` (`B2:B102`) correlate negatively with `Cs8` (`C2:C102`: `r_d1 = -0.61470`, `p = 1.02e-11`; `r_d2 = -0.60606`, `p = 2.99e-11`) and positively with `Cs12` (`D2:D102`: `r_d1 = +0.47535`, `p = 5.81e-07`; `r_d2 = +0.61464`, `p = 1.31e-11`).

---

### Observation 4: Sensitivity of Arrhenius Activation Energy ($E_a$) and Acceleration Factor (`AF`) (`Fig4.xlsx`, `FigS36.xlsx`)

Exponential fits to the stability curves yield extrapolated $T_{80}$ and $-\ln k$ values of `104,225 h` (`-ln k = 13.054`) for `Fig. S35A` `Cs8` (~30 °C), `9,503 h` (`-ln k = 10.659`) for `Fig. 4D` `Cs8` (~100 °C), and `1,122 h` (`-ln k = 8.523`) for `Fig. S35A` `Cs12` (~30 °C). In `Fig4.xlsx | Fig. 4F` (`A2:G5`), the four inverse-temperature rows correspond to `1/kBT = 38.298749999999998`, `34.332909999999998`, `32.414859999999997`, and `31.111319999999999` eV⁻¹ (~`29.85`, `64.85`, `84.85`, and `99.85` °C). In `FigS36.xlsx | Fig. S36` Row 5 (~100 °C), the reported `ln(AF)` values are `1.9046700000000001` (`AF = 6.72x`) for `Cs4`, `2.49404` (`AF = 12.11x`) for `Cs8`, and `1.38717` (`AF = 4.00x`) for `Cs12`.

Comparing ordinary least-squares Arrhenius fits across all `4` points in `Fig. 4F` against `3`-point fits excluding Row 2 (~30 °C, `Fig. S35A`) gives:

| Composition | 4-Point $E_a$ (eV) | 4-Point $R^2$ | 4-Point `AF` (30→100 °C) | Excl. 30 °C $E_a$ (eV) | Excl. 30 °C $R^2$ | Excl. 30 °C `AF` (30→100 °C) | `delta_AF` (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Cs4` | `0.2537` | `0.9931` | `6.19x` | `0.2679` | `0.9696` | `6.86x` | `+10.8%` |
| `Cs8` | `0.3466` | `0.9828` | `12.07x` | `0.2856` | `0.9186` | `7.79x` | `-35.5%` |
| `Cs12` | `0.1932` | `0.9861` | `4.01x` | `0.2286` | `0.9735` | `5.17x` | `+29.0%` |

Excluding Row 2 (~30 °C) changes the fitted $E_a$ difference `Cs8 - Cs4` from `0.0929 eV` to `0.0177 eV` and `Cs8 - Cs12` from `0.1534 eV` to `0.0570 eV`.

---

## 3. Plausible Procedural / Benign Explanations

Several procedural or workflow mechanisms should be evaluated alongside the numerical observations in Section 2:

1. **Shared Acquisition Template or Resampled Time Axis:** Exporting multi-run stability measurements from an instrument or plotting template (such as Origin, LabVIEW, or a Python/MATLAB interpolation script) onto a common reference timestamp vector could produce `101/101` identical `Time (h)` values across four temperature sheets (Observation 1).
2. **Shared Environmental, Illumination, or Reference-Channel Artifacts:** Simultaneous testing inside a single stability chamber or shared reference-diode normalization can introduce lag-`0` fluctuation correlations across channels in the same run (potentially accounting for the lag-`0` correlations within `Fig. S35C` in Observation 3). However, because `Fig. 4D` (~100 °C) and `Fig. S35A` (~30 °C) represent separate temperatures and `Fig. S35A` `Cs8` vs `Cs12` aligns at lag `+1` rather than lag `0` while sibling lag-`0` pairs in `Fig. S35A` and `Fig. 4D` remain uncorrelated (`|r_d1| <= 0.18857`), confirming whether a shared processing script or reference baseline produced Observation 2 requires raw MPPT/J-V logs.
3. **Post-Processing Script or Normalization Pipeline Error:** Applying a common baseline-correction, smoothing, or rescaling script to an already-loaded column—or accidentally indexing a prior column offset by one row (`D3:D102`) during figure-table assembly—could produce rescaled or shifted fluctuation patterns across exported Excel sheets.
4. **Upload of an Intermediate Plotting Workbook:** The Zenodo Excel workbooks (`Fig4.xlsx`, `FigS35.xlsx`) may contain resampled or intermediate plotting tables rather than the raw multi-channel maximum-power-point tracking (MPPT) logs used in the original degradation analysis.

---

## 4. Open Technical Questions

The numerical observations in Section 2 raise the following open technical questions that cannot be resolved from the published workbooks alone:

1. **Origin of the identical non-uniform `Time (h)` column across four temperature sheets:** Whether the `101/101` verbatim `Time (h)` values shared across `Fig. 4D`, `Fig. S35A`, `Fig. S35B`, and `Fig. S35C` (`max_lin_resid = 0.05682 h`) reflect interpolation onto a common grid, a shared plotting template, or reuse of a single run's time vector remains an open technical question resolvable via raw MPPT acquisition timestamps.
2. **Origin of the lag-`0` and lag-`+1` difference-series correlations across `Fig. 4D` `Cs8`, `Fig. S35A` `Cs8`, and `Fig. S35A` `Cs12`:** How `Fig. 4D!C2:C102` (~100 °C), `Fig. S35A!C2:C102` (~30 °C), and `Fig. S35A!D3:D102` (~30 °C, offset by `+1` row after `D3 = 1.01336`) exhibit `r_d1 = 0.871152–0.970688` (`p <= 1.00e-31`) and `r_d2 = 0.887458–0.968065` (`p <= 4.63e-34`) despite `0.233%` vs `2.86%` vs `18.24%` total drops—and why `Fig. S35A` `Cs8[i]` and `Cs12[i+1]` follow a power law with `RMSE = 0.000022` while same-run lag-`0` pairs show `|r_d1| <= 0.18857`—cannot be determined without raw instrument records.
3. **Origin of same-sheet lag-`0` difference correlations in `Fig. S35C`:** Whether the negative (`Cs4` vs `Cs8`, `r_d1 = -0.61470`) and positive (`Cs4` vs `Cs12`, `r_d1 = +0.47535`) lag-`0` difference correlations in `Fig. S35C` (~85 °C) stem from a shared testing fixture, reference-diode correction, or data-processing step warrants verification against raw `85 °C` logs.
4. **Verification of Arrhenius $E_a$ and `AF` against raw multi-temperature MPPT datasets:** How the degradation rates in `Fig. 4F` and acceleration factors in `Fig. S36` (where omitting the 30 °C `Fig. S35A` row shifts `Cs8` `AF` by `-35.5%` and `Cs12` `AF` by `+29.0%`) compare with fits recomputed directly from unresampled raw MPPT stability logs remains an open point for independent verification.

---

## Reproducibility

All SHA-256 checksums, worksheet dimensions, raw OOXML `<v>` strings, difference correlations, power-law fits, and Arrhenius sensitivity metrics reported above can be reproduced independently using Python 3.10+, `openpyxl`, `numpy`, and `scipy` on the unmodified files downloaded from Zenodo ([`10.5281/zenodo.18739088`](https://doi.org/10.5281/zenodo.18739088); see [`provenance.json`](provenance.json)):

```bash
python verify.py --dir <path_to_downloaded_zenodo_files>
```
