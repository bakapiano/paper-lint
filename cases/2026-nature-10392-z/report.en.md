# Technical Data Verification Note: `10.1038/s41586-026-10392-z`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** Pixelated quantum-dot superlattice LEDs
- **Journal:** *Nature*, Vol. 652, Issue 8112, pp. 1173–1180
- **Publication Date:** 2026-04-15
- **Article DOI:** [`10.1038/s41586-026-10392-z`](https://doi.org/10.1038/s41586-026-10392-z) (PMID: `41986716`)
- **Publisher Source Data Page:** [Nature Article Source Data](https://www.nature.com/articles/s41586-026-10392-z) (metadata recorded in [`provenance.json`](provenance.json))

### Public Dataset Inventory

| Filename | Public Source URL | Size (Bytes) | SHA-256 Checksum | Workbook Layout |
| :--- | :--- | :---: | :--- | :--- |
| `41586_2026_10392_MOESM8_ESM.xlsx` (`Source Data Fig. 3`) | `https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-10392-z/MediaObjects/41586_2026_10392_MOESM8_ESM.xlsx` | `2680396` | `bc26c21f2a1e0f9f08bc58951176364beb4c551ad32e3b3bc833087e70ddb759` | `6` visible sheets, `0` formula cells |

### Inspection Scope & Method
All cell coordinates, headers, raw numerical strings, and time-series metrics reported below were extracted directly from raw Office Open XML (OOXML) `<v>` and `<f>` elements inside the unmodified `.xlsx` ZIP archive and cross-checked against worksheet dimensions using `openpyxl`, `numpy`, and `scipy` via the standalone script [`verify.py`](verify.py). Across all `6` visible worksheets (`Fig. 3f`, `Fig. 3g`, `Fig. 3h`, `Fig. 3i`, `Fig. 3j`, and `Fig. 3k`), `0` Excel formulas are present.

All observations below occur in worksheet **`Fig. 3j`** (`117,267` rows × `3` columns; `290,100` populated cells, `0` formulas). Row 1 stores `('Time', 'L/L0', 'L/L0')`, Row 2 stores `('min', None, None)`, and Row 3 labels the two luminance decay series as `Assembled` (`B3`) and `Spin-coated` (`C3`). Column `B` (`B4:B117267`) contains `117,264` numeric entries spanning `0.00` to `19543.83 min` (`325.73 h`) on a `5`-decimal grid (`max_err = 1.455e-11`), whereas Column `C` (`C4:C55569`) contains `55,566` numeric entries spanning `0.00` to `9260.83 min` (`154.35 h`) on a `4`-decimal grid (`max_err = 1.819e-12`).

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from the publicly downloadable Source Data workbook associated with the publication listed above. It documents verifiable cell-level and time-series properties for scientific clarification and data verification only, and makes no claim or inference regarding data-generation motives, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

### Representative Raw OOXML `<v>` Entries (`Fig. 3j`)

The table below lists verbatim raw OOXML `<v>` strings at the series endpoints (`Rows 4–6`, `Rows 55568–55569`, `Row 117267`) and across a prominent aligned local peak centered at `Row 20130` (`t = 3354.33 min`), together with interior `101`-point moving-average high-pass residuals (`ra = ya - MA_101(ya)`, `rs = ys - MA_101(ys)`):

| Excel Row | Raw `Col A` (`Time`, min) | Raw `Col B` (`Assembled`, `L/L0`) | Interior Residual `ra` | Raw `Col C` (`Spin-coated`, `L/L0`) | Interior Residual `rs` |
| :---: | :--- | :--- | :---: | :--- | :---: |
| `4` | `0` | `1.0029300000000001` | `edge` | `1.0025999999999999` | `edge` |
| `5` | `0.17` | `1.0046299999999999` | `edge` | `1.0024999999999999` | `edge` |
| `6` | `0.33` | `1.00484` | `edge` | `1.0028999999999999` | `edge` |
| `20128` | `3354` | `0.80637999999999999` | `+0.01004` | `0.67059999999999997` | `+0.00844` |
| `20129` | `3354.17` | `0.80832000000000004` | `+0.01199` | `0.67200000000000004` | `+0.00986` |
| `20130` | `3354.33` | `0.80913000000000002` | `+0.01282` | `0.67269999999999996` | `+0.01058` |
| `20131` | `3354.5` | `0.80871999999999999` | `+0.01245` | `0.67249999999999999` | `+0.01041` |
| `20132` | `3354.67` | `0.80728` | `+0.01105` | `0.67159999999999997` | `+0.00954` |
| `55568` | `9260.67` | `0.57815000000000005` | `edge` | `0.37280000000000002` | `edge` |
| `55569` | `9260.83` | `0.57809999999999995` | `edge` | `0.37540000000000001` | `edge` |
| `117267` | `19543.830000000002` | `0.36005999999999999` | `edge` | `<empty>` | `edge` |

---

### Observation 1: Zero-Lag High-Frequency Correlation and Local Peak Alignment Across `B4:C55569`

Across all `55,566` overlapping time points (`Rows 4–55569`, `n = 55,565` first differences, `0.00` to `154.35 h`), the `Assembled` (`ya`, `Col B`) and `Spin-coated` (`ys`, `Col C`) series share highly correlated, zero-lag high-frequency fluctuations:

| Quantitative Metric (`Fig. 3j`, `B4:C55569`) | Value | Scope / Sample Size |
| :--- | :--- | :--- |
| Pearson `r(diff(ya), diff(ys))` | `0.969564` (`R^2 = 0.940054`, `p = 0.00e+00`) | `n = 55,565` consecutive steps |
| Pearson `r(diff(ln ya), diff(ys))` | `0.981336` (`R^2 = 0.963021`, `p = 0.00e+00`) | `n = 55,565` consecutive steps |
| Lag sweep `r(diff(ln ya), diff(ys))` at `lag = -2, -1, +0, +1, +2` | `0.644233`, `0.891843`, `0.981336`, `0.892124`, `0.644623` | Strict maximum at `lag = +0` |
| High-pass `101`-pt MA residual `r(ra, rs)` | `0.981506` | Interior `Rows 504:55069` (`n = 54,566`) |
| Local peak alignment (`Assembled` peaks `ra > 0.002` vs `Spin-coated` `rs > 0.001`) | `1647/2389` (`68.9%`) at exact `lag = 0`; `2286/2389` (`95.7%`) within `<= 1` step | `n = 2,389` interior local peaks |

---

### Observation 2: Multiplicative vs. Additive Fluctuation Scaling Across `10` Consecutive Time Windows

Partitioning the interior overlap (`Rows 504:50503`, `50,000` points) into `10` consecutive `5,000`-point windows (`W01`–`W10`) reveals opposite amplitude-scaling behavior in the two series as mean `L/L0` declines:

| Window | Excel Rows | Mean `ya` | Mean `ys` | `SD(ra)` | `SD(ra)/ya` | `SD(rs)` | `SD(rs)/ys` | `Slope(rs/ra)` | `Slope(rs/ra) * ya` |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `W01` | `504..5503` | `0.956671` | `0.923213` | `0.003606` | `0.003770` | `0.002473` | `0.002678` | `0.68014` | `0.65067` |
| `W02` | `5504..10503` | `0.901350` | `0.828930` | `0.003449` | `0.003827` | `0.002504` | `0.003021` | `0.72058` | `0.64949` |
| `W03` | `10504..15503` | `0.854691` | `0.752810` | `0.003420` | `0.004002` | `0.002636` | `0.003502` | `0.76521` | `0.65402` |
| `W04` | `15504..20503` | `0.812877` | `0.687488` | `0.003191` | `0.003926` | `0.002583` | `0.003757` | `0.80294` | `0.65269` |
| `W05` | `20504..25503` | `0.774507` | `0.630025` | `0.002908` | `0.003755` | `0.002474` | `0.003926` | `0.84446` | `0.65404` |
| `W06` | `25504..30503` | `0.739388` | `0.579243` | `0.002978` | `0.004028` | `0.002644` | `0.004565` | `0.88086` | `0.65130` |
| `W07` | `30504..35503` | `0.706507` | `0.533536` | `0.002913` | `0.004124` | `0.002720` | `0.005099` | `0.92698` | `0.65491` |
| `W08` | `35504..40503` | `0.676140` | `0.492703` | `0.002690` | `0.003979` | `0.002633` | `0.005344` | `0.97185` | `0.65711` |
| `W09` | `40504..45503` | `0.647481` | `0.455568` | `0.002568` | `0.003965` | `0.002618` | `0.005748` | `1.01291` | `0.65584` |
| `W10` | `45504..50503` | `0.620284` | `0.421569` | `0.002599` | `0.004190` | `0.002779` | `0.006591` | `1.06226` | `0.65890` |

Across all `10` windows:
- In `Assembled` (`Col B`), absolute residual standard deviation `SD(ra)` decreases proportionally with mean `ya` (`0.003606` to `0.002568`, `CV = 0.1158`, `r = +0.9788` with `mean(ya)`), while relative fluctuation `SD(ra)/ya` remains nearly constant (`0.003755` to `0.004190`, `CV = 0.0342`).
- In `Spin-coated` (`Col C`), absolute residual standard deviation `SD(rs)` remains nearly constant (`0.002473` to `0.002779`, `CV = 0.0369`), while relative fluctuation `SD(rs)/ys` increases `2.46x` as `ys` decays (`0.002678` to `0.006591`, `CV = 0.2706`, `r = -0.9664` with `mean(ys)`).
- Consequently, the regression slope `Slope(rs/ra)` rises monotonically from `0.68014` to `1.06226`, whereas the product `Slope(rs/ra) * ya` stays nearly invariant across all `10` windows (`0.64949` to `0.65890`, mean `0.65390`, `CV = 0.00428`), in contrast to `Slope(rs/ra) * (ya/ys)` (`0.70479` to `1.56297`, `CV = 0.24612`).

---

### Observation 3: Frequency-Domain Coherence, Zero-Phase Gain Roll-Off, and Symmetric Filter Reconstruction

Evaluating the cross-spectrum between relative `Assembled` residuals (`ra / ma_a`) and absolute `Spin-coated` residuals (`rs`) over `Rows 1004:51003` (`n = 50,000`, sampling rate `6` points/min) yields near-unity coherence with `0.00 deg` phase shift and high-frequency attenuation:

| Frequency Band (cyc/min) | Coherence | Transfer Gain | Phase Shift (deg) |
| :---: | :---: | :---: | :---: |
| `[0.02, 0.10]` | `0.99998` | `0.6991` | `-0.00` |
| `[0.10, 0.25]` | `0.99997` | `0.6944` | `-0.01` |
| `[0.25, 0.40]` | `0.99984` | `0.6792` | `+0.00` |
| `[0.40, 0.55]` | `0.98642` | `0.5792` | `+0.01` |
| `[0.55, 0.70]` | `0.99159` | `0.3679` | `+0.01` |

Time-domain linear reconstruction of `diff(ys)` directly from `diff(ln ya)` confirms a symmetric zero-phase relationship:
- Applying a zero-phase `Savitzky-Golay(13, 2)` filter to `ln(ya)` reproduces `diff(ys)` with `r = 0.997587` (`R^2 = 0.995180`).
- Fitting an unconstrained `11`-tap FIR model across lags `-5..+5` on `diff(ln ya)` reproduces `diff(ys)` with `R^2 = 0.995914` and `residual_SD = 0.000050`, approaching the theoretical `4`-decimal first-difference rounding floor (`0.000041`). The fitted tap weights are symmetric around `lag +0`:
  - `lag -5: -0.474646` vs `lag +5: -0.478290`
  - `lag -4: +0.835185` vs `lag +4: +0.834617`
  - `lag -3: -0.046094` vs `lag +3: -0.027202`
  - `lag -2: -0.554511` vs `lag +2: -0.575590`
  - `lag -1: +0.198310` vs `lag +1: +0.202132`
  - `lag +0: +0.757681`

---

### Observation 4: Operational Lifetime Summary Metrics and Stretched-Exponential Fits

Fitting $L(t)/L_0 = \exp(-(t/\tau)^\beta)$ to the two curves in `Fig. 3j` (sampled every `100`th row, consistent across both series) yields:

| Series (`Fig. 3j`) | Data Points (`n`) | `T80` (h) | `T50` (h) | Stretched-Exp `tau` (h) | Shape Parameter `beta` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `Assembled` (`B4:B117267`) | `117,264` | `52.44` | `201.31` | `317.98` | `0.8503` |
| `Spin-coated` (`C4:C55569`) | `55,566` | `26.59` | `101.28` | `158.43` | `0.8497` |
| **Ratio / Absolute Difference** | — | `1.9725` | `1.9876` | `2.0071` | `0.0006` |

---

## 3. Plausible Procedural / Benign Explanations

Several technical or workflow mechanisms should be evaluated before drawing any inference regarding how the two columns in `Fig. 3j` were produced:

1. **Simultaneous Dual-Channel Measurement Under Shared Environmental or Electrical Perturbations:** Testing two LED devices concurrently in the same measurement chamber or on the same power supply can introduce correlated ambient temperature, humidity, or drive-current fluctuations at zero time lag. However, verifying whether physical common-mode coupling can explain the multiplicative-to-additive scaling difference (`SD(ra)/ya` constant in `Assembled` vs `SD(rs)` constant in `Spin-coated`, `Slope(rs/ra) * ya` constant at `CV = 0.00428`), the `0.99998` coherence with `0.00 deg` phase shift alongside high-frequency gain attenuation (`0.6991` to `0.3679`), and the `0.000050` residual standard deviation after symmetric `11`-tap filtering would require raw instrument channel logs.
2. **Post-Processing, Baseline Detrending, or Smoothing Pipeline Reuse:** Plotting or analysis scripts (e.g., Origin, MATLAB, or Python workflows) that apply logarithmic transformation, zero-phase smoothing filters (such as Savitzky-Golay), or baseline scaling during figure preparation can inadvertently reuse or cross-link a processed residual array when exporting multiple traces to a single spreadsheet.
3. **Export Precision and Intermediate Working-File Mix-Up:** The difference in decimal precision (`5` decimal places in `Col B` vs `4` decimal places in `Col C`) is consistent with separate software export settings or merging outputs from different processing stages, and the published workbook could represent an intermediate plotting export rather than raw photodetector logs.

---

## 4. Open Technical Questions

The quantitative observations in Section 2 leave the following open technical questions that cannot be resolved from the published Source Data workbook alone:

1. **Origin of zero-lag high-frequency correspondence between `Assembled` and `Spin-coated`:** How the `55,566` overlapping points in `Fig. 3j` (`B4:C55569`, `0.00` to `154.35 h`) exhibit first-difference correlation `r(diff(ln ya), diff(ys)) = 0.981336`, `95.7%` local peak alignment within `<= 1` step, and `0.99998` spectral coherence (`[0.02, 0.10]` cyc/min) remains an open technical question resolvable via raw multichannel lifetime-tester logs.
2. **Mechanism behind multiplicative-to-additive scaling across decay:** Why shared high-frequency fluctuations scale proportionally with `ya` in `Col B` (`SD(ra)/ya` constant, `CV = 0.0342`) while maintaining constant absolute amplitude in `Col C` (`SD(rs)` constant, `CV = 0.0369`; `Slope(rs/ra) * ya` invariant at `0.64949`–`0.65890`, `CV = 0.00428`) cannot be determined from the static values in `Fig. 3j` alone.
3. **Origin of the zero-phase symmetric low-pass transfer characteristic:** Whether the `0.00 deg` phase shift combined with high-frequency gain roll-off (`0.6991` to `0.3679`), symmetric `11`-tap FIR reconstruction (`R^2 = 0.995914`, `residual_SD = 0.000050` near the `0.000041` quantization floor), and `5`-dp vs `4`-dp precision difference reflect a data-processing script, zero-phase smoothing export, or workbook assembly step warrants verification against archived raw measurement files and plotting scripts.
4. **Reconciliation with reported operational lifetime parameters:** How unsmoothed, raw photodetector outputs for both `Assembled` and `Spin-coated` devices compare with the published `T80` (`52.44 h` vs `26.59 h`), `T50` (`201.31 h` vs `101.28 h`), and stretched-exponential fits (`tau = 317.98 h` vs `158.43 h`, `beta = 0.8503` vs `0.8497`) remains an open point for independent verification.

---

## Reproducibility

All checksums, cell coordinates, raw OOXML `<v>` strings, window statistics, spectral metrics, FIR weights, and lifetime fits reported above can be reproduced independently using Python 3.10+ with `openpyxl`, `numpy`, and `scipy` on the unmodified `Source Data Fig. 3` workbook listed in [`provenance.json`](provenance.json):

```bash
python verify.py --file 41586_2026_10392_MOESM8_ESM.xlsx
```

*(Alternatively, pass `--dir <directory_containing_source_data>`.)*
