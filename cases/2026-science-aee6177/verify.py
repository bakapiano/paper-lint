#!/usr/bin/env python3
"""Standalone public verification script for 10.1126/science.aee6177.

Reads raw OOXML <v> and <f> elements directly from the unmodified public
Zenodo Source Data workbooks (`behavior data-rats.xlsx` and
`whole-cell patch.xlsx`) and recomputes every checksum, cell coordinate,
raw XML string comparison, arithmetic mean comparison, outlier statistic,
and sensitivity test reported in report.en.md and report.zh.md.
"""

from __future__ import annotations

import argparse
import hashlib
import posixpath
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
import openpyxl
from scipy import stats

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

FILE_RATS = "behavior data-rats.xlsx"
FILE_PATCH = "whole-cell patch.xlsx"


def sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def read_xlsx_raw_cells(path: Path) -> tuple[list[tuple[str, str]], dict[str, dict[str, dict[str, str | None]]]]:
    """Extract sheet states and raw OOXML <v>/<f> values from an .xlsx archive."""
    sheet_meta: list[tuple[str, str]] = []
    out: dict[str, dict[str, dict[str, str | None]]] = {}
    with zipfile.ZipFile(path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sst_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sst_root.findall(f"{{{NS_MAIN}}}si"):
                shared_strings.append("".join(t.text or "" for t in si.iter(f"{{{NS_MAIN}}}t")))

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rid_to_target: dict[str, str] = {}
        for rel in rels_root:
            rid = rel.attrib.get("Id")
            target = rel.attrib.get("Target", "")
            if rid and target:
                norm = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
                rid_to_target[rid] = norm

        for sheet_el in wb_root.findall(f".//{{{NS_MAIN}}}sheets/{{{NS_MAIN}}}sheet"):
            name = sheet_el.attrib["name"]
            state = sheet_el.attrib.get("state", "visible")
            rid = sheet_el.attrib.get(f"{{{NS_REL}}}id")
            if not rid or rid not in rid_to_target:
                continue
            ws_path = rid_to_target[rid]
            if ws_path not in zf.namelist():
                continue
            sheet_meta.append((name, state))
            ws_root = ET.fromstring(zf.read(ws_path))
            cells: dict[str, dict[str, str | None]] = {}
            for c in ws_root.findall(f".//{{{NS_MAIN}}}sheetData/{{{NS_MAIN}}}row/{{{NS_MAIN}}}c"):
                ref = c.attrib.get("r")
                if not ref:
                    continue
                ctype = c.attrib.get("t", "n")
                v_el = c.find(f"{{{NS_MAIN}}}v")
                f_el = c.find(f"{{{NS_MAIN}}}f")
                raw_v = v_el.text if v_el is not None else None
                raw_f = f_el.text if f_el is not None else None
                text = raw_v
                if ctype == "s" and raw_v is not None and raw_v.isdigit():
                    idx = int(raw_v)
                    text = shared_strings[idx] if 0 <= idx < len(shared_strings) else raw_v
                elif ctype == "inlineStr":
                    is_el = c.find(f"{{{NS_MAIN}}}is")
                    if is_el is not None:
                        text = "".join(t.text or "" for t in is_el.iter(f"{{{NS_MAIN}}}t"))
                if raw_v is not None or raw_f is not None or text is not None:
                    cells[ref] = {"v": raw_v, "f": raw_f, "t": ctype, "text": text}
            out[name] = cells
    return sheet_meta, out


def mad_modified_z(values: np.ndarray) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    if mad == 0.0:
        return np.where(arr == med, 0.0, np.inf)
    return 0.6745 * (arr - med) / mad


def print_workbook_inventory(path: Path) -> dict[str, dict[str, dict[str, str | None]]]:
    sha, size = sha256_file(path)
    sheet_meta, raw = read_xlsx_raw_cells(path)
    wb = openpyxl.load_workbook(path, data_only=False)
    total_formulas = sum(1 for s in raw.values() for cell in s.values() if cell["f"] is not None)
    print(f"File name   : {path.name}")
    print(f"File size   : {size} bytes")
    print(f"SHA-256     : {sha}")
    print(f"Sheets      : {len(sheet_meta)} (formulas={total_formulas})")
    for name, state in sheet_meta:
        ws = wb[name]
        nf = sum(1 for cell in raw[name].values() if cell["f"] is not None)
        print(f"  - '{name}': state={state}, max_row={ws.max_row}, max_column={ws.max_column}, raw_cells={len(raw[name])}, formulas={nf}")
    wb.close()
    print()
    return raw


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify numerical and structural observations in public Source Data for 10.1126/science.aee6177."
    )
    parser.add_argument(
        "--dir",
        type=Path,
        required=True,
        help="Directory containing unmodified Zenodo files 'behavior data-rats.xlsx' and 'whole-cell patch.xlsx'.",
    )
    args = parser.parse_args()

    rats_path = args.dir / FILE_RATS
    patch_path = args.dir / FILE_PATCH
    for req in (rats_path, patch_path):
        if not req.is_file():
            print(f"ERROR: Required source file not found: {req.name}", file=sys.stderr)
            return 1

    print("=" * 84)
    print("1. PUBLIC FILE PROVENANCE & WORKBOOK DIMENSIONS")
    print("=" * 84)
    print("Article DOI : 10.1126/science.aee6177")
    print("Zenodo DOI  : 10.5281/zenodo.18358465")
    print()
    raw_rats = print_workbook_inventory(rats_path)
    raw_patch = print_workbook_inventory(patch_path)

    # ------------------------------------------------------------------
    # Observation 1: Cross-sheet identical raw XML <v> blocks in vonFrey
    # ------------------------------------------------------------------
    print("=" * 84)
    print("2. OBSERVATION 1: IDENTICAL RAW OOXML <v> BLOCKS (Sham-CCI-vonFrey vs Ibo-Col-vonFrey)")
    print("=" * 84)
    s_sc = raw_rats["Sham-CCI-vonFrey"]
    s_ic = raw_rats["Ibo-Col-vonFrey"]
    blocks = [
        ("Day7 Sham vs Sham-IBO", [f"B{r}" for r in range(2, 9)], [f"C{r}" for r in range(2, 9)]),
        ("Day7 CCI vs CCI-IBO", [f"C{r}" for r in range(2, 9)], [f"D{r}" for r in range(2, 9)]),
        ("Day30 Sham vs Sham-IBO", [f"B{r}" for r in range(11, 15)], [f"C{r}" for r in range(11, 15)]),
        ("Day30 CCI vs CCI-IBO", [f"C{r}" for r in range(11, 16)], [f"D{r}" for r in range(11, 16)]),
    ]
    total_match = 0
    total_cells = 0
    for label, refs_a, refs_b in blocks:
        matched = 0
        print(f"Block: {label} ({refs_a[0]}:{refs_a[-1]} vs {refs_b[0]}:{refs_b[-1]})")
        for ra, rb in zip(refs_a, refs_b):
            va = s_sc[ra]["v"]
            vb = s_ic[rb]["v"]
            eq = va == vb
            if eq:
                matched += 1
            print(f"  Sham-CCI-vonFrey!{ra} = {va!r} | Ibo-Col-vonFrey!{rb} = {vb!r} | exact={eq}")
        print(f"  Block exact raw XML <v> matches: {matched}/{len(refs_a)}")
        total_match += matched
        total_cells += len(refs_a)
    c15_v = s_ic["C15"]["v"]
    b6_v = s_sc["B6"]["v"]
    print(f"Additional cell match: Ibo-Col-vonFrey!C15 = {c15_v!r} vs Sham-CCI-vonFrey!B6 = {b6_v!r} | exact={c15_v == b6_v}")
    print(f"Total paired block exact raw XML <v> matches: {total_match}/{total_cells} (+1 cell C15 == B6)")

    print("Sibling assay exact-value overlap check (Sham-CCI-* vs Ibo-Col-*):")
    for assay in ("LDT", "EPM", "SPT"):
        vals_sc = {cell["v"] for cell in raw_rats[f"Sham-CCI-{assay}"].values() if cell["t"] == "n" and cell["v"] is not None}
        vals_ic = {cell["v"] for cell in raw_rats[f"Ibo-Col-{assay}"].values() if cell["t"] == "n" and cell["v"] is not None}
        print(f"  {assay}: Sham-CCI unique numeric={len(vals_sc)}, Ibo-Col unique numeric={len(vals_ic)}, shared exact={len(vals_sc & vals_ic)}")
    print()

    # ------------------------------------------------------------------
    # Observation 2: Trailing replicate cells equal to arithmetic mean of preceding cells
    # ------------------------------------------------------------------
    print("=" * 84)
    print("3. OBSERVATION 2: TRAILING REPLICATES MATCHING ARITHMETIC MEAN OF PRECEDING CELLS")
    print("=" * 84)
    mean_checks = [
        ("Sham-CCI-vonFrey", "Day7 CCI", [f"C{r}" for r in range(2, 9)], "Ibo-Col-vonFrey!D8"),
        ("Sham-CCI-vonFrey", "Day30 Sham", [f"B{r}" for r in range(11, 15)], "Ibo-Col-vonFrey!C14"),
        ("Sham-CCI-vonFrey", "Day30 CCI", [f"C{r}" for r in range(11, 16)], "Ibo-Col-vonFrey!D15"),
    ]
    for sheet, label, refs, mirror_ref in mean_checks:
        raw_strs = [raw_rats[sheet][r]["v"] for r in refs]
        arr = np.array([float(x) for x in raw_strs], dtype=float)
        sub = arr[:-1]
        tail_val = float(arr[-1])
        mean_sub = float(np.mean(sub))
        diff = abs(tail_val - mean_sub)
        sd_full = float(np.std(arr, ddof=1))
        sd_sub = float(np.std(sub, ddof=1))
        sem_full = sd_full / float(np.sqrt(len(arr)))
        sem_sub = sd_sub / float(np.sqrt(len(sub)))
        sd_ratio = sd_full / sd_sub
        sem_ratio = sem_full / sem_sub
        print(f"  {sheet}!{refs[-1]} (mirrored at {mirror_ref}) [{label}]:")
        print(f"    raw <v>={raw_strs[-1]!r}, preceding n={len(sub)}, mean(preceding)={mean_sub:.8f}, abs_diff={diff:.2e}")
        print(f"    SD full={sd_full:.6f} vs excl={sd_sub:.6f} (ratio={sd_ratio:.4f}, delta={(sd_ratio - 1.0) * 100:.1f}%)")
        print(f"    SEM full={sem_full:.6f} vs excl={sem_sub:.6f} (ratio={sem_ratio:.4f}, delta={(sem_ratio - 1.0) * 100:.1f}%)")

    sc_d30_sham = np.array([float(s_sc[f"B{r}"]["v"]) for r in range(11, 15)], dtype=float)
    sc_d30_cci = np.array([float(s_sc[f"C{r}"]["v"]) for r in range(11, 16)], dtype=float)
    t_vf_full, p_vf_full = stats.ttest_ind(sc_d30_sham, sc_d30_cci, equal_var=False)
    t_vf_excl, p_vf_excl = stats.ttest_ind(sc_d30_sham[:-1], sc_d30_cci[:-1], equal_var=False)
    print(f"  Day30 Sham vs CCI Welch t-test (full n=4 vs 5): t={t_vf_full:.4f}, p={p_vf_full:.2e}")
    print(f"  Day30 Sham vs CCI Welch t-test (excl B14,C15; n=3 vs 4): t={t_vf_excl:.4f}, p={p_vf_excl:.2e}")
    print()

    # ------------------------------------------------------------------
    # Observation 3: Cross-assay identical terminal pair (Sham-CCI-OFT vs Sham-CCI-SPT)
    # ------------------------------------------------------------------
    print("=" * 84)
    print("4. OBSERVATION 3: IDENTICAL TERMINAL PAIR ACROSS ASSAYS (Sham-CCI-OFT vs Sham-CCI-SPT)")
    print("=" * 84)
    s_oft = raw_rats["Sham-CCI-OFT"]
    s_spt = raw_rats["Sham-CCI-SPT"]
    print(f"  Sham-CCI-SPT!C34 = {s_spt['C34']['v']!r} vs Sham-CCI-OFT!C33 = {s_oft['C33']['v']!r} | exact={s_spt['C34']['v'] == s_oft['C33']['v']}")
    print(f"  Sham-CCI-SPT!C35 = {s_spt['C35']['v']!r} vs Sham-CCI-OFT!C34 = {s_oft['C34']['v']!r} | exact={s_spt['C35']['v'] == s_oft['C34']['v']}")
    print("  25 fps (0.04 s) frame-grid check: 71 * 0.04 = 2.84, 56 * 0.04 = 2.24")

    spt_sham = np.array([float(s_spt[f"B{r}"]["v"]) for r in range(26, 30)], dtype=float)
    spt_cci_full = np.array([float(s_spt[f"C{r}"]["v"]) for r in range(26, 36)], dtype=float)
    spt_cci_excl = spt_cci_full[:-2]
    mz = mad_modified_z(spt_cci_full)
    print("  Sham-CCI-SPT Day30 Sham (B26:B29, n=4):", [s_spt[f"B{r}"]["v"] for r in range(26, 30)])
    print("  Sham-CCI-SPT Day30 CCI (C26:C35, n=10):", [s_spt[f"C{r}"]["v"] for r in range(26, 36)])
    print(f"  MAD modified Z-scores within Day30 CCI: C34 (2.84) M_i={mz[8]:.3f}, C35 (2.24) M_i={mz[9]:.3f}")
    print(f"  Day30 Sham (n=4): mean={spt_sham.mean():.4f}, SD={spt_sham.std(ddof=1):.4f}")
    print(f"  Day30 CCI full (n=10): mean={spt_cci_full.mean():.4f}, SD={spt_cci_full.std(ddof=1):.4f}")
    print(f"  Day30 CCI excl C34:C35 (n=8): mean={spt_cci_excl.mean():.4f}, SD={spt_cci_excl.std(ddof=1):.4f}")
    print(f"  Mean shift (excl - full): {spt_cci_excl.mean() - spt_cci_full.mean():+.4f} percentage points")

    tw_f, pw_f = stats.ttest_ind(spt_sham, spt_cci_full, equal_var=False)
    tw_c, pw_c = stats.ttest_ind(spt_sham, spt_cci_excl, equal_var=False)
    ts_f, ps_f = stats.ttest_ind(spt_sham, spt_cci_full, equal_var=True)
    ts_c, ps_c = stats.ttest_ind(spt_sham, spt_cci_excl, equal_var=True)
    u_f, pu_f = stats.mannwhitneyu(spt_sham, spt_cci_full, alternative="two-sided")
    u_c, pu_c = stats.mannwhitneyu(spt_sham, spt_cci_excl, alternative="two-sided")
    print(f"  Welch t-test   : full t={tw_f:.4f}, p={pw_f:.5f} | excl C34:C35 t={tw_c:.4f}, p={pw_c:.5f}")
    print(f"  Student t-test : full t={ts_f:.4f}, p={ps_f:.5f} | excl C34:C35 t={ts_c:.4f}, p={ps_c:.5f}")
    print(f"  Mann-Whitney U : full U={u_f:.1f}, p={pu_f:.5f} | excl C34:C35 U={u_c:.1f}, p={pu_c:.5f}")
    print()

    # ------------------------------------------------------------------
    # Observation 4: Cross-sheet identical 9-cell Sham prefix in whole-cell patch.xlsx
    # ------------------------------------------------------------------
    print("=" * 84)
    print("5. OBSERVATION 4: IDENTICAL 9-CELL SHAM SERIES (whole-cell patch.xlsx)")
    print("=" * 84)
    m_mat = raw_patch["Nestin-mature EI ratio"]
    m_new = raw_patch["Nestin-newborn EI ratio"]
    matched_ei = 0
    for r in range(2, 11):
        va = m_mat[f"B{r}"]["v"]
        vb = m_new[f"B{r}"]["v"]
        eq = va == vb
        if eq:
            matched_ei += 1
        print(f"  Nestin-mature EI ratio!B{r} = {va!r} | Nestin-newborn EI ratio!B{r} = {vb!r} | exact={eq}")
    print(f"  Exact raw XML <v> matches across B2:B10: {matched_ei}/9")

    mat_sham = np.array([float(m_mat[f"B{r}"]["v"]) for r in range(2, 21)], dtype=float)
    new_sham = np.array([float(m_new[f"B{r}"]["v"]) for r in range(2, 11)], dtype=float)
    new_cci = np.array([float(m_new[f"C{r}"]["v"]) for r in range(2, 19)], dtype=float)
    omitted = mat_sham[9:]
    sd_ratio_ei = float(new_sham.std(ddof=1) / mat_sham.std(ddof=1))
    u_om, p_om = stats.mannwhitneyu(new_sham, omitted, alternative="two-sided")
    tn_9, pn_9 = stats.ttest_ind(new_sham, new_cci, equal_var=False)
    tn_19, pn_19 = stats.ttest_ind(mat_sham, new_cci, equal_var=False)
    print(f"  B2:B10 (n=9)  : mean={new_sham.mean():.6f}, SD={new_sham.std(ddof=1):.6f}, max={new_sham.max():.6f}")
    print(f"  B11:B20 (n=10): mean={omitted.mean():.6f}, SD={omitted.std(ddof=1):.6f}, max={omitted.max():.6f}")
    print(f"  B2:B20 (n=19) : mean={mat_sham.mean():.6f}, SD={mat_sham.std(ddof=1):.6f}, max={mat_sham.max():.6f}")
    print(f"  SD ratio (n=9 / n=19): {sd_ratio_ei:.4f}")
    print(f"  Two-sided Mann-Whitney U (B2:B10 vs B11:B20): U={u_om:.1f}, p={p_om:.4f}")
    print(f"  Newborn Sham (n=9) vs CCI (n=17) Welch t-test : t={tn_9:.4f}, p={pn_9:.5f}")
    print(f"  Full Sham (n=19) vs CCI (n=17) Welch t-test   : t={tn_19:.4f}, p={pn_19:.5f}")
    print()

    # ------------------------------------------------------------------
    # Observation 5: Localized exact cell-pair repetitions in LDT and NOR
    # ------------------------------------------------------------------
    print("=" * 84)
    print("6. OBSERVATION 5: LOCALIZED EXACT REPETITIONS (Sham-CCI-LDT, Sham-CCI-NOR, Ibo-Col-LDT)")
    print("=" * 84)
    s_ldt = raw_rats["Sham-CCI-LDT"]
    s_nor = raw_rats["Sham-CCI-NOR"]
    s_ic_ldt = raw_rats["Ibo-Col-LDT"]
    print(
        f"  Sham-CCI-LDT Day30 CCI (C29={s_ldt['C29']['v']!r}, C30={s_ldt['C30']['v']!r}) vs "
        f"Day100 CCI (C41={s_ldt['C41']['v']!r}, C42={s_ldt['C42']['v']!r}) | "
        f"exact={(s_ldt['C29']['v'], s_ldt['C30']['v']) == (s_ldt['C41']['v'], s_ldt['C42']['v'])}"
    )
    ldt_s100 = np.array([float(s_ldt[f"B{r}"]["v"]) for r in range(33, 39)], dtype=float)
    ldt_c100_full = np.array([float(s_ldt[f"C{r}"]["v"]) for r in range(33, 43)], dtype=float)
    ldt_c100_dedup = ldt_c100_full[:-2]
    tl_f, pl_f = stats.ttest_ind(ldt_s100, ldt_c100_full, equal_var=False)
    tl_c, pl_c = stats.ttest_ind(ldt_s100, ldt_c100_dedup, equal_var=False)
    print(f"    Day100 LDT Welch t-test: full (n=6 vs 10) t={tl_f:.4f}, p={pl_f:.5f} | excl C41:C42 (n=6 vs 8) t={tl_c:.4f}, p={pl_c:.5f}")

    print(
        f"  Sham-CCI-NOR Day30 CCI row 26 (D26={s_nor['D26']['v']!r}, E26={s_nor['E26']['v']!r}) vs "
        f"row 28 (D28={s_nor['D28']['v']!r}, E28={s_nor['E28']['v']!r}) | "
        f"exact={(s_nor['D26']['v'], s_nor['E26']['v']) == (s_nor['D28']['v'], s_nor['E28']['v'])}"
    )
    o1 = np.array([float(s_nor[f"D{r}"]["v"]) for r in range(23, 31)], dtype=float)
    o2 = np.array([float(s_nor[f"E{r}"]["v"]) for r in range(23, 31)], dtype=float)
    tnor_f, pnor_f = stats.ttest_rel(o1, o2)
    tnor_c, pnor_c = stats.ttest_rel(np.delete(o1, 5), np.delete(o2, 5))
    print(f"    Day30 NOR paired t-test: full (n=8) t={tnor_f:.4f}, p={pnor_f:.5f} | excl row 28 (n=7) t={tnor_c:.4f}, p={pnor_c:.5f}")

    print(
        f"  Ibo-Col-LDT Day30 Sham-IBO (C13={s_ic_ldt['C13']['v']!r}) vs "
        f"Sham-Col (E13={s_ic_ldt['E13']['v']!r}) | exact={s_ic_ldt['C13']['v'] == s_ic_ldt['E13']['v']}"
    )
    print()
    print("VERIFICATION COMPLETED SUCCESSFULLY (EXIT 0).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
