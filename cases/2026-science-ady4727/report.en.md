# Technical Data Verification Note: `10.1126/science.ady4727`

## 1. Public Data Provenance & Scope Disclaimer

### Publication Identification
- **Title:** Chronic low-dose exposure to chlorpyrifos reduces life span in a wild fish by accelerating aging
- **Journal:** *Science*, Vol. 391, Issue 6782, pp. 275–279
- **Publication Date:** 2026-01-15
- **Article DOI:** [`10.1126/science.ady4727`](https://doi.org/10.1126/science.ady4727) (PMID: `41538437`)
- **Public Data Repository (Dryad):** [`10.5061/dryad.pc866t23m`](https://doi.org/10.5061/dryad.pc866t23m) ([Dryad Landing Page](https://datadryad.org/stash/dataset/doi:10.5061/dryad.pc866t23m))

### Public Dataset Inventory

| Filename (Archive Member) | Public Source URL | Size (Bytes) | SHA-256 Checksum | Workbook Layout |
| :--- | :--- | :---: | :--- | :--- |
| `ady4727_Data_2.xlsx` (`ady4727_Data.xlsx`) | `https://datadryad.org/api/v2/versions/418136/download` | `398957` | `6ec1ffbdd8b06e308a20e6f5fa03682209aa844739b1bf1fe4c2c2fd82f4be18` | `8` visible sheets, `0` formula cells |

### Inspection Scope & Method
All cell coordinates, sample metadata, and numerical strings reported below were extracted directly from raw Office Open XML (OOXML) `<v>` and `<f>` elements inside the unmodified `.xlsx` ZIP archive and cross-checked against worksheet dimensions using `openpyxl` via the standalone script [`verify.py`](verify.py). Across all `8` worksheets (`Body weight distribution data`, `Body length distribution data`, `Age structures data`, `Field pesticide_ aging data`, `Chronic exposure data`, `Chronic exposure survival data`, `Acute exposure data`, and `Acute exposure survival data`), `0` Excel formulas are present.

All observations below occur in worksheet **`Field pesticide_ aging data`** (`1,347` rows × `32` grid columns; populated data in `A1:AB1347`, comprising `1,346` fish rows with `1,346` unique `Fish ID` entries, of which `1,195` rows contain at least one numeric pesticide concentration across the `19` pesticide columns `J:AB`, while non-numeric entries in `J:AB` consist solely of `'＜MQL'` (`9,320` cells) and `'NA'` (`2,869` cells)). No comparable multi-analyte cross-cohort profile repetitions were identified in the remaining `7` worksheets during this check.

> **Scope Disclaimer:** This technical note records objective, reproducible numerical and structural observations derived exclusively from the publicly downloadable Source Data workbook associated with the publication listed above. It documents verifiable cell-level correspondences for scientific clarification and data verification only, and makes no claim or inference regarding data-generation motives, authorship actions, or editorial conclusions.

---

## 2. Factual Quantitative Observations

An exhaustive raw OOXML `<v>` comparison across all `1,195` numeric-pesticide rows (`Rows 2–1347`, Columns `J:AB`) in **`Field pesticide_ aging data`** identifies **`92` row pairs** sharing `>= 2` verbatim numeric raw `<v>` pesticide strings. These `92` pairs involve **`78` unique later-row entries** (`44` in high-overlap pairs of `>= 6` matching analytes and `47` in partial-overlap pairs of `2–4` matching analytes, with `13` rows belonging to both sets) and **`142` unique rows** in total. Every pair falls into one of four mutually exclusive categories summarized below:

| Observation | Pattern in `Field pesticide_ aging data` (`J:AB`) | Pair Count | Matching Columns (Raw OOXML `<v>`) |
| :---: | :--- | :---: | :--- |
| **Observation 1** | Full-profile pairs matching `18/18` non-Chlorpyrifos columns (`K:AB`), differing solely in `Chlorpyrifos` (`Col J`) with `12–14` shared trailing/contiguous digits | `7` | `6–11` numeric analytes + identical `＜MQL` across `K:AB` |
| **Observation 2** | Exact `19/19` pesticide-profile matches (`J:AB`) across rows with distinct `Fish ID`, `Year`, `Season`, `Site`, `Sex`, and/or `Age` labels | `29` | `10–13` numeric analytes + identical `＜MQL` across `J:AB` |
| **Observation 3** | `2023 Summer` `Age 1` vs `Age 2` pairs matching `18/18` columns (`J:AA`), differing solely in `Butachlor` (`Col AB`: numeric vs `'＜MQL'`) | `8` | `10–13` numeric analytes + identical `＜MQL` across `J:AA` |
| **Observation 4** | Partial-column matches restricted to `{J, N, O, R}` (`Chlorpyrifos`, `Dichlorvos`, `Acetamiprid`, `Azoxystrobin`) while differing across the other `15` pesticide columns | `48` | `2–4` numeric analytes in `{J, N, O, R}` (`29` four-column matches + `19` two-/three-column matches) |
| **Total** | **All pairs sharing `>= 2` verbatim raw `<v>` numeric pesticide values** | **`92`** | **`78` unique later rows; `142` unique rows involved** |

---

### Observation 1: Seven Full-Profile Row Pairs Differing Solely in `Chlorpyrifos` (`Column J`) with `12–14` Shared Digits

Seven row pairs in **`Field pesticide_ aging data`** exhibit `18/18` verbatim matches across all non-Chlorpyrifos pesticide columns (`K:AB`, comprising `6–11` exact 15-significant-digit floating-point strings and identical `'＜MQL'` entries), while carrying distinct `Fish ID` and `Year` (`2020` vs `2023`, or `2021` vs `2023`) metadata with differing `Season`, `Site`, `Sex`, `Age`, and/or `RTL` entries, and differing solely in **`Chlorpyrifos` (`Column J`)**. In all `7` pairs, the two raw OOXML `<v>` strings in `Column J` share `12–14` trailing or contiguous digits:

| Earlier Cell & Sample Metadata | Later Cell & Sample Metadata | Identical Numeric Analytes (`K:AB`) | Raw OOXML `<v>` (Earlier `Col J`) | Raw OOXML `<v>` (Later `Col J`) | Numeric Difference (`Later − Earlier`) | Shared Digit Comparison |
| :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| `J20` (`S142006D013`, 2020 Summer, West Liangzi Lake, M, Age 1) | `J561` (`S82306D025`, 2023 Summer, East Liangzi Lake, M, Age 1) | `9 / 9` | `4.59566846744953` | `5.95668467449531` | `+1.3610` (`+1.36101620704578`) | `14` contiguous shared digits (`59566846744953`); leading `4` absent and decimal shifted (`d_lev_digits = 2`) |
| `J22` (`S152006D002`, 2020 Summer, West Liangzi Lake, F, Age 1) | `J535` (`S142306D036`, 2023 Summer, West Liangzi Lake, F, Age 1) | `6 / 6` | `6.96335546414521` | `3.96335546414521` | `-3.0000` (`-3`) | Leading digit differs (`6` vs `3`) with `14` identical trailing decimal digits (`d_lev = 1`) |
| `J23` (`S152006D003`, 2020 Summer, West Liangzi Lake, M, Age 1) | `J554` (`S72306D004`, 2023 Summer, East Liangzi Lake, F, Age 1) | `9 / 9` | `3.95232798039053` | `7.95232798039053` | `+4.0000` (`+4`) | Leading digit differs (`3` vs `7`) with `14` identical trailing decimal digits (`d_lev = 1`) |
| `J24` (`S92006D007`, 2020 Summer, West Liangzi Lake, M, Age 1) | `J556` (`S72306D045`, 2023 Summer, East Liangzi Lake, F, Age 1) | `11 / 11` | `4.64394915036699` | `22.6439491503669` | `+18.0000` (`+17.99999999999991`) | Integer part differs (`4` vs `22`) with `13` identical digits immediately following `.` (`6439491503669`) |
| `J25` (`S92006D012`, 2020 Summer, West Liangzi Lake, M, Age 1) | `J557` (`S72306D046`, 2023 Summer, East Liangzi Lake, F, Age 1) | `11 / 11` | `1.45668215648344` | `4.56682156483442` | `+3.1101` (`+3.11013940835098`) | `14` contiguous shared digits (`45668215648344`); leading `1` absent and decimal shifted (`d_lev_digits = 2`) |
| `J847` (`S22112D015`, 2021 Winter, Niushan Lake, M, Age 3) | `J1076` (`S32309D025`, 2023 Autumn, Niushan Lake, F, Age 3) | `8 / 8` | `0.0980678694897039` | `0.0510678694897039` | `-0.0470` (`-0.047`) | Digits `98` vs `51` with `13` identical trailing decimal digits (`d_lev = 2`) |
| `J848` (`S22112D016`, 2021 Winter, Niushan Lake, F, Age 2) | `J1096` (`S152309D004`, 2023 Autumn, West Liangzi Lake, F, Age 3) | `11 / 11` | `0.198194478424433` | `0.195194478424433` | `-0.0030` (`-0.003`) | Third decimal digit differs (`8` vs `5`) with `12` identical trailing decimal digits (`d_lev = 1`) |

---

### Observation 2: Twenty-Nine Exact `19/19` Pesticide-Profile Matches Across Distinct Cohort Labels

Twenty-nine row pairs in **`Field pesticide_ aging data`** contain `19/19` verbatim identical values across all pesticide columns (`J:AB`, including `10–13` exact 15-significant-digit numeric values plus identical `'＜MQL'` cells), while carrying distinct `Fish ID` identifiers and differing in `Year`, `Season`, `Site`, `Sex`, and/or `Age`. Two contiguous source blocks account for `23` of the `29` pairs (`Rows 837–850` from `2021 Winter Niushan Lake`, where `12` rows match verbatim and the remaining `2` rows, `R847` and `R848`, appear in Observation 1; and `Rows 1018–1028` from `2022 Winter West Liangzi Lake`, where all `11` contiguous rows match verbatim into `2023 Autumn` and `2023 Winter`), alongside `6` additional cross-lake or cross-age pairs:

| # | Earlier Row & Sample Metadata | Later Row & Sample Metadata | Numeric Matches (`J:AB`) | Raw OOXML `<v>` (`Col J`, Chlorpyrifos) | Raw OOXML `<v>` (`Col R`, Azoxystrobin) |
| :---: | :--- | :--- | :---: | :--- | :--- |
| 1 | `R167` (`S12106D009`, 2021 Summer, Niushan Lake, F, Age 2) | `R195` (`S112106D006`, 2021 Summer, West Liangzi Lake, M, Age 2) | `10 / 19` | `0.433055325530075` | `0.094342088328985` |
| 2 | `R348` (`S62206D048`, 2022 Summer, East Liangzi Lake, F, Age 1) | `R421` (`S72206D004`, 2022 Summer, East Liangzi Lake, F, Age 2) | `11 / 19` | `58.5650397189566` | `0.133276108005321` |
| 3 | `R499` (`S12306D031`, 2023 Summer, Niushan Lake, M, Age 1) | `R583` (`S32306D012`, 2023 Summer, Niushan Lake, M, Age 2) | `11 / 19` | `0.823655842449698` | `0.031353533623792` |
| 4 | `R505` (`S22306D034`, 2023 Summer, Niushan Lake, F, Age 1) | `R587` (`S32306D018`, 2023 Summer, Niushan Lake, M, Age 2) | `10 / 19` | `0.562815611607802` | `＜MQL` |
| 5 | `R564` (`S12306D002`, 2023 Summer, Niushan Lake, F, Age 2) | `R655` (`S32306D010`, 2023 Summer, Niushan Lake, F, Age 3) | `10 / 19` | `1.38451905964056` | `0.0166288256386048` |
| 6 | `R634` (`S82306D008`, 2023 Summer, East Liangzi Lake, M, Age 2) | `R690` (`S82306D002`, 2023 Summer, East Liangzi Lake, F, Age 3) | `12 / 19` | `8.61851124851207` | `0.0210551317290345` |
| 7 | `R837` (`S12112D001`, 2021 Winter, Niushan Lake, M, Age 1) | `R1089` (`S132309D010`, 2023 Autumn, West Liangzi Lake, F, Age 1) | `11 / 19` | `0.0683458385330863` | `0.0293861236344165` |
| 8 | `R838` (`S12112D003`, 2021 Winter, Niushan Lake, M, Age 3) | `R1090` (`S142309D001`, 2023 Autumn, West Liangzi Lake, M, Age 1) | `11 / 19` | `0.227471290318761` | `0.0583578502332972` |
| 9 | `R839` (`S12112D004`, 2021 Winter, Niushan Lake, M, Age 1) | `R1091` (`S142309D002`, 2023 Autumn, West Liangzi Lake, M, Age 2) | `11 / 19` | `0.174336888300878` | `0.0255468850838953` |
| 10 | `R840` (`S12112D009`, 2021 Winter, Niushan Lake, M, Age 2) | `R1092` (`S142309D003`, 2023 Autumn, West Liangzi Lake, F, Age 2) | `10 / 19` | `0.222934452073341` | `0.044799913672038` |
| 11 | `R841` (`S12112D017`, 2021 Winter, Niushan Lake, F, Age 3) | `R1093` (`S142309D006`, 2023 Autumn, West Liangzi Lake, F, Age 1) | `10 / 19` | `0.042165346006257` | `0.0189610444402215` |
| 12 | `R842` (`S12112D024`, 2021 Winter, Niushan Lake, F, Age 3) | `R1094` (`S152309D002`, 2023 Autumn, West Liangzi Lake, M, Age 1) | `10 / 19` | `0.18806606762474` | `0.0725033766241196` |
| 13 | `R843` (`S12112D025`, 2021 Winter, Niushan Lake, F, Age 1) | `R1191` (`S72312D004`, 2023 Winter, East Liangzi Lake, F, Age 3) | `10 / 19` | `0.136489666331433` | `0.0500122654988452` |
| 14 | `R844` (`S12112D033`, 2021 Winter, Niushan Lake, F, Age 2) | `R1192` (`S72312D005`, 2023 Winter, East Liangzi Lake, M, Age 1) | `10 / 19` | `0.154673778783401` | `0.0670765162445194` |
| 15 | `R845` (`S22112D004`, 2021 Winter, Niushan Lake, F, Age 1) | `R1196` (`S82311D008`, 2023 Winter, East Liangzi Lake, F, Age 1) | `10 / 19` | `0.116342144642274` | `0.0764175220002171` |
| 16 | `R846` (`S22112D009`, 2021 Winter, Niushan Lake, M, Age 1) | `R1095` (`S152309D003`, 2023 Autumn, West Liangzi Lake, M, Age 3) | `13 / 19` | `0.190160657845755` | `0.0885265380255174` |
| 17 | `R849` (`S22112D024`, 2021 Winter, Niushan Lake, F, Age 3) | `R1097` (`S152309D008`, 2023 Autumn, West Liangzi Lake, F, Age 2) | `10 / 19` | `0.122987707664162` | `0.0207786336989388` |
| 18 | `R850` (`S22112D028`, 2021 Winter, Niushan Lake, M, Age 3) | `R1116` (`S72309D003`, 2023 Autumn, East Liangzi Lake, M, Age 3) | `10 / 19` | `0.0951127940915328` | `0.393622764672712` |
| 19 | `R1018` (`S122212D007`, 2022 Winter, West Liangzi Lake, M, Age 1) | `R1117` (`S72309D004`, 2023 Autumn, East Liangzi Lake, F, Age 1) | `12 / 19` | `0.383753663834799` | `0.0427265768560891` |
| 20 | `R1019` (`S132212D003`, 2022 Winter, West Liangzi Lake, F, Age 2) | `R1118` (`S72309D005`, 2023 Autumn, East Liangzi Lake, F, Age 2) | `12 / 19` | `0.905917611034356` | `0.0520787658778518` |
| 21 | `R1020` (`S132212D004`, 2022 Winter, West Liangzi Lake, F, Age 1) | `R1119` (`S72309D006`, 2023 Autumn, East Liangzi Lake, M, Age 1) | `12 / 19` | `0.447683392615602` | `0.25451667983239` |
| 22 | `R1021` (`S132212D005`, 2022 Winter, West Liangzi Lake, M, Age 2) | `R1120` (`S82309D001`, 2023 Autumn, East Liangzi Lake, M, Age 2) | `12 / 19` | `0.580954944979372` | `0.0525018914279321` |
| 23 | `R1022` (`S142212D002`, 2022 Winter, West Liangzi Lake, M, Age 3) | `R1121` (`S82309D002`, 2023 Autumn, East Liangzi Lake, M, Age 2) | `12 / 19` | `0.558406814230493` | `0.0417220025907242` |
| 24 | `R1023` (`S142212D004`, 2022 Winter, West Liangzi Lake, F, Age 2) | `R1122` (`S82309D003`, 2023 Autumn, East Liangzi Lake, F, Age 1) | `13 / 19` | `0.47924937719021` | `0.0943617908565901` |
| 25 | `R1024` (`S142212D005`, 2022 Winter, West Liangzi Lake, M, Age 1) | `R1123` (`S82309D004`, 2023 Autumn, East Liangzi Lake, F, Age 2) | `12 / 19` | `0.290767168278102` | `0.137220880128757` |
| 26 | `R1025` (`S142212D008`, 2022 Winter, West Liangzi Lake, F, Age 3) | `R1124` (`S82309D005`, 2023 Autumn, East Liangzi Lake, M, Age 1) | `12 / 19` | `0.354255791183866` | `0.261543156247261` |
| 27 | `R1026` (`S152212D001`, 2022 Winter, West Liangzi Lake, F, Age 3) | `R1164` (`S142312D006`, 2023 Winter, West Liangzi Lake, F, Age 3) | `11 / 19` | `0.359616411577898` | `0.0325270918462712` |
| 28 | `R1027` (`S152212D004`, 2022 Winter, West Liangzi Lake, M, Age 2) | `R1165` (`S142312D007`, 2023 Winter, West Liangzi Lake, F, Age 1) | `13 / 19` | `0.538198540159237` | `0.32890078377752` |
| 29 | `R1028` (`S152212D005`, 2022 Winter, West Liangzi Lake, F, Age 2) | `R1166` (`S142312D008`, 2023 Winter, West Liangzi Lake, M, Age 2) | `11 / 19` | `0.530446696165491` | `0.0639816363715717` |

---

### Observation 3: Eight `2023 Summer` `Age 1` vs `Age 2` Row Pairs Differing Solely in `Butachlor` (`Column AB`)

In `2023 Summer`, numeric `Butachlor` (`Column AB`) entries appear in `47 / 68` (`69.1%`) `Age 1` rows, compared with `0 / 72` (`0.0%`) `Age 2` rows and `0 / 57` (`0.0%`) `Age 3` rows (all `Age 2` and `Age 3` rows record `'＜MQL'`). Eight `Age 2` rows (`R584:R586` in `Niushan Lake`; `R607:R611` in `West Liangzi Lake`) match `18/18` columns across `J:AA` (`10–13` exact 15-significant-digit numeric values plus identical `'＜MQL'` cells) with `Age 1` rows from the same lake (`R501:R503`; `R518:R521`, `R526`), while carrying distinct `Fish ID` and `RTL` values and recording `'＜MQL'` in `Column AB` where the corresponding `Age 1` rows record numeric `Butachlor` concentrations:

| Age 1 Row & Metadata (`Fish ID`, Site, Sex, `RTL`) | Age 2 Row & Metadata (`Fish ID`, Site, Sex, `RTL`) | Identical Numeric Analytes (`J:AA`) | Raw OOXML `<v>` (`Col J`, Chlorpyrifos) | Raw `Col AB` (`Age 1` Butachlor) | Raw `Col AB` (`Age 2` Butachlor) |
| :--- | :--- | :---: | :--- | :--- | :---: |
| `R501` (`S12306D042`, Niushan Lake, M, `1.30623892444841`) | `R584` (`S32306D015`, Niushan Lake, M, `0.984729870886186`) | `11` | `0.652212257473441` | `0.0589790210086603` | `＜MQL` |
| `R502` (`S12306D046`, Niushan Lake, F, `1.53904327160383`) | `R585` (`S32306D016`, Niushan Lake, F, `0.888675510899074`) | `11` | `0.557414297760804` | `0.0408496579830726` | `＜MQL` |
| `R503` (`S22306D021`, Niushan Lake, M, `1.3314264595992`) | `R586` (`S32306D017`, Niushan Lake, F, `0.995689137241621`) | `12` | `0.927600846002452` | `0.0671679681028984` | `＜MQL` |
| `R518` (`S92306D024`, West Liangzi Lake, M, `0.959621232473771`) | `R607` (`S142306D002`, West Liangzi Lake, M, `0.756502824293366`) | `11` | `3.20057792249975` | `0.046825502403012` | `＜MQL` |
| `R519` (`S92306D028`, West Liangzi Lake, M, `0.992401911050437`) | `R608` (`S142306D003`, West Liangzi Lake, M, `0.706586711472619`) | `10` | `3.34720260309644` | `0.0381651704046218` | `＜MQL` |
| `R520` (`S92306D029`, West Liangzi Lake, F, `0.957719070796351`) | `R609` (`S152306D002`, West Liangzi Lake, F, `0.731789672823175`) | `11` | `4.26165940908786` | `0.0552425141705911` | `＜MQL` |
| `R521` (`S92306D036`, West Liangzi Lake, M, `1.08602404266958`) | `R610` (`S152306D003`, West Liangzi Lake, F, `0.696275101653946`) | `11` | `3.86425971244673` | `0.0609552194055524` | `＜MQL` |
| `R526` (`S112306D005`, West Liangzi Lake, M, `0.981722802927792`) | `R611` (`S152306D005`, West Liangzi Lake, M, `0.617188853772344`) | `13` | `4.20430578962505` | `0.0343298860687345` | `＜MQL` |

---

### Observation 4: Forty-Eight Partial-Column Matches Across `{J, N, O, R}` (`Chlorpyrifos`, `Dichlorvos`, `Acetamiprid`, `Azoxystrobin`)

Forty-eight additional row pairs (`47` unique later rows) share `2–4` verbatim raw OOXML `<v>` numeric strings restricted exclusively to the four non-adjacent columns **`J` (`Chlorpyrifos`)**, **`N` (`Dichlorvos`)**, **`O` (`Acetamiprid`)**, and **`R` (`Azoxystrobin`)**, while differing across all remaining `15` pesticide columns (`K:M`, `P:Q`, `S:AB`). Exact numeric-column combination counts are:
- `['J', 'N', 'O', 'R']`: **`29` pairs**
- `['J', 'R']`: **`9` pairs** (in all `9` pairs, both rows also share `'＜MQL'` in `N` and `O`)
- `['N', 'O', 'R']`: **`4` pairs** (see shared-tail `Col J` table below)
- `['J', 'N']`: **`2` pairs** (`R846`/`R892` and `R892`/`R1095`)
- `['J', 'O', 'R']`: **`2` pairs** (`R248`/`R884` and `R250`/`R1190`, where both rows also share `'＜MQL'` in `N`)
- `['J', 'N', 'R']`: **`1` pair** (`R112`/`R848`, where both rows also share `'＜MQL'` in `O`)
- `['N', 'R']`: **`1` pair** (`R112`/`R1096`, chained with `R848`/`R1096` in Observation 1)

Rows from `2021 Summer Niushan Lake` (`R107:R110`, `R112:R113`, `R115:R123` [i.e., `R107:R123` excluding `R111`, `R114`] and the contiguous block `R237:R254`) match rows across `2021 Winter Niushan Lake` (`R843:R846`, `R848:R849` [i.e., `R843:R849` excluding `R847`], and `R852:R855`), `2021 Winter West Liangzi Lake` (`R871:R884`), `2022 Winter West Liangzi Lake` (`R1018:R1024`), `2023 Autumn West/East Liangzi Lake` (`R1095:R1097`, `R1117:R1123`), and `2023 Winter West/East Liangzi Lake` (`R1169`, `R1190:R1192`, `R1196`). In particular, `Rows 240–246` (`2021 Summer Niushan Lake`) match `{J, N, O, R}` in `Rows 1018–1024` (`2022 Winter West Liangzi Lake`), which in turn match `19/19` columns in `Rows 1117–1123` (`2023 Autumn East Liangzi Lake`, Observation 2).

Furthermore, in all `4` `['N', 'O', 'R']` pairs (`R110`↔`R846`, `R110`↔`R1095`, `R118`↔`R874`, `R119`↔`R875`), the `Column J` (`Chlorpyrifos`) raw `<v>` strings share **`14` identical trailing decimal digits** while differing by an additional leading decimal digit `1` after `0.`:

| Earlier Row & Metadata | Later Row & Metadata | Raw `Col J` (Earlier) | Raw `Col J` (Later) | Identical `Col N` (`Dichlorvos`) | Identical `Col O` (`Acetamiprid`) | Identical `Col R` (`Azoxystrobin`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `R110` (`S22106D001`, 2021 Summer, Niushan Lake, F, Age 1) | `R846` (`S22112D009`, 2021 Winter, Niushan Lake, M, Age 1) | `0.90160657845755` | `0.190160657845755` | `0.132679586240037` | `0.017148079289168` | `0.0885265380255174` |
| `R110` (`S22106D001`, 2021 Summer, Niushan Lake, F, Age 1) | `R1095` (`S152309D003`, 2023 Autumn, West Liangzi Lake, M, Age 3) | `0.90160657845755` | `0.190160657845755` | `0.132679586240037` | `0.017148079289168` | `0.0885265380255174` |
| `R118` (`S32106D015`, 2021 Summer, Niushan Lake, M, Age 1) | `R874` (`S122112D005`, 2021 Winter, West Liangzi Lake, F, Age 3) | `0.76849849308449` | `0.176849849308449` | `0.0668046043397676` | `0.0157215471837643` | `0.0596032785580592` |
| `R119` (`S32106D026`, 2021 Summer, Niushan Lake, F, Age 1) | `R875` (`S132112D001`, 2021 Winter, West Liangzi Lake, F, Age 3) | `0.48020953239945` | `0.148020953239945` | `0.205684541861285` | `0.0292662740439368` | `0.137331405458518` |

*(The full 48-pair coordinate and raw-XML listing is printed by `verify.py`.)*

---

### Observation 5: Quantitative Sensitivity Check on `2023 Autumn` and `2023 Winter` Inter-Lake Summaries

To assess numerical sensitivity, cohort sample sizes (`n`), arithmetic means, standard errors of the mean (`SEM`), and three-lake tie-corrected Kruskal-Wallis tests (`df = 2`, asymptotic $\chi^2_2$ $p$-value) were compared between the published `Field pesticide_ aging data` table and the subset excluding the `78` unique later-row entries identified across Observations 1–4:

| Cohort & Metric | Site | Full Table (`n`, Mean ± SEM) | Excluding `78` Later Rows (`n`, Mean ± SEM) | SEM Ratio (`Full / Subset`) | Inter-Lake Kruskal-Wallis (`df = 2`) |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **2023 Autumn — Chlorpyrifos (`Col J`)** | Niushan Lake | `24`, `0.5066` ± `0.0594` | `23`, `0.5264` ± `0.0585` | `1.016` | Full: `H = 7.5675`, `p = 0.0227` |
| **2023 Autumn — Chlorpyrifos (`Col J`)** | West Liangzi Lake | `24`, `0.3621` ± `0.0586` | `15`, `0.4838` ± `0.0777` | `0.754` | Subset: `H = 1.9850`, `p = 0.3707` |
| **2023 Autumn — Chlorpyrifos (`Col J`)** | East Liangzi Lake | `24`, `0.6124` ± `0.0855` | `15`, `0.7068` ± `0.1250` | `0.684` | — |
| **2023 Autumn — Summed Detected Pesticides (`J:AB`)** | Niushan Lake | `24`, `27.3920` ± `2.9189` | `23`, `28.3344` ± `2.8854` | `1.012` | Full: `H = 6.7861`, `p = 0.0336` |
| **2023 Autumn — Summed Detected Pesticides (`J:AB`)** | West Liangzi Lake | `24`, `17.0214` ± `1.7049` | `15`, `21.6637` ± `1.8277` | `0.933` | Subset: `H = 29.8395`, `p = 3.31e-07` |
| **2023 Autumn — Summed Detected Pesticides (`J:AB`)** | East Liangzi Lake | `24`, `52.8925` ± `10.7373` | `15`, `81.3937` ± `12.1769` | `0.882` | — |
| **2023 Winter — Chlorpyrifos (`Col J`)** | Niushan Lake | `24`, `0.5395` ± `0.0778` | `24`, `0.5395` ± `0.0778` | `1.000` | Full: `H = 2.4426`, `p = 0.2949` |
| **2023 Winter — Chlorpyrifos (`Col J`)** | West Liangzi Lake | `22`, `0.3684` ± `0.0409` | `18`, `0.3572` ± `0.0479` | `0.855` | Subset: `H = 4.3741`, `p = 0.1122` |
| **2023 Winter — Chlorpyrifos (`Col J`)** | East Liangzi Lake | `22`, `0.6390` ± `0.1744` | `18`, `0.7479` ± `0.2052` | `0.850` | — |
| **2023 Winter — Summed Detected Pesticides (`J:AB`)** | Niushan Lake | `24`, `22.0805` ± `2.3786` | `24`, `22.0805` ± `2.3786` | `1.000` | Full: `H = 10.0365`, `p = 0.0066` |
| **2023 Winter — Summed Detected Pesticides (`J:AB`)** | West Liangzi Lake | `24`, `16.1793` ± `1.5770` | `20`, `18.2467` ± `1.4885` | `1.059` | Subset: `H = 16.3693`, `p = 0.0003` |
| **2023 Winter — Summed Detected Pesticides (`J:AB`)** | East Liangzi Lake | `24`, `75.4169` ± `14.2739` | `20`, `88.6782` ± `15.5049` | `0.921` | — |

---

## 3. Plausible Procedural / Benign Explanations

Before drawing conclusions about how these cell correspondences originated, several realistic procedural or technical causes should be considered:

1. **Spreadsheet Copy-Paste, Column-Sorting, or Workbook Assembly Errors:** During manual compilation of multi-year (`2020`–`2023`) chemical-analysis spreadsheets into a single publication workbook, contiguous blocks of rows or selected columns (`J`, `N`, `O`, `R`) can be inadvertently copied, dragged, or misaligned onto adjacent or later-year cohorts. This could plausibly account for verbatim block repetitions such as `Rows 837–850` and `Rows 1018–1028` (Observation 2) or multi-row column subsets (Observation 4), although clarifying how `4` non-adjacent columns (`J`, `N`, `O`, `R`) aligned across multiple cohorts would require checking the intermediate assembly sheets.
2. **Database, LIMS, or Script Join / Key-Mapping Bugs:** Merging biological metadata tables (`Fish ID`, `Year`, `Season`, `Site`, `Sex`, `Age`, `RTL`) with LC-MS/MS concentration exports via script or spreadsheet lookup can assign the same analytical profile to multiple sample IDs if merge keys are reused, unsorted, or fall back to an earlier batch. Similarly, an automated batch-level quantification-limit recoding rule applied to `2023 Summer` `Age 2` records could convert numeric `Butachlor` entries to `'＜MQL'` (Observation 3) if the underlying rows had already been mapped from `Age 1` profiles.
3. **Workbook Template Reuse or Partial Overwriting:** Reusing an earlier year's (`2020`, `2021`, or `2022`) spreadsheet template when entering `2023` field data can leave un-overwritten blocks of earlier pesticide columns alongside newly entered `Fish ID` and `RTL` columns.
4. **Upload of an Intermediate Working Version:** The Dryad archive (`ady4727_Data.xlsx`) may reflect an intermediate working spreadsheet deposited in place of the final reconciled dataset used to produce the published statistical analyses and figures.
5. **Typographical Entry Corrections or Decimal-Shift Formatting Artifacts:** In Observation 1 (`7` pairs) and the `4` `{N, O, R}` pairs in Observation 4 (`R110`/`R846`, `R110`/`R1095`, `R118`/`R874`, `R119`/`R875`), differences confined to leading digits or decimal positions while `12–14` trailing digits remain identical could arise from manual typographical edits (such as correcting a perceived decimal-point or dilution-factor entry) performed on previously copied cells. Access to raw LC-MS/MS instrument export logs would clarify how these specific numeric strings were generated.

---

## 4. Open Technical Questions

The cell-level observations documented in Section 2 raise the following open technical questions that cannot be resolved from the published workbook alone:

1. **Origin of full-profile pairs differing solely in `Chlorpyrifos` (`Column J`):** How the `7` row pairs in `Field pesticide_ aging data` (`J20`/`J561`, `J22`/`J535`, `J23`/`J554`, `J24`/`J556`, `J25`/`J557`, `J847`/`J1076`, and `J848`/`J1096`) came to share `18/18` verbatim non-Chlorpyrifos columns (`K:AB`) while differing in the leading digits or decimal position of `Column J` yet retaining `12–14` identical trailing or contiguous digits remains an open technical question resolvable from raw LC-MS/MS export records.
2. **Origin of exact `19/19` pesticide-profile matches across distinct cohorts:** Whether the `29` row pairs in `Field pesticide_ aging data`—including contiguous blocks `Rows 837–850` (`2021 Winter Niushan Lake`) and `Rows 1018–1028` (`2022 Winter West Liangzi Lake`)—that share `19/19` identical pesticide values (`J:AB`) despite distinct `Fish ID` identifiers and differing `Year`, `Season`, `Site`, `Sex`, and/or `Age` labels reflect a table-compilation, template-reuse, or sample-indexing artifact rather than independent specimen records warrants technical verification.
3. **Origin of `2023 Summer` `Age 1` vs `Age 2` pairs differing solely in `Butachlor` (`Column AB`):** How the `8` row pairs (`Rows 501–503` vs `584–586`; `Rows 518–521, 526` vs `607–611`) came to share `18/18` identical columns across `J:AA` alongside distinct `Fish ID` and `RTL` entries while recording numeric `Butachlor` (`Column AB`) in the `Age 1` rows and `'＜MQL'` in the `Age 2` rows remains an open technical point.
4. **Origin of partial `{J, N, O, R}` column matches across years and lakes:** How `48` row pairs (including `R107:R110`, `R112:R113`, `R115:R123` [excluding `R111`, `R114`] and `R237:R254` from `2021 Summer Niushan Lake`, chained overlaps `Rows 240–246` ↔ `1018–1024` ↔ `1117–1123`, and the `4` `{N, O, R}` pairs `R110`/`R846`, `R110`/`R1095`, `R118`/`R874`, `R119`/`R875` sharing `14` trailing decimal digits in `Column J`) came to share verbatim numeric strings specifically across the four non-adjacent columns `{J, N, O, R}` while differing across the remaining `15` pesticide columns cannot be determined without intermediate compilation files.
5. **Reconciliation with published cohort analyses:** Whether the published `2023 Autumn` and `2023 Winter` inter-lake summaries and statistical tests were computed directly from the deposited Dryad workbook (`ady4727_Data.xlsx`) or from a separate reconciled dataset—and how any updated source tables or raw instrument exports align with the sensitivity values in Observation 5—remains an open point for independent verification.

---

## Reproducibility

All checksums, coordinates, raw OOXML `<v>` strings, counts, and sensitivity statistics reported above can be reproduced independently using Python 3.10+ and `openpyxl` on the unmodified workbook downloaded from Dryad ([`10.5061/dryad.pc866t23m`](https://doi.org/10.5061/dryad.pc866t23m)):

```bash
python verify.py --file ady4727_Data_2.xlsx
```

*(If running on the member extracted directly from the Dryad ZIP archive without renaming, pass `--file ady4727_Data.xlsx`.)*
