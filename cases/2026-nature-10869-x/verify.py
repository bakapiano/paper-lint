#!/usr/bin/env python3
"""Standalone verification script for public Source Data of 10.1038/s41586-026-10869-x.

Inspects raw OOXML <v>/<f> elements and numerical scaling properties in
`41586_2026_10869_MOESM6_ESM.xlsx` (Source Data Fig. 3, sheet `Fig.3f`)
using Python standard library, openpyxl, and numpy only.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import posixpath
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
import openpyxl

EXPECTED_FILENAME = "41586_2026_10869_MOESM6_ESM.xlsx"
NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def sha256_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def resolve_input_file(file_arg: str | None, dir_arg: str | None) -> Path:
    if file_arg:
        p = Path(file_arg)
        if not p.is_file():
            raise FileNotFoundError(f"Input file not found: {p.name}")
        return p
    if dir_arg:
        d = Path(dir_arg)
        candidate = d / EXPECTED_FILENAME
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"Expected file {EXPECTED_FILENAME} not found in specified directory")
    raise ValueError("Provide either --file <path_to_xlsx> or --dir <directory_containing_xlsx>")


def read_workbook_inventory_and_fig3f_raw(
    path: Path,
) -> tuple[list[dict[str, object]], dict[str, str]]:
    """Read sheet inventory, formula counts, and raw OOXML <v> strings for Fig.3f."""
    inventory: list[dict[str, object]] = []
    fig3f_cells: dict[str, str] = {}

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
                norm = (
                    target.lstrip("/")
                    if target.startswith("/")
                    else posixpath.normpath(posixpath.join("xl", target))
                )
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

            ws_root = ET.fromstring(zf.read(ws_path))
            formula_count = 0
            cell_count = 0
            for c_el in ws_root.findall(f".//{{{NS_MAIN}}}sheetData/{{{NS_MAIN}}}row/{{{NS_MAIN}}}c"):
                ref = c_el.attrib.get("r", "")
                ctype = c_el.attrib.get("t", "n")
                f_el = c_el.find(f"{{{NS_MAIN}}}f")
                v_el = c_el.find(f"{{{NS_MAIN}}}v")
                if f_el is not None:
                    formula_count += 1
                raw_v = v_el.text if v_el is not None else None
                text: str | None = raw_v
                if ctype == "s" and raw_v is not None and raw_v.isdigit():
                    idx = int(raw_v)
                    text = shared_strings[idx] if 0 <= idx < len(shared_strings) else raw_v
                elif ctype == "inlineStr":
                    is_el = c_el.find(f"{{{NS_MAIN}}}is")
                    if is_el is not None:
                        text = "".join(t.text or "" for t in is_el.iter(f"{{{NS_MAIN}}}t"))
                if text is not None or f_el is not None:
                    cell_count += 1
                if name == "Fig.3f" and text is not None and ref:
                    fig3f_cells[ref] = text

            inventory.append(
                {
                    "name": name,
                    "state": state,
                    "raw_cells": cell_count,
                    "formulas": formula_count,
                }
            )

    return inventory, fig3f_cells


def array_gcd(int_values: np.ndarray) -> int:
    g = 0
    for val in int_values:
        g = math.gcd(g, int(val))
    return g


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify Source Data Fig. 3 (41586_2026_10869_MOESM6_ESM.xlsx) for 10.1038/s41586-026-10869-x."
    )
    parser.add_argument("--file", dest="file_path", help="Path to 41586_2026_10869_MOESM6_ESM.xlsx")
    parser.add_argument("--dir", dest="dir_path", help="Directory containing 41586_2026_10869_MOESM6_ESM.xlsx")
    args = parser.parse_args()

    try:
        xlsx_path = resolve_input_file(args.file_path, args.dir_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    sha, nbytes = sha256_file(xlsx_path)
    inventory, fig3f = read_workbook_inventory_and_fig3f_raw(xlsx_path)

    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    props = wb.properties
    dim_map = {name: (wb[name].max_row, wb[name].max_column) for name in wb.sheetnames}
    wb.close()

    if "Fig.3f" not in dim_map:
        print("ERROR: Worksheet 'Fig.3f' not found in workbook.", file=sys.stderr)
        return 1

    print("=" * 84)
    print("1. PUBLIC FILE PROVENANCE & WORKBOOK INVENTORY")
    print("=" * 84)
    print("Article DOI : 10.1038/s41586-026-10869-x")
    print("Source Data : Source Data Fig. 3")
    print(f"File name   : {xlsx_path.name}")
    print(f"File size   : {nbytes} bytes")
    print(f"SHA-256     : {sha}")
    print(f"Timestamps  : created={props.created} UTC, modified={props.modified} UTC")
    print(f"Sheets      : {len(inventory)}")
    total_formulas = 0
    for item in inventory:
        sname = str(item["name"])
        max_r, max_c = dim_map.get(sname, (0, 0))
        total_formulas += int(item["formulas"])
        print(
            f"  - '{sname}': state={item['state']}, max_row={max_r}, max_column={max_c}, "
            f"raw_cells={item['raw_cells']}, formulas={item['formulas']}"
        )
    print(f"Total formula cells across all sheets: {total_formulas}")

    # Extract Target (A3:E564, n=562) and Control (G3:K170, n=168) from raw OOXML <v>
    tgt_rows = list(range(3, 565))
    ctl_rows = list(range(3, 171))

    tgt_t = np.array([float(fig3f[f"A{r}"]) for r in tgt_rows], dtype=float)
    tgt_v = np.array([float(fig3f[f"B{r}"]) for r in tgt_rows], dtype=float)
    tgt_ff = np.array([float(fig3f[f"C{r}"]) for r in tgt_rows], dtype=float)
    tgt_j = np.array([float(fig3f[f"D{r}"]) for r in tgt_rows], dtype=float)
    tgt_p = np.array([float(fig3f[f"E{r}"]) for r in tgt_rows], dtype=float)

    ctl_t = np.array([float(fig3f[f"G{r}"]) for r in ctl_rows], dtype=float)
    ctl_v = np.array([float(fig3f[f"H{r}"]) for r in ctl_rows], dtype=float)
    ctl_ff = np.array([float(fig3f[f"I{r}"]) for r in ctl_rows], dtype=float)
    ctl_j = np.array([float(fig3f[f"J{r}"]) for r in ctl_rows], dtype=float)
    ctl_p = np.array([float(fig3f[f"K{r}"]) for r in ctl_rows], dtype=float)

    k_v = 1.04
    k_ff = 1.10
    k_p = 1.27
    k_j = k_p / (k_v * k_ff)  # 1.27 / 1.144 = 1.1101398601398602

    # Observation 1: Target baseline native 5-decimal grid vs Control precision
    tgt_v_err5 = float(np.max(np.abs(tgt_v * 1e5 - np.round(tgt_v * 1e5))))
    tgt_ff_err5 = float(np.max(np.abs(tgt_ff * 1e5 - np.round(tgt_ff * 1e5))))
    tgt_j_err5 = float(np.max(np.abs(tgt_j * 1e5 - np.round(tgt_j * 1e5))))
    tgt_p_err = float(np.max(np.abs(tgt_p - tgt_v * tgt_ff * tgt_j / 100.0)))

    tgt_gcd_v = array_gcd(np.round(tgt_v * 1e5).astype(np.int64))
    tgt_gcd_ff = array_gcd(np.round(tgt_ff * 1e5).astype(np.int64))
    tgt_gcd_j = array_gcd(np.round(tgt_j * 1e5).astype(np.int64))

    tgt_v_non5 = int(np.sum(np.round(tgt_v * 1e7).astype(np.int64) % 100 != 0))
    tgt_ff_non5 = int(np.sum(np.round(tgt_ff * 1e6).astype(np.int64) % 10 != 0))
    ctl_v_non5 = int(np.sum(np.round(ctl_v * 1e7).astype(np.int64) % 100 != 0))
    ctl_ff_non5 = int(np.sum(np.round(ctl_ff * 1e6).astype(np.int64) % 10 != 0))

    tgt_v_mod104 = int(np.sum(np.round(tgt_v * 1e7).astype(np.int64) % 104 == 0))
    tgt_ff_mod11 = int(np.sum(np.round(tgt_ff * 1e6).astype(np.int64) % 11 == 0))
    tgt_j_match5 = int(np.sum(np.abs((tgt_j / k_j) * 1e5 - np.round((tgt_j / k_j) * 1e5)) < 1e-6))

    print("\n" + "=" * 84)
    print("2. OBSERVATION 1: TARGET BASELINE PRECISION VS CONTROL PRECISION ('Fig.3f')")
    print("=" * 84)
    print(
        f"Headers: B1={fig3f['B1']!r}, A2:E2=({fig3f['A2']!r}, {fig3f['B2']!r}, {fig3f['C2']!r}, {fig3f['D2']!r}, {fig3f['E2']!r})"
    )
    print(
        f"         H1={fig3f['H1']!r}, G2:K2=({fig3f['G2']!r}, {fig3f['H2']!r}, {fig3f['I2']!r}, {fig3f['J2']!r}, {fig3f['K2']!r})"
    )
    print(f"Target  (A3:E564, n={len(tgt_rows)}, t={tgt_t[0]:.0f} to {tgt_t[-1]:.0f} h):")
    print(
        f"  5-dp grid max_err: Voc={tgt_v_err5:.3e}, FF={tgt_ff_err5:.3e}, Jsc={tgt_j_err5:.3e}"
    )
    print(f"  Integer GCD (value * 1e5): Voc={tgt_gcd_v}, FF={tgt_gcd_ff}, Jsc={tgt_gcd_j}")
    print(f"  Rows exceeding 5 decimal places: Voc={tgt_v_non5}/{len(tgt_rows)}, FF={tgt_ff_non5}/{len(tgt_rows)}")
    print(
        f"  Baseline divisibility hits: (Voc*1e7)%104==0: {tgt_v_mod104}/{len(tgt_rows)}, "
        f"(FF*1e6)%11==0: {tgt_ff_mod11}/{len(tgt_rows)}, "
        f"(Jsc/k_Jsc) on 5-dp grid: {tgt_j_match5}/{len(tgt_rows)}"
    )
    print(f"  Internal consistency max|PCE - Voc*FF*Jsc/100| = {tgt_p_err:.3e}")

    # Observation 2: Exact coupled algebraic rescaling of Control block (H3:K170)
    ctl_v_raw = ctl_v / k_v
    ctl_ff_raw = ctl_ff / k_ff
    ctl_j_raw = ctl_j / k_j
    ctl_p_raw = ctl_v_raw * ctl_ff_raw * ctl_j_raw / 100.0

    err_v_raw = float(np.max(np.abs(ctl_v_raw * 1e5 - np.round(ctl_v_raw * 1e5))))
    err_ff_raw = float(np.max(np.abs(ctl_ff_raw * 1e5 - np.round(ctl_ff_raw * 1e5))))
    err_j_raw = float(np.max(np.abs(ctl_j_raw * 1e5 - np.round(ctl_j_raw * 1e5))))
    ctl_p_err = float(np.max(np.abs(ctl_p - ctl_v * ctl_ff * ctl_j / 100.0)))
    pce_ratio = ctl_p / ctl_p_raw

    ctl_v_mod104 = int(np.sum(np.round(ctl_v * 1e7).astype(np.int64) % 104 == 0))
    ctl_ff_mod11 = int(np.sum(np.round(ctl_ff * 1e6).astype(np.int64) % 11 == 0))
    ctl_j_match5 = int(np.sum(np.abs(ctl_j_raw * 1e5 - np.round(ctl_j_raw * 1e5)) < 1e-6))

    ctl_gcd_v_rep = array_gcd(np.round(ctl_v * 1e7).astype(np.int64))
    ctl_gcd_ff_rep = array_gcd(np.round(ctl_ff * 1e6).astype(np.int64))
    ctl_gcd_v_raw = array_gcd(np.round(ctl_v_raw * 1e5).astype(np.int64))
    ctl_gcd_ff_raw = array_gcd(np.round(ctl_ff_raw * 1e5).astype(np.int64))
    ctl_gcd_j_raw = array_gcd(np.round(ctl_j_raw * 1e5).astype(np.int64))

    log10_p_voc = len(ctl_rows) * math.log10(1.0 / 104.0)
    log10_p_ff = len(ctl_rows) * math.log10(1.0 / 11.0)
    log10_p_comb = log10_p_voc + log10_p_ff

    print("\n" + "=" * 84)
    print("3. OBSERVATION 2: COUPLED MULTI-FACTOR SCALING IN CONTROL BLOCK (H3:K170)")
    print("=" * 84)
    print(f"Control (G3:K170, n={len(ctl_rows)}, 672 numeric cells in H3:K170, t={ctl_t[0]:.0f} to {ctl_t[-1]:.0f} h):")
    print(f"  Rows exceeding 5 decimal places: Voc={ctl_v_non5}/{len(ctl_rows)}, FF={ctl_ff_non5}/{len(ctl_rows)}")
    print(f"  Internal consistency max|PCE - Voc*FF*Jsc/100| = {ctl_p_err:.3e}")
    print(
        f"  Voc (H3:H170) / 1.04            -> 5-dp residual={err_v_raw:.3e} | "
        f"(Voc*1e7)%104==0: {ctl_v_mod104}/{len(ctl_rows)} | reported GCD={ctl_gcd_v_rep}, unscaled GCD={ctl_gcd_v_raw}"
    )
    print(
        f"  FF  (I3:I170) / 1.10            -> 5-dp residual={err_ff_raw:.3e} | "
        f"(FF*1e6)%11==0: {ctl_ff_mod11}/{len(ctl_rows)} | reported GCD={ctl_gcd_ff_rep}, unscaled GCD={ctl_gcd_ff_raw}"
    )
    print(
        f"  Jsc (J3:J170) / (1.27 / 1.144)  -> 5-dp residual={err_j_raw:.3e} | "
        f"exact 5-dp match: {ctl_j_match5}/{len(ctl_rows)} | k_Jsc={k_j:.12f} | unscaled GCD={ctl_gcd_j_raw}"
    )
    print(
        f"  PCE (K3:K170) / PCE_unscaled    -> min={float(np.min(pce_ratio)):.12f}, "
        f"max={float(np.max(pce_ratio)):.12f} (exact factor 1.27)"
    )
    print(
        f"  Uniform-residue null log10 probabilities: Voc mod 104 = {log10_p_voc:.2f}, "
        f"FF mod 11 = {log10_p_ff:.2f}, combined (Voc & FF) = {log10_p_comb:.2f}"
    )

    if not (ctl_v_mod104 == 168 and ctl_ff_mod11 == 168 and ctl_j_match5 == 168):
        print("ERROR: Expected exact 168/168 divisibility/recovery counts not met.", file=sys.stderr)
        return 1

    print("\n" + "=" * 84)
    print("4. OBSERVATION 3: REPRESENTATIVE RAW OOXML <v> STRINGS & UNSCALED PRE-IMAGES")
    print("=" * 84)
    for idx in [0, 1, 2, 3, 166, 167]:
        r = idx + 3
        print(f"  Row {r:3d} (t={ctl_t[idx]:3.0f} h):")
        print(f"    H{r} raw='{fig3f[f'H{r}']}' | H{r}/1.04 = {ctl_v_raw[idx]:.5f}")
        print(f"    I{r} raw='{fig3f[f'I{r}']}' | I{r}/1.10 = {ctl_ff_raw[idx]:.5f}")
        print(f"    J{r} raw='{fig3f[f'J{r}']}' | J{r}/(1.27/1.144) = {ctl_j_raw[idx]:.5f}")
        print(f"    K{r} raw='{fig3f[f'K{r}']}' | K{r}/1.27 = {ctl_p_raw[idx]:.5f}")

    # Observation 4: Counterfactual comparison (unscaled vs reported Control)
    ret_raw = float(ctl_p_raw[-1] / ctl_p_raw[0] * 100.0)
    ret_rep = float(ctl_p[-1] / ctl_p[0] * 100.0)
    t80_idx = int(np.where(ctl_p / ctl_p[0] <= 0.80)[0][0])
    t80_idx_raw = int(np.where(ctl_p_raw / ctl_p_raw[0] <= 0.80)[0][0])

    print("\n" + "=" * 84)
    print("5. OBSERVATION 4: COUNTERFACTUAL SUMMARY COMPARISON (UNSCALED VS REPORTED CONTROL)")
    print("=" * 84)
    print(f"  Target initial PCE (E3, t=0 h)          : {tgt_p[0]:.5f}% (raw E3='{fig3f['E3']}')")
    print(
        f"  Control t=0 h   Voc (V)                 : {ctl_v_raw[0]:.5f} (unscaled) -> {ctl_v[0]:.6f} (reported), "
        f"delta={ctl_v[0] - ctl_v_raw[0]:+.5f} V (+4.00%)"
    )
    print(
        f"  Control t=0 h   FF  (%)                 : {ctl_ff_raw[0]:.5f} (unscaled) -> {ctl_ff[0]:.6f} (reported), "
        f"delta={ctl_ff[0] - ctl_ff_raw[0]:+.5f}% pts (+10.00%)"
    )
    print(
        f"  Control t=0 h   Jsc (mA cm^-2)          : {ctl_j_raw[0]:.5f} (unscaled) -> {ctl_j[0]:.6f} (reported), "
        f"delta={ctl_j[0] - ctl_j_raw[0]:+.5f} (+11.01%)"
    )
    print(
        f"  Control t=0 h   PCE (%)                 : {ctl_p_raw[0]:.5f} (unscaled) -> {ctl_p[0]:.6f} (reported), "
        f"delta={ctl_p[0] - ctl_p_raw[0]:+.5f}% pts (+27.00%)"
    )
    print(
        f"  Control t=334 h PCE (%)                 : {ctl_p_raw[-1]:.5f} (unscaled) -> {ctl_p[-1]:.6f} (reported), "
        f"delta={ctl_p[-1] - ctl_p_raw[-1]:+.5f}% pts (+27.00%)"
    )
    print(
        f"  Control mean PCE (0..334 h, %)          : {float(np.mean(ctl_p_raw)):.5f} (unscaled) -> "
        f"{float(np.mean(ctl_p)):.6f} (reported), delta={float(np.mean(ctl_p) - np.mean(ctl_p_raw)):+.5f}% pts (+27.00%)"
    )
    print(
        f"  Initial PCE gap vs Target (t=0 h)       : {tgt_p[0] - ctl_p_raw[0]:.5f}% pts (unscaled) -> "
        f"{tgt_p[0] - ctl_p[0]:.5f}% pts (reported), delta={(tgt_p[0] - ctl_p[0]) - (tgt_p[0] - ctl_p_raw[0]):+.5f}% pts"
    )
    print(
        f"  Relative PCE retention (t=334 / t=0)    : {ret_raw:.4f}% (unscaled) vs {ret_rep:.4f}% (reported; delta={ret_rep - ret_raw:+.4f}%, invariant)"
    )
    print(
        f"  T80 (first t with PCE <= 80% of t=0)    : {ctl_t[t80_idx_raw]:.0f} h (unscaled) vs {ctl_t[t80_idx]:.0f} h (reported; invariant)"
    )
    print("\nVERIFICATION COMPLETE: EXIT 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
