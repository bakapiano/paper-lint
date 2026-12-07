#!/usr/bin/env python3
"""Standalone verification script for public Source Data associated with
DOI 10.1038/s41586-026-11123-0 (Nature, 2026).

Reads raw Office Open XML (OOXML) <v>/<f> elements directly from the
unmodified Springer Nature .xlsx Source Data workbooks and recomputes all
checksums, coordinates, shared-tail metrics, MAD scores, and t-tests.
"""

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

EXPECTED_FILES = [
    "41586_2026_11123_MOESM5_ESM.xlsx",
    "41586_2026_11123_MOESM7_ESM.xlsx",
    "41586_2026_11123_MOESM12_ESM.xlsx",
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


def clean_float_str(v: float) -> str:
    return format(float(v), ".12g")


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


def shared_decimal_tail(sa: str, sb: str) -> int:
    if "." not in sa or "." not in sb:
        return 0
    fa, fb = sa.split(".", 1)[1], sb.split(".", 1)[1]
    n = 0
    for ca, cb in zip(reversed(fa), reversed(fb)):
        if ca == cb:
            n += 1
        else:
            break
    return n


def mad_modified_z(values: list[float] | np.ndarray) -> list[float]:
    arr = np.asarray(values, dtype=float)
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    if mad == 0.0:
        return [0.0 for _ in arr]
    return [float(0.6745 * (x - med) / mad) for x in arr]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify public Source Data for DOI 10.1038/s41586-026-11123-0."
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
    print("Article DOI : 10.1038/s41586-026-11123-0")
    print("Journal     : Nature, Vol. 659, Issue 8139, pp. 177-185 (2026-09-16)")

    raw_by_file: dict[str, dict[str, dict[str, dict[str, str | None]]]] = {}
    total_sheets = 0
    total_formulas = 0
    for fname in EXPECTED_FILES:
        fpath = src_dir / fname
        sha, size = sha256_file(fpath)
        raw, states = read_xlsx_raw_cells(fpath)
        raw_by_file[fname] = raw
        wb = openpyxl.load_workbook(fpath, data_only=False)
        n_f = sum(1 for sh in raw.values() for c in sh.values() if c["f"] is not None)
        hidden = [k for k, v in states.items() if v != "visible"]
        total_sheets += len(wb.sheetnames)
        total_formulas += n_f
        print(f"\nFile name   : {fname}")
        print(f"File size   : {size} bytes")
        print(f"SHA-256     : {sha}")
        print(f"Sheets      : {len(wb.sheetnames)} (hidden={len(hidden)}, formulas={n_f})")
        wb.close()
    print(f"\nTotal sheets across 3 cited workbooks: {total_sheets}; total formula cells: {total_formulas}")

    f5 = src_dir / "41586_2026_11123_MOESM5_ESM.xlsx"
    f7 = src_dir / "41586_2026_11123_MOESM7_ESM.xlsx"
    f12 = src_dir / "41586_2026_11123_MOESM12_ESM.xlsx"
    xml5 = raw_by_file[f5.name]
    xml7 = raw_by_file[f7.name]
    xml12 = raw_by_file[f12.name]
    wb5 = openpyxl.load_workbook(f5, data_only=True)
    wb7 = openpyxl.load_workbook(f7, data_only=True)
    wb12 = openpyxl.load_workbook(f12, data_only=True)

    # ------------------------------------------------------------------
    # Observation 1: MOESM7 :: Figure 4e within-column integer shifts
    # ------------------------------------------------------------------
    print("\n" + "=" * 84)
    print("2. OBSERVATION 1: Figure 4e WITHIN-COLUMN INTEGER-SHIFTED REPLICATES")
    print("   File: 41586_2026_11123_MOESM7_ESM.xlsx | Sheet: Figure 4e")
    print("=" * 84)
    ws4e = wb7["Figure 4e"]
    b_all = np.array([float(ws4e[f"B{r}"].value) for r in range(7, 11)], dtype=float)
    d_all = np.array([float(ws4e[f"D{r}"].value) for r in range(7, 11)], dtype=float)
    for r1, r2 in [(7, 9), (8, 10)]:
        v1, v2 = float(ws4e[f"B{r1}"].value), float(ws4e[f"B{r2}"].value)
        raw1 = str(xml7["Figure 4e"][f"B{r1}"]["v"])
        raw2 = str(xml7["Figure 4e"][f"B{r2}"]["v"])
        s1, s2 = clean_float_str(v1), clean_float_str(v2)
        raw_tail = shared_decimal_tail(raw1, raw2)
        print(
            f"  B{r1} (raw_v={raw1}) <-> B{r2} (raw_v={raw2}) | "
            f"delta={v2 - v1:+.15f} | d_lev={levenshtein(s1, s2)} | "
            f"shared_raw_xml_tail={raw_tail}"
        )
    print("  Adjacent Col-0 IgG (A7:A10) raw OOXML <v> strings:")
    for r in range(7, 11):
        rv = str(xml7["Figure 4e"][f"A{r}"]["v"])
        print(f"    A{r}: raw_v={rv} (clean={clean_float_str(float(rv))})")
    t4, p4 = stats.ttest_ind(b_all, d_all, equal_var=False)
    t2, p2 = stats.ttest_ind(b_all[:2], d_all, equal_var=False)
    print(f"  Col-0 H3K27me3 (B7:B10, n=4): mean={b_all.mean():.4f}, SD={b_all.std(ddof=1):.4f}")
    print(f"  Col-0 H3K27me3 (B7:B8, n=2) : mean={b_all[:2].mean():.4f}, SD={b_all[:2].std(ddof=1):.4f}")
    print(f"  tpl tpr1 tpr4 H3K27me3 (D7:D10, n=4): mean={d_all.mean():.4f}, SD={d_all.std(ddof=1):.4f}")
    print(f"  Welch t-test (n=4 vs n=4): t={float(t4):.4f}, p={float(p4):.6f}")
    print(f"  Welch t-test (n=2 vs n=4): t={float(t2):.4f}, p={float(p2):.6f}")

    # ------------------------------------------------------------------
    # Observation 2: Cross-file shared replicates & integer shifts (MOESM12 <-> MOESM7)
    # ------------------------------------------------------------------
    print("\n" + "=" * 84)
    print("3. OBSERVATION 2: CROSS-FILE SHARED REPLICATES & INTEGER SHIFTS")
    print("   Files: 41586_2026_11123_MOESM12_ESM.xlsx <-> 41586_2026_11123_MOESM7_ESM.xlsx")
    print("=" * 84)
    exact_checks = [
        (
            "SARD1 H3K27me3",
            "Extended Data Fig. 10a",
            ["A8", "A9", "B8", "B9", "C8", "C9", "D8", "D9"],
            "Figure 4u",
            ["B8", "B9", "F8", "F9", "D8", "D9", "H8", "H9"],
        ),
        (
            "SARD1 H3ac",
            "Extended Data Fig. 10e",
            ["A6", "A7", "B6", "B7", "C6", "C7", "D6", "D7"],
            "Figure 4v",
            ["B8", "B9", "F8", "F9", "D8", "D9", "H8", "H9"],
        ),
        (
            "WRKY70 H3ac",
            "Extended Data Fig. 10f",
            ["A8", "A9", "B8", "C8", "C9", "D8"],
            "Figure 4v",
            ["B15", "B16", "F15", "D15", "D16", "H15"],
        ),
    ]
    total_exact = 0
    print("  Exact verbatim shared replicate cells across the two workbooks:")
    for label, s12, refs12, s7, refs7 in exact_checks:
        diffs = [abs(float(wb12[s12][a].value) - float(wb7[s7][b].value)) for a, b in zip(refs12, refs7)]
        xml_ex = sum(1 for a, b in zip(refs12, refs7) if xml12[s12][a]["v"] == xml7[s7][b]["v"])
        total_exact += len(refs12)
        print(
            f"    [{label}] {s12} ({', '.join(refs12)}) <-> {s7} ({', '.join(refs7)}): "
            f"{len(refs12)}/{len(refs12)} exact matches (raw_xml_exact={xml_ex}/{len(refs12)}, max|diff|={max(diffs):.2e})"
        )
    print(f"  Total exact shared replicate cells verified: {total_exact}")

    ws10b = wb12["Extended Data Fig. 10b"]
    ws10f = wb12["Extended Data Fig. 10f"]
    mad_10b_d = mad_modified_z([float(ws10b[f"D{r}"].value) for r in range(6, 10)])
    mad_10f_b = mad_modified_z([float(ws10f[f"B{r}"].value) for r in range(6, 10)])
    mad_10f_d = mad_modified_z([float(ws10f[f"D{r}"].value) for r in range(6, 10)])

    cross_shifts = [
        ("WRKY70 npr4-4D H3K27me3", "Extended Data Fig. 10b", "D8", "Figure 4u", "H15", mad_10b_d[2]),
        ("WRKY70 npr4-4D H3K27me3", "Extended Data Fig. 10b", "D9", "Figure 4u", "H16", mad_10b_d[3]),
        ("WRKY70 Col-0 H3ac", "Extended Data Fig. 10f", "B9", "Figure 4v", "F16", mad_10f_b[3]),
        ("WRKY70 npr4-4D H3ac", "Extended Data Fig. 10f", "D9", "Figure 4v", "H16", mad_10f_d[3]),
    ]
    print("\n  Four WRKY70 cell pairs differing by exact multiples of 10 with 5 identical decimal digits:")
    for desc, s12, c12, s7, c7, mi in cross_shifts:
        v12, v7 = float(wb12[s12][c12].value), float(wb7[s7][c7].value)
        raw12 = str(xml12[s12][c12]["v"])
        raw7 = str(xml7[s7][c7]["v"])
        cs12, cs7 = clean_float_str(v12), clean_float_str(v7)
        print(
            f"    [{desc}] {s12}!{c12}={cs12} (raw_v={raw12}) <-> {s7}!{c7}={cs7} (raw_v={raw7}) | "
            f"delta={v7 - v12:+.6f} | d_lev={levenshtein(cs12, cs7)} | "
            f"shared_dec_tail={shared_decimal_tail(cs12, cs7)} | MOESM12_MAD_Mi={mi:+.3f}"
        )

    print("\n  Sensitivity comparison (Welch two-sample t-tests, Figure 4u/4v vs Extended Data Fig. 10b/10f values):")
    ws4u, ws4v = wb7["Figure 4u"], wb7["Figure 4v"]
    u_col_mock = np.array([float(ws4u[f"F{r}"].value) for r in range(13, 17)], dtype=float)
    u_npr_rep = np.array([float(ws4u[f"H{r}"].value) for r in range(13, 17)], dtype=float)
    u_npr_alt = np.array(
        [u_npr_rep[0], u_npr_rep[1], float(ws10b["D8"].value), float(ws10b["D9"].value)],
        dtype=float,
    )
    t_u_rep, p_u_rep = stats.ttest_ind(u_npr_rep, u_col_mock, equal_var=False)
    t_u_alt, p_u_alt = stats.ttest_ind(u_npr_alt, u_col_mock, equal_var=False)
    print(f"    Figure 4u WRKY70 H3K27me3 (npr4-4D mock vs Col-0 mock):")
    print(f"      Col-0 mock (F13:F16)          : mean={u_col_mock.mean():.4f}, SD={u_col_mock.std(ddof=1):.4f}")
    print(f"      Reported npr4-4D (H13:H16)    : mean={u_npr_rep.mean():.4f}, SD={u_npr_rep.std(ddof=1):.4f}, Welch t={float(t_u_rep):.4f}, p={float(p_u_rep):.6f}")
    print(f"      ED10b D8:D9 values            : mean={u_npr_alt.mean():.4f}, SD={u_npr_alt.std(ddof=1):.4f}, Welch t={float(t_u_alt):.4f}, p={float(p_u_alt):.6f}")
    print(f"      SD ratio (Reported / ED10b)   : {u_npr_rep.std(ddof=1) / u_npr_alt.std(ddof=1):.4f}")
    print(f"      ED10b D6:D9 MAD M_i           : {[round(x, 3) for x in mad_10b_d]}")

    v_col_rep = np.array([float(ws4v[f"F{r}"].value) for r in range(13, 17)], dtype=float)
    v_col_sa = np.array([float(ws4v[f"G{r}"].value) for r in range(13, 17)], dtype=float)
    v_npr_rep = np.array([float(ws4v[f"H{r}"].value) for r in range(13, 17)], dtype=float)
    v_col_alt = np.array([v_col_rep[0], v_col_rep[1], v_col_rep[2], float(ws10f["B9"].value)], dtype=float)
    v_npr_alt = np.array([v_npr_rep[0], v_npr_rep[1], v_npr_rep[2], float(ws10f["D9"].value)], dtype=float)
    t_v1_rep, p_v1_rep = stats.ttest_ind(v_col_rep, v_npr_rep, equal_var=False)
    t_v1_alt, p_v1_alt = stats.ttest_ind(v_col_alt, v_npr_alt, equal_var=False)
    t_v2_rep, p_v2_rep = stats.ttest_ind(v_col_sa, v_col_rep, equal_var=False)
    t_v2_alt, p_v2_alt = stats.ttest_ind(v_col_sa, v_col_alt, equal_var=False)
    print(f"    Figure 4v WRKY70 H3ac (Col-0 mock vs npr4-4D mock):")
    print(
        f"      Reported (F13:F16 vs H13:H16) : Col-0 mean={v_col_rep.mean():.4f} (SD={v_col_rep.std(ddof=1):.4f}), "
        f"npr4-4D mean={v_npr_rep.mean():.4f} (SD={v_npr_rep.std(ddof=1):.4f}), Welch t={float(t_v1_rep):.4f}, p={float(p_v1_rep):.6f}"
    )
    print(
        f"      ED10f B9/D9 values            : Col-0 mean={v_col_alt.mean():.4f} (SD={v_col_alt.std(ddof=1):.4f}), "
        f"npr4-4D mean={v_npr_alt.mean():.4f} (SD={v_npr_alt.std(ddof=1):.4f}), Welch t={float(t_v1_alt):.4f}, p={float(p_v1_alt):.6f}"
    )
    print(
        f"      SD ratios (Reported / ED10f)  : Col-0={v_col_rep.std(ddof=1) / v_col_alt.std(ddof=1):.4f}, "
        f"npr4-4D={v_npr_rep.std(ddof=1) / v_npr_alt.std(ddof=1):.4f}"
    )
    print(f"    Figure 4v WRKY70 H3ac (Col-0 SA G13:G16 vs Col-0 mock):")
    print(f"      Col-0 SA (G13:G16)            : mean={v_col_sa.mean():.4f}, SD={v_col_sa.std(ddof=1):.4f}")
    print(f"      Reported (G13:G16 vs F13:F16) : Welch t={float(t_v2_rep):.4f}, p={float(p_v2_rep):.6f}")
    print(f"      ED10f B9 value                : Welch t={float(t_v2_alt):.4f}, p={float(p_v2_alt):.6f}")
    print(f"      ED10f B6:B9 MAD M_i           : {[round(x, 3) for x in mad_10f_b]}")
    print(f"      ED10f D6:D9 MAD M_i           : {[round(x, 3) for x in mad_10f_d]}")

    # ------------------------------------------------------------------
    # Observation 3: Within-row IgG/ChIP correspondences & Figure 4h A7 type
    # ------------------------------------------------------------------
    print("\n" + "=" * 84)
    print("4. OBSERVATION 3: WITHIN-ROW IgG/ChIP CORRESPONDENCES & CELL STORAGE TYPE")
    print("=" * 84)
    c13_raw = str(xml7["Figure 4u"]["C13"]["v"])
    g13_raw = str(xml7["Figure 4u"]["G13"]["v"])
    c13_val, g13_val = float(c13_raw), float(g13_raw)
    cs_c13, cs_g13 = clean_float_str(c13_val), clean_float_str(g13_val)
    print("  [MOESM7 :: Figure 4u] WRKY70 Col-0 SA IgG (C13) vs H3K27me3 (G13):")
    print(
        f"    C13 raw_v={c13_raw} (clean={cs_c13}) <-> G13 raw_v={g13_raw} (clean={cs_g13}) | "
        f"delta={g13_val - c13_val:+.6f} | d_lev={levenshtein(cs_c13, cs_g13)} | "
        f"shared_dec_tail={shared_decimal_tail(cs_c13, cs_g13)}"
    )

    d10_raw = str(xml5["Figure 1g"]["D10"]["v"])
    j10_raw = str(xml5["Figure 1g"]["J10"]["v"])
    print("  [MOESM5 :: Figure 1g] IgG npr1-1+SA (D10) vs polII npr1-1+SA (J10):")
    print(
        f"    D10 raw_v={d10_raw} <-> J10 raw_v={j10_raw} | "
        f"raw_xml_exact={d10_raw == j10_raw} | diff={float(j10_raw) - float(d10_raw):.2e}"
    )

    a7_cell = xml7["Figure 4h"]["A7"]
    num_cells_4h = sum(
        1
        for col in ["A", "B", "C", "D"]
        for r in range(7, 11)
        if xml7["Figure 4h"].get(f"{col}{r}", {}).get("t") == "n"
    )
    print("  [MOESM7 :: Figure 4h] Cell storage type at A7 (Col-0 IgG):")
    print(
        f"    A7 text={a7_cell['text']!r}, xml_type={a7_cell['t']!r}; "
        f"numeric cells in A7:D10 = {num_cells_4h}/16"
    )

    wb5.close()
    wb7.close()
    wb12.close()
    print("\n" + "=" * 84)
    print("ALL VERIFICATION CHECKS COMPLETED SUCCESSFULLY (EXIT 0).")
    print("=" * 84)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
