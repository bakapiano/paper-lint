#!/usr/bin/env python3
"""Standalone public verification script for 10.1126/science.aef1620.

Reads raw OOXML <v> and <f> elements directly from the unmodified public
Zenodo Source Data workbooks (`Fig4.xlsx`, `FigS35.xlsx`, and `FigS36.xlsx`)
and recomputes every checksum, timestamp comparison, first/second-difference
correlation, power-law rescaling fit, same-run lag-0 comparison, and
Arrhenius sensitivity metric reported in report.en.md and report.zh.md.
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
from scipy.stats import binomtest, pearsonr, spearmanr

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

FILE_FIG4 = "Fig4.xlsx"
FILE_FIGS35 = "FigS35.xlsx"
FILE_FIGS36 = "FigS36.xlsx"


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


def col_float_array(sheet_cells: dict[str, dict[str, str | None]], col: str, r_start: int, r_end: int) -> np.ndarray:
    return np.array([float(sheet_cells[f"{col}{r}"]["v"]) for r in range(r_start, r_end + 1)], dtype=float)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify numerical and structural observations in public Source Data for 10.1126/science.aef1620."
    )
    parser.add_argument(
        "--dir",
        type=Path,
        required=True,
        help="Directory containing unmodified Zenodo files 'Fig4.xlsx', 'FigS35.xlsx', and 'FigS36.xlsx'.",
    )
    args = parser.parse_args()

    p_fig4 = args.dir / FILE_FIG4
    p_s35 = args.dir / FILE_FIGS35
    p_s36 = args.dir / FILE_FIGS36
    for req in (p_fig4, p_s35, p_s36):
        if not req.is_file():
            print(f"ERROR: Required source file not found: {req.name}", file=sys.stderr)
            return 1

    print("=" * 84)
    print("1. PUBLIC FILE PROVENANCE & WORKBOOK DIMENSIONS")
    print("=" * 84)
    print("Article DOI : 10.1126/science.aef1620")
    print("Zenodo DOI  : 10.5281/zenodo.18739088")
    print()
    raw_f4 = print_workbook_inventory(p_fig4)
    raw_s35 = print_workbook_inventory(p_s35)
    raw_s36 = print_workbook_inventory(p_s36)

    s_4d = raw_f4["Fig. 4D"]
    s_35a = raw_s35["Fig. S35A"]
    s_35b = raw_s35["Fig. S35B"]
    s_35c = raw_s35["Fig. S35C"]
    s_4f = raw_f4["Fig. 4F"]
    s_36 = raw_s36["Fig. S36"]

    # ------------------------------------------------------------------
    # Observation 1: Identical non-uniform Time (h) column across 4 temperature sheets
    # ------------------------------------------------------------------
    print("=" * 84)
    print("2. OBSERVATION 1: IDENTICAL NON-UNIFORM Time (h) COLUMN ACROSS 4 TEMPERATURE SHEETS")
    print("=" * 84)
    t_4d = col_float_array(s_4d, "A", 2, 102)
    t_lin_resid = float(np.max(np.abs(t_4d - np.linspace(0.0, t_4d[-1], len(t_4d)))))
    print(f"  Sample raw <v> timestamps in Fig. 4D!A2:A102: A2={s_4d['A2']['v']!r}, A3={s_4d['A3']['v']!r}, A4={s_4d['A4']['v']!r}, A5={s_4d['A5']['v']!r}, A102={s_4d['A102']['v']!r}")
    print(f"  Max deviation from linear spacing across 101 points: {t_lin_resid:.5f} h")
    for sname, sdict in (("Fig. S35A", s_35a), ("Fig. S35B", s_35b), ("Fig. S35C", s_35c)):
        exact_t = sum(1 for r in range(2, 103) if s_4d[f"A{r}"]["v"] == sdict[f"A{r}"]["v"])
        max_diff = float(np.max(np.abs(t_4d - col_float_array(sdict, "A", 2, 102))))
        print(f"  Fig. 4D!A2:A102 vs {sname}!A2:A102: raw XML <v> exact={exact_t}/101, max_abs_diff={max_diff:.1f} h")
    print()

    # ------------------------------------------------------------------
    # Observation 2: Difference-series correlations & power-law rescaling across 3 curves
    # ------------------------------------------------------------------
    print("=" * 84)
    print("3. OBSERVATION 2: HIGH-FREQUENCY FLUCTUATION CORRELATIONS ACROSS 3 STABILITY CURVES")
    print("=" * 84)
    c4d_cs4 = col_float_array(s_4d, "B", 2, 102)
    c4d_cs8 = col_float_array(s_4d, "C", 2, 102)
    c4d_cs12 = col_float_array(s_4d, "D", 2, 102)
    c35a_cs4 = col_float_array(s_35a, "B", 2, 102)
    c35a_cs8 = col_float_array(s_35a, "C", 2, 102)
    c35a_cs12 = col_float_array(s_35a, "D", 2, 102)

    print("  Representative raw <v> values (initial & final rows):")
    for r in (2, 3, 4, 5, 101, 102):
        print(
            f"    Row {r:3d} (t={s_4d[f'A{r}']['v']}): "
            f"Fig. 4D!C{r}={s_4d[f'C{r}']['v']!r} | "
            f"Fig. S35A!C{r}={s_35a[f'C{r}']['v']!r} | "
            f"Fig. S35A!D{r}={s_35a[f'D{r}']['v']!r}"
        )

    drop_4d_cs8 = (1.0 - c4d_cs8[-1]) * 100.0
    drop_35a_cs8 = (1.0 - c35a_cs8[-1]) * 100.0
    drop_35a_cs12 = (1.0 - c35a_cs12[-1]) * 100.0
    print(f"  Total relative drop from 1.0 to Row 102: Fig. S35A Cs8={drop_35a_cs8:.3f}%, Fig. 4D Cs8={drop_4d_cs8:.2f}%, Fig. S35A Cs12={drop_35a_cs12:.2f}%")
    print(f"  Initial step in Fig. S35A Cs12: D2={s_35a['D2']['v']!r} -> D3={s_35a['D3']['v']!r} at t={s_35a['A3']['v']} h")
    print()

    triad_pairs = [
        ("Fig. 4D!C2:C102 (Cs8, ~100C) vs Fig. S35A!C2:C102 (Cs8, ~30C) [lag 0, n=101]", c4d_cs8, c35a_cs8),
        ("Fig. S35A!C2:C101 (Cs8, ~30C) vs Fig. S35A!D3:D102 (Cs12, ~30C) [lag +1, n=100]", c35a_cs8[:-1], c35a_cs12[1:]),
        ("Fig. 4D!C2:C101 (Cs8, ~100C) vs Fig. S35A!D3:D102 (Cs12, ~30C) [lag +1, n=100]", c4d_cs8[:-1], c35a_cs12[1:]),
    ]
    for label, a, b in triad_pairs:
        d1a, d1b = np.diff(a), np.diff(b)
        d2a, d2b = np.diff(a, 2), np.diff(b, 2)
        r1, p1 = pearsonr(d1a, d1b)
        rho1, prho1 = spearmanr(d1a, d1b)
        r2, p2 = pearsonr(d2a, d2b)
        rho2, prho2 = spearmanr(d2a, d2b)
        nz = (np.abs(d2a) > 1e-12) & (np.abs(d2b) > 1e-12)
        agree = int(np.sum(np.sign(d2a[nz]) == np.sign(d2b[nz])))
        tot = int(np.sum(nz))
        pb = float(binomtest(agree, tot, 0.5).pvalue)
        top5 = np.argsort(-np.abs(d2a))[:5]
        mask = np.ones(len(d2a), dtype=bool)
        mask[top5] = False
        r2_no5, p2_no5 = pearsonr(d2a[mask], d2b[mask])
        print(f"  Pair: {label}")
        print(f"    1st-diff: Pearson r={r1:.6f} (p={p1:.2e}), Spearman rho={rho1:.6f} (p={prho1:.2e})")
        print(f"    2nd-diff: Pearson r={r2:.6f} (p={p2:.2e}), Spearman rho={rho2:.6f} (p={prho2:.2e})")
        print(f"    2nd-diff sign agreement: {agree}/{tot} ({agree / tot:.2%}, exact binomial p={pb:.2e})")
        print(f"    2nd-diff excl. top 5 spikes: Pearson r={r2_no5:.6f} (p={p2_no5:.2e})")

    # Power-law relationship between Fig. S35A Cs8[i] and Cs12[i+1]
    m_pow = np.polyfit(np.log(c35a_cs8[:-1]), np.log(c35a_cs12[1:]), 1)
    z_pred = np.exp(m_pow[1]) * (c35a_cs8[:-1] ** m_pow[0])
    rmse_z = float(np.sqrt(np.mean((c35a_cs12[1:] - z_pred) ** 2)))
    m_pow_inv = np.polyfit(np.log(c35a_cs12[1:]), np.log(c35a_cs8[:-1]), 1)
    y_pred = np.exp(m_pow_inv[1]) * (c35a_cs12[1:] ** m_pow_inv[0])
    rmse_y = float(np.sqrt(np.mean((c35a_cs8[:-1] - y_pred) ** 2)))
    print(f"  Power-law fit: S35A_Cs12[i+1] = {np.exp(m_pow[1]):.6f} * S35A_Cs8[i]^{m_pow[0]:.4f} (RMSE={rmse_z:.6f})")
    print(f"  Inverse fit  : S35A_Cs8[i] = {np.exp(m_pow_inv[1]):.6f} * S35A_Cs12[i+1]^{m_pow_inv[0]:.6f} (RMSE={rmse_y:.6f})")
    print()

    print("  Same-run lag-0 comparison pairs (sibling columns within Fig. S35A and Fig. 4D):")
    for label, a, b in (
        ("Fig. S35A Cs4 vs Cs8 (lag 0)", c35a_cs4, c35a_cs8),
        ("Fig. S35A Cs4 vs Cs12 (lag 0)", c35a_cs4, c35a_cs12),
        ("Fig. S35A Cs8 vs Cs12 (lag 0)", c35a_cs8, c35a_cs12),
        ("Fig. 4D Cs4 vs Cs8 (lag 0)", c4d_cs4, c4d_cs8),
        ("Fig. 4D Cs8 vs Cs12 (lag 0)", c4d_cs8, c4d_cs12),
    ):
        r1, p1 = pearsonr(np.diff(a), np.diff(b))
        r2, p2 = pearsonr(np.diff(a, 2), np.diff(b, 2))
        print(f"    {label:34s}: r_d1={r1:+.5f} (p={p1:.2e}), r_d2={r2:+.5f} (p={p2:.2e})")
    print()

    # ------------------------------------------------------------------
    # Observation 3: Lag-0 difference correlations within Fig. S35C (~85 C)
    # ------------------------------------------------------------------
    print("=" * 84)
    print("4. OBSERVATION 3: SAME-SHEET LAG-0 DIFFERENCE CORRELATIONS WITHIN Fig. S35C (~85 C)")
    print("=" * 84)
    c35c_cs4 = col_float_array(s_35c, "B", 2, 102)
    c35c_cs8 = col_float_array(s_35c, "C", 2, 102)
    c35c_cs12 = col_float_array(s_35c, "D", 2, 102)
    for label, a, b in (
        ("Fig. S35C Cs4 (B2:B102) vs Cs8 (C2:C102)", c35c_cs4, c35c_cs8),
        ("Fig. S35C Cs4 (B2:B102) vs Cs12 (D2:D102)", c35c_cs4, c35c_cs12),
    ):
        r1, p1 = pearsonr(np.diff(a), np.diff(b))
        r2, p2 = pearsonr(np.diff(a, 2), np.diff(b, 2))
        print(f"  {label}: r_d1={r1:+.5f} (p={p1:.2e}), r_d2={r2:+.5f} (p={p2:.2e})")
    print()

    # ------------------------------------------------------------------
    # Observation 4: Sensitivity of Arrhenius Ea and Acceleration Factor (Fig. 4F & Fig. S36)
    # ------------------------------------------------------------------
    print("=" * 84)
    print("5. OBSERVATION 4: ARRHENIUS ACTIVATION ENERGY & ACCELERATION FACTOR SENSITIVITY")
    print("=" * 84)
    x_inv = col_float_array(s_4f, "A", 2, 5)
    k_b = 8.617333262e-5
    temps_c = [1.0 / (k_b * v) - 273.15 for v in x_inv]
    print("  Fig. 4F raw <v> rows (A2:G5):")
    for r in range(2, 6):
        print(
            f"    Row {r} (~{temps_c[r - 2]:.2f} C): 1/kBT={s_4f[f'A{r}']['v']}, "
            f"Cs4={s_4f[f'B{r}']['v']} (+/-{s_4f[f'C{r}']['v']}), "
            f"Cs8={s_4f[f'D{r}']['v']} (+/-{s_4f[f'E{r}']['v']}), "
            f"Cs12={s_4f[f'F{r}']['v']} (+/-{s_4f[f'G{r}']['v']})"
        )
    print("  Fig. S36 Row 5 (~100 C) reported ln(AF) values:")
    print(
        f"    Cs4: ln(AF)={s_36['B5']['v']} (AF={np.exp(float(s_36['B5']['v'])):.2f}x) | "
        f"Cs8: ln(AF)={s_36['C5']['v']} (AF={np.exp(float(s_36['C5']['v'])):.2f}x) | "
        f"Cs12: ln(AF)={s_36['D5']['v']} (AF={np.exp(float(s_36['D5']['v'])):.2f}x)"
    )

    dx = float(x_inv[0] - x_inv[-1])
    ea_map_4: dict[str, float] = {}
    ea_map_3: dict[str, float] = {}
    for lbl, col in (("Cs4", "B"), ("Cs8", "D"), ("Cs12", "F")):
        y_lnk = col_float_array(s_4f, col, 2, 5)
        ea_4 = float(np.polyfit(x_inv, y_lnk, 1)[0])
        r2_4 = float(np.corrcoef(x_inv, y_lnk)[0, 1] ** 2)
        ea_3 = float(np.polyfit(x_inv[1:], y_lnk[1:], 1)[0])
        r2_3 = float(np.corrcoef(x_inv[1:], y_lnk[1:])[0, 1] ** 2)
        af_4 = float(np.exp(ea_4 * dx))
        af_3 = float(np.exp(ea_3 * dx))
        pct = (af_3 / af_4 - 1.0) * 100.0
        ea_map_4[lbl] = ea_4
        ea_map_3[lbl] = ea_3
        print(
            f"  {lbl:4s}: 4-pt Ea={ea_4:.4f} eV (R2={r2_4:.4f}, AF={af_4:.2f}x) | "
            f"excl. 30C (Row 2) Ea={ea_3:.4f} eV (R2={r2_3:.4f}, AF={af_3:.2f}x, delta_AF={pct:+.1f}%)"
        )
    print(
        f"  Ea difference (Cs8 - Cs4): 4-pt={ea_map_4['Cs8'] - ea_map_4['Cs4']:.4f} eV -> excl. 30C={ea_map_3['Cs8'] - ea_map_3['Cs4']:.4f} eV"
    )
    print(
        f"  Ea difference (Cs8 - Cs12): 4-pt={ea_map_4['Cs8'] - ea_map_4['Cs12']:.4f} eV -> excl. 30C={ea_map_3['Cs8'] - ea_map_3['Cs12']:.4f} eV"
    )

    k_s35a_cs8 = float(-np.polyfit(t_4d, np.log(c35a_cs8), 1)[0])
    k_4d_cs8 = float(-np.polyfit(t_4d, np.log(c4d_cs8), 1)[0])
    k_s35a_cs12 = float(-np.polyfit(t_4d, np.log(c35a_cs12), 1)[0])
    print(
        f"  Exponential-fit extrapolated T80 and -ln(k): "
        f"Fig. S35A Cs8 (~30C): T80={-np.log(0.8) / k_s35a_cs8:,.0f} h (-ln k={-np.log(k_s35a_cs8):.3f}) | "
        f"Fig. 4D Cs8 (~100C): T80={-np.log(0.8) / k_4d_cs8:,.0f} h (-ln k={-np.log(k_4d_cs8):.3f}) | "
        f"Fig. S35A Cs12 (~30C): T80={-np.log(0.8) / k_s35a_cs12:,.0f} h (-ln k={-np.log(k_s35a_cs12):.3f})"
    )
    print()
    print("VERIFICATION COMPLETED SUCCESSFULLY (EXIT 0).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
