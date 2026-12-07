# Scientific Spreadsheet Audit Playbook (`AUDIT_SKILL.md`)

A domain-agnostic, deterministic numerical and structural audit playbook for raw scientific Source Data spreadsheets (`.xlsx`, `.csv`, `.tsv`) across biology, electrophysiology, oncology, clinical trials, materials science, physics, psychology, and chemistry.

Designed for any Coding Agent equipped with Python (`openpyxl`, `lxml`, `pandas`, `numpy`, `scipy`, `statsmodels`) — usable for pre-submission lab QC, peer-review screening, and reproducible post-publication verification via `paper-lint`.

---

## 0. Core Operating Principle: `Signal, Not Verdict`

1. **Compute Everything; Eyeball Nothing.** Never estimate arithmetic, counts, diffs, z-scores, p-values, or curve fits by visual inspection. Write and execute Python scripts for every single claim and coordinate.
2. **Inspect All Three Layers of Every Workbook.**
   - `openpyxl(data_only=True)`: evaluated/cached numeric values.
   - `openpyxl(data_only=False)`: formulas, hidden sheets/rows/columns, merged cells, comments, formatting.
   - Raw OOXML (`zipfile` + `lxml` on `xl/worksheets/sheet*.xml`): exact stored decimal strings (`<v>`), unrounded IEEE-754 representation, formula text (`<f>`), and workbook metadata/revision artifacts.
3. **Actively Test Benign Explanations First.** Before assigning `high` severity, systematically test innocent alternatives (export rounding, consistent statistical outlier removal, unit/normalization rescaling, independent replication, plotting-range truncation, software fit defaults) and record the quantitative outcome of each test.
4. **Report Verifiable Signals, Never Intent.** State exact files, sheets, `A1` coordinates, raw values, statistical tests, and counterfactual impacts in neutral, objective language. Never allege intent, wrongdoing, or editorial conclusions.

---

## 1. Six-Stage Systematic Audit Checklist

Execute all six stages in order. Do not skip stages when an early anomaly appears — real datasets often contain multiple distinct signals across different files or sheets.

### Stage 1: Asset & Layout Discovery

**Goal:** Build a complete structural map of every file, sheet, hidden object, and logical data block without assuming tidy single-table layouts.

1. **Enumerate all assets:** Recursively list all `.xlsx`, `.csv`, `.tsv` (and `.zip` archives if present) with byte sizes and SHA-256 hashes.
2. **Inspect workbook-level metadata & OOXML structure:**
   - Read `wb.properties` (`creator`, `lastModifiedBy`, `created`, `modified`).
   - Inspect ZIP entries inside each `.xlsx` for `xl/comments*.xml`, `xl/externalLinks/`, `xl/calcChain.xml`, revision logs, or unexpected auxiliary sheets.
3. **Inventory every worksheet:**
   - Record `sheet_name`, `sheet_state` (`visible`, `hidden`, `veryHidden`), `max_row`, `max_column`, and `merged_cells.ranges`.
   - Record all hidden rows (`row_dimensions[r].hidden`), hidden columns (`column_dimensions[c].hidden`), and zero-height/zero-width rows or columns that contain non-empty cells.
4. **Segment multi-block layouts programmatically (do NOT blindly call `pd.read_excel()`):**
   - Scientific Source Data sheets routinely pack multiple **side-by-side** blocks, **vertically stacked** blocks (each with its own repeated X-axis column), **summary tables** (Mean, SD, SEM, `n`, Median, IQR), **embedded curve-fit / parameter tables**, and **scratch columns** onto a single sheet.
   - Resolve merged cells in header rows so group/condition labels propagate across all spanned columns.
   - Partition each sheet into rectangular **DataBlocks** using blank rows/columns and repeated header/X-axis boundaries. For every block, retain:
     - `source_file`, `sheet_name`, `block_id`, inferred group/condition label(s);
     - Exact 1-based Excel `row_indices` and `col_indices` (and `A1` bounds);
     - Row key / X-axis column (numeric axis such as dose, time, voltage, temperature, concentration, or categorical condition key) and replicate/series column headers;
     - Parallel 2D matrices of: numeric `float` values (`data_only=True`), raw XML `<v>` strings, and formula strings (`data_only=False`).
   - Tag blocks as `raw_replicates`, `summary_stats`, `fit_parameters`, or `auxiliary/scratch` based on header keywords (`mean`, `avg`, `sd`, `sem`, `se`, `n`, `fit`, `r2`, `slope`, `ic50`, `ec50`, `half`, `p`, `ci`) and formula presence.

---

### Stage 2: Cross-File & Cross-Sheet Homologous Block Matching & Diff

**Goal:** Automatically detect any data blocks reused or shared across files, sheets, or panels — even when transposed in layout (stacked vs. side-by-side), shifted in coordinates, renamed, or with reordered/inserted/deleted columns — and extract every cell-level difference.

1. **All-pairs homologous block search:**
   - Compare every numeric block `A` against every other numeric block `B` across **all files and all sheets** (including distinct blocks within the same sheet). Never rely solely on matching sheet names or column titles.
   - **Step 2a — Row/X-axis alignment:** Check whether `A` and `B` share a substantial overlap of numeric X-values (or normalized string row keys), accounting for ascending/descending order, subsetting, or minor floating tolerance (`1e-9`).
   - **Step 2b — Value-based column alignment:** Over the shared X-keys, compute a similarity matrix between every column `i` of `A` and every column `j` of `B`:
     - Exact-match count and exact-match rate (`|a - b| <= 1e-9` over mutually non-null shared X-rows);
     - Near-match count (`|a - b| <= 1e-4`) and Pearson correlation `r`.
     - Solve optimal 1-to-1 column correspondence with `scipy.optimize.linear_sum_assignment` on `-exact_match_count - 0.1 * near_match_count` (never assume column 1 in `A` is column 1 in `B`).
   - **Step 2c — Homology trigger:** Flag `(A, B)` as a homologous pair if aligned columns show substantial verbatim identity (e.g., `>= 25%` exact cell-value overlap across mutually non-null cells, or `>= 2` replicate columns with `>= 50%` exact matches), OR if headers/labels explicitly indicate the same experimental group/control condition.
2. **Exhaustive cell-level diff extraction:**
   - Over every aligned `(shared_x, matched_col)` cell in homologous pair `(A, B)`, partition all cells into four exhaustive categories:
     1. **Exact Match:** `|val_a - val_b| <= 1e-9` (separately flag rounding-only differences `1e-9 < |val_a - val_b| <= 1e-4` when string precision differs purely by decimal truncation/rounding).
     2. **Numeric Discrepancy (Altered Cell):** Both `val_a` and `val_b` are finite numbers and `|val_a - val_b| > tol`. Record exact `A1` coordinates in both files, raw XML strings (`str_a`, `str_b`), `val_a`, `val_b`, `delta = val_b - val_a`, `abs_delta`, and `rel_delta`.
     3. **Asymmetric Missingness (`A_only`):** Finite number in `A`, blank/NaN/non-numeric in `B`.
     4. **Asymmetric Missingness (`B_only`):** Blank/NaN/non-numeric in `A`, finite number in `B`.
   - Also record **unmatched X-rows** (entire X-levels present in one version and absent in the other) and **unmatched replicate columns** (entire samples added or dropped between versions).

---

### Stage 3: Localized Cell-Edit & Digit-Preservation Signatures (On All Numeric Diffs)

**Goal:** Distinguish benign numerical differences (rounding, global rescaling, unit conversion, independent re-measurement) from localized cell-level edits.

Run all three diagnostic families on every set of numeric discrepancies from Stage 2:

1. **String-Level Digit-Edit Diagnostics:**
   - Extract canonical decimal strings directly from raw XML `<v>` (falling back to `format(val, ".15g")` if unavailable).
   - For each differing cell pair `(str_a, str_b)`, compute:
     - **Levenshtein edit distance** `d_lev(str_a, str_b)` on the full numeric string and on the digit-only string.
     - **Longest Common Decimal Tail (Suffix) length** `L_tail`: count of identical consecutive trailing fractional digits shared by `str_a` and `str_b` (after verifying both strings carry multi-digit fractional precision, e.g., `0.8347192` vs `0.9347192` yields `d_lev = 1`, `L_tail = 6`; `1.042851` vs `0.042851` yields `d_lev = 1`, `L_tail = 6`).
       *Why this matters:* Independent re-measurements, re-normalizations, or formula recalculations destroy trailing noise digits; preserving `>= 3–4` identical trailing decimal digits alongside a small edit distance (`d_lev <= 2`) is a strong numerical signature of localized digit insertion, deletion, or single-character editing.
     - **Decimal-point shift:** Check whether `val_a / val_b` is within `1e-6` of `10^k` (`k ∈ {±1, ±2, ±3}`) or whether removing `.` yields identical digit sequences.
     - **Sign flip:** Check whether `|val_a + val_b| <= tol` or whether unsigned decimal tails match with opposite signs.
     - **Exact integer / boundary overwrite:** Flag cases where a multi-decimal float (e.g., `>= 3` fractional digits) is replaced by an exact integer or canonical boundary value (`0`, `1`, `100`, etc.).
2. **Directional Pull & Boundary Convergence:**
   - Compute the sign distribution of `delta = val_b - val_a` and run a two-sided exact binomial test (`scipy.stats.binomtest`) against `p = 0.5`.
   - Test directional pull toward natural domain targets/plateaus (`target ∈ {0, 1, 100}`, plus the row median/mean):
     - Count cells where `|val_b - target| < |val_a - target|` (moved strictly closer to target) vs moved away; run an exact binomial test.
     - Measure the proportion of diffs overwritten to an exact integer/boundary value.
   - Test spatial concentration along the X-axis (are edits clustered in a transition region, plateau, baseline, or tail?).
3. **Statistical Outlier Consistency & Same-Column Paradox Check:**
   - Test the benign hypothesis *"those values were altered because they were statistical outliers"* on the **unaltered distribution** (compute separately using Version A as reference and Version B as reference):
     - For each X-row (each condition), compute the replicate `median` and `MAD = median(|x_i - median|)`, then the **Iglewicz–Hoaglin modified Z-score**:
       $$M_i = \frac{0.6745 \cdot (x_i - \text{median})}{\text{MAD}}$$
       Flag standard statistical outliers at `|M_i| >= 3.5`. (When `MAD == 0` due to tied values, also report leave-one-out standard Z-score and Tukey IQR fences `[Q1 - 1.5*IQR, Q3 + 1.5*IQR]` and `[Q1 - 3*IQR, Q3 + 3*IQR]`.)
     - Quantify:
       1. What count and percentage of **altered cells** were statistically normal (`|M_i| < 3.5`, and separately `|M_i| < 2.0`) in the unaltered version?
       2. **Same-Sample / Same-Column Paradox:** Within each replicate column (and across the block), check whether statistically normal cells (`|M_i| < 3.5`) were edited while **genuine extreme outliers (`|M_i| >= 3.5`, or strictly larger `|M_i|`) in that exact same column/block were left untouched**. List exact coordinates and `M_i` values for every such paradox!

---

### Stage 4: Selective Missingness (MNAR) & Sample-Size Integrity

**Goal:** Determine whether cells blanked out in one version relative to another are Missing Completely At Random (MCAR) or selectively omitted (MNAR), and audit all sample sizes (`n`) and embedded summary/fit tables.

1. **Missing-Not-At-Random (MNAR) Diagnostics on Asymmetric Blanks:**
   - Run separately for `A_only` (present in A, missing in B) and `B_only` (present in B, missing in A):
     - **Value-level bias:** Compare omitted values against retained values at the *same* X-conditions (use both raw values within matched X-rows and per-row centered residuals `r_i = x_i - median_row` / per-row percentile ranks to eliminate confounding by X-level!). Run two-sided **Mann-Whitney U test** (`scipy.stats.mannwhitneyu`), report U, p-value, median residual of omitted vs retained cells, and fraction of omitted cells strictly above vs below their row median (exact binomial test).
     - **Bidirectional selective deletion:** If both `A_only` and `B_only` are non-empty, directly compare `A_only` residuals vs `B_only` residuals (Mann-Whitney U) and compare their X-value distributions. Bidirectional opposite-direction or distinct-zone deletions across two versions of the same dataset are a high-priority signal.
     - **Contiguous X-range clustering:** Inspect the distribution of missingness across X-levels. Check whether blanks cluster in a contiguous X-band (e.g., mid-range transition zone vs plateau/tail) or specific replicate columns using Fisher's exact test / chi-square test / runs test.
     - **Outlier justification on omitted cells:** Compute per-row modified Z-scores `M_i` on all omitted cells. Report what fraction had `|M_i| < 3.5` (normal values deleted) and check for same-column paradoxes (normal points deleted while extreme outliers in the same replicate column remain retained).
2. **Sample-Size (`n`) & Summary/Fit Table Integrity:**
   - Compare every declared `n` (in column headers, `n` rows, figure labels, or formula ranges) against the actual non-null numeric replicate count at **every X-value**. Flag silent `n` attrition (e.g., reported fixed `n = 12` when tail/mid-range rows actually have `n = 6` or `n = 9`).
   - Locate all embedded summary tables (`Mean`, `SD`, `SEM`, `n`) and curve-fit / parameter tables in every sheet:
     - Recompute Mean, SD (`ddof=1` and `ddof=0`), and SEM from the raw replicates and flag any mismatch exceeding `1e-4` (or formatting rounding tolerance).
     - **Residual / contradictory sub-sample fit check:** Check whether embedded per-replicate or group fit parameter tables contain a different number of samples `n`, different replicate labels, or parameter values inconsistent with refitting the displayed raw data (which can indicate an earlier unedited dataset or leftover subset was used to generate the fit table).

---

### Stage 5: File/XML Structural Inspection & General Statistical Anomalies

**Goal:** Audit **all** sheets and files (including standalone blocks with no cross-file match) for spreadsheet formula/serialization anomalies and statistical/duplication patterns.

1. **Formula & XML Integrity (`openpyxl(data_only=False)` + raw XML):**
   - **Mixed formula / hardcoded-constant series:** For every column and row containing Excel formulas, check whether all data cells follow a consistent formula template. Flag any cell where a formula is replaced by a hardcoded static constant, or where the formula structure diverges from its neighbors (e.g., dropped cell in `AVERAGE()`, altered reference range, or an appended manual offset/multiplier).
   - **Cached-value vs formula mismatch:** Where formulas are simple arithmetic/aggregations (`SUM`, `AVERAGE`, `STDEV`, `STDEV.S`, `COUNT`, cell ratios), recompute the expected value and flag discrepancies against the cached `<v>` value.
   - **Hidden content & orphaned blocks:** Inspect all hidden sheets, hidden rows/columns, and unreferenced scratch regions for numeric data that differs from or contradicts the visible tables.
   - **Decimal precision heterogeneity:** Within each raw measurement column, check the distribution of decimal places in raw XML `<v>`. Flag columns where high-precision machine-exported floats (e.g., 6–15 fractional digits) are interspersed with abrupt low-precision/integer static entries.
2. **General Statistical & Duplication Checks (Across All Blocks):**
   - **Exact & transformed replicate duplication:** Compare all pairs of replicate columns (and rows) within and across sheets for:
     - Exact copy-paste (`max(|B - A|) <= 1e-9` over `>= 4` points);
     - Constant-offset copy (`std(B - A) <= 1e-6` with non-zero mean offset `c`);
     - Scaled copy (`std(B / A) <= 1e-6` with `k != 1` on non-zero values);
     - Near-identical correlation (`r > 0.9999` across `>= 5` non-monotonic or noisy points).
   - **Variance / SEM uniformity & implausible dispersion:** Flag repeated identical SD/SEM values across distinct experimental conditions, exact zero variance across independent continuous measurements, or unusually constant coefficients of variation.
   - **Granularity & summary-stat consistency:**
     - Recompute all reported means, SDs, SEMs, ratios, and percentages from raw data.
     - For integer-valued count/scale data with small `n`, apply **GRIM** (test whether `mean * n` is within rounding tolerance of an integer).
     - For large unconstrained raw measurement arrays, optionally check trailing-digit uniformity (chi-square). Apply Benford's Law **only** when values span multiple orders of magnitude without artificial bounds (never apply Benford to bounded ratios like `[0, 1]` or `[0, 100]`).

---

### Stage 6: Quantitative Impact & Model Sensitivity Inversion

**Trigger:** Execute whenever Stages 2–5 identify any `high`-severity signal (or `medium`-severity signal affecting primary reported curves/endpoints).

**Goal:** Determine whether the observed data discrepancies are harmless cosmetic noise or materially shift summary statistics, fitted parameters, model selection, or reported conclusions.

1. **Summary-Statistic Impact & Counterfactual "True Deletion" Test:**
   - For each affected condition/X-level (and across affected regions), compute and tabulate:
     - `(a) Version A` (unaltered baseline): `n_A`, `Mean_A`, `SD_A`, `SEM_A`.
     - `(b) Version B` (edited/reported): `n_B`, `Mean_B`, `SD_B`, `SEM_B`.
     - `(c) Version B_true_del` (Version A with all cells altered or deleted in B genuinely set to `NaN`): `n_del`, `Mean_del`, `SD_del`, `SEM_del`.
   - Compute:
     - **Mean shift:** `Mean_B - Mean_A` and crucially **`Mean_B - Mean_del`** (quantifies whether replacing values with target/boundary numbers introduces systematic bias compared to genuinely excluding those points).
     - **Dispersion shrinkage ratio:** `SEM_B / SEM_A` and `SD_B / SD_A` (detects variance compression).
     - **Group comparison stability:** If the workbook compares multiple conditions (e.g., control vs treatment/variant/dose), re-run the appropriate statistical comparison (Welch's t-test, Mann-Whitney U, one-way ANOVA) across `(a)`, `(b)`, and `(c)` to check for p-value or significance flips.
2. **Dynamic Model Sensitivity & Inversion Analysis:**
   - Infer the appropriate mathematical model from the data structure, axis labels, and any embedded fit/parameter tables in the workbook (use `scipy.optimize.curve_fit` with sensible bounds/multi-start initialization and/or `statsmodels`):
     - **Sigmoidal / activation / dose-response / binding data:** Fit single-component sigmoidal / Boltzmann / 4PL logistic / Hill equation; if the data display biphasic shoulders or if embedded fit tables include two components (e.g., two midpoint parameters and component weights `f1, 1 - f1`), **also fit a two-component (double Boltzmann / double Hill) model** and compare single vs double via AIC, BIC, and extra-sum-of-squares F-test!
     - **Time-course / kinetic data:** Single vs double exponential decay/association, Michaelis–Menten.
     - **Continuous / survival / categorical association:** OLS / WLS / nonlinear regression / logistic / survival models via `statsmodels`.
   - Fit the selected model(s) — both to **condition means** (unweighted and SEM-weighted) and to **individual replicates / pooled observations** — across **four standardized counterfactual variants**:
     - **(a) Version A** (full baseline);
     - **(b) Version B** (as reported / edited);
     - **(c) Version B_true_del** (differing cells genuinely set to `NaN` rather than overwritten);
     - **(d) Tail-truncated / range-matched subset** (restricting both versions to their common non-missing X-range or removing boundary/tail X-levels where discrepancies cluster, testing whether boundary edits or tail omissions drive fitted midpoints, slopes, component weights, or single-vs-double model preference).
   - Report parameter estimates, standard errors (`sqrt(diag(pcov))`) or bootstrap 95% CIs, goodness-of-fit (`R^2`, RMSE, AIC, BIC), and explicit deltas between `(a)`, `(b)`, `(c)`, and `(d)`.

---

## 2. Signal Classification, Conclusion Impact & Severity Calibration

### 2.1 Signal Taxonomy (`signal_class` & `conclusion_impact`)

Every audit MUST classify anomalies along **two objective, quantifiable axes** — strictly following `Signal, Not Verdict` (characterizing measurable spreadsheet structure and statistical effect, never alleging intent):

1. **`signal_class`** — Structural & statistical origin signature:
   - **`selective_or_reuse_signal`**: Non-uniform, localized, or cross-condition anomalies that cannot be explained by a single mechanical export or paste slip:
     - Localized digit-preserving edits (small edit distance `d_lev <= 2` preserving `>= 3–4` multi-digit fractional tail digits, localized sign flips, or boundary/integer overwrites on statistically normal points);
     - Cross-condition, cross-panel, or cross-replicate transformed duplication (constant-scaled `*k`, piecewise-scaled, constant-offset `+c`, permuted replicate blocks, or mosaic combinations drawn from multiple source blocks);
     - Hardcoded arithmetic reallocation formulas or selective formula-to-constant overrides that alter reported summaries;
     - Exact arithmetic progressions or integer-shifted replicate series/triplets;
     - Selective Missing-Not-At-Random (MNAR) deletions or asymmetric edits that compress variance/SEM, improve fit, or strengthen/flip statistical significance.
   - **`systematic_assembly_error`**: Mechanical whole-column, whole-block, or raw-export assembly mistakes with **no localized digit editing and no statistical/conclusion gain**:
     - Uniform whole-column or multi-column transformation without statistical benefit (e.g., top-to-bottom row reversal `y[::-1]` across an entire column block relative to a monotonic X-axis, where extrema, summary distributions, and primary conclusions are mathematically invariant);
     - Accidental contiguous column/block paste misalignment from an adjacent column that visibly degrades monotonicity, stoichiometry, conservation laws, or goodness-of-fit (self-harming);
     - Isolated bit-for-bit verbatim duplication of a single raw exported curve/series across two panels (zero localized cell edits, zero scaling/offsetting) while all adjacent conditions/series in the workbook are distinct and unedited and the conclusion does not depend on treating them as independent replicates.
   - **`ambiguous`**: A reproducible, non-benign numerical or structural anomaly whose selective-vs-mechanical origin cannot be separated from the Source Data spreadsheets alone.
   - **`none`**: Clean dataset or benign-only formatting/rounding/hygiene observations (`low`).

2. **`conclusion_impact`** — Quantitative effect on reported summaries, fits, and claims (Stage 6):
   - **`material`**: Shifts means, variance/SEM, fitted parameters, model preference (AIC/BIC), or significance tests in a way that strengthens, creates, or alters reported claims.
   - **`invariant`**: Primary endpoints, extrema, summary distributions, and main scientific conclusions remain mathematically unchanged despite the spreadsheet error.
   - **`self_harming`**: Visibly degrades monotonicity, stoichiometry, or goodness-of-fit, or inflates noise/weakens the apparent claim (typical of accidental paste misalignment).
   - **`unknown`**: Impact on primary conclusions cannot be determined from the Source Data files alone.

#### Quantitative Discriminators: `selective_or_reuse_signal` vs. `systematic_assembly_error`

| Dimension | `selective_or_reuse_signal` | `systematic_assembly_error` |
| :--- | :--- | :--- |
| **Spatial symmetry & uniformity** | Localized cell subset, non-uniform piecewise scaling, permuted/mosaic blocks, or selective row/replicate drops. | Single uniform whole-column/whole-block operation (e.g., `y[::-1]`) or one contiguous misaligned paste block. |
| **Digit-tail & formula diagnostics** | Multi-digit decimal tails preserved across changed leading digits (`d_lev <= 2`), exact integer/decimal shifts, or hardcoded override formulas. | Bit-for-bit verbatim block copy, shift, or reversal with zero digit-level alteration or arithmetic rescaling. |
| **Directionality & statistical gain** | Pulls toward target/plateau, shrinks SD/SEM, improves fit, or strengthens/flips significance (`material`). | Summary extrema/conclusions unchanged (`invariant`) or visibly degrades monotonicity/stoichiometry/fit (`self_harming`). |
| **Sibling-condition context** | Coordinated reuse, permutations, or asymmetric omissions spanning multiple conditions/panels. | Isolated single-curve verbatim export copy while all adjacent sibling conditions/curves are distinct and unedited. |

### 2.2 Severity Calibration & Risk Rating Guide (`overall_risk`)

> **Mandatory Risk Calibration Rule:**
> - **ONLY `selective_or_reuse_signal`** (or severe unexplained **`ambiguous`** signals with proven **`material`** impact) may receive `overall_risk == "high"`.
> - **Pure `systematic_assembly_error` MUST be capped at `overall_risk == "medium"`** — still reported factually and transparently as a real spreadsheet data error, never mixed into `high` priority signals.
> - Clean or benign-only datasets (`signal_class == "none"`) receive `overall_risk == "low"`.

| Severity / `overall_risk` | `signal_class` | Criteria |
| :--- | :--- | :--- |
| **`high`** | `selective_or_reuse_signal` (or severe `ambiguous` with `material` impact) | Converging, statistically strong signals whose benign **and** mechanical-assembly explanations are quantitatively refuted: e.g., cross-file/cross-sheet digit-preserving cell edits (`d_lev <= 2` with `>= 3` shared decimal tail digits), systematic directional/boundary overwrites on statistically normal cells (`|M_i| < 3.5`) alongside untouched same-column outliers, statistically significant MNAR or bidirectional selective deletion, formula-to-hardcoded-constant overrides changing reported outputs, cross-condition scaled/offset/permuted/mosaic replicate duplication, exact arithmetic/shifted series, or severe unexplained anomalies that materially shift summary statistics/model parameters. |
| **`medium`** | `systematic_assembly_error` or `ambiguous` | Confirmed mechanical spreadsheet assembly/export errors (`systematic_assembly_error` — e.g., whole-column reversal with `invariant` metrics, `self_harming` paste misalignment, isolated verbatim raw-export copy with distinct sibling conditions), **OR** reproducible `ambiguous` anomalies without clear selective-edit signatures (e.g., unexplained `n` discrepancies without directional bias, non-significant MNAR, stale formula caches, non-trivial summary-table recomputation errors). |
| **`low`** | `none` | Minor data hygiene, formatting, or provenance quirks unlikely to alter conclusions: e.g., floating-point export rounding (`<= 1e-4`), hidden empty scratch columns, inconsistent display formatting, or benign metadata differences. |

### Evidence Strength Tier (`evidence_tier`) — Separating Composite Signals from Single-Panel Signals & Assembly Errors
In addition to `signal_class` and `conclusion_impact`, assign an objective **`evidence_tier`** (`tier_1a` | `tier_1b` | `tier_2` | `none`) both at the top level of `audit.json` and per finding, based strictly on **operational complexity, scope, source-target pairing, and refutability of benign/mechanical explanations**:

| `evidence_tier` | Required `signal_class` & `overall_risk` | Objective Quantitative Criteria |
| :--- | :--- | :--- |
| **`tier_1a`**<br>*(Composite / Multi-Step Signal)* | `selective_or_reuse_signal` + `high` | Must satisfy at least ONE of: **(1) Multi-step compound transform** impossible via a single accidental copy-paste or global unit error (e.g., permuted replicate block with single-cell edit; row-wise varying multipliers + localized digit-preserving offset; lagged piecewise-constant scaling across `>= 3` distinct rational factors; hardcoded arithmetic reallocation formula compressing SD); **(2) Direct source-target localized digit-preserving edits** (preserving `>= 5` trailing decimals in raw XML) with **directional statistical gain** (`conclusion_impact == "material"`, e.g. flipping significance) or affecting `>= 10` cells; **(3) `>= 2` independent `high`-severity source-target findings** across distinct panels or workbooks. |
| **`tier_1b`**<br>*(Single-Panel / Small-N or Statistical Signal)* | `selective_or_reuse_signal` (or severe `ambiguous` with `material` impact) + `high` | Real non-assembly signals that do NOT clear the `tier_1a` multi-step/multi-panel bar: e.g., single-column small-N constant-factor scaling (`~5–10` points at a single constant ratio), isolated very-small-N (`<= 3` cells) integer shift or arithmetic progression without multi-panel corroboration, or **pure statistical digit-distribution / bigram anomalies** with no direct source-target cell pair. |
| **`tier_2`**<br>*(Systematic Assembly / Export Error)* | `systematic_assembly_error` + `medium` | Confirmed mechanical spreadsheet assembly/export errors (whole-column reversal with `invariant` peak/conclusion, `self_harming` contiguous paste misalignment from an adjacent column, or isolated verbatim raw-export copy with all sibling conditions distinct). Never assign `tier_1a` or `tier_1b` to a pure assembly error. |
| **`none`** | `none` + `low` (or non-assembly `medium` hygiene) | Clean datasets, benign-only observations, or minor non-selective hygiene notes. |

### Mandatory Benign & Mechanical-Assembly Checklist
For every `high` or `medium` finding, explicitly test and document each applicable hypothesis in `audit.json` and `report.md`:
1. **Export / Rounding Precision:** Could `|val_a - val_b|` arise solely from decimal rounding or Excel/CSV export precision?
2. **Consistent Outlier Exclusion:** Do altered/omitted cells satisfy an objective outlier criterion (`|M_i| >= 3.5`, Tukey `1.5×/3× IQR`) consistently applied across the block, without sparing larger outliers in the same column?
3. **Global Rescaling / Normalization / Baseline Shift:** Does a single constant offset (`+c`) or scale factor (`*k`) explain all differences across a replicate or block?
4. **Independent Cohort vs Shared Raw Source:** Does exact multi-decimal overlap show the two blocks derive from the same underlying replicate recordings rather than an independent repeat?
5. **Axis/Plot Truncation vs Selective Omission:** Are missing cells uniform across all replicates at extreme X-values (benign axis clipping), or selectively dropped from specific replicates/mid-range points?
6. **Fitting Software / Constraint Defaults:** Do embedded parameter differences disappear when refitting with standard weighting (`1/SEM^2` vs unweighted) or shared parameter bounds?
7. **Mechanical Assembly / Export Error (`systematic_assembly_error`):** Could a uniform whole-column/whole-block reversal (`y[::-1]`) with `invariant` summary metrics, a `self_harming` contiguous paste misalignment from an adjacent column, or an isolated verbatim raw-export copy with all adjacent conditions distinct explain the anomaly without any localized digit edits or statistical gain?

---

## 3. Mandatory Output Contract

Every audit MUST write the following three synchronized deliverables into its designated output directory:

1. **`verify.py`** — Standalone, deterministic verification script:
   - Reads raw source files directly from disk (no hardcoded outputs).
   - Executes cleanly via `python verify.py` with exit code `0`.
   - Recomputes and prints all exact findings: file/sheet inventory, homologous block matches, every differing cell (`A1` coordinates, raw strings, Levenshtein distance, tail match length, MAD z-score), MNAR test statistics, formula/XML findings, counterfactual summary-stat shifts, and model-fit tables.
2. **`audit.json`** — Machine-readable structured audit record (including top-level and per-finding `signal_class`, `evidence_tier`, and `conclusion_impact`):
   ```json
   {
     "overall_risk": "high | medium | low",
     "signal_class": "selective_or_reuse_signal | systematic_assembly_error | ambiguous | none",
     "evidence_tier": "tier_1a | tier_1b | tier_2 | none",
     "conclusion_impact": "material | invariant | self_harming | unknown",
     "stages_completed": [1, 2, 3, 4, 5, 6],
     "summary": "Concise factual executive summary",
     "audit_metadata": {
       "timestamp_utc": "ISO-8601",
       "target_dir": "path",
       "files_inspected": [{"file": "...", "sha256": "...", "sheets": ["..."]}],
       "python_packages": {"openpyxl": "...", "numpy": "...", "scipy": "..."}
     },
     "inventory": [],
     "findings": [
       {
         "id": "F001",
         "stage": "Stage 3",
         "category": "localized_digit_edit",
         "severity": "high",
         "signal_class": "selective_or_reuse_signal",
         "evidence_tier": "tier_1a",
         "conclusion_impact": "material",
         "title": "Concise descriptive signal title",
         "files": ["file_01.xlsx"],
         "sheets": ["Sheet1"],
         "coordinates": ["B2:D10"],
         "locations": [{"file": "...", "sheet": "...", "range_a1": "...", "cells_a1": ["..."]}],
         "summary": "Objective factual summary",
         "evidence": {},
         "benign_check": [
           {"hypothesis": "...", "test_performed": "...", "result": "...", "ruled_out": true}
         ],
         "evidence_samples": []
       }
     ],
     "impact_and_sensitivity": {},
     "overall_summary": {"high": 0, "medium": 0, "low": 0, "key_signals": []}
   }
   ```
3. **`report.md`** — Concise, objective technical audit report (`Signal, Not Verdict`):
   - **Executive Summary & Asset Inventory** (files, sheets, blocks audited, `overall_risk`, `signal_class`, `conclusion_impact`, and finding counts by severity).
   - **High-Severity Signals (`selective_or_reuse_signal`)** (crisp Markdown tables with exact files, sheets, `A1` coordinates, raw values, edit metrics, MAD `M_i`, and p-values).
   - **Assembly Errors & Medium/Low Findings** (concise factual tables clearly separating `systematic_assembly_error` from `ambiguous` and `low` hygiene items).
   - **Benign & Mechanical-Assembly Assessment** (structured matrix of hypotheses tested and quantitative verdicts).
   - **Quantitative Impact & Model Sensitivity** (Stage 6 counterfactual table comparing Version A, Version B, True Deletion, and Tail-Truncated fits, with explicit `conclusion_impact`).
   - **Reproducibility** (exact shell command to run `verify.py` and confirm all reported figures).

---

## 4. Reference Python Audit Primitives

Use these tested building blocks when writing exploratory scripts and `verify.py`:

### 4.1 Raw OOXML `<v>` & `<f>` Extraction (Preserves Exact Stored Strings)
```python
import zipfile
from lxml import etree

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

def extract_raw_xml_cells(xlsx_path: str) -> dict[str, dict[str, dict]]:
    """Return {sheet_name: {A1_coord: {'v': raw_v_str, 'f': formula_str, 't': cell_type}}}."""
    out = {}
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        wb_xml = etree.fromstring(zf.read("xl/workbook.xml"))
        rels_xml = etree.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rid_to_target = {r.attrib["Id"]: r.attrib["Target"].lstrip("/") for r in rels_xml}
        for sheet in wb_xml.findall(".//m:sheets/m:sheet", NS):
            name = sheet.attrib["name"]
            rid = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target = rid_to_target[rid]
            if not target.startswith("xl/"):
                target = "xl/" + target
            root = etree.fromstring(zf.read(target))
            cells = {}
            for c in root.findall(".//m:sheetData/m:row/m:c", NS):
                ref = c.attrib.get("r")
                ctype = c.attrib.get("t", "n")
                v_el = c.find("m:v", NS)
                f_el = c.find("m:f", NS)
                if v_el is not None or f_el is not None:
                    cells[ref] = {
                        "v": v_el.text if v_el is not None else None,
                        "f": f_el.text if f_el is not None else None,
                        "t": ctype,
                    }
            out[name] = cells
    return out
```

### 4.2 Levenshtein Distance & Longest Common Decimal Tail
```python
def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = curr
    return prev[-1]

from decimal import Decimal, InvalidOperation

def canonical_dec_str(s: str) -> str:
    """Expand scientific notation (e.g. '1.23e-05') to plain decimal string without trailing noise."""
    try:
        d = Decimal(s.strip())
        out = format(d, "f")
        if "." in out:
            out = out.rstrip("0").rstrip(".") or "0"
        return out
    except InvalidOperation:
        return s.strip()

def shared_decimal_tail(sa: str, sb: str) -> int:
    """Count identical trailing digits after the decimal point (requires both to have decimals)."""
    ca_s, cb_s = canonical_dec_str(sa), canonical_dec_str(sb)
    if "." not in ca_s or "." not in cb_s:
        return 0
    fa = ca_s.split(".", 1)[1]
    fb = cb_s.split(".", 1)[1]
    n = 0
    for ca, cb in zip(reversed(fa), reversed(fb)):
        if ca == cb:
            n += 1
        else:
            break
    return n
```

### 4.3 Per-Row MAD Modified Z-Score (Iglewicz & Hoaglin)
```python
import numpy as np

def mad_modified_z(values: np.ndarray) -> np.ndarray:
    """Compute Iglewicz-Hoaglin modified Z-scores; returns NaN where MAD == 0 (flag ties separately)."""
    arr = np.asarray(values, dtype=float)
    valid = arr[~np.isnan(arr)]
    if valid.size < 3:
        return np.full_like(arr, np.nan)
    med = np.median(valid)
    mad = np.median(np.abs(valid - med))
    if mad == 0:
        return np.where(np.isnan(arr), np.nan, np.where(arr == med, 0.0, np.inf))
    return 0.6745 * (arr - med) / mad
```

### 4.4 Bipartite Column Alignment for Homologous Blocks
```python
from scipy.optimize import linear_sum_assignment

def align_columns(mat_a: np.ndarray, mat_b: np.ndarray, tol: float = 1e-9):
    """Align columns of mat_a (R x Ca) and mat_b (R x Cb) sharing the same R X-rows."""
    ca, cb = mat_a.shape[1], mat_b.shape[1]
    score = np.zeros((ca, cb), dtype=float)
    for i in range(ca):
        for j in range(cb):
            mask = ~np.isnan(mat_a[:, i]) & ~np.isnan(mat_b[:, j])
            if not np.any(mask):
                continue
            diff = np.abs(mat_a[mask, i] - mat_b[mask, j])
            exact = np.sum(diff <= tol)
            near = np.sum((diff > tol) & (diff <= 1e-4))
            score[i, j] = exact + 0.1 * near
    row_ind, col_ind = linear_sum_assignment(-score)
    return [(int(i), int(j), float(score[i, j])) for i, j in zip(row_ind, col_ind) if score[i, j] > 0]
```

### 4.5 Multi-Model Sensitivity Fitting & AIC/BIC Comparison
```python
from scipy.optimize import curve_fit

def aic_bic(y_true: np.ndarray, y_pred: np.ndarray, k_params: int) -> tuple[float, float, float]:
    resid = y_true - y_pred
    n = resid.size
    rss = float(np.sum(resid ** 2))
    rmse = float(np.sqrt(rss / n))
    aic = n * np.log(max(rss / n, 1e-30)) + 2 * k_params
    bic = n * np.log(max(rss / n, 1e-30)) + k_params * np.log(n)
    return rmse, float(aic), float(bic)
```

---

## 5. Final Verification Gate Before Reporting

Before concluding any audit:
1. Run `python verify.py` from a clean shell and confirm **exit code `0`**.
2. Verify that every number, coordinate, p-value, and fit parameter in `report.md` and `audit.json` matches `verify.py` stdout exactly.
3. Confirm `audit.json` parses cleanly with `json.load()` and contains all required top-level keys.
4. Confirm zero unsubstantiated claims of intent — every finding is framed as a verifiable quantitative signal paired with tested benign explanations.
