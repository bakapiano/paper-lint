# paper-lint — Public Technical Notes (`cases/`)

[← Project Home](../README.md) | **English** | [中文](README.zh.md)

Reproducible, standalone verification notes for numerical and structural observations in publicly downloadable scientific Source Data spreadsheets.

> **Scope & Neutrality Notice — Signal, Not Verdict:** Every note in this repository documents deterministic, independently reproducible numerical or structural observations derived exclusively from publicly downloadable Source Data files (`.xlsx` / `.csv`). Each observation is a technical signal recorded for open scientific verification only, accompanied by plausible procedural or workflow explanations and impersonal open technical questions. This repository makes no claim regarding motives, authorship actions, or editorial outcomes.

---

## Batch 1 Overview

- **Scope:** `11` `C4 · Tier 1A` publicly verifiable Source Data notes (`6` *Science*, `4` *Nature*, `1` *Cell*; 2026 publications).
- **Cryptographic Provenance:** `23` publicly downloadable publisher and repository files (`Dryad`, `Zenodo`, `Springer Nature ESM`, `Elsevier Supplemental Data`), each indexed by exact filename, byte size, public URL, and `SHA-256` checksum in `provenance.json`.
- **Standalone Verification:** `11 / 11` independent `verify.py` scripts execute cleanly with exit code `0` using only Python standard library modules plus `openpyxl`, `numpy`, and `scipy`, matching each checked-in `verify_output.txt` bit-for-bit.
- **No Third-Party Redistribution:** Raw publisher spreadsheets (`.xlsx`, `.csv`, `.zip`, `.pdf`) are not redistributed in this repository; independent verification runs directly against unmodified files downloaded from the official links in `provenance.json`.

---

## Master Case Index

Each case directory under `cases/<case_id>/` contains exactly five files: `provenance.json`, `report.en.md`, `report.zh.md`, `verify.py`, and `verify_output.txt`. Bibliographic details reside neutrally inside each case report.

| Case | Journal (Date) | DOI | Signal Type | Verifiable Numerical Observation Summary | Artifacts | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| `2026-science-ady4727` | *Science* (2026-01-15) | [`10.1126/science.ady4727`](https://doi.org/10.1126/science.ady4727) | Cross-cohort raw-XML matches & shared decimal tails | `92` row pairs (`78` unique later rows) share `>= 2` verbatim OOXML `<v>` pesticide values across `19` columns (`J:AB`): `7` full-profile pairs differ solely in `Chlorpyrifos` (`Col J`) while preserving `12–14` trailing/contiguous digits, `29` exact `19/19` profile matches, `8` `Butachlor`-only (`Col AB`) pairs, and `48` partial `{J, N, O, R}` matches. | [EN](2026-science-ady4727/report.en.md) · [ZH](2026-science-ady4727/report.zh.md) · [verify.py](2026-science-ady4727/verify.py) · [output](2026-science-ady4727/verify_output.txt) | `Open Note` |
| `2026-science-aee6177` | *Science* (2026-03-19) | [`10.1126/science.aee6177`](https://doi.org/10.1126/science.aee6177) | Cross-assay raw-XML block matches & mean-matching trailing cells | All `23 / 23` cells across four Day 7 and Day 30 blocks in `Sham-CCI-vonFrey` match `Ibo-Col-vonFrey` verbatim; `9 / 9` `Sham` cells match across `Nestin-mature EI ratio` and `Nestin-newborn EI ratio`; trailing replicate cells match the arithmetic mean of preceding cells in `behavior data-rats.xlsx`. | [EN](2026-science-aee6177/report.en.md) · [ZH](2026-science-aee6177/report.zh.md) · [verify.py](2026-science-aee6177/verify.py) · [output](2026-science-aee6177/verify_output.txt) | `Open Note` |
| `2026-science-adz2894` | *Science* (2026-04-02) | [`10.1126/science.adz2894`](https://doi.org/10.1126/science.adz2894) | Index-adjacent trial correlation & effective sample-size decay | In `Data_S2.csv` (`20` subjects × `200` training trials), index-adjacent subject pairs (`d = 1`, `n = 19`) show mean trial-by-trial choice agreement `0.7592` (`r = +0.5034`), persisting in early near-chance trials (`t = 1..60`, agreement `0.7193`) and decaying monotonically with index distance `d`, yielding `N_eff = 5.65 / 20`; `3 / 20` subjects differ in landing counts between `Data_S1` and `Data_S3`. | [EN](2026-science-adz2894/report.en.md) · [ZH](2026-science-adz2894/report.zh.md) · [verify.py](2026-science-adz2894/verify.py) · [output](2026-science-adz2894/verify_output.txt) | `Open Note` |
| `2026-science-aef1620` | *Science* (2026-05-14) | [`10.1126/science.aef1620`](https://doi.org/10.1126/science.aef1620) | Identical timestamp grids & high-frequency curve rescaling | Four multi-temperature stability sheets (~30, 65, 85, 100 °C) share identical non-uniform `Time (h)` grids; normalized PCE trajectories show high first-/second-difference tracking (`r = 0.881596` at lag `0` for `Fig. 4D` vs `Fig. S35A` `Cs8`; `r = 0.970688` at lag `+1` for `Fig. S35A` `Cs8` vs `Cs12` with power-law exponent `92.5008`), shifting `Cs8` Arrhenius `AF` by `-35.5%` when excluding 30 °C. | [EN](2026-science-aef1620/report.en.md) · [ZH](2026-science-aef1620/report.zh.md) · [verify.py](2026-science-aef1620/verify.py) · [output](2026-science-aef1620/verify_output.txt) | `Open Note` |
| `2026-science-aee6277` | *Science* (2026-07-02) | [`10.1126/science.aee6277`](https://doi.org/10.1126/science.aee6277) | Piecewise constant-sum reflection & cross-file column propagation | Across all `997` numeric rows (`42` segments) of `Fig3D.xlsx`, `Col B + Col C = C_seg` holds to `max residual = 1.137e-13` (`r = -1.000000000000000` in `40 / 40` segments with `>= 3` points), with positive-drift `Col C` (`Δt`) raw OOXML `<v>` strings propagating verbatim into `Fig3E.xlsx` `Col B` (`Conductance(μS)`). | [EN](2026-science-aee6277/report.en.md) · [ZH](2026-science-aee6277/report.zh.md) · [verify.py](2026-science-aee6277/verify.py) · [output](2026-science-aee6277/verify_output.txt) | `Open Note` |
| `2026-science-aeh3697` | *Science* (2026-09-10) | [`10.1126/science.aeh3697`](https://doi.org/10.1126/science.aeh3697) | Opposite-direction constant & piecewise scaling between main and SI | Comparing `Fig. 2` (`Fig. 2D`, `201 / 201` rows) against `SI` (`S10`), voltage matches identically while OFF current scales by `0.1×` and ON current scales by `5.0×` (amplifying ON/OFF ratio by `50.00×`, median `6.6610e+04` → `3.3305e+06`); `Fig. 2E` vs `SI S10` shows piecewise `0.1×` OFF / `8.0×` ON scaling, alongside synchronized tail-block repetitions in `SI S11`. | [EN](2026-science-aeh3697/report.en.md) · [ZH](2026-science-aeh3697/report.zh.md) · [verify.py](2026-science-aeh3697/verify.py) · [output](2026-science-aeh3697/verify_output.txt) | `Open Note` |
| `2026-nature-10164-9` | *Nature* (2026-02-25) | [`10.1038/s41586-026-10164-9`](https://doi.org/10.1038/s41586-026-10164-9) | Contiguous raw-XML segment matches & near-integer pulse amplitudes | In `MOESM13`, `14` contiguous segments in `Fig. 3b` match `Fig. 3a` verbatim (`405 / 442` OFF baseline rows from `Dry`; `436 / 715` ON plateau rows from `Fully wet`), alongside verbatim tail repetitions in `Fig. 3e`; in `MOESM14` `Fig. 4e`, all `33 / 33` large pulses (`|V| > 0.5 mV`) in `V3`–`V9` fall within `±0.097517 mV` of exact integers; `MOESM12` exhibits histogram deficits and shared-tail replicates. | [EN](2026-nature-10164-9/report.en.md) · [ZH](2026-nature-10164-9/report.zh.md) · [verify.py](2026-nature-10164-9/verify.py) · [output](2026-nature-10164-9/verify_output.txt) | `Open Note` |
| `2026-nature-10392-z` | *Nature* (2026-04-15) | [`10.1038/s41586-026-10392-z`](https://doi.org/10.1038/s41586-026-10392-z) | Zero-lag high-frequency tracking & symmetric filter coupling | Across `55,566` overlapping points in `Fig. 3j` (`B4:C55569`), `Assembled` and `Spin-coated` luminance traces exhibit strict zero-lag first-difference correlation `r(diff(ln ya), diff(ys)) = 0.981336` (`R^2 = 0.963021`), `68.9%` exact zero-lag local peak alignment (`1647 / 2389`), and `R^2 = 0.995914` reconstruction via a symmetric `11`-tap FIR filter. | [EN](2026-nature-10392-z/report.en.md) · [ZH](2026-nature-10392-z/report.zh.md) · [verify.py](2026-nature-10392-z/verify.py) · [output](2026-nature-10392-z/verify_output.txt) | `Open Note` |
| `2026-nature-10869-x` | *Nature* (2026-07-13) | [`10.1038/s41586-026-10869-x`](https://doi.org/10.1038/s41586-026-10869-x) | Coupled exact multi-factor scaling & divisibility grid signature | While `Target` (`562` rows) in `Fig.3f` lies strictly on a `5`-decimal grid with unit GCDs, all `168 / 168` rows of `Control` (`H3:K170`) satisfy exact coupled scaling from `5`-decimal pre-images: `Voc × 1.04` (`168 / 168` divisible by `104`), `FF × 1.10` (`168 / 168` divisible by `11`), `Jsc × (1.27 / 1.144)`, and `PCE × 1.27` (`max residual <= 9.313e-10`). | [EN](2026-nature-10869-x/report.en.md) · [ZH](2026-nature-10869-x/report.zh.md) · [verify.py](2026-nature-10869-x/verify.py) · [output](2026-nature-10869-x/verify_output.txt) | `Open Note` |
| `2026-nature-11123-0` | *Nature* (2026-09-16) | [`10.1038/s41586-026-11123-0`](https://doi.org/10.1038/s41586-026-11123-0) | Integer-shifted replicates preserving 15-digit IEEE-754 decimal tails | In `MOESM7` `Figure 4e` (`Col-0 H3K27me3`), pairs `B7`/`B9` (`-2`) and `B8`/`B10` (`-7`) preserve `15` identical raw IEEE-754 decimal digits; across `MOESM12` (`Extended Data Fig. 10`) and `MOESM7` (`Figure 4u`/`4v`), `22 / 22` ChIP-qPCR replicates match verbatim while sibling replicates differ by exact integers (`+40`, `+20`, `-20`, `-10`) with preserved decimal tails. | [EN](2026-nature-11123-0/report.en.md) · [ZH](2026-nature-11123-0/report.zh.md) · [verify.py](2026-nature-11123-0/verify.py) · [output](2026-nature-11123-0/verify_output.txt) | `Open Note` |
| `2026-cell-2026-08-050` | *Cell* (2026-09) | [`10.1016/j.cell.2026.08.050`](https://doi.org/10.1016/j.cell.2026.08.050) | Verbatim multi-hundred-scan GC-MS chromatograms & replicate overlaps | In `mmc3.xlsx` `Figure 3`, all `453 / 453` GC-MS scans match verbatim between Panel E and Panel I, and `408 / 412` consecutive scans match Panel K before diverging in the terminal `4` scans; multi-hundred-scan chromatograms match across `Figure 1`, `Figure 3`, and `Figure S3`, alongside `8 / 8` identical egg-preference values with `3 / 8` differing egg-pod pairs and a `19 / 19` identical column in `Figure 4` Panel B. | [EN](2026-cell-2026-08-050/report.en.md) · [ZH](2026-cell-2026-08-050/report.zh.md) · [verify.py](2026-cell-2026-08-050/verify.py) · [output](2026-cell-2026-08-050/verify_output.txt) | `Open Note` |

---

## Independent Reproduction (2 Steps)

Any reader can reproduce every SHA-256 checksum, raw OOXML `<v>` string, cell coordinate, and statistical metric directly on the unmodified public files:

1. **Install minimal dependencies (Python 3.10+, see [`../requirements.txt`](../requirements.txt)):**
   ```bash
   # Run from repository root (or use `pip install -r ../requirements.txt` from inside cases/)
   pip install -r requirements.txt
   ```
2. **Download the unmodified public Source Data listed in `cases/<case_id>/provenance.json` and run `verify.py` (from repository root):**
   ```bash
   # Single-file case (from repository root; example: 2026-science-ady4727)
   python cases/2026-science-ady4727/verify.py --file path/to/ady4727_Data_2.xlsx

   # Multi-file case (from repository root; example: 2026-nature-10164-9)
   python cases/2026-nature-10164-9/verify.py --dir path/to/downloaded_source_data/
   ```
   Confirm that the printed `SHA-256` checksum(s) match `cases/<case_id>/provenance.json` and that stdout matches `cases/<case_id>/verify_output.txt`.

---

## Status Lifecycle & Factual Updates

| Status | Meaning |
| :--- | :--- |
| `Open Note` | Deterministic numerical or structural observation documented from the currently published Source Data archive; no linked upstream update or published correction recorded yet. |
| `Upstream Updated` | The publisher or data repository has replaced or amended the public Source Data file(s) with a new `SHA-256` checksum; a re-verification note is appended. |
| `Correction Published` | An official journal Correction, Addendum, or Editorial Note addressing the referenced Source Data has been published and linked. |
| `Clarified` | Public technical documentation, raw instrument exports, or data-processing scripts resolve the documented cell-level observation. |

**Factual Update Channel:** To record an upstream dataset revision, link an official publisher correction, or report a technical erratum in any verification script or report, open a GitHub Issue or Pull Request citing the `case_id`, article DOI, official public URL, and exact `SHA-256` checksum of the referenced file(s).
