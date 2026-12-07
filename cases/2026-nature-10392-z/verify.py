#!/usr/bin/env python3
"""Standalone verification script for public Source Data of 10.1038/s41586-026-10392-z.

Inspects raw OOXML <v>/<f> elements and numeric time series in
`41586_2026_10392_MOESM8_ESM.xlsx` (Source Data Fig. 3, sheet `Fig. 3j`)
using Python standard library, openpyxl, numpy, and scipy only.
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
from scipy.signal import savgol_filter
from scipy.stats import pearsonr

EXPECTED_FILENAME = "41586_2026_10392_MOESM8_ESM.xlsx"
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


def read_workbook_inventory_and_fig3j_raw(
    path: Path,
) -> tuple[list[dict[str, object]], dict[int, dict[str, str]]]:
    """Read sheet inventory, formula counts, and raw OOXML <v> strings for Fig. 3j."""
    inventory: list[dict[str, object]] = []
    fig3j_raw: dict[int, dict[str, str]] = {}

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
            for row_el in ws_root.findall(f".//{{{NS_MAIN}}}sheetData/{{{NS_MAIN}}}row"):
                rnum = int(row_el.attrib["r"])
                row_map: dict[str, str] = {}
                for c_el in row_el.findall(f"{{{NS_MAIN}}}c"):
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
                    if name == "Fig. 3j" and text is not None and ref:
                        col = "".join(ch for ch in ref if ch.isalpha())
                        row_map[col] = text
                if name == "Fig. 3j" and row_map:
                    fig3j_raw[rnum] = row_map

            inventory.append(
                {
                    "name": name,
                    "state": state,
                    "raw_cells": cell_count,
                    "formulas": formula_count,
                }
            )

    return inventory, fig3j_raw


def stretched_exp(x: np.ndarray, tau: float, beta: float) -> np.ndarray:
    return np.exp(-((x / tau) ** beta))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify Source Data Fig. 3 (41586_2026_10392_MOESM8_ESM.xlsx) for 10.1038/s41586-026-10392-z."
    )
    parser.add_argument("--file", dest="file_path", help="Path to 41586_2026_10392_MOESM8_ESM.xlsx")
    parser.add_argument("--dir", dest="dir_path", help="Directory containing 41586_2026_10392_MOESM8_ESM.xlsx")
    args = parser.parse_args()

    try:
        xlsx_path = resolve_input_file(args.file_path, args.dir_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    sha, nbytes = sha256_file(xlsx_path)
    inventory, fig3j_raw = read_workbook_inventory_and_fig3j_raw(xlsx_path)

    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    dim_map = {name: (wb[name].max_row, wb[name].max_column) for name in wb.sheetnames}
    wb.close()

    if "Fig. 3j" not in dim_map:
        print("ERROR: Worksheet 'Fig. 3j' not found in workbook.", file=sys.stderr)
        return 1

    print("=" * 84)
    print("1. PUBLIC FILE PROVENANCE & WORKBOOK INVENTORY")
    print("=" * 84)
    print("Article DOI : 10.1038/s41586-026-10392-z")
    print("Source Data : Source Data Fig. 3")
    print(f"File name   : {xlsx_path.name}")
    print(f"File size   : {nbytes} bytes")
    print(f"SHA-256     : {sha}")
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

    # Parse Fig. 3j columns directly from raw OOXML <v>
    data_rows = sorted(r for r in fig3j_raw if r >= 4 and "A" in fig3j_raw[r] and "B" in fig3j_raw[r])
    n_as = len(data_rows)
    overlap_rows = [r for r in data_rows if "C" in fig3j_raw[r]]
    n_sc = len(overlap_rows)

    t_all = np.array([float(fig3j_raw[r]["A"]) for r in data_rows], dtype=float)
    y_as_all = np.array([float(fig3j_raw[r]["B"]) for r in data_rows], dtype=float)
    tn = np.array([float(fig3j_raw[r]["A"]) for r in overlap_rows], dtype=float)
    ya = np.array([float(fig3j_raw[r]["B"]) for r in overlap_rows], dtype=float)
    ys = np.array([float(fig3j_raw[r]["C"]) for r in overlap_rows], dtype=float)

    b_grid5_err = float(np.max(np.abs(y_as_all * 1e5 - np.round(y_as_all * 1e5))))
    c_grid4_err = float(np.max(np.abs(ys * 1e4 - np.round(ys * 1e4))))

    print("\n" + "=" * 84)
    print("2. WORKSHEET 'Fig. 3j' STRUCTURE & RAW OOXML <v> SAMPLES")
    print("=" * 84)
    print(
        f"Headers: Row 1 = ({fig3j_raw[1].get('A')!r}, {fig3j_raw[1].get('B')!r}, {fig3j_raw[1].get('C')!r}) | "
        f"Row 2 = ({fig3j_raw[2].get('A')!r}, None, None) | "
        f"Row 3 = (None, {fig3j_raw[3].get('B')!r}, {fig3j_raw[3].get('C')!r})"
    )
    print(
        f"Assembled   (Col B, B4:B{data_rows[-1]}): n={n_as}, "
        f"t=0.00 to {t_all[-1]:.2f} min ({t_all[-1]/60.0:.2f} h), "
        f"5-dp grid max_err={b_grid5_err:.3e}"
    )
    print(
        f"Spin-coated (Col C, C4:C{overlap_rows[-1]}): n={n_sc}, "
        f"t=0.00 to {tn[-1]:.2f} min ({tn[-1]/60.0:.2f} h), "
        f"4-dp grid max_err={c_grid4_err:.3e}"
    )

    # High-pass 101-pt moving-average residuals
    win = 101
    kernel = np.ones(win, dtype=float) / win
    ma_a = np.convolve(ya, kernel, mode="same")
    ma_s = np.convolve(ys, kernel, mode="same")
    ra = ya - ma_a
    rs = ys - ma_s

    print("\nRepresentative raw OOXML <v> entries (endpoints and prominent aligned peak at Row 20130):")
    sample_rows = [4, 5, 6, 20128, 20129, 20130, 20131, 20132, 55568, 55569, 117267]
    for r in sample_rows:
        is_interior = 54 <= r <= 55519
        ra_str = f"{ra[r - 4]:+.5f}" if is_interior else "edge"
        rs_str = f"{rs[r - 4]:+.5f}" if is_interior else "edge"
        c_str = fig3j_raw[r].get("C", "<empty>")
        print(
            f"  Row {r:6d}: A{r}='{fig3j_raw[r]['A']}' | "
            f"B{r}='{fig3j_raw[r]['B']}' (ra={ra_str}) | "
            f"C{r}='{c_str}' (rs={rs_str})"
        )

    # Observation 1: First-difference, lag sweep, high-pass residual, and peak alignment
    da = np.diff(ya)
    ds = np.diff(ys)
    d_lnya = np.diff(np.log(ya))
    r_diff, p_diff = pearsonr(da, ds)
    r_dlog, p_dlog = pearsonr(d_lnya, ds)
    r_hp = float(np.corrcoef(ra[500:-500], rs[500:-500])[0, 1])

    peaks_a = np.where((ra[1:-1] > ra[:-2]) & (ra[1:-1] > ra[2:]) & (ra[1:-1] > 0.002))[0] + 1
    peaks_s = np.where((rs[1:-1] > rs[:-2]) & (rs[1:-1] > rs[2:]) & (rs[1:-1] > 0.001))[0] + 1
    interior_peaks_a = [pa for pa in peaks_a if 200 <= pa <= n_sc - 200]
    dists = np.array([int(np.min(np.abs(peaks_s - pa))) for pa in interior_peaks_a], dtype=int)
    exact_lag0 = int(np.sum(dists == 0))
    within_1 = int(np.sum(dists <= 1))

    print("\n" + "=" * 84)
    print("3. OBSERVATION 1: ZERO-LAG HIGH-FREQUENCY CORRELATION & PEAK ALIGNMENT (B4:C55569)")
    print("=" * 84)
    print(f"First-difference sample size: n={len(da)}")
    print(f"  Pearson r(diff(ya), diff(ys))    = {r_diff:.6f} (R^2={r_diff**2:.6f}, p={p_diff:.2e})")
    print(f"  Pearson r(diff(ln ya), diff(ys)) = {r_dlog:.6f} (R^2={r_dlog**2:.6f}, p={p_dlog:.2e})")
    print("  Lag sweep of Pearson r(diff(ln ya), diff(ys)) across lags -2..+2:")
    for lag in [-2, -1, 0, 1, 2]:
        if lag == 0:
            rl = float(np.corrcoef(d_lnya, ds)[0, 1])
        elif lag > 0:
            rl = float(np.corrcoef(d_lnya[lag:], ds[:-lag])[0, 1])
        else:
            rl = float(np.corrcoef(d_lnya[:lag], ds[-lag:])[0, 1])
        print(f"    lag={lag:+d}: r={rl:.6f}")
    print(f"  High-pass 101-pt MA residual r(ra, rs) (Rows 504:55069, n={n_sc - 1000}): r={r_hp:.6f}")
    print(
        f"  Local peak alignment (n={len(dists)} Assembled peaks with ra>0.002 in interior): "
        f"exact lag-0 = {exact_lag0}/{len(dists)} ({100.0 * exact_lag0 / len(dists):.1f}%), "
        f"within <=1 step = {within_1}/{len(dists)} ({100.0 * within_1 / len(dists):.1f}%)"
    )

    # Observation 2: Multiplicative vs additive scaling across 10 consecutive 5,000-pt windows
    bins = [(500 + 5000 * k, 500 + 5000 * (k + 1)) for k in range(10)]
    ya_m, ys_m, sa_l, ss_l, sa_rel, ss_rel, slopes = [], [], [], [], [], [], []
    print("\n" + "=" * 84)
    print("4. OBSERVATION 2: MULTIPLICATIVE VS ADDITIVE SCALING ACROSS 10 TIME WINDOWS")
    print("=" * 84)
    print("  Window | Rows          | Mean ya  | Mean ys  | SD(ra)   | SD(ra)/ya | SD(rs)   | SD(rs)/ys | Slope(rs/ra) | Slope*ya")
    for idx_w, (s, e) in enumerate(bins, 1):
        ym_a = float(np.mean(ya[s:e]))
        ym_s = float(np.mean(ys[s:e]))
        sa = float(np.std(ra[s:e]))
        ss = float(np.std(rs[s:e]))
        sl = float(np.dot(ra[s:e], rs[s:e]) / np.dot(ra[s:e], ra[s:e]))
        ya_m.append(ym_a)
        ys_m.append(ym_s)
        sa_l.append(sa)
        ss_l.append(ss)
        sa_rel.append(sa / ym_a)
        ss_rel.append(ss / ym_s)
        slopes.append(sl)
        print(
            f"  W{idx_w:02d}    | {s+4:5d}..{e+3:5d} | {ym_a:.6f} | {ym_s:.6f} | "
            f"{sa:.6f} | {sa/ym_a:.6f}  | {ss:.6f} | {ss/ym_s:.6f}  | {sl:.5f}      | {sl*ym_a:.5f}"
        )

    ya_m_arr = np.array(ya_m)
    ys_m_arr = np.array(ys_m)
    sa_arr = np.array(sa_l)
    ss_arr = np.array(ss_l)
    sa_rel_arr = np.array(sa_rel)
    ss_rel_arr = np.array(ss_rel)
    sl_arr = np.array(slopes)
    sl_ya = sl_arr * ya_m_arr
    sl_ratio = sl_arr * (ya_m_arr / ys_m_arr)

    print("\nSummary across 10 windows (Rows 504:50503, 50,000 points):")
    print(
        f"  Assembled   SD(ra)             : {sa_arr.min():.6f} to {sa_arr.max():.6f} "
        f"(CV={sa_arr.std()/sa_arr.mean():.4f}), r with mean(ya) = {pearsonr(sa_arr, ya_m_arr)[0]:+.4f}"
    )
    print(
        f"  Assembled   SD(ra)/ya          : {sa_rel_arr.min():.6f} to {sa_rel_arr.max():.6f} "
        f"(CV={sa_rel_arr.std()/sa_rel_arr.mean():.4f})"
    )
    print(
        f"  Spin-coated SD(rs)             : {ss_arr.min():.6f} to {ss_arr.max():.6f} "
        f"(CV={ss_arr.std()/ss_arr.mean():.4f})"
    )
    print(
        f"  Spin-coated SD(rs)/ys          : {ss_rel_arr.min():.6f} to {ss_rel_arr.max():.6f} "
        f"(CV={ss_rel_arr.std()/ss_rel_arr.mean():.4f}, ratio max/min={ss_rel_arr.max()/ss_rel_arr.min():.2f}x), "
        f"r with mean(ys) = {pearsonr(ss_rel_arr, ys_m_arr)[0]:+.4f}"
    )
    print(f"  Slope(rs/ra)                   : {sl_arr.min():.5f} to {sl_arr.max():.5f}")
    print(
        f"  Slope(rs/ra) * ya              : {sl_ya.min():.5f} to {sl_ya.max():.5f} "
        f"(mean={sl_ya.mean():.5f}, CV={sl_ya.std()/sl_ya.mean():.5f})"
    )
    print(
        f"  Slope(rs/ra) * (ya/ys)         : {sl_ratio.min():.5f} to {sl_ratio.max():.5f} "
        f"(CV={sl_ratio.std()/sl_ratio.mean():.5f})"
    )

    # Observation 3: Spectral coherence, zero-phase transfer function, and symmetric FIR fit
    rel_a = ra / ma_a
    seg_a = rel_a[1000:51000]
    seg_s = rs[1000:51000]
    fa = np.fft.rfft(seg_a)
    fs = np.fft.rfft(seg_s)
    freqs = np.fft.rfftfreq(len(seg_a), d=1.0 / 6.0)

    print("\n" + "=" * 84)
    print("5. OBSERVATION 3: SPECTRAL COHERENCE, ZERO-PHASE GAIN & FILTER RECONSTRUCTION")
    print("=" * 84)
    print("Frequency-domain coherence between (ra/ma_a) and rs (Rows 1004:51003, n=50,000):")
    for f1, f2 in [(0.02, 0.10), (0.10, 0.25), (0.25, 0.40), (0.40, 0.55), (0.55, 0.70)]:
        mask = (freqs >= f1) & (freqs < f2)
        pa = float(np.sum(np.abs(fa[mask]) ** 2))
        ps = float(np.sum(np.abs(fs[mask]) ** 2))
        cross = complex(np.sum(fs[mask] * np.conj(fa[mask])))
        coh = float(abs(cross) ** 2 / (pa * ps + 1e-30))
        gain = float(abs(cross) / (pa + 1e-30))
        phase = float(np.degrees(np.angle(cross)))
        print(f"  f=[{f1:.2f}, {f2:.2f}] cyc/min: coherence={coh:.5f}, gain={gain:.4f}, phase={phase:+.2f} deg")

    sg13 = savgol_filter(np.log(ya), 13, 2)
    r_sg, _ = pearsonr(np.diff(sg13)[50:-50], ds[50:-50])

    k_half = 5
    m_len = len(d_lnya) - 2 * k_half
    x_mat = np.column_stack([d_lnya[k_half + lag : k_half + lag + m_len] for lag in range(-k_half, k_half + 1)])
    y_tgt = ds[k_half : k_half + m_len]
    h_fir, _, _, _ = np.linalg.lstsq(x_mat, y_tgt, rcond=None)
    err = y_tgt - x_mat @ h_fir
    r2_fir = 1.0 - float(np.var(err) / np.var(y_tgt))
    quant_floor = float(np.sqrt(2.0 / 12.0) * 1e-4)

    print("\nZero-phase filter reconstruction of diff(ys) from diff(ln ya):")
    print(f"  Savitzky-Golay(13, 2) on ln(ya) -> diff(ys): r={r_sg:.6f} (R^2={r_sg**2:.6f})")
    print(
        f"  Symmetric 11-tap FIR (lags -5..+5) on diff(ln ya) -> diff(ys): "
        f"R^2={r2_fir:.6f}, residual_SD={float(np.std(err)):.6f} "
        f"(4-dp diff quantization floor={quant_floor:.6f})"
    )
    print("  11-tap FIR weights (lag -5..+5):")
    for lag, weight in zip(range(-k_half, k_half + 1), h_fir):
        print(f"    lag {lag:+d}: {weight:+.6f}")

    # Observation 4: Operational lifetime metrics & stretched-exponential comparison
    t80_a = float(t_all[np.where(y_as_all <= 0.8)[0][0]] / 60.0)
    t50_a = float(t_all[np.where(y_as_all <= 0.5)[0][0]] / 60.0)
    t80_s = float(tn[np.where(ys <= 0.8)[0][0]] / 60.0)
    t50_s = float(tn[np.where(ys <= 0.5)[0][0]] / 60.0)

    popt_a, _ = curve_fit(stretched_exp, t_all[::100] / 60.0, y_as_all[::100], p0=[250.0, 0.9], maxfev=5000)
    popt_s, _ = curve_fit(stretched_exp, tn[::100] / 60.0, ys[::100], p0=[120.0, 0.9], maxfev=5000)

    print("\n" + "=" * 84)
    print("6. OBSERVATION 4: OPERATIONAL LIFETIME METRICS & STRETCHED-EXPONENTIAL FITS")
    print("=" * 84)
    print(
        f"Assembled   (n={n_as}): T80={t80_a:.2f} h, T50={t50_a:.2f} h | "
        f"stretched-exp tau={popt_a[0]:.2f} h, beta={popt_a[1]:.4f}"
    )
    print(
        f"Spin-coated (n={n_sc}): T80={t80_s:.2f} h, T50={t50_s:.2f} h | "
        f"stretched-exp tau={popt_s[0]:.2f} h, beta={popt_s[1]:.4f}"
    )
    print(
        f"Ratios / difference: T80_ratio={t80_a / t80_s:.4f}, T50_ratio={t50_a / t50_s:.4f}, "
        f"tau_ratio={popt_a[0] / popt_s[0]:.4f}, abs_diff_beta={abs(popt_a[1] - popt_s[1]):.4f}"
    )
    print("\nVERIFICATION COMPLETE: EXIT 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
