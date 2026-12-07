# Technical Data Verification Note: `10.1126/science.aee6177`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** From chronic pain to depression: Neurogenesis-driven microglial remodeling in the hippocampal dentate gyrus
- **Journal:** *Science*, Vol. 391, Issue 6791
- **Publication Date:** 2026-03-19
- **Article DOI:** [`10.1126/science.aee6177`](https://doi.org/10.1126/science.aee6177)
- **Public Data Repository (Zenodo):** [`10.5281/zenodo.18358465`](https://doi.org/10.5281/zenodo.18358465) ([Zenodo Record Page](https://zenodo.org/records/18358465))

### Public Dataset Inventory
File provenance metadata is recorded in [`provenance.json`](provenance.json). The observations below pertain to two workbooks from the Zenodo deposit:

| Filename | Public Source URL | Size (Bytes) | SHA-256 Checksum | Workbook Layout |
| :--- | :--- | :---: | :--- | :--- |
| `behavior data-rats.xlsx` | `https://zenodo.org/api/records/18358465/files/behavior%20data-rats.xlsx/content` | `30537` | `effc57ca652bc054c425cb82bbf2fb754f6baa85512e8f4e2f1f2b021fb6e4f4` | `15` visible sheets, `0` formula cells |
| `whole-cell patch.xlsx` | `https://zenodo.org/api/records/18358465/files/whole-cell%20patch.xlsx/content` | `16805` | `735ad4ee5f184342b4ffa466290610cf78350fccabaae9a8d5f4e3a8920865e7` | `5` visible sheets, `0` formula cells |

### Inspection Scope & Method
All cell coordinates, condition labels, raw Office Open XML (OOXML) `<v>` and `<f>` strings, and statistical tests reported below were extracted directly from the unmodified `.xlsx` ZIP archives and cross-checked with `openpyxl`, `numpy`, and `scipy` using the standalone script [`verify.py`](verify.py). Across both inspected workbooks (`20` worksheets total), `0` Excel formulas and `0` hidden worksheets are present; all numeric entries are stored as static literals.

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from publicly downloadable Source Data files associated with the publication listed above. It documents verifiable cell-level correspondences and numerical sensitivity checks for scientific clarification only, and makes no claim or inference regarding data-generation motives, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

### Observation 1: Identical Raw OOXML `<v>` Blocks Across `Sham-CCI-vonFrey` and `Ibo-Col-vonFrey` (`behavior data-rats.xlsx`)

In `behavior data-rats.xlsx`, all `23/23` cells across four Day 7 and Day 30 condition blocks in worksheet `Sham-CCI-vonFrey` (`Sham` and `CCI`) match the corresponding cells in worksheet `Ibo-Col-vonFrey` (`Sham-IBO` and `CCI-IBO`) verbatim in raw OOXML `<v>` strings, including floating-point storage tails such as `33.159999999999997`, `39.066670000000002`, `39.688890000000001`, `22.524999999999999`, and `20.020420000000001`. In addition, the fifth cell of `Ibo-Col-vonFrey` Day 30 `Sham-IBO` (`C15`) matches `Sham-CCI-vonFrey` Day 7 `Sham` (`B6`) verbatim (`'37.68'`).

| Block Pair | `Sham-CCI-vonFrey` Range | `Ibo-Col-vonFrey` Range | Exact Raw `<v>` Matches | Representative Verbatim Raw `<v>` Strings |
| :--- | :--- | :--- | :---: | :--- |
| Day 7 `Sham` vs `Sham-IBO` | `B2:B8` | `C2:C8` | `7 / 7` | `33.159999999999997`, `31.58`, `37.68`, `34.44` |
| Day 7 `CCI` vs `CCI-IBO` | `C2:C8` | `D2:D8` | `7 / 7` | `12.28`, `13.1`, `13.96`, `12.49667` |
| Day 30 `Sham` vs `Sham-IBO` | `B11:B14` | `C11:C14` | `4 / 4` | `40`, `39.066670000000002`, `39.688890000000001` |
| Day 30 `CCI` vs `CCI-IBO` | `C11:C15` | `D11:D15` | `5 / 5` | `22.524999999999999`, `18.16667`, `17.940000000000001`, `20.020420000000001` |
| Additional single-cell match | `B6` (Day 7 `Sham`) | `C15` (Day 30 `Sham-IBO`) | `1 / 1` | `37.68` |

By contrast, exact-string overlap across the three sibling assay pairs in `behavior data-rats.xlsx` is limited to `0` shared unique numeric `<v>` values between `Sham-CCI-LDT` (`59` unique values) and `Ibo-Col-LDT` (`49`), `2` between `Sham-CCI-EPM` (`56`) and `Ibo-Col-EPM` (`54`), and `1` between `Sham-CCI-SPT` (`60`) and `Ibo-Col-SPT` (`53`).

---

### Observation 2: Trailing Replicate Values Matching the Arithmetic Mean of Preceding Cells (`behavior data-rats.xlsx`)

Three terminal cells in `Sham-CCI-vonFrey` (`C8`, `B14`, and `C15`)—along with their verbatim counterparts in `Ibo-Col-vonFrey` (`D8`, `C14`, and `D15`)—equal the 5-decimal-rounded arithmetic mean of the preceding replicates in the same column (`abs_diff <= 3.33e-06`). Including a trailing entry equal to the preceding column mean leaves the mean unchanged while reducing the sample standard deviation (SD) and standard error of the mean (SEM):

| Cell (`Ibo-Col-vonFrey` Mirror) | Condition | Raw OOXML `<v>` | Preceding `n` | Mean of Preceding Cells | Abs Diff | SD Full vs Excl. (Ratio) | SEM Full vs Excl. (Ratio) |
| :--- | :--- | :--- | :---: | :--- | :---: | :--- | :--- |
| `Sham-CCI-vonFrey!C8` (`D8`) | Day 7 `CCI` | `12.49667` | `6` | `12.49666667` | `3.33e-06` | `0.837410` vs `0.917337` (`0.9129`, `-8.7%`) | `0.316511` vs `0.374501` (`0.8452`, `-15.5%`) |
| `Sham-CCI-vonFrey!B14` (`C14`) | Day 30 `Sham` | `39.688890000000001` | `3` | `39.68889000` | `0.00e+00` | `0.439976` vs `0.538858` (`0.8165`, `-18.4%`) | `0.219988` vs `0.311110` (`0.7071`, `-29.3%`) |
| `Sham-CCI-vonFrey!C15` (`D15`) | Day 30 `CCI` | `20.020420000000001` | `4` | `20.02041750` | `2.50e-06` | `2.005066` vs `2.315251` (`0.8660`, `-13.4%`) | `0.896693` vs `1.157625` (`0.7746`, `-22.5%`) |

For `Sham-CCI-vonFrey` Day 30 `Sham` vs `CCI`, a two-sided Welch *t*-test yields `t = 21.3027` (`p = 1.14e-05`) on the full columns (`n = 4` vs `5`) compared with `t = 16.4081` (`p = 2.25e-04`) when `B14` and `C15` are excluded (`n = 3` vs `4`).

---

### Observation 3: Identical Terminal Value Pair Across `Sham-CCI-OFT` and `Sham-CCI-SPT` (`behavior data-rats.xlsx`)

In `behavior data-rats.xlsx`, the final two cells of Day 30 `CCI` in worksheet `Sham-CCI-SPT` (Sucrose Preference Test, percentage scale) match the final two cells of Day 30 `CCI` in worksheet `Sham-CCI-OFT` (Open Field Test, duration in seconds) verbatim in raw OOXML `<v>` strings:

| `Sham-CCI-SPT` Cell | Raw OOXML `<v>` | `Sham-CCI-OFT` Cell | Raw OOXML `<v>` | Exact `<v>` Match | 25 fps (`0.04 s`) Grid | MAD Modified Z (`M_i`) in SPT Day 30 `CCI` |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: |
| `Sham-CCI-SPT!C34` | `2.84` | `Sham-CCI-OFT!C33` | `2.84` | Yes | `71 * 0.04 = 2.84` | `-4.100` |
| `Sham-CCI-SPT!C35` | `2.2400000000000002` | `Sham-CCI-OFT!C34` | `2.2400000000000002` | Yes | `56 * 0.04 = 2.24` | `-4.132` |

In `Sham-CCI-SPT` Day 30, the four `Sham` cells (`B26:B29`) have mean `94.6062` (`SD = 5.3656`), while the ten listed `CCI` cells (`C26:C35`) have mean `61.4863` (`SD = 39.1076`). Excluding `C34:C35` (`n = 8`, `C26:C33`) shifts the `CCI` mean to `76.2229` (`SD = 26.9332`, shift `+14.7366` percentage points) and alters the two-group comparison across tests:

| Statistical Test (`Sham-CCI-SPT` Day 30 `Sham` vs `CCI`) | Full Column (`n = 4` vs `10`) | Excluding `C34:C35` (`n = 4` vs `8`) |
| :--- | :--- | :--- |
| Two-sided Welch *t*-test | `t = 2.6172`, `p = 0.02612` | `t = 1.8582`, `p = 0.10003` |
| Two-sided Student *t*-test | `t = 1.6478`, `p = 0.12531` | `t = 1.3210`, `p = 0.21593` |
| Two-sided Mann-Whitney U test | `U = 34.0`, `p = 0.05395` | `U = 26.0`, `p = 0.10909` |

---

### Observation 4: Identical 9-Cell `Sham` Series Across `Nestin-mature EI ratio` and `Nestin-newborn EI ratio` (`whole-cell patch.xlsx`)

In `whole-cell patch.xlsx`, all `9/9` cells in `Nestin-newborn EI ratio` (`Sham`, `B2:B10`) are verbatim raw OOXML `<v>` matches to the first `9` rows (`B2:B10`) of `Nestin-mature EI ratio` (`Sham-EGFP`, total `n = 19` spanning `B2:B20`):

| Row | `Nestin-mature EI ratio` (`Sham-EGFP`) | `Nestin-newborn EI ratio` (`Sham`) | Exact Raw `<v>` Match |
| :---: | :--- | :--- | :---: |
| `B2` | `0.23089199999999999` | `0.23089199999999999` | Yes |
| `B3` | `0.39909699999999998` | `0.39909699999999998` | Yes |
| `B4` | `0.245423` | `0.245423` | Yes |
| `B5` | `0.287964` | `0.287964` | Yes |
| `B6` | `0.37673200000000001` | `0.37673200000000001` | Yes |
| `B7` | `0.31157800000000002` | `0.31157800000000002` | Yes |
| `B8` | `0.37113099999999999` | `0.37113099999999999` | Yes |
| `B9` | `0.31241099999999999` | `0.31241099999999999` | Yes |
| `B10` | `0.247361` | `0.247361` | Yes |

Comparing the first `9` rows (`B2:B10`: mean `0.309177`, `SD = 0.062217`, max `0.399097`) against the remaining `10` rows of `Nestin-mature EI ratio` (`B11:B20`: mean `0.376828`, `SD = 0.155221`, max `0.726024`; two-sided Mann-Whitney U between `B2:B10` and `B11:B20`: `U = 36.0`, `p = 0.4877`) and against the full `19`-cell series (`B2:B20`: mean `0.344782`, `SD = 0.122359`, max `0.726024`) yields an SD ratio (`n = 9` / `n = 19`) of `0.5085`. Against `Nestin-newborn EI ratio` `CCI` (`C2:C18`, `n = 17`), a two-sided Welch *t*-test yields `t = -3.5823` (`p = 0.00180`) using `B2:B10` (`n = 9`) versus `t = -2.7796` (`p = 0.01018`) using the full `B2:B20` series (`n = 19`).

---

### Observation 5: Localized Exact Repetitions in `Sham-CCI-LDT`, `Sham-CCI-NOR`, and `Ibo-Col-LDT` (`behavior data-rats.xlsx`)

Three localized exact raw `<v>` repetitions occur elsewhere in `behavior data-rats.xlsx`:
1. **`Sham-CCI-LDT` (`C29:C30` vs `C41:C42`):** The final two cells of Day 30 `CCI` (`C29 = '58.48'`, `C30 = '10.92'`) match the final two cells of Day 100 `CCI` (`C41 = '58.48'`, `C42 = '10.92'`). For Day 100 `Sham` (`B33:B38`, `n = 6`) vs `CCI`, a two-sided Welch *t*-test yields `t = 2.4317` (`p = 0.05114`) on the full column (`n = 10`) versus `t = 2.3913` (`p = 0.05186`) when `C41:C42` are excluded (`n = 8`).
2. **`Sham-CCI-NOR` (`D26:E26` vs `D28:E28`):** Within Day 30 `CCI`, row 26 (`D26 = '26.52'`, `E26 = '39.28'`) matches row 28 (`D28 = '26.52'`, `E28 = '39.28'`). A two-sided paired *t*-test (`D23:D30` vs `E23:E30`) yields `t = -3.9771` (`p = 0.00534`, `n = 8`) versus `t = -3.4024` (`p = 0.01445`, `n = 7`) when row 28 is excluded.
3. **`Ibo-Col-LDT` (`C13` vs `E13`):** Within Day 30, `Sham-IBO` (`C13 = '73.85333'`) and `Sham-Col` (`E13 = '73.85333'`) share the same 5-decimal value.

---

## 3. Plausible Procedural / Benign Explanations

Several procedural or workflow mechanisms could contribute to the observations in Section 2:

1. **Spreadsheet Copy-Paste and Adjacent-Tab Assembly Errors:** When assembling multi-assay behavioral spreadsheets from separate GraphPad Prism or Excel analysis sheets into a consolidated Zenodo workbook, an analyst can inadvertently paste a block into an adjacent worksheet or column. This could plausibly account for the two-cell overlap between `Sham-CCI-OFT!C33:C34` and `Sham-CCI-SPT!C34:C35` (Observation 3), the two-cell tail repetition in `Sham-CCI-LDT` (`C29:C30` vs `C41:C42`), and the repeated row in `Sham-CCI-NOR` (`D26:E26` vs `D28:E28`, Observation 5).
2. **Workbook Template Reuse or Shared Baseline Controls:** Reusing a prior `Sham`/`CCI` sheet as a template when formatting `Ibo-Col-vonFrey` (Observation 1) or sharing an identical `Sham` baseline recording table between `Nestin-mature EI ratio` and `Nestin-newborn EI ratio` (Observation 4) could yield verbatim raw `<v>` blocks. Determining whether `Ibo-Col-vonFrey` was intended to display a shared reference cohort—and why sibling `Ibo-Col` assays do not share `Sham-CCI` values while `Nestin-newborn EI ratio` includes `9` of `19` rows—requires experimental records beyond the workbook.
3. **Summary-Row Carryover During Table Export:** In Observation 2, copying a column that ended with a summary `AVERAGE()` row (pasted as values into the published sheet, which contains `0` formulas) would place a 5-decimal arithmetic mean immediately beneath the individual replicates (`C8`, `B14`, `C15`). Checking original analysis files would clarify whether those trailing cells were summary rows retained in the replicate range or distinct animal measurements.
4. **Upload of an Intermediate Working Workbook:** The Zenodo deposit may reflect an intermediate compilation copy rather than the finalized statistical input tables used to generate the published figures and *p*-values.

---

## 4. Open Technical Questions

The cell-level observations in Section 2 raise the following open technical questions that cannot be resolved from the published workbooks alone:

1. **Relationship between `Sham-CCI-vonFrey` and `Ibo-Col-vonFrey` (`behavior data-rats.xlsx`):** Whether the `23/23` verbatim raw `<v>` matches across `Sham-CCI-vonFrey` (`B2:C8`, `B11:C15`) and `Ibo-Col-vonFrey` (`C2:D8`, `C11:D15`), together with `C15 == B6` (`37.68`), reflect shared baseline measurements, template reuse, or a worksheet-assembly substitution—given that sibling `Ibo-Col-LDT`, `Ibo-Col-EPM`, and `Ibo-Col-SPT` sheets do not duplicate `Sham-CCI` columns—remains an open technical question resolvable via raw behavioral logs.
2. **Nature of trailing mean-matching cells in `Sham-CCI-vonFrey` and `Ibo-Col-vonFrey`:** Whether `Sham-CCI-vonFrey!C8` (`12.49667`), `B14` (`39.688890000000001`), and `C15` (`20.020420000000001`)—and their mirrors `Ibo-Col-vonFrey!D8`, `C14`, and `D15`—represent individual subject measurements or pasted summary-mean rows retained inside the replicate blocks, and whether they were included in the published variance and *t*-test calculations, warrants verification against original analysis files.
3. **Origin of `2.84` and `2.2400000000000002` in `Sham-CCI-SPT!C34:C35`:** Whether `Sham-CCI-SPT!C34:C35` (`2.84` and `2.2400000000000002`), which match `Sham-CCI-OFT!C33:C34` verbatim and conform to the 25 fps (`0.04 s`) video-tracking grid, represent sucrose-preference measurements or values carried over from the Open Field Test worksheet—and whether the published Day 30 SPT statistics included or excluded those two entries—remains an open technical point.
4. **Relationship between `Nestin-mature EI ratio!B2:B20` and `Nestin-newborn EI ratio!B2:B10` (`whole-cell patch.xlsx`):** Whether the `9/9` verbatim raw `<v>` matches in `B2:B10` reflect a shared electrophysiology control set or separate recordings, and what selection or ordering rule accounts for the absence of rows `B11:B20` (`n = 10`, SD ratio `0.5085`) from `Nestin-newborn EI ratio`, cannot be determined from the published spreadsheet alone.
5. **Origin of localized repetitions in `Sham-CCI-LDT`, `Sham-CCI-NOR`, and `Ibo-Col-LDT`:** Whether the repeated pairs in `Sham-CCI-LDT` (`C29:C30` vs `C41:C42`), `Sham-CCI-NOR` (`D26:E26` vs `D28:E28`), and `Ibo-Col-LDT` (`C13` vs `E13`) stem from table-compilation copy-paste slips or independent measurements remains resolvable from raw behavioral tracking outputs.

---

## Reproducibility

All SHA-256 checksums, worksheet dimensions, raw OOXML `<v>` strings, and statistical sensitivity checks reported above can be reproduced independently using Python 3.10+, `openpyxl`, `numpy`, and `scipy` on the unmodified files downloaded from Zenodo ([`10.5281/zenodo.18358465`](https://doi.org/10.5281/zenodo.18358465); see [`provenance.json`](provenance.json)):

```bash
python verify.py --dir <path_to_downloaded_zenodo_files>
```
