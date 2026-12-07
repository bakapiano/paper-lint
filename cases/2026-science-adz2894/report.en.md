# Technical Data Verification Note: `10.1126/science.adz2894`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** Flexible, abstract rhythm perception in bumble bees
- **Journal:** *Science*, Vol. 392, Issue 6793, pp. 93–95
- **Publication Date:** 2026-04-02
- **Article DOI:** [`10.1126/science.adz2894`](https://doi.org/10.1126/science.adz2894)
- **Public Data Repository (Dryad):** [`10.5061/dryad.b8gtht7qt`](https://doi.org/10.5061/dryad.b8gtht7qt) ([Dryad Landing Page](https://datadryad.org/stash/dataset/doi:10.5061/dryad.b8gtht7qt))
- **Provenance Manifest:** [`provenance.json`](provenance.json)

### Public Dataset Inventory

| Filename (Archive Member) | Public Source URL | Size (Bytes) | SHA-256 Checksum | Table Layout |
| :--- | :--- | :---: | :--- | :--- |
| `Data_S1_2.csv` (`Data_S1.csv`) | `https://datadryad.org/api/v2/versions/431832/download` | `10229` | `b694486b64b9b12542f0c18db437e70bbe46960ec92bd99a25d6c1440ed62b0c` | `502` rows × `6` cols (`0` empty cells) |
| `Data_S2.csv` (`Data_S2.csv`) | `https://datadryad.org/api/v2/versions/431832/download` | `68874` | `144a50065e2728f494367ca1d56c91babbc3ace259e757b933394837b1cbca42` | `4,040` rows × `7` cols (`0` empty cells) |
| `Data_S3.csv` (`Data_S3.csv`) | `https://datadryad.org/api/v2/versions/431832/download` | `7129` | `7053b012ae3947e7e2d3e7154e5e24c552e028243b7da5c3726ca004ed440ce6` | `246` rows × `5` cols (`0` empty cells) |

### Inspection Scope & Method
All line numbers, raw CSV tokens, counts, exact tests, permutation tests, and sensitivity statistics reported below were computed directly from the unmodified public CSV files using Python's standard `csv` module, `numpy`, and `scipy` via the standalone script [`verify.py`](verify.py). All three tables contain `0` missing/empty cells.

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from the publicly downloadable Source Data files associated with the publication listed above. It documents verifiable data correspondences for scientific clarification and data verification only, and makes no claim or inference regarding data-generation motives, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

### Observation 1: Index-Adjacent Trial-by-Trial Choice Agreement and Distance Decay Across All `20` Subjects in `Data_S2.csv`

In `Data_S2.csv` (`4,040` data rows; columns `beeID, colony, setting, testseq, trial, pattern, choice`), `20` subjects (`beeID 1..20`) each have `200` numeric training trials (`trial 1..200`, `4,000` rows total) plus `2` test trials (`testA`, `testB`). Pairwise binary choice agreement across all `190` subject pairs (`20 × 19 / 2`) exhibits strong monotonic decay as a function of numeric subject-index distance `d = |beeID_i − beeID_j|` (**Spearman `rho = -0.7069`, `p = 4.409e-30`**):

#### Table 2.1 — Pairwise Choice Agreement and Pearson Correlation by Index Distance `d = |i − j|`

| Index Distance `d` | Pair Count (`n`) | Mean Agreement `[min, max]` | Observed Mean `r(d)` | 1st-Order Markov Benchmark `r(1)^d` |
| :---: | :---: | :---: | :---: | :---: |
| `1` | `19` | `0.7592` `[0.620, 0.875]` | `+0.5034` | `+0.5034` |
| `2` | `18` | `0.6894` `[0.565, 0.775]` | `+0.3360` | `+0.2534` |
| `3` | `17` | `0.6382` `[0.505, 0.750]` | `+0.2239` | `+0.1276` |
| `4` | `16` | `0.5981` `[0.470, 0.695]` | `+0.1397` | `+0.0642` |
| `5` | `15` | `0.5860` `[0.510, 0.695]` | `+0.1104` | `+0.0323` |
| `6` | `14` | `0.5668` `[0.485, 0.650]` | `+0.0685` | `+0.0163` |
| `7` | `13` | `0.5719` `[0.475, 0.655]` | `+0.0810` | `+0.0082` |
| `8` | `12` | `0.5533` `[0.500, 0.600]` | `+0.0557` | `+0.0041` |
| `9` | `11` | `0.5550` `[0.500, 0.635]` | `+0.0236` | `+0.0021` |
| `10` | `10` | `0.5315` `[0.490, 0.610]` | `-0.0077` | `+0.0010` |

Across all **`19 / 19`** consecutive subject pairs (`beeID i` vs `beeID i + 1`), two-sided Fisher exact tests over `t1..200` yield `p <= 8.651e-05` (down to `p = 7.778e-26`), and `12 / 19` pairs retain Fisher `p < 0.01` within the first `60` trials (`t1..60`). Consecutive subjects share extended verbatim choice runs up to **`44` consecutive trials** (`b16–b17`, `t98..141`, `Data_S2.csv` lines `L3129..L3172` vs `L3331..L3374`, exact binary sequence `00111110111000110010101111111111011101101011`) and **`29` consecutive trials** spanning the Colony 1 → Colony 2 boundary (`b10–b11`, `t55..83`, `Data_S2.csv` lines `L1874..L1902` vs `L2076..L2104`, exact binary sequence `00100011101011100010110101110`):

#### Table 2.2 — All `19` Consecutive Subject Pairs (`Data_S2.csv`, `t1..200` and `t1..60`)

| Pair | Colony | `t1..200` Agreement | Fisher OR | Fisher `p` (`t1..200`) | `t1..60` Agreement | Fisher `p` (`t1..60`) | Longest Identical Run |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `b01–b02` | `col1` | `156/200` (`0.780`) | `12.64` | `1.005e-15` | `43/60` | `4.69e-04` | `38` (`t163..200`) |
| `b02–b03` | `col1` | `124/200` (`0.620`) | `7.79` | `3.519e-05` | `30/60` | `2.19e-01` | `8` (`t34..41`) |
| `b03–b04` | `col1` | `132/200` (`0.660`) | `6.02` | `8.651e-05` | `36/60` | `3.70e-02` | `24` (`t141..164`) |
| `b04–b05` | `col1` | `165/200` (`0.825`) | `30.58` | `2.276e-20` | `50/60` | `1.17e-07` | `18` (`t10..27`) |
| `b05–b06` | `col1` | `155/200` (`0.775`) | `9.61` | `1.333e-11` | `36/60` | `1.95e-01` | `27` (`t174..200`) |
| `b06–b07` | `col1` | `153/200` (`0.765`) | `8.80` | `2.614e-11` | `39/60` | `3.68e-02` | `25` (`t176..200`) |
| `b07–b08` | `col1` | `174/200` (`0.870`) | `42.41` | `2.853e-25` | `51/60` | `1.59e-08` | `27` (`t174..200`) |
| `b08–b09` | `col1` | `149/200` (`0.745`) | `7.50` | `7.449e-10` | `37/60` | `1.07e-01` | `21` (`t171..191`) |
| `b09–b10` | `col1` | `153/200` (`0.765`) | `9.92` | `6.095e-12` | `38/60` | `5.76e-02` | `21` (`t160..180`) |
| **`b10–b11`** | **`COL1->COL2`** | **`154/200` (`0.770`)** | **`17.56`** | **`1.099e-16`** | **`51/60`** | **`1.09e-08`** | **`29` (`t55..83`)** |
| `b11–b12` | `col2` | `136/200` (`0.680`) | `8.69` | `1.534e-09` | `39/60` | `4.64e-04` | `13` (`t151..163`) |
| `b12–b13` | `col2` | `147/200` (`0.735`) | `20.93` | `8.416e-15` | `44/60` | `2.17e-04` | `27` (`t124..150`) |
| `b13–b14` | `col2` | `135/200` (`0.675`) | `7.03` | `2.679e-08` | `52/60` | `5.68e-09` | `19` (`t43..61`) |
| `b14–b15` | `col2` | `164/200` (`0.820`) | `16.63` | `2.331e-13` | `40/60` | `5.44e-03` | `39` (`t90..128`) |
| `b15–b16` | `col2` | `166/200` (`0.830`) | `33.54` | `2.345e-17` | `37/60` | `1.13e-02` | `33` (`t45..77`) |
| `b16–b17` | `col2` | `175/200` (`0.875`) | `47.12` | `7.778e-26` | `51/60` | `4.71e-08` | `44` (`t98..141`) |
| `b17–b18` | `col2` | `172/200` (`0.860`) | `43.73` | `1.962e-25` | `54/60` | `1.80e-10` | `34` (`t134..167`) |
| `b18–b19` | `col2` | `133/200` (`0.665`) | `3.75` | `2.143e-05` | `45/60` | `6.06e-06` | `14` (`t77..90`) |
| `b19–b20` | `col2` | `142/200` (`0.710`) | `5.22` | `2.243e-07` | `47/60` | `1.88e-07` | `25` (`t86..110`) |

---

### Observation 2: Controls for Shared Learning Curves, Stimulus Schedule, Early Near-Chance Trials, and Experimental Covariates (`Data_S2.csv`)

Five control analyses evaluate whether the index-adjacent choice agreement reflects a shared learning trajectory, stimulus schedule, or experimental grouping variable:

1. **Mantel Permutation Test (`n = 10,000` random permutations of subject order, `seed = 42`):** Observed adjacent mean agreement (`0.7592`) exceeds non-adjacent agreement (`0.5792`, `diff = +0.1800`) and exceeds every permutation draw (permutation null `mean = 0.5972`, `sd = 0.0184`, `max = 0.6732`, `p = 0.000100`).
2. **Exact Trial-Mean Detrending (`choice_{i,t} − p_t`):** After subtracting the exact per-trial mean accuracy across all `20` subjects at each trial `t = 1..200`, adjacent residual pairs retain mean `r = +0.3959` compared with non-adjacent pairs mean `r = -0.1019` (one-sided Mann-Whitney `U = 3193.0`, `p = 2.690e-12`).
3. **Early Near-Chance Trials (`t = 1..60`):** Across the initial `60` trials where overall accuracy is `0.5042`, adjacent mean agreement remains `0.7193` with mean `r = +0.4784`.
4. **Stimulus `pattern` Schedule:** The `pattern` column is identical across all `20` subjects on `163 / 200` trials and shows no index-distance decay (`d = 1` agreement `0.9553` vs `d = 10` agreement `0.9550`).
5. **Covariate Stratification (`colony`, `setting`, `testseq`):** Adjacent choice agreement is comparable or higher across differing factor levels:
   - `colony`: same = `0.7586` (`n = 18`), different = `0.7700` (`n = 1`, `b10–b11`).
   - `setting`: same = `0.7564` (`n = 11`), different = `0.7631` (`n = 8`).
   - `testseq`: same = `0.7200` (`n = 3`), different = `0.7666` (`n = 16`).

---

### Observation 3: Effective Sample Size (`N_eff`) and Inferential Sensitivity (`Data_S2.csv`)

Across all `190` subject pairs in `Data_S2.csv`, mean pairwise choice correlation is `r = +0.1336`, corresponding to an implied effective sample size of **`N_eff = 5.65 / 20`** (`20 / (1 + 19 × 0.1336)`):

- **Trial-Mean Variance Inflation (`40`-Trial Blocks):** Comparing empirical variance of the `20`-bee trial mean against the independent-subject binomial expectation across all five `40`-trial blocks yields variance inflation factors (VIF) between **`2.22×`** and **`3.88×`**:
  - `Trials 1–40`: `emp_var = 0.02779` vs `indep_exp = 0.01148` (`VIF = 2.42×`, `N_eff = 8.26 / 20`)
  - `Trials 41–80`: `emp_var = 0.02511` vs `indep_exp = 0.01133` (`VIF = 2.22×`, `N_eff = 9.03 / 20`)
  - `Trials 81–120`: `emp_var = 0.04100` vs `indep_exp = 0.01056` (`VIF = 3.88×`, `N_eff = 5.15 / 20`)
  - `Trials 121–160`: `emp_var = 0.02225` vs `indep_exp = 0.00949` (`VIF = 2.34×`, `N_eff = 8.53 / 20`)
  - `Trials 161–200`: `emp_var = 0.02217` vs `indep_exp = 0.00708` (`VIF = 3.13×`, `N_eff = 6.39 / 20`)
- **Final `20`-Trial Block (`t181–200`, `mean = 0.8200`, `SD = 0.1534`) vs `0.50`:**
  - Standard (`N = 20`): `SEM = 0.0343`, `t = 9.33`, `df = 19.00`, `p = 1.589e-08`.
  - `N_eff`-adjusted (`N = 5.65`): `SEM = 0.0645`, `t = 4.96`, `df = 4.65`, `p = 5.173e-03`.
- **Logistic Learning Curve (`choice ~ trial`):** Pooled MLE across all `20` bees (`N = 4,000`) gives `slope = 0.00838`, `SE = 0.00060`, `z = 13.94` (`p = 0.000e+00`). Across the four stride-4 spaced `5`-bee subsets, standard errors approximately double (`SE = 0.00118` to `0.00124`) and slopes range from `0.00516` to `0.01090`:
  - `[1, 5, 9, 13, 17]`: `slope = 0.00821`, `SE = 0.00118`, `z = 6.94`, `p = 3.850e-12`
  - `[2, 6, 10, 14, 18]`: `slope = 0.00936`, `SE = 0.00120`, `z = 7.79`, `p = 6.661e-15`
  - `[3, 7, 11, 15, 19]`: `slope = 0.00516`, `SE = 0.00121`, `z = 4.27`, `p = 1.981e-05`
  - `[4, 8, 12, 16, 20]`: `slope = 0.01090`, `SE = 0.00124`, `z = 8.76`, `p = 0.000e+00`

---

### Observation 4: Cross-File Landing Count Comparison Between `Data_S1.csv` (`Data_S1_2.csv`) and `Data_S3.csv` (`beeID 21..40`)

Comparing `Data_S1_2.csv` (`exp = 'irregular'`, `beeID 21..40`) against `Data_S3.csv` (`d 21..40`, `behavior ∈ {hover_land_CS+, hover_land_CS-}`):

- **`17 / 20` subjects** have identical total landing counts and `CS+` counts across both tables; **`3` subjects** differ:
  - `beeID 21`: `Data_S1` `n = 4` (`CS+ = 4`) vs `Data_S3` `n = 7` (`CS+ = 5`)
  - `beeID 27`: `Data_S1` `n = 15` (`CS+ = 10`) vs `Data_S3` `n = 14` (`CS+ = 9`)
  - `beeID 39`: `Data_S1` `n = 5` (`CS+ = 3`) vs `Data_S3` `n = 5` (`CS+ = 4`)
- **Totals and Group Means:** Overall totals are `161` landings (`108 CS+`) in `Data_S1` vs `163` landings (`109 CS+`) in `Data_S3`. Group bee-level accuracy is nearly unchanged: `Data_S1` `mean = 0.6790`, `SD = 0.1452`, `t = 5.514`, `p = 2.5585e-05` vs `Data_S3` `mean = 0.6736`, `SD = 0.1273`, `t = 6.098`, `p = 7.3034e-06`.
- **Frame-Rate Quantization in `Data_S3.csv`:** All `246 / 246` `duration` values lie within `0.05` frames of exact `1/60 s` multiples (`max err = 0.0400` frames), consistent with `60`-fps video coding.

---

## 3. Plausible Procedural / Benign Explanations

Before drawing conclusions regarding how these numerical patterns originated, several realistic procedural or technical causes should be considered:

1. **Spreadsheet Template Reuse or Partial Overwriting During Data Entry:** When transcribing `200`-trial binary behavioral logs sequentially into a spreadsheet (`beeID 1` through `beeID 20`), duplicating the previous subject's `200`-row block as a formatting template (to preserve `trial` and `pattern` columns) and manually editing the `choice` column could leave un-overwritten segments of the prior subject's `choice` vector in place, naturally inducing index-adjacent agreement that decays with `|beeID_i − beeID_j|` and crosses colony boundaries (`b10–b11`).
2. **Post-Hoc Ordering or Clustering of Subject IDs:** Re-indexing subjects post-hoc by behavioral trajectory similarity could increase adjacent correlation; however, in `Data_S2.csv` subjects `1–10` belong to Colony 1 and `11–20` to Colony 2, and adjacent agreement remains `0.770` (`29`-trial exact run) directly across the `b10–b11` colony boundary as well as `0.7193` in near-chance early trials (`t1–60`).
3. **Environmental or Experimental Batch Drift:** Shared apparatus conditions, stimulus-schedule quirks, or testing-day drift can induce trial-level covariance across subjects tested close in time. Nonetheless, exact per-trial-mean detrending removes any trial-specific stimulus effect shared across the cohort while preserving adjacent residual correlation (`+0.3959` vs `-0.1019`, `p = 2.690e-12`).
4. **Independent Live Scoring vs. Video Coding (`Data_S1` vs. `Data_S3`):** Minor landing-count differences on `3 / 20` bees (`beeID 21, 27, 39`) with invariant group accuracy (`0.6790` vs `0.6736`) are consistent with independent live-scoring versus `60`-fps video-coding passes or minor export revisions.
5. **Upload of an Intermediate Working Spreadsheet:** The deposited `Data_S2.csv` file could represent a preliminary transcription or merged working table rather than the finalized trial-level log exported directly from experimental recording software.

---

## 4. Open Technical Questions

The quantitative observations in Section 2 leave the following open technical questions that cannot be resolved from the published CSV files alone:

1. **Origin of sequential index-adjacent choice dependence in `Data_S2.csv`:** How consecutive subject vectors (`beeID 1..20`) came to share `62.0%–87.5%` trial-by-trial agreement (`19 / 19` adjacent pairs Fisher `p <= 8.651e-05`), monotonic distance decay (`Spearman rho = -0.7069`, `p = 4.409e-30`), and exact identical runs up to `44` trials (`b16–b17`, `L3129..L3172` vs `L3331..L3374`)—including across the Colony 1 → Colony 2 boundary (`b10–b11`, `154 / 200`, `29`-trial run `L1874..L1902` vs `L2076..L2104`)—remains an open technical question resolvable from raw trial-recording logs or video timestamps.
2. **Persistence of adjacent dependence in early near-chance trials and detrended residuals:** What experimental or data-compilation mechanism accounts for `0.7193` adjacent agreement (`mean r = +0.4784`) during `t1..60` (overall accuracy `0.5042`) and `+0.3959` detrended residual correlation (`p = 2.690e-12`) cannot be determined from `Data_S2.csv` alone.
3. **Effective sample size and statistical inference for `Data_S2.csv`:** Whether the published training-curve analyses were computed directly from `Data_S2.csv` under an `N = 20` independent-subjects assumption—and how raw verified trial logs affect the variance inflation (`2.22×–3.88×`) and `N_eff = 5.65 / 20` sensitivity metrics in Observation 3—warrants verification against original source recordings.
4. **Reconciliation of `Data_S1.csv` and `Data_S3.csv` for `beeID 21`, `27`, and `39`:** Whether the count differences on `3 / 20` subjects between `Data_S1.csv` (`irregular`) and `Data_S3.csv` (`hover_land`) reflect distinct scoring passes (live vs `60`-fps video) or an export discrepancy remains verifiable from the original video-scoring files.

---

## Reproducibility

All checksums, CSV line spans, agreement matrices, permutation and detrended tests, sensitivity metrics, and cross-file counts reported above can be reproduced independently using Python 3.10+, `numpy`, and `scipy` on the unmodified files downloaded from Dryad ([`10.5061/dryad.b8gtht7qt`](https://doi.org/10.5061/dryad.b8gtht7qt)):

```bash
python verify.py --dir <dryad_csv_dir>
```

*(Accepts either `Data_S1_2.csv` or the Dryad archive member `Data_S1.csv` alongside `Data_S2.csv` and `Data_S3.csv`.)*
