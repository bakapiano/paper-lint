#!/usr/bin/env python3
"""Standalone verification script for public Source Data associated with
DOI 10.1038/s41586-026-10164-9 (Nature, 2026).

Reads raw Office Open XML (OOXML) <v>/<f> elements directly from the
unmodified Springer Nature .xlsx Source Data workbooks and recomputes all
checksums, coordinates, segment correspondences, and numerical statistics.
"""

import argparse
import hashlib
import posixpath
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import openpyxl
from scipy import stats

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

EXPECTED_FILES = [
    "41586_2026_10164_MOESM11_ESM.xlsx",
    "41586_2026_10164_MOESM12_ESM.xlsx",
    "41586_2026_10164_MOESM13_ESM.xlsx",
    "41586_2026_10164_MOESM14_ESM.xlsx",
]


def sha256_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def read_xlsx_raw_cells(
    path: Path,
) -> tuple[dict[str, dict[str, dict[str, str | None]]], dict[str, str]]:
    """Return ({sheet: {A1: {v, f, t, text}}}, {sheet: visibility_state})."""
    out: dict[str, dict[str, dict[str, str | None]]] = {}
    states: dict[str, str] = {}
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
            states[name] = sheet_el.attrib.get("state", "visible")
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
    return out, states


def find_exact_segments(
    target: list[float],
    source: list[float | None],
    source_label: str,
    source_col: str,
    min_len: int = 5,
) -> list[tuple[int, int, int, int, int, str, str]]:
    pos: dict[float, list[int]] = defaultdict(list)
    for i, v in enumerate(source):
        if v is not None:
            pos[round(float(v), 6)].append(i)
    visited: set[tuple[int, int]] = set()
    segs: list[tuple[int, int, int, int, int, str, str]] = []
    n_t, n_s = len(target), len(source)
    for j in range(n_t):
        r6 = round(float(target[j]), 6)
        for i in pos.get(r6, []):
            if (j - 1, i - 1) in visited:
                continue
            k = 0
            while (
                j + k < n_t
                and i + k < n_s
                and source[i + k] is not None
                and abs(target[j + k] - float(source[i + k])) <= 1e-9
            ):
                visited.add((j + k, i + k))
                k += 1
            if k >= min_len:
                segs.append((j, j + k - 1, i, i + k - 1, k, source_label, source_col))
    return segs


def find_self_segments(arr: list[float], row_offset: int, min_len: int = 5) -> list[tuple[int, int, int, int, int]]:
    pos: dict[float, list[int]] = defaultdict(list)
    for i, v in enumerate(arr):
        pos[round(float(v), 6)].append(i)
    visited: set[tuple[int, int]] = set()
    segs: list[tuple[int, int, int, int, int]] = []
    n = len(arr)
    for i in range(n):
        for j in pos[round(float(arr[i]), 6)]:
            if j <= i or (i - 1, j - 1) in visited:
                continue
            k = 0
            while i + k < n and j + k < n and abs(arr[i + k] - arr[j + k]) <= 1e-9:
                visited.add((i + k, j + k))
                k += 1
            if k >= min_len:
                segs.append((i + row_offset, i + k - 1 + row_offset, j + row_offset, j + k - 1 + row_offset, k))
    return segs


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify public Source Data for DOI 10.1038/s41586-026-10164-9."
    )
    parser.add_argument(
        "--dir",
        type=Path,
        required=True,
        help="Directory containing the unmodified Springer Nature Source Data .xlsx files.",
    )
    args = parser.parse_args()
    src_dir: Path = args.dir

    missing = [name for name in EXPECTED_FILES if not (src_dir / name).is_file()]
    if missing:
        print(f"ERROR: Missing required Source Data file(s): {', '.join(missing)}", file=sys.stderr)
        return 1

    print("=" * 84)
    print("1. PUBLIC FILE PROVENANCE & WORKBOOK INVENTORY")
    print("=" * 84)
    print("Article DOI : 10.1038/s41586-026-10164-9")
    print("Journal     : Nature, Vol. 651, Issue 8105, pp. 371-376 (2026-02-25)")
    total_sheets = 0
    total_formulas = 0
    raw_by_file: dict[str, dict[str, dict[str, dict[str, str | None]]]] = {}
    for fname in EXPECTED_FILES:
        fpath = src_dir / fname
        sha, size = sha256_file(fpath)
        raw, states = read_xlsx_raw_cells(fpath)
        raw_by_file[fname] = raw
        wb = openpyxl.load_workbook(fpath, data_only=False)
        n_f = sum(1 for sh in raw.values() for c in sh.values() if c["f"] is not None)
        total_sheets += len(wb.sheetnames)
        total_formulas += n_f
        print(f"\nFile name   : {fname}")
        print(f"File size   : {size} bytes")
        print(f"SHA-256     : {sha}")
        print(f"Sheets      : {len(wb.sheetnames)} (formulas={n_f})")
        for sname in wb.sheetnames:
            ws = wb[sname]
            sf = sum(1 for c in raw.get(sname, {}).values() if c["f"] is not None)
            print(
                f"  - '{sname}': state={states.get(sname, 'visible')}, "
                f"max_row={ws.max_row}, max_column={ws.max_column}, formulas={sf}"
            )
        wb.close()
    print(f"\nTotal sheets across 4 workbooks: {total_sheets}; total formula cells: {total_formulas}")

    # ------------------------------------------------------------------
    # Observation 1: 41586_2026_10164_MOESM13_ESM.xlsx :: Fig. 3b vs Fig. 3a
    # ------------------------------------------------------------------
    print("\n" + "=" * 84)
    print("2. OBSERVATION 1: Fig. 3b SEGMENT CORRESPONDENCES WITH Fig. 3a & EDGE PATTERNS")
    print("   File: 41586_2026_10164_MOESM13_ESM.xlsx")
    print("=" * 84)
    f3 = src_dir / "41586_2026_10164_MOESM13_ESM.xlsx"
    xml3 = raw_by_file[f3.name]
    wb3 = openpyxl.load_workbook(f3, data_only=True)
    ws3a, ws3b = wb3["Fig. 3a"], wb3["Fig. 3b"]
    dry3a = [ws3a.cell(r, 2).value for r in range(3, ws3a.max_row + 1)]
    wet3a = [ws3a.cell(r, 3).value for r in range(3, ws3a.max_row + 1)]
    t3b = [float(ws3b.cell(r, 1).value) for r in range(2, ws3b.max_row + 1)]
    v3b = [float(ws3b.cell(r, 2).value) for r in range(2, ws3b.max_row + 1)]

    segs_dry = find_exact_segments(v3b, dry3a, "Fig. 3a Dry (Col B)", "B", min_len=5)
    segs_wet = find_exact_segments(v3b, wet3a, "Fig. 3a Fully wet (Col C)", "C", min_len=5)
    all_segs = sorted(segs_dry + segs_wet, key=lambda x: x[0])

    m_dry = np.zeros(len(v3b), dtype=bool)
    m_wet = np.zeros(len(v3b), dtype=bool)
    raw_xml_exact_total = 0
    for idx, (j0, j1, i0, i1, k, label, scol) in enumerate(all_segs, 1):
        if scol == "B":
            m_dry[j0 : j1 + 1] = True
        else:
            m_wet[j0 : j1 + 1] = True
        xml_ex = sum(
            1
            for offset in range(k)
            if xml3["Fig. 3b"].get(f"B{j0 + 2 + offset}", {}).get("v")
            == xml3["Fig. 3a"].get(f"{scol}{i0 + 3 + offset}", {}).get("v")
        )
        raw_xml_exact_total += xml_ex
        v_start = xml3["Fig. 3b"][f"B{j0 + 2}"]["v"]
        v_end = xml3["Fig. 3b"][f"B{j1 + 2}"]["v"]
        print(
            f"  Seg {idx:2d}: Fig. 3b B{j0 + 2}:B{j1 + 2} (len={k:3d}, t={t3b[j0]:.2f}..{t3b[j1]:.2f} s) "
            f"== {label} {scol}{i0 + 3}:{scol}{i1 + 3} | raw_xml_exact={xml_ex}/{k} "
            f"| start_v={v_start}, end_v={v_end}"
        )

    m_any = m_dry | m_wet
    v3b_arr = np.array(v3b)
    off_mask = v3b_arr < 1.0
    on_mask = v3b_arr > 20.0
    print(
        f"\n  Segment summary: {len(all_segs)} contiguous segments ({len(segs_dry)} Dry, {len(segs_wet)} Fully wet); "
        f"{int(m_any.sum())}/{len(v3b)} ({100.0 * m_any.mean():.1f}%) rows match Fig. 3a "
        f"(raw OOXML <v> exact: {raw_xml_exact_total}/{int(m_any.sum())})."
    )
    print(
        f"  Dry segments total  : {int(m_dry.sum())} rows; OFF baseline (<1 mV): "
        f"{int(m_dry[off_mask].sum())}/{int(off_mask.sum())} ({100.0 * m_dry[off_mask].mean():.1f}%)."
    )
    print(
        f"  Wet segments total  : {int(m_wet.sum())} rows; ON plateau (>20 mV): "
        f"{int(m_wet[on_mask].sum())}/{int(on_mask.sum())} ({100.0 * m_wet[on_mask].mean():.1f}%)."
    )

    print("\n  Falling-edge cell pairs in Fig. 3b (B480:B493 vs B1059:B1072):")
    for offset in range(14):
        r1, r2 = 480 + offset, 1059 + offset
        s1 = xml3["Fig. 3b"][f"B{r1}"]["v"]
        s2 = xml3["Fig. 3b"][f"B{r2}"]["v"]
        diff = float(s2) - float(s1)
        print(f"    B{r1} (raw_v={s1}) <-> B{r2} (raw_v={s2}) | diff={diff:+.6f}")

    print("\n  Additional shared-trailing-decimal cells in Fig. 3b:")
    for ref in ["B694", "B706", "B707", "B709", "B1048", "B1067"]:
        print(f"    {ref}: raw_v={xml3['Fig. 3b'][ref]['v']}")
    diff_1048_1067 = float(xml3["Fig. 3b"]["B1067"]["v"]) - float(xml3["Fig. 3b"]["B1048"]["v"])
    print(f"    B1067 - B1048 = {diff_1048_1067:+.6f}")

    # ------------------------------------------------------------------
    # Observation 2: 41586_2026_10164_MOESM14_ESM.xlsx :: Fig. 4e
    # ------------------------------------------------------------------
    print("\n" + "=" * 84)
    print("3. OBSERVATION 2: Fig. 4e NEAR-INTEGER PULSE AMPLITUDES IN CHANNELS V3..V9")
    print("   File: 41586_2026_10164_MOESM14_ESM.xlsx")
    print("=" * 84)
    f4 = src_dir / "41586_2026_10164_MOESM14_ESM.xlsx"
    xml4 = raw_by_file[f4.name]
    wb4 = openpyxl.load_workbook(f4, data_only=True)
    ws4e = wb4["Fig. 4e"]

    big_v3_v9: list[tuple[str, str, int, str, float, int, float]] = []
    small_v3_v9: list[float] = []
    big_v1_v2: list[tuple[str, str, int, str, float, int, float]] = []

    print("  Per-channel summary (Rows 3..23, n=21 timepoints per channel):")
    for c in range(2, 11):
        hdr = str(ws4e.cell(1, c).value)
        col_l = openpyxl.utils.get_column_letter(c)
        col_vals = np.array([float(ws4e.cell(r, c).value) for r in range(3, 24)], dtype=float)
        p2p = float(col_vals.max() - col_vals.min())
        stripped = col_vals - np.round(col_vals)
        sp2p = float(stripped.max() - stripped.min())
        col_big = []
        for r in range(3, 24):
            v = float(ws4e.cell(r, c).value)
            raw_v = str(xml4["Fig. 4e"][f"{col_l}{r}"]["v"])
            if abs(v) > 0.5:
                nearest = int(round(v))
                res = v - nearest
                col_big.append((hdr, col_l, r, raw_v, v, nearest, res))
            elif c >= 4:
                small_v3_v9.append(v)
        max_r = max(abs(x[6]) for x in col_big)
        p_col = (2.0 * max_r) ** len(col_big) if max_r < 0.5 else 1.0
        print(
            f"    {hdr} (Col {col_l}): n_big(|V|>0.5)={len(col_big):2d}, "
            f"max|v-round(v)|={max_r:.6f}, P_unif={p_col:.2e}, "
            f"reported_p2p={p2p:.6f} ({p2p:.3f}), stripped_p2p={sp2p:.6f} ({sp2p:.3f})"
        )
        if c >= 4:
            big_v3_v9.extend(col_big)
        else:
            big_v1_v2.extend(col_big)

    res_big = np.array([x[6] for x in big_v3_v9], dtype=float)
    abs_res_big = np.abs(res_big)
    small_arr = np.array(small_v3_v9, dtype=float)
    max_abs = float(abs_res_big.max())
    p_all = (2.0 * max_abs) ** len(res_big)
    ks_d, ks_p = stats.kstest(abs_res_big, "uniform", args=(0.0, 0.5))
    mw_u, mw_p = stats.mannwhitneyu(abs_res_big, np.abs(small_arr), alternative="two-sided")
    abs_v12 = np.abs([x[6] for x in big_v1_v2])
    ks12_d, ks12_p = stats.kstest(abs_v12, "uniform", args=(0.0, 0.5))

    print(
        f"\n  Pooled V3..V9 pulses (N={len(res_big)}): "
        f"max|v-round(v)|={max_abs:.6f}, median|res|={float(np.median(abs_res_big)):.6f}, "
        f"SD={float(res_big.std(ddof=1)):.6f}"
    )
    print(
        f"  V3..V9 baseline (|V|<=0.5 mV, n={len(small_arr)}): "
        f"max|s|={float(np.max(np.abs(small_arr))):.6f}, "
        f"median|s|={float(np.median(np.abs(small_arr))):.6f}, "
        f"SD={float(small_arr.std(ddof=1)):.6f}"
    )
    print(
        f"  Exact uniform probability P(all {len(res_big)} <= {max_abs:.6f}) = {p_all:.2e} "
        f"| KS D={float(ks_d):.4f} ({float(ks_d):.6f}), p={float(ks_p):.2e}"
    )
    print(f"  Two-sided Mann-Whitney U (|res_big| vs |baseline|): U={float(mw_u):.1f}, p={float(mw_p):.4f}")
    print(
        f"  Adjacent channels V1..V2 (N={len(big_v1_v2)}): "
        f"max|v-round(v)|={float(abs_v12.max()):.6f}, KS D={float(ks12_d):.4f}, p={float(ks12_p):.4f}"
    )

    print(f"\n  Complete enumeration of all {len(big_v3_v9)} pulses (|V|>0.5 mV) in V3..V9:")
    for hdr, col_l, r, raw_v, v, nearest, res in big_v3_v9:
        print(f"    {hdr} {col_l}{r}: raw_v={raw_v} | nearest_int={nearest:+3d} | residual={res:+.6f}")
    wb4.close()

    # ------------------------------------------------------------------
    # Observation 3: 41586_2026_10164_MOESM13_ESM.xlsx :: Fig. 3e
    # ------------------------------------------------------------------
    print("\n" + "=" * 84)
    print("4. OBSERVATION 3: Fig. 3e REPEATED TAIL SEGMENTS IN 10 uL/min AND 20 uL/min")
    print("   File: 41586_2026_10164_MOESM13_ESM.xlsx")
    print("=" * 84)
    ws3e = wb3["Fig. 3e"]
    for lbl, col_idx, col_l, cut_row in [
        ("10 uL/min", 5, "E", 1688),
        ("20 uL/min", 8, "H", 1737),
    ]:
        arr = [
            float(ws3e.cell(r, col_idx).value)
            for r in range(3, ws3e.max_row + 1)
            if isinstance(ws3e.cell(r, col_idx).value, (int, float))
        ]
        segs = find_self_segments(arr, 3, min_len=5)
        full_arr = np.array(arr, dtype=float)
        trunc_arr = np.array(arr[: cut_row - 3], dtype=float)
        t_end = xml3["Fig. 3e"][f"{openpyxl.utils.get_column_letter(col_idx - 1)}1746"]["v"]
        print(
            f"  {lbl} (Col {col_l}): n_full={len(full_arr)} (end row 1746, t={t_end} s), "
            f"n_trunc={len(trunc_arr)}, self-matching segments={len(segs)}"
        )
        print(
            f"    full_mean={full_arr.mean():.6f} (SD={full_arr.std(ddof=1):.6f}) | "
            f"trunc_mean={trunc_arr.mean():.6f} (SD={trunc_arr.std(ddof=1):.6f}) | "
            f"delta_mean={full_arr.mean() - trunc_arr.mean():+.6f} ({full_arr.mean() - trunc_arr.mean():+.5f})"
        )
        for r1a, r1b, r2a, r2b, k in sorted(segs, key=lambda x: x[2]):
            xml_ex = sum(
                1
                for offset in range(k)
                if xml3["Fig. 3e"].get(f"{col_l}{r2a + offset}", {}).get("v")
                == xml3["Fig. 3e"].get(f"{col_l}{r1a + offset}", {}).get("v")
            )
            v_start = xml3["Fig. 3e"][f"{col_l}{r2a}"]["v"]
            v_end = xml3["Fig. 3e"][f"{col_l}{r2b}"]["v"]
            print(
                f"    {col_l}{r2a}:{col_l}{r2b} (len={k:2d}) == {col_l}{r1a}:{col_l}{r1b} "
                f"| raw_xml_exact={xml_ex}/{k} | start_v={v_start}, end_v={v_end}"
            )
    wb3.close()

    # ------------------------------------------------------------------
    # Observation 4: 41586_2026_10164_MOESM12_ESM.xlsx :: Fig. 2j & Fig. 2k
    # ------------------------------------------------------------------
    print("\n" + "=" * 84)
    print("5. OBSERVATION 4: Fig. 2j HISTOGRAM TOTALS & Fig. 2k SHARED-TAIL REPLICATES")
    print("   File: 41586_2026_10164_MOESM12_ESM.xlsx")
    print("=" * 84)
    f2 = src_dir / "41586_2026_10164_MOESM12_ESM.xlsx"
    xml2 = raw_by_file[f2.name]
    wb2 = openpyxl.load_workbook(f2, data_only=True)
    ws2j = wb2["Fig. 2j"]
    print("  Fig. 2j frequency sums across all 6 histograms:")
    for label, col, r1, r2 in [
        ("dv-Base (B2:B12)", 2, 2, 12),
        ("dv-Middle (D2:D15)", 4, 2, 15),
        ("dv-Apex (F2:F10)", 6, 2, 10),
        ("dt-Apex (B19:B32)", 2, 19, 32),
        ("dt-Middle (D19:D31; header C18='dv (μm)-Middle')", 4, 19, 31),
        ("dt-Base (F19:F32; header E18='dv (μm)-Base')", 6, 19, 32),
    ]:
        vals = [float(ws2j.cell(r, col).value) for r in range(r1, r2 + 1) if ws2j.cell(r, col).value is not None]
        s_val = sum(vals)
        print(f"    {label}: bins={len(vals):2d}, sum={s_val:.6f}, deficit_from_1={1.0 - s_val:+.6f}")

    print("\n  Fig. 2j raw OOXML <v> cells in dv-Apex (F4:F10) vs dt-Middle (D29:D31):")
    for ref in ["F4", "F5", "F6", "F7", "F8", "F9", "F10", "D29", "D30", "D31"]:
        raw_v = xml2["Fig. 2j"][ref]["v"]
        fv = float(raw_v)
        print(f"    {ref}: raw_v={raw_v} | x180={fv * 180.0:.4f} | x3393={fv * 3393.0:.4f}")
    print(f"    Exact XML equality F9 == D29: {xml2['Fig. 2j']['F9']['v'] == xml2['Fig. 2j']['D29']['v']}")
    print(
        f"    Exact XML equality F10 == D30 == D31: "
        f"{xml2['Fig. 2j']['F10']['v'] == xml2['Fig. 2j']['D30']['v'] == xml2['Fig. 2j']['D31']['v']}"
    )
    print(
        f"    Row 18 headers: A18={ws2j['A18'].value!r}, C18={ws2j['C18'].value!r}, E18={ws2j['E18'].value!r}"
    )

    ws2k = wb2["Fig. 2k"]
    d4_raw = xml2["Fig. 2k"]["D4"]["v"]
    d5_raw = xml2["Fig. 2k"]["D5"]["v"]
    d4, d5 = float(d4_raw), float(d5_raw)
    apex_sa = np.array([float(ws2k.cell(r, 4).value) for r in range(2, 6)], dtype=float)
    base_sa = np.array([float(ws2k.cell(r, 2).value) for r in range(2, 6)], dtype=float)
    t4, p4 = stats.ttest_ind(apex_sa, base_sa, equal_var=False)
    t3, p3 = stats.ttest_ind(apex_sa[:3], base_sa, equal_var=False)
    print("\n  Fig. 2k Surface area (m2/g) Apex (D2:D5) vs Base (B2:B5):")
    print(f"    D4 raw_v={d4_raw} | D5 raw_v={d5_raw} | D5 - D4 = {d5 - d4:+.10f} ({d5 - d4:+.5f})")
    print(
        f"    Apex (n=4): mean={apex_sa.mean():.6f}, SD={apex_sa.std(ddof=1):.6f} | "
        f"Base (n=4): mean={base_sa.mean():.6f}, SD={base_sa.std(ddof=1):.6f}"
    )
    print(f"    Welch t-test (n=4 vs n=4): t={float(t4):.4f}, p={float(p4):.5f}")
    print(
        f"    Welch t-test excluding D5 (n=3 vs n=4): "
        f"Apex mean={apex_sa[:3].mean():.6f}, SD={apex_sa[:3].std(ddof=1):.6f}, "
        f"t={float(t3):.4f}, p={float(p3):.5f}"
    )
    wb2.close()

    print("\n" + "=" * 84)
    print("ALL VERIFICATION CHECKS COMPLETED SUCCESSFULLY (EXIT 0).")
    print("=" * 84)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
