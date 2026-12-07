# Technical Data Verification Note: `10.1038/s41586-026-10164-9`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** Echinoderm stereom gradient structures enable mechanoelectrical perception
- **Journal:** *Nature*, Vol. 651, Issue 8105, pp. 371–376
- **Publication Date:** 2026-02-25
- **Article DOI:** [`10.1038/s41586-026-10164-9`](https://doi.org/10.1038/s41586-026-10164-9)
- **Public Source Data Host:** [Nature Article Page (Electronic Supplementary Material)](https://www.nature.com/articles/s41586-026-10164-9) (full structured metadata in [`provenance.json`](provenance.json))

### Public Dataset Inventory

| Filename | Dataset Label | Public Source URL | Size (Bytes) | SHA-256 Checksum | Workbook Layout |
| :--- | :--- | :--- | :---: | :--- | :--- |
| `41586_2026_10164_MOESM11_ESM.xlsx` | Source Data Fig. 1 | `https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-10164-9/MediaObjects/41586_2026_10164_MOESM11_ESM.xlsx` | `185313` | `fb405a5ee3c31289e144ff399cae4071f332eb79b845a7c0549dd25d4358b68c` | `3` visible sheets, `0` formula cells |
| `41586_2026_10164_MOESM12_ESM.xlsx` | Source Data Fig. 2 | `https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-10164-9/MediaObjects/41586_2026_10164_MOESM12_ESM.xlsx` | `11520` | `a1b868336d5a49453a24f320956143543fdad8427bb784570386df968222c11a` | `2` visible sheets, `0` formula cells |
| `41586_2026_10164_MOESM13_ESM.xlsx` | Source Data Fig. 3 | `https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-10164-9/MediaObjects/41586_2026_10164_MOESM13_ESM.xlsx` | `328759` | `f599872232ccc3a1b1b998c71459691c037902265c06f9c27473c058447f3ce9` | `4` visible sheets, `0` formula cells |
| `41586_2026_10164_MOESM14_ESM.xlsx` | Source Data Fig. 4 | `https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-10164-9/MediaObjects/41586_2026_10164_MOESM14_ESM.xlsx` | `14780` | `4c222a9a1b8996cbba869df329dc8bbc91e179bea1a12f09c3b7948829ca5a46` | `3` visible sheets, `0` formula cells |

### Inspection Scope & Method
All cell coordinates, column headers, raw Office Open XML (OOXML) `<v>` and `<f>` strings, and quantitative statistics reported below were extracted directly from the four unmodified `.xlsx` Source Data ZIP archives (`12` visible worksheets in total; `0` hidden worksheets; `0` Excel formula cells) and cross-checked with `openpyxl`, `numpy`, and `scipy` via the standalone script [`verify.py`](verify.py). No comparable multi-row verbatim correspondences or integer-offset structures were identified in `41586_2026_10164_MOESM11_ESM.xlsx` (`Fig. 1d`, `Fig. 1e`, `Fig. 1f`) during this check; all four quantitative observations below occur in `41586_2026_10164_MOESM13_ESM.xlsx`, `41586_2026_10164_MOESM14_ESM.xlsx`, and `41586_2026_10164_MOESM12_ESM.xlsx`.

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from publicly downloadable Source Data files associated with the publication listed above. It documents verifiable numerical correspondences and table structures for scientific clarification only, and makes no claim or inference regarding data-generation intent, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

### Observation 1: Contiguous Raw-XML Segment Correspondences Between `Fig. 3b` and `Fig. 3a` and Integer-Shifted Transition Pairs (`41586_2026_10164_MOESM13_ESM.xlsx`)

In `41586_2026_10164_MOESM13_ESM.xlsx`, worksheet **`Fig. 3b`** (`1,170` numeric rows in `A2:B1171`, columns `Time (s)` and `Voltage (mV)`) contains **`14` contiguous segments** (each `>= 5` consecutive rows) whose raw OOXML `<v>` strings match worksheet **`Fig. 3a`** (`Dry` in `Column B` and `Fully wet` in `Column C`) bit-for-bit across **`841 / 1170` rows (`71.9%`; raw OOXML `<v>` exact `841 / 841`)**:
- **`12` segments (`405` rows)** match `Fig. 3a` `Dry` (`Column B`), accounting for **`405 / 442` (`91.6%`)** of all `Fig. 3b` rows in the OFF baseline (`< 1 mV`).
- **`2` segments (`436` rows)** match `Fig. 3a` `Fully wet` (`Column C`), accounting for **`436 / 715` (`61.0%`)** of all `Fig. 3b` rows on the ON plateaus (`> 20 mV`).

| Segment | `Fig. 3b` Range | Length (Rows) | `Fig. 3b` Time Range (s) | Verbatim Matching Range in `Fig. 3a` | Raw OOXML Exact | First Raw `<v>` | Last Raw `<v>` |
| :---: | :--- | :---: | :---: | :--- | :---: | :--- | :--- |
| 1 | `B12:B69` | `58` | `0.94..5.82` | `Dry` (`Col B`) `B125:B182` | `58/58` | `-2.6079999999999999E-2` | `-3.8600000000000001E-3` |
| 2 | `B70:B83` | `14` | `5.89..7.01` | `Dry` (`Col B`) `B197:B210` | `14/14` | `-6.5740000000000007E-2` | `-4.0370000000000003E-2` |
| 3 | `B88:B112` | `25` | `7.44..9.49` | `Dry` (`Col B`) `B1733:B1757` | `25/25` | `-9.7999999999999997E-3` | `-6.9180000000000005E-2` |
| 4 | `B123:B356` | `234` | `10.43..30.33` | `Fully wet` (`Col C`) `C3088:C3321` | `234/234` | `21.99267` | `22.197929999999999` |
| 5 | `B490:B635` | `146` | `41.77..54.16` | `Dry` (`Col B`) `B208:B353` | `146/146` | `-6.3E-3` | `-1.7420000000000001E-2` |
| 6 | `B636:B646` | `11` | `54.25..55.11` | `Dry` (`Col B`) `B624:B634` | `11/11` | `-6.812E-2` | `-3.3860000000000001E-2` |
| 7 | `B648:B657` | `10` | `55.29..56.05` | `Dry` (`Col B`) `B820:B829` | `10/10` | `-0.11158999999999999` | `-1.14E-2` |
| 8 | `B661:B702` | `42` | `56.39..59.90` | `Dry` (`Col B`) `B861:B902` | `42/42` | `-4.7410000000000001E-2` | `-4.7460000000000002E-2` |
| 9 | `B710:B911` | `202` | `60.57..77.75` | `Fully wet` (`Col C`) `C3313:C3514` | `202/202` | `22.208559999999999` | `22.463249999999999` |
| 10 | `B1073:B1082` | `10` | `91.61..92.37` | `Dry` (`Col B`) `B898:B907` | `10/10` | `-8.6660000000000001E-2` | `-6.5000000000000002E-2` |
| 11 | `B1083:B1087` | `5` | `92.46..92.80` | `Dry` (`Col B`) `B966:B970` | `5/5` | `-7.1120000000000003E-2` | `-8.0379999999999993E-2` |
| 12 | `B1088:B1104` | `17` | `92.89..94.26` | `Dry` (`Col B`) `B867:B883` | `17/17` | `-5.185E-2` | `3.6630000000000003E-2` |
| 13 | `B1105:B1138` | `34` | `94.33..97.16` | `Dry` (`Col B`) `B1064:B1097` | `34/34` | `-4.8719999999999999E-2` | `-6.4700000000000001E-3` |
| 14 | `B1139:B1171` | `33` | `97.25..99.97` | `Dry` (`Col B`) `B1102:B1134` | `33/33` | `4.6429999999999999E-2` | `-2.9819999999999999E-2` |

In addition, the two falling-edge transitions inside **`Fig. 3b`** (`B480:B493` vs `B1059:B1072`, `14` consecutive rows) exhibit exact integer offsets (`-3.000000`, `-4.000000`, `-2.000000`, `-1.000000` mV) preserving all `5` decimal places across the first `4` rows, followed by `10` bit-for-bit identical raw OOXML `<v>` strings:

| Cycle 1 Cell | Cycle 1 Raw OOXML `<v>` | Cycle 2 Cell | Cycle 2 Raw OOXML `<v>` | Exact Difference (`Cycle 2 − Cycle 1`) |
| :---: | :--- | :---: | :--- | :---: |
| `B480` | `21.362030000000001` | `B1059` | `18.362030000000001` | `-3.000000` |
| `B481` | `18.329070000000002` | `B1060` | `14.32907` | `-4.000000` |
| `B482` | `12.474119999999999` | `B1061` | `10.474119999999999` | `-2.000000` |
| `B483` | `8.0190000000000001` | `B1062` | `7.0190000000000001` | `-1.000000` |
| `B484` | `4.0472200000000003` | `B1063` | `4.0472200000000003` | `+0.000000` |
| `B485` | `2.0555300000000001` | `B1064` | `2.0555300000000001` | `+0.000000` |
| `B486` | `1.01963` | `B1065` | `1.01963` | `+0.000000` |
| `B487` | `0.51485000000000003` | `B1066` | `0.51485000000000003` | `+0.000000` |
| `B488` | `0.21779000000000001` | `B1067` | `0.21779000000000001` | `+0.000000` |
| `B489` | `-0.11020000000000001` | `B1068` | `-0.11020000000000001` | `+0.000000` |
| `B490` | `-6.3E-3` | `B1069` | `-6.3E-3` | `+0.000000` |
| `B491` | `-3.1649999999999998E-2` | `B1070` | `-3.1649999999999998E-2` | `+0.000000` |
| `B492` | `-4.0370000000000003E-2` | `B1071` | `-4.0370000000000003E-2` | `+0.000000` |
| `B493` | `-9.468E-2` | `B1072` | `-9.468E-2` | `+0.000000` |

Additional cells on the second-cycle rising edge and plateau of **`Fig. 3b`** also share identical `4–5` trailing decimal digits: `B694` (`-7.2919999999999999E-2`), `B706` (`21.07292`), `B707` (`21.872920000000001`), and `B709` (`22.07292`) share trailing decimal digits `7292` (or `.07292`), while `B1048` (`22.217790000000001`) and `B1067` (`0.21779000000000001`) differ by exactly `-22.000000` mV.

---

### Observation 2: All `33` Large-Amplitude Pulses (`|V| > 0.5 mV`) in `Fig. 4e` Channels `V3`–`V9` Lie Within `±0.097517 mV` of Exact Integers (`41586_2026_10164_MOESM14_ESM.xlsx`)

In `41586_2026_10164_MOESM14_ESM.xlsx`, worksheet **`Fig. 4e`** tabulates `21` timepoints (`Rows 3–23`, `Column A`: `Time (s)`) across nine voltage channels `V1`–`V9` (`Columns B–J`, `Voltage (mV)`). Across channels **`V3`–`V9` (`D3:J23`)**, every single entry with `|V| > 0.5 mV` (`N = 33`, spanning `-10 mV` to `+15 mV`) falls within **`±0.097517 mV`** of an exact integer (`median |v - round(v)| = 0.012851 mV`, `SD = 0.033944 mV`):
- Under a continuous uniform fractional-part null `U(-0.5, 0.5)`, the exact probability that all `33` values satisfy `|v - round(v)| <= 0.097517` is **`P = 3.75e-24`** (one-sample Kolmogorov–Smirnov test against `U(0, 0.5)`: `D = 0.8148`, `p = 2.07e-24`).
- The distribution of `|v - round(v)|` for those `33` pulses is statistically indistinguishable from the `114` baseline entries (`|V| <= 0.5 mV`) in the same seven channels (`max |s| = 0.109783 mV`, `median |s| = 0.020667 mV`, `SD = 0.035693 mV`; two-sided Mann–Whitney `U = 1582.0`, `p = 0.1658`).
- In contrast, adjacent channels **`V1`–`V2` (`B3:C23`)** on the identical worksheet and timebase display continuous non-integer pulse amplitudes (`N = 13`, `max |v - round(v)| = 0.497700 mV`, KS `D = 0.2513`, `p = 0.3276`).
- Removing the nearest integer component (`v - round(v)`) reduces peak-to-peak amplitudes in `V3`–`V9` from `2.102–25.004 mV` down to `0.069–0.195 mV`.

| Channel (Column) | `n_big` (`|V| > 0.5 mV`) | `max |v - round(v)|` (mV) | Per-Channel `P_unif` | Reported Peak-to-Peak (mV) | Integer-Stripped Peak-to-Peak (mV) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `V1` (`Col B`) | `9` | `0.453076` | `4.12e-01` | `4.507` (`4.506689`) | `0.899` (`0.899331`) |
| `V2` (`Col C`) | `4` | `0.497700` | `9.82e-01` | `3.523` (`3.522964`) | `0.871` (`0.871337`) |
| `V3` (`Col D`) | `2` | `0.097517` | `3.80e-02` | `2.102` (`2.101762`) | `0.114` (`0.114194`) |
| `V4` (`Col E`) | `6` | `0.077437` | `1.38e-05` | `14.091` (`14.091485`) | `0.195` (`0.195441`) |
| `V5` (`Col F`) | `4` | `0.029237` | `1.17e-05` | `4.055` (`4.055085`) | `0.069` (`0.069371`) |
| `V6` (`Col G`) | `3` | `0.041262` | `5.62e-04` | `7.044` (`7.044033`) | `0.127` (`0.127445`) |
| `V7` (`Col H`) | `6` | `0.045656` | `5.80e-07` | `25.004` (`25.003597`) | `0.078` (`0.078468`) |
| `V8` (`Col I`) | `5` | `0.030955` | `9.09e-07` | `13.040` (`13.039835`) | `0.080` (`0.079600`) |
| `V9` (`Col J`) | `7` | `0.049660` | `9.53e-08` | `5.059` (`5.058796`) | `0.109` (`0.108680`) |

Representative raw OOXML `<v>` strings in `V7` (`Column H`, `H14:H19`) illustrate the pattern: `H14 = -6.9941069302999104` (`-7`, residual `+0.005893`), `H15 = -8.0456559994627295` (`-8`, residual `-0.045656`), `H16 = -10.0010094490728` (`-10`, residual `-0.001009`), `H17 = 4.0093465878355401` (`+4`, residual `+0.009347`), `H18 = 15.0025874751727` (`+15`, residual `+0.002587`), and `H19 = 8.0066739196801997` (`+8`, residual `+0.006674`). *(All `33` pulse coordinates, raw `<v>` strings, and residuals are printed in full by `verify.py`.)*

---

### Observation 3: Verbatim Self-Matching Tail Segments in `Fig. 3e` (`10 μL/min` and `20 μL/min`, `41586_2026_10164_MOESM13_ESM.xlsx`)

In `41586_2026_10164_MOESM13_ESM.xlsx`, worksheet **`Fig. 3e`** contains three flow-rate voltage traces (`4 μL/min` in `A3:B1751`, `10 μL/min` in `D3:E1746`, and `20 μL/min` in `G3:H1746`). In `10 μL/min` (`Column E`, `n = 1,744` rows ending at row `1746`, `t = 149.51002 s`), the final `59` rows (`E1688:E1746`) consist entirely of five contiguous raw-XML-identical segments matching earlier rows in the same column (`E1712:E1723` and `E1735:E1746` both match `E1601:E1612`), and in `20 μL/min` (`Column H`, `n = 1,744` rows ending at row `1746`, `t = 149.51002 s`), the final `10` rows (`H1737:H1746`) match `H1663:H1672` bit-for-bit:

| Series (Column) | Tail Range | Length (Rows) | Matching Earlier Range | Raw OOXML Exact | First Raw `<v>` | Last Raw `<v>` |
| :--- | :--- | :---: | :--- | :---: | :--- | :--- |
| `10 μL/min` (`Col E`) | `E1688:E1699` | `12` | `E979:E990` | `12/12` | `22.421289999999999` | `22.265339999999998` |
| `10 μL/min` (`Col E`) | `E1700:E1711` | `12` | `E1282:E1293` | `12/12` | `21.808779999999999` | `21.85417` |
| `10 μL/min` (`Col E`) | `E1712:E1723` | `12` | `E1601:E1612` | `12/12` | `21.960159999999998` | `21.941189999999999` |
| `10 μL/min` (`Col E`) | `E1724:E1734` | `11` | `E994:E1004` | `11/11` | `21.999500000000001` | `21.811019999999999` |
| `10 μL/min` (`Col E`) | `E1735:E1746` | `12` | `E1601:E1612` (`== E1712:E1723`) | `12/12` | `21.960159999999998` | `21.941189999999999` |
| `20 μL/min` (`Col H`) | `H1737:H1746` | `10` | `H1663:H1672` | `10/10` | `26.44595` | `26.441890000000001` |

Excluding these tail ranges has a negligible effect on series means and standard deviations: for `10 μL/min`, `mean = 21.979045` (`SD = 0.322809`, `n = 1,744`) vs `21.978858` (`SD = 0.324676`, `n = 1,685`; `delta = +0.000187 mV`); for `20 μL/min`, `mean = 26.708988` (`SD = 0.196582`, `n = 1,744`) vs `26.710567` (`SD = 0.196042`, `n = 1,734`; `delta = -0.001579 mV`).

---

### Observation 4: `Fig. 2j` Frequency Histogram Deficit & Cross-Table Tail Values and `Fig. 2k` Shared-Tail Replicates (`41586_2026_10164_MOESM12_ESM.xlsx`)

1. **`Fig. 2j` (`dv-Apex` Frequency Sum & Cross-Table Raw-XML Matches):** Five of the six frequency histograms on worksheet **`Fig. 2j`** sum to `0.998930–1.000003` (`dv-Base B2:B12 = 1.000001`, `dv-Middle D2:D15 = 0.999981`, `dt-Apex B19:B32 = 0.998930`, `dt-Middle D19:D31 = 1.000003`, `dt-Base F19:F32 = 0.999982`), whereas **`dv-Apex` (`F2:F10`) sums to `0.901484`** (a deficit of `0.098516` from `1.0`). Within `F4:F8`, the five entries (`6.6669999999999993E-2`, `0.27778000000000003`, `0.33333000000000002`, `0.16667000000000001`, `5.5559999999999998E-2`) are multiples of `1/180` (`12`, `50`, `60`, `30`, and `10` divided by `180`, rounded to 5 decimals), whereas the final two cells `F9` (`8.8417300000000003E-4`) and `F10` (`5.8944900000000003E-4`) match `dt-Middle` cells `D29` (`8.8417300000000003E-4`, `3/3393`) and `D30:D31` (`5.8944900000000003E-4`, `2/3393`) bit-for-bit in raw OOXML. In addition, row `18` labels `C18` (`'dv (μm)-Middle'`) and `E18` (`'dv (μm)-Base'`) retain the `'dv'` prefix in the lower `dt` table alongside `A18` (`'dt (μm)-Apex'`).
2. **`Fig. 2k` (`Surface area (m2/g)` Apex Replicates `D4:D5`):** In worksheet **`Fig. 2k`**, Apex surface-area replicates `D4` (`2.5190700000000001`) and `D5` (`2.4190700000000001`) differ by exactly **`-0.1000000000`** (`-0.10000`) while sharing all `4` trailing decimal digits (`1907`). Comparing Apex (`D2:D5`, `mean = 2.499942`, `SD = 0.138076`) against Base (`B2:B5`, `mean = 2.030028`, `SD = 0.022918`) yields Welch two-sample `t = 6.7148`, `p = 0.00568` (`n = 4` vs `n = 4`), and excluding `D5` (`Apex n = 3`, `mean = 2.526900`, `SD = 0.155683`) yields `t = 5.4836`, `p = 0.02951`.

---

## 3. Plausible Procedural / Benign Explanations

Before drawing conclusions about how these patterns arose, several realistic procedural or technical explanations merit consideration:

1. **Spreadsheet Copy-Paste, Alignment, or Plot-Length Padding Errors:** When assembling multi-panel electrokinetic time-series workbooks in Excel or plotting software (e.g., Origin), shorter series (`10 μL/min` and `20 μL/min` in `Fig. 3e`) or cyclic-switching illustrations (`Fig. 3b`) may be aligned to a shared time axis (`t = 149.51002 s` or `100 s`) by copying baseline or steady-state blocks from adjacent recordings (`Fig. 3a`) or earlier rows (`Fig. 3e`). While copy-paste alignment can explain verbatim block reuse, verifying why `Fig. 3b` combines `14` distinct segments from two columns of `Fig. 3a` alongside exact integer differences (`-3`, `-4`, `-2`, `-1` mV) on `B480:B483` vs `B1059:B1062` would require original oscilloscope/electrometer recordings.
2. **Baseline-Offset Addition, Calibration-Step Processing, or Simulation Export Artifacts:** In `Fig. 4e`, channels `V3`–`V9` could reflect a workflow in which integer-valued calibration offsets, discrete reference levels, or baseline-corrected step amplitudes were added to a measured noise trace during post-processing or figure preparation. However, because `V1` and `V2` on the identical worksheet and timebase exhibit continuous non-integer amplitudes (`KS p = 0.3276`), determining whether `V3`–`V9` underwent a distinct processing step requires access to the raw multi-channel acquisition files.
3. **Histogram Template Reuse and Partial Overwriting:** In `Fig. 2j`, reusing a prior histogram worksheet template (or pasting a `dv-Apex` table over an earlier `dt-Middle` block) could readily leave un-overwritten tail cells (`F9:F10` matching `D29:D31`) and carry over row-18 header labels (`C18`, `E18`), while omitting one or more upper-tail bins accounting for the `0.098516` frequency deficit.
4. **Upload of an Intermediate Working Workbook or Typographical Entry Error:** The published Source Data files may correspond to intermediate working spreadsheets assembled for plotting rather than direct instrument exports, and isolated single-digit differences such as `Fig. 2k` `D4` vs `D5` (`-0.10000`) could reflect a typographical transcription or copy-and-edit entry error during table compilation.

---

## 4. Open Technical Questions

The verifiable observations in Section 2 raise the following open technical questions that cannot be resolved from the published Excel workbooks alone:

1. **Origin of the `14` verbatim `Fig. 3a` segments and falling-edge offsets in `Fig. 3b`:** Whether the `841 / 1170` rows in `Fig. 3b` (`41586_2026_10164_MOESM13_ESM.xlsx`) that match `Fig. 3a` `Dry` (`12` segments, `405` rows) and `Fully wet` (`2` segments, `436` rows) bit-for-bit—together with the `14`-row falling-edge correspondence (`B480:B493` vs `B1059:B1072`) exhibiting exact integer differences (`-3`, `-4`, `-2`, `-1` mV) followed by `10` identical rows and shared trailing-decimal entries (`B694`, `B706`, `B707`, `B709`, `B1048`, `B1067`)—originated from a figure-assembly or data-export workflow rather than an independent continuous cyclic recording remains an open technical question resolvable via raw instrument logs.
2. **Origin of exact integer-centered pulse amplitudes in `Fig. 4e` channels `V3`–`V9`:** Why all `33` values with `|V| > 0.5 mV` across channels `V3`–`V9` (`D3:J23` in `41586_2026_10164_MOESM14_ESM.xlsx`) lie within `±0.097517 mV` of exact integers (`P = 3.75e-24`) with fractional residuals statistically indistinguishable from baseline noise (`U = 1582.0`, `p = 0.1658`), whereas adjacent channels `V1`–`V2` (`B3:C23`) on the same sheet exhibit continuous non-integer amplitudes (`KS p = 0.3276`), cannot be determined without raw multi-channel acquisition files or processing scripts.
3. **Origin of repeated tail segments in `Fig. 3e`:** Whether the `59`-row tail in `10 μL/min` (`E1688:E1746`, comprising five verbatim `11–12`-row segments from earlier in `Column E`) and the `10`-row tail in `20 μL/min` (`H1737:H1746 == H1663:H1672`) in `41586_2026_10164_MOESM13_ESM.xlsx` reflect time-axis alignment padding during figure assembly warrants confirmation against the original flow-rate time-series exports.
4. **Reconciliation of `Fig. 2j` histogram totals and `Fig. 2k` replicates:** How the `0.098516` frequency deficit in `Fig. 2j` `dv-Apex` (`F2:F10`, sum `0.901484`), the verbatim raw-XML overlap between `F9:F10` and `dt-Middle` `D29:D31`, the row-`18` header labels (`C18`, `E18`), and the exact `-0.10000` difference between `Fig. 2k` `D4` and `D5` (`41586_2026_10164_MOESM12_ESM.xlsx`) relate to the underlying micro-CT and BET surface-area measurement outputs remains resolvable via uncompiled raw exports.

---

## Reproducibility

All SHA-256 checksums, workbook inventories, cell coordinates, raw OOXML `<v>` strings, segment mappings, and statistical test results reported above can be reproduced independently using Python 3.10+ with `openpyxl`, `numpy`, and `scipy` on a directory containing the four unmodified Springer Nature Source Data `.xlsx` files listed in [`provenance.json`](provenance.json):

```bash
python verify.py --dir <path_to_source_data_directory>
```
