#!/usr/bin/env python3
"""Standalone verification script for 10.1126/science.aee6277 (Fig3D.xlsx, Fig3E.xlsx).

Reads raw Office Open XML (<v> and <f>) elements directly from the unmodified
public workbooks and reproduces all segment-level reflection checks, cross-file
raw XML string comparisons, and kinetic curve-fit comparisons.
Dependencies: Python 3.10+ standard library, openpyxl, numpy, scipy.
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
from scipy.optimize import curve_fit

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


def read_xlsx_raw_cells(path: Path) -> dict[str, dict[str, dict[str, str | None]]]:
    """Return {sheet_name: {A1_coord: {'v': raw_v, 'f': raw_f, 't': cell_type, 'text': text}}}."""
    out: dict[str, dict[str, dict[str, str | None]]] = {}
    with zipfile.ZipFile(path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sst_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sst_root.findall(f"{{{NS_MAIN}}}si"):
                parts = [t.text or "" for t in si.iter(f"{{{NS_MAIN}}}t")]
                shared_strings.append("".join(parts))

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rid_to_target: dict[str, str] = {}
        for rel in rels_root:
            rid = rel.attrib.get("Id")
            target = rel.attrib.get("Target", "")
            if rid and target:
                if target.startswith("/"):
                    norm = target.lstrip("/")
                else:
                    norm = posixpath.normpath(posixpath.join("xl", target))
                rid_to_target[rid] = norm

        for sheet_el in wb_root.findall(f".//{{{NS_MAIN}}}sheets/{{{NS_MAIN}}}sheet"):
            name = sheet_el.attrib["name"]
            rid = sheet_el.attrib.get(f"{{{NS_REL}}}id")
            if not rid or rid not in rid_to_target:
                continue
            ws_path = rid_to_target[rid]
            if ws_path not in zf.namelist():
                continue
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
                text: str | None = raw_v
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
    return out


def find_in_dir(root: Path, filename: str) -> Path:
    direct = root / filename
    if direct.is_file():
        return direct
    matches = sorted(root.rglob(filename))
    if matches:
        return matches[0]
    raise FileNotFoundError(f"Required file not found in directory: {filename}")


def exp_model(t: np.ndarray, g_inf: float, amp: float, tau: float) -> np.ndarray:
    return g_inf + amp * np.exp(-t / tau)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify numerical correspondences in Fig3D.xlsx and Fig3E.xlsx for 10.1126/science.aee6277."
    )
    parser.add_argument(
        "--dir",
        help="Directory containing Fig3D.xlsx and Fig3E.xlsx (flat or extracted Data.zip hierarchy)",
    )
    parser.add_argument("--fig3d", help="Explicit path to Fig3D.xlsx")
    parser.add_argument("--fig3e", help="Explicit path to Fig3E.xlsx")
    args = parser.parse_args()

    try:
        if args.dir:
            base = Path(args.dir)
            if not base.is_dir():
                raise FileNotFoundError("Supplied --dir path is not an existing directory.")
            p3d = Path(args.fig3d) if args.fig3d else find_in_dir(base, "Fig3D.xlsx")
            p3e = Path(args.fig3e) if args.fig3e else find_in_dir(base, "Fig3E.xlsx")
        elif args.fig3d and args.fig3e:
            p3d = Path(args.fig3d)
            p3e = Path(args.fig3e)
        else:
            raise ValueError("Provide --dir <folder> or both --fig3d and --fig3e.")
        for p in (p3d, p3e):
            if not p.is_file():
                raise FileNotFoundError(f"File not found: {p.name}")
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print("=" * 76)
    print("DATASET PROVENANCE & WORKBOOK INVENTORY")
    print("=" * 76)
    print("DOI      : 10.1126/science.aee6277")
    print("Source   : Zenodo (10.5281/zenodo.19162997)")
    raw_by_name = {}
    for p in (p3d, p3e):
        digest, size_bytes = sha256_file(p)
        wb = openpyxl.load_workbook(p, data_only=True)
        raw = read_xlsx_raw_cells(p)
        raw_by_name[p.name] = raw["Sheet1"]
        n_formulas = sum(
            1 for sh in raw.values() for cell in sh.values() if cell["f"] is not None
        )
        ws = wb["Sheet1"]
        print(f"Filename : {p.name}")
        print(f"  Bytes  : {size_bytes}")
        print(f"  SHA-256: {digest}")
        print(
            f"  Layout : sheets={wb.sheetnames}, Sheet1 state={ws.sheet_state}, "
            f"max_row={ws.max_row}, max_col={ws.max_column}, formulas={n_formulas}"
        )
        wb.close()

    xml3d = raw_by_name[p3d.name]
    xml3e = raw_by_name[p3e.name]

    # Load numeric arrays directly from openpyxl
    wb3d = openpyxl.load_workbook(p3d, data_only=True, read_only=True)
    d3d = list(wb3d["Sheet1"].iter_rows(values_only=True))[1:]
    wb3d.close()
    a3d = np.array(
        [[float(v) if isinstance(v, (int, float)) else np.nan for v in r] for r in d3d],
        dtype=float,
    )

    wb3e = openpyxl.load_workbook(p3e, data_only=True, read_only=True)
    d3e = list(wb3e["Sheet1"].iter_rows(values_only=True))[1:]
    wb3e.close()
    t3e_raw = np.array([float(r[0]) for r in d3e if r[0] is not None], dtype=float)
    g3e_raw = np.array([float(r[1]) for r in d3e if r[1] is not None], dtype=float)
    t3e_fit = np.array([float(r[2]) for r in d3e if r[2] is not None], dtype=float)
    g3e_fit = np.array([float(r[3]) for r in d3e if r[3] is not None], dtype=float)

    # -------------------------------------------------------------------------
    # Observation 1: Piecewise Arithmetic Reflection in Fig3D.xlsx (A2:C1002)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 1: Piecewise Constant-Sum Reflection in Fig3D.xlsx (A2:C1002)")
    print("=" * 76)
    print(
        f"Headers Fig3D.xlsx: A1={xml3d['A1']['text']!r}, B1={xml3d['B1']['text']!r}, "
        f"C1={xml3d['C1']['text']!r}"
    )

    s = a3d[:, 1] + a3d[:, 2]
    segs: list[tuple[int, int, float]] = []
    nan_rows: list[int] = []
    start = 0
    for i in range(1, len(s) + 1):
        if (
            i == len(s)
            or (np.isnan(s[i]) != np.isnan(s[start]))
            or (not np.isnan(s[i]) and abs(s[i] - s[start]) > 1e-6)
        ):
            if not np.isnan(s[start]):
                segs.append((start, i - 1, float(np.mean(s[start:i]))))
            else:
                for k in range(start, i):
                    nan_rows.append(k + 2)
            start = i

    max_dev = 0.0
    r_vals: list[float] = []
    slopes_b_ge10: list[float] = []
    slopes_c_ge10: list[float] = []
    neg_b_cnt = 0
    pos_c_cnt = 0
    for st, en, c_val in segs:
        b = a3d[st : en + 1, 1]
        c = a3d[st : en + 1, 2]
        t = a3d[st : en + 1, 0]
        max_dev = max(max_dev, float(np.max(np.abs((b + c) - c_val))))
        if len(b) >= 3:
            r_vals.append(float(np.corrcoef(b, c)[0, 1]))
        if len(b) >= 10:
            mb = float(np.polyfit(t - t[0], b, 1)[0])
            mc = float(np.polyfit(t - t[0], c, 1)[0])
            slopes_b_ge10.append(mb)
            slopes_c_ge10.append(mc)
            if mb < 0:
                neg_b_cnt += 1
            if mc > 0:
                pos_c_cnt += 1

    n_valid = int((~np.isnan(a3d[:, 2])).sum())
    n_nan = int(np.isnan(a3d[:, 2]).sum())
    c_min = min(x[2] for x in segs)
    c_max = max(x[2] for x in segs)

    print(f"Data rows in Fig3D.xlsx (R2:R1002): {len(a3d)} total | {n_valid} numeric Col C | {n_nan} blank Col C")
    print(f"Blank Col C reset rows: {['R' + str(r) for r in nan_rows]}")
    print(f"Contiguous constant-sum segments (Col B + Col C == C_seg): {len(segs)}")
    print(f"Segment constant range C_seg: min={c_min:.12f}, max={c_max:.12f}")
    print(f"Max |(Col B + Col C) - C_seg| across all {n_valid} points: {max_dev:.3e}")
    print(
        f"Within-segment Pearson r(Col B, Col C) (n={len(r_vals)} segments with >=3 pts): "
        f"min={min(r_vals):.15f}, max={max(r_vals):.15f}"
    )
    print(
        f"Linear drift slope across {len(slopes_b_ge10)} segments with >=10 pts: "
        f"Col B negative={neg_b_cnt}/{len(slopes_b_ge10)} (mean={np.mean(slopes_b_ge10):+.4f} uS/s), "
        f"Col C positive={pos_c_cnt}/{len(slopes_c_ge10)} (mean={np.mean(slopes_c_ge10):+.4f} uS/s)"
    )

    print("\nSelected segments (5 cycle-start exact integers + Segment 26 + last segment):")
    highlight_idxs = {1, 9, 18, 26, 27, 35, 42}
    for idx, (st, en, c_val) in enumerate(segs, 1):
        if idx in highlight_idxs:
            b = a3d[st : en + 1, 1]
            c = a3d[st : en + 1, 2]
            t = a3d[st : en + 1, 0]
            mb = float(np.polyfit(t - t[0], b, 1)[0])
            mc = float(np.polyfit(t - t[0], c, 1)[0])
            print(
                f"  Seg {idx:2d} (R{st+2:4d}:R{en+2:4d}, n={en-st+1:3d}): "
                f"C_seg={c_val:.12f} | slope_B={mb:+.4f} uS/s | slope_C={mc:+.4f} uS/s"
            )

    assert n_valid == 997 and n_nan == 4 and len(segs) == 42
    assert max_dev < 1e-12
    assert neg_b_cnt == 40 and pos_c_cnt == 40

    # -------------------------------------------------------------------------
    # Observation 2: Cross-File Raw OOXML Propagation (Fig3D -> Fig3E)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 2: Cross-File Raw OOXML Match (Fig3D.xlsx -> Fig3E.xlsx)")
    print("=" * 76)
    print(
        f"Headers Fig3E.xlsx: A1={xml3e['A1']['text']!r}, B1={xml3e['B1']['text']!r}, "
        f"C1={xml3e['C1']['text']!r}, D1={xml3e['D1']['text']!r}"
    )

    exact_t_xml = sum(
        1 for i in range(98) if xml3e[f"A{i+2}"]["v"] == xml3d[f"A{i+568}"]["v"]
    )
    exact_g_to_c_xml = sum(
        1 for i in range(98) if xml3e[f"B{i+2}"]["v"] == xml3d[f"C{i+568}"]["v"]
    )
    exact_g_to_b_xml = sum(
        1 for i in range(98) if xml3e[f"B{i+2}"]["v"] == xml3d[f"B{i+568}"]["v"]
    )
    print(f"Fig3E.xlsx!A2:A99 == Fig3D.xlsx!A568:A665 (raw <v> exact): {exact_t_xml}/98")
    print(f"Fig3E.xlsx!B2:B99 == Fig3D.xlsx!C568:C665 (raw <v> exact): {exact_g_to_c_xml}/98")
    print(f"Fig3E.xlsx!B2:B99 == Fig3D.xlsx!B568:B665 (raw <v> exact): {exact_g_to_b_xml}/98")

    print("\nRepresentative raw OOXML <v> rows (Fig3D.xlsx Seg 26 slice vs Fig3E.xlsx):")
    for offset in [0, 1, 2, 3, 97]:
        r3d = 568 + offset
        r3e = 2 + offset
        b_val = float(xml3d[f"B{r3d}"]["v"])
        c_val = float(xml3d[f"C{r3d}"]["v"])
        print(
            f"  Fig3D R{r3d:3d} -> Fig3E R{r3e:2d}: "
            f"A={xml3d[f'A{r3d}']['v']} | Fig3D!B={xml3d[f'B{r3d}']['v']} | "
            f"Fig3D!C={xml3d[f'C{r3d}']['v']} | B+C={b_val+c_val:.12f} | "
            f"Fig3E!B={xml3e[f'B{r3e}']['v']}"
        )

    assert exact_t_xml == 98 and exact_g_to_c_xml == 98 and exact_g_to_b_xml == 0

    # -------------------------------------------------------------------------
    # Observation 3: Kinetic Curve-Fit Sensitivity Comparison (Fig3E.xlsx Col D)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 3: Kinetic Curve-Fit Comparison on Slice R568:R665 (n=98)")
    print("=" * 76)
    b_orig = a3d[566:664, 1]
    c_refl = a3d[566:664, 2]
    c_seg26 = float(np.mean(b_orig + c_refl))
    dt = t3e_raw - t3e_raw[0]
    slope_b = float(np.polyfit(dt, b_orig, 1)[0])
    slope_c = float(np.polyfit(dt, c_refl, 1)[0])

    popt_b, _ = curve_fit(exp_model, dt, b_orig, p0=[31.0, 5.0, 0.04])
    popt_c, _ = curve_fit(exp_model, dt, c_refl, p0=[43.0, -5.0, 0.04])

    g3e_fit_at_raw = np.interp(t3e_raw, t3e_fit, g3e_fit)
    rmse_vs_c = float(np.sqrt(np.mean((c_refl - g3e_fit_at_raw) ** 2)))
    rmse_vs_b = float(np.sqrt(np.mean((b_orig - g3e_fit_at_raw) ** 2)))
    r2_vs_c = float(
        1.0
        - np.sum((c_refl - g3e_fit_at_raw) ** 2)
        / np.sum((c_refl - np.mean(c_refl)) ** 2)
    )

    print(f"Time span (n=98): t_start={t3e_raw[0]:.4f} s, t_end={t3e_raw[-1]:.4f} s")
    print(f"Segment 26 reflection constant C_seg26 = {c_seg26:.12f}")
    print(
        f"Start -> End Conductance (Fig3D Col B): {b_orig[0]:.4f} -> {b_orig[-1]:.4f} uS "
        f"(delta={b_orig[-1]-b_orig[0]:+.4f} uS)"
    )
    print(
        f"Start -> End Conductance (Fig3E Col B = Fig3D Col C): {c_refl[0]:.4f} -> {c_refl[-1]:.4f} uS "
        f"(delta={c_refl[-1]-c_refl[0]:+.4f} uS)"
    )
    print(
        f"Original Fig3D Col B:  linear slope={slope_b:+.4f} uS/s | "
        f"exp fit G_inf={popt_b[0]:.4f} uS, A={popt_b[1]:+.4f} uS, tau={popt_b[2]:.5f} s"
    )
    print(
        f"Reflected Fig3E Col B: linear slope={slope_c:+.4f} uS/s | "
        f"exp fit G_inf={popt_c[0]:.4f} uS, A={popt_c[1]:+.4f} uS, tau={popt_c[2]:.5f} s"
    )
    print(
        f"Asymptote sum (G_inf_B + G_inf_C) = {popt_b[0] + popt_c[0]:.4f} uS | "
        f"difference (G_inf_C - G_inf_B) = {popt_c[0] - popt_b[0]:+.4f} uS"
    )
    print(
        f"Fig3E Col D ('Fit Curve', n={len(g3e_fit)}) vs Fig3E Col B (reflected): "
        f"RMSE={rmse_vs_c:.4f} uS, R2={r2_vs_c:.4f}"
    )
    print(
        f"Fig3E Col D ('Fit Curve', n={len(g3e_fit)}) vs Fig3D Col B (original):  "
        f"RMSE={rmse_vs_b:.4f} uS"
    )

    print("\nALL VERIFICATION CHECKS PASSED (exit 0).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
