#!/usr/bin/env python3
"""Standalone public verification script for 10.1016/j.cell.2026.08.050.

Reads raw OOXML <v> and <f> elements directly from the unmodified public
Cell / Elsevier supplemental workbooks (`1-s2.0-S0092867426010615-mmc3.xlsx`
and `1-s2.0-S0092867426010615-mmc4.xlsx`) and recomputes every checksum,
chromatogram comparison, survival-rate overlap, oviposition-preference
comparison, and statistical sensitivity check reported in report.en.md and
report.zh.md.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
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

FILE_MMC3 = "1-s2.0-S0092867426010615-mmc3.xlsx"
FILE_MMC4 = "1-s2.0-S0092867426010615-mmc4.xlsx"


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


def compare_series(
    raw: dict[str, dict[str, dict[str, str | None]]],
    s1: str,
    col1: str,
    r1: int,
    s2: str,
    col2: str,
    r2: int,
    n: int,
) -> tuple[int, int, list[tuple[str, str | None, str, str | None, float]]]:
    exact_v = 0
    exact_num = 0
    diffs: list[tuple[str, str | None, str, str | None, float]] = []
    for k in range(n):
        c1 = f"{col1}{r1 + k}"
        c2 = f"{col2}{r2 + k}"
        v1 = raw[s1].get(c1, {}).get("v")
        v2 = raw[s2].get(c2, {}).get("v")
        if v1 == v2:
            exact_v += 1
        f1 = float(v1) if v1 is not None else float("nan")
        f2 = float(v2) if v2 is not None else float("nan")
        if abs(f1 - f2) <= 1e-9:
            exact_num += 1
        else:
            diffs.append((c1, v1, c2, v2, f2 - f1))
    return exact_v, exact_num, diffs


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify numerical and structural observations in public Source Data for 10.1016/j.cell.2026.08.050."
    )
    parser.add_argument(
        "--dir",
        type=Path,
        required=True,
        help="Directory containing unmodified Elsevier supplemental files mmc3.xlsx and mmc4.xlsx.",
    )
    args = parser.parse_args()

    p_mmc3 = args.dir / FILE_MMC3
    p_mmc4 = args.dir / FILE_MMC4
    for req in (p_mmc3, p_mmc4):
        if not req.is_file():
            print(f"ERROR: Required source file not found: {req.name}", file=sys.stderr)
            return 1

    print("=" * 84)
    print("1. PUBLIC FILE PROVENANCE & WORKBOOK DIMENSIONS")
    print("=" * 84)
    print("Article DOI : 10.1016/j.cell.2026.08.050")
    print("PMID        : 42777705")
    print()
    raw3 = print_workbook_inventory(p_mmc3)
    raw4 = print_workbook_inventory(p_mmc4)

    # ------------------------------------------------------------------
    # Observation 1: Figure 3 Panel E vs Panel I vs Panel K GC-MS chromatogram
    # ------------------------------------------------------------------
    print("=" * 84)
    print("2. OBSERVATION 1: IDENTICAL GC-MS CHROMATOGRAM IN Figure 3 (Panels E, I, and K)")
    print("=" * 84)
    f3 = raw3["Figure 3"]
    ev_ou, en_ou, _ = compare_series(raw3, "Figure 3", "O", 3, "Figure 3", "U", 3, 453)
    ev_oal, en_oal, diffs_oal = compare_series(raw3, "Figure 3", "O", 3, "Figure 3", "AL", 5, 412)
    o_peak_row, o_peak_val = max(((r, float(f3[f"O{r}"]["v"])) for r in range(3, 456)), key=lambda x: x[1])
    s_peak_row, s_peak_val = max(((r, float(f3[f"S{r}"]["v"])) for r in range(3, 456)), key=lambda x: x[1])
    print(f"  Figure 3!O3:O455 (Panel E, 'E. roggenkampii') vs Figure 3!U3:U455 (Panel I, 'E. roggenkampii + 10mg Lys'):")
    print(f"    raw XML <v> exact = {ev_ou}/453, numeric exact = {en_ou}/453")
    print(f"    Panel E / Panel I (+10mg Lys) peak at row {o_peak_row}: raw <v>={f3[f'O{o_peak_row}']['v']!r} ({o_peak_val:.1f}), RT={f3[f'M{o_peak_row}']['v']!r} min")
    print(f"    Panel I baseline 'E. roggenkampii' (S3:S455) peak at row {s_peak_row}: raw <v>={f3[f'S{s_peak_row}']['v']!r} ({s_peak_val:.1f})")
    print(f"  Figure 3!O3:O414 (Panel E) vs Figure 3!AL5:AL416 (Panel K, 'L-Lysine-12C6,14N2'):")
    print(f"    raw XML <v> exact = {ev_oal}/412 (O3:O410 == AL5:AL412), terminal diffs = {len(diffs_oal)}")
    for c1, v1, c2, v2, d in diffs_oal:
        print(f"    diff: Figure 3!{c1}={v1!r} vs Figure 3!{c2}={v2!r} (delta={d:+.1f})")
    print()

    # ------------------------------------------------------------------
    # Observation 2: Cross-panel identical GC-MS chromatograms under distinct labels
    # ------------------------------------------------------------------
    print("=" * 84)
    print("3. OBSERVATION 2: IDENTICAL GC-MS CHROMATOGRAMS ACROSS Figure 1, Figure 3, AND Figure S3")
    print("=" * 84)
    chroma_pairs = [
        ("Figure 1!AB410:AB638 ('G-eggs', Panel J) vs Figure S3!Q3:Q231 ('S-female', Panel D)",
         "Figure 1", "AB", 410, "Figure S3", "Q", 3, 229),
        ("Figure 1!AF410:AF638 ('soil', Panel J) vs Figure S3!V3:V231 ('S-Germ-depleted pod foam', Panel D)",
         "Figure 1", "AF", 410, "Figure S3", "V", 3, 229),
        ("Figure 1!AF410:AF638 ('soil', Panel J) vs Figure S3!AO3:AO231 ('S-Germ-depleted pod foam', Panel M)",
         "Figure 1", "AF", 410, "Figure S3", "AO", 3, 229),
        ("Figure 3!E3:E185 ('sterilized G-pod foams', Panel B) vs Figure S3!E94:E276 ('sterilized G-pod foams/UV', Panel B)",
         "Figure 3", "E", 3, "Figure S3", "E", 94, 183),
        ("Figure S3!E48:E276 ('sterilized G-pod foams/UV', Panel B) vs Figure S3!T3:T231 ('S-Germ-depleted female', Panel D)",
         "Figure S3", "E", 48, "Figure S3", "T", 3, 229),
        ("Figure S3!E48:E276 ('sterilized G-pod foams/UV', Panel B) vs Figure S3!AM3:AM231 ('S-Germ-depleted female', Panel M)",
         "Figure S3", "E", 48, "Figure S3", "AM", 3, 229),
    ]
    for label, s1, c1, r1, s2, c2, r2, n in chroma_pairs:
        ev, en, _ = compare_series(raw3, s1, c1, r1, s2, c2, r2, n)
        first_v = raw3[s1][f"{c1}{r1}"]["v"]
        last_v = raw3[s1][f"{c1}{r1 + n - 1}"]["v"]
        print(f"  {label}:")
        print(f"    raw XML <v> exact = {ev}/{n}, numeric exact = {en}/{n}, first={first_v!r}, last={last_v!r}")
    print()

    # ------------------------------------------------------------------
    # Observation 3: Figure 4 Panel G survival-rate overlap & directional differences
    # ------------------------------------------------------------------
    print("=" * 84)
    print("4. OBSERVATION 3: Figure 4 PANEL G SURVIVAL RATES ('10-6 246-TMP' vs '10-5 246-TMP')")
    print("=" * 84)
    f4 = raw3["Figure 4"]
    groups = {
        "sugar_water": ["BE", "BF", "BG", "BH", "BI", "BJ"],
        "10-6_246-TMP": ["BK", "BL", "BM", "BN", "BO", "BP"],
        "10-5_246-TMP": ["BQ", "BR", "BS", "BT", "BU", "BV"],
        "10-4_246-TMP": ["BW", "BX", "BY", "BZ", "CA", "CB"],
        "10-3_246-TMP": ["CC", "CD", "CE", "CF", "CG", "CH"],
    }
    mats = {
        g: np.array([[float(f4[f"{col}{r}"]["v"]) for col in cols] for r in range(3, 16)], dtype=float)
        for g, cols in groups.items()
    }
    print("  Pairwise exact-cell matches across all 5 dose groups (78 cells per block = 6 reps x 13 timepoints):")
    other_pcts = []
    for g1, g2 in itertools.combinations(groups.keys(), 2):
        eq_cnt = int(np.sum(np.abs(mats[g1] - mats[g2]) <= 1e-9))
        pct = 100.0 * eq_cnt / 78.0
        print(f"    {g1:13s} vs {g2:13s}: {eq_cnt:2d}/78 ({pct:.1f}%)")
        if {g1, g2} != {"10-6_246-TMP", "10-5_246-TMP"}:
            other_pcts.append(pct)
    print(f"  Other dose-pair exact-match range: {min(other_pcts):.1f}% to {max(other_pcts):.1f}%")

    g106 = mats["10-6_246-TMP"]
    g105 = mats["10-5_246-TMP"]
    diff_g = g105 - g106
    exact_g = int(np.sum(np.abs(diff_g) <= 1e-9))
    nz_g = diff_g[np.abs(diff_g) > 1e-9]
    n_neg = int(np.sum(nz_g < 0))
    n_pos = int(np.sum(nz_g > 0))
    binom_p = float(stats.binomtest(n_neg, len(nz_g), 0.5).pvalue)
    print(f"  BK3:BP15 ('10-6') vs BQ3:BV15 ('10-5'): exact={exact_g}/78 ({100.0 * exact_g / 78.0:.1f}%), differing={len(nz_g)}/78")
    for rep in range(6):
        c_a = groups["10-6_246-TMP"][rep]
        c_b = groups["10-5_246-TMP"][rep]
        eq_rep = sum(1 for r in range(3, 16) if f4[f"{c_a}{r}"]["v"] == f4[f"{c_b}{r}"]["v"])
        print(f"    Replicate {rep + 1} ({c_a}3:{c_a}15 vs {c_b}3:{c_b}15): raw XML <v> exact = {eq_rep}/13")
    print(f"  Differing cells direction: 10-5 < 10-6 in {n_neg}/{len(nz_g)}, 10-5 > 10-6 in {n_pos}/{len(nz_g)}, two-sided exact binomial p={binom_p:.6g}")
    print(f"  24 h (row 15) survival mean +/- SD: 10-6={g106[-1].mean():.4f} +/- {g106[-1].std(ddof=1):.4f} | 10-5={g105[-1].mean():.4f} +/- {g105[-1].std(ddof=1):.4f}")
    print()

    # ------------------------------------------------------------------
    # Observation 4: Figure 1 Panel O ('10-3 2,4,6-TMP') vs Figure 2 Panel J ('WT')
    # ------------------------------------------------------------------
    print("=" * 84)
    print("5. OBSERVATION 4: Figure 1 PANEL O ('10-3 2,4,6-TMP') vs Figure 2 PANEL J ('WT')")
    print("=" * 84)
    f1 = raw3["Figure 1"]
    f2 = raw3["Figure 2"]
    pv = raw4["p vaule"]
    ev_eggs, en_eggs, _ = compare_series(raw3, "Figure 1", "AZ", 4, "Figure 2", "F", 92, 8)
    ev_pods, en_pods, diffs_pods = compare_series(raw3, "Figure 1", "AU", 4, "Figure 2", "A", 92, 8)
    print(f"  Eggs preference (Figure 1!AZ4:AZ11 vs Figure 2!F92:F99): raw XML <v> exact = {ev_eggs}/8, numeric exact = {en_eggs}/8")
    print(f"  Egg-pod preference (Figure 1!AU4:AU11 vs Figure 2!A92:A99): raw XML <v> exact = {ev_pods}/8, numeric exact = {en_pods}/8")
    for k in range(8):
        r1 = 4 + k
        r2 = 92 + k
        print(
            f"    Rep {k + 1}: Pods Fig1!AU{r1}={f1[f'AU{r1}']['v']!r} vs Fig2!A{r2}={f2[f'A{r2}']['v']!r} | "
            f"Eggs Fig1!AZ{r1}={f1[f'AZ{r1}']['v']!r} vs Fig2!F{r2}={f2[f'F{r2}']['v']!r}"
        )
    for c1, v1, c2, v2, d in diffs_pods:
        print(f"    Pod diff: Figure 1!{c1}={v1!r} vs Figure 2!{c2}={v2!r} (delta={d:+.5f})")

    print(f"  Reported p-values in {FILE_MMC4} ('p vaule'):")
    print(f"    Figure 1 Panel O egg pods (10-3) [C37]: {pv['C37']['text']!r} | eggs (10-3) [C42]: {pv['C42']['text']!r}")
    print(f"    Figure 2 Panel J egg pods (WT)   [G53]: {pv['G53']['text']!r} | eggs (WT)   [G58]: {pv['G58']['text']!r}")

    f1_pods = np.array([float(f1[f"AU{r}"]["v"]) for r in range(4, 12)], dtype=float)
    f2_pods = np.array([float(f2[f"A{r}"]["v"]) for r in range(92, 100)], dtype=float)
    or36_pods = np.array([float(f2[f"C{r}"]["v"]) for r in range(92, 100)], dtype=float)
    p_t_f1 = float(stats.ttest_ind(f1_pods, or36_pods, equal_var=True).pvalue)
    p_t_f2 = float(stats.ttest_ind(f2_pods, or36_pods, equal_var=True).pvalue)
    p_mw_f1 = float(stats.mannwhitneyu(f1_pods, or36_pods, alternative="two-sided").pvalue)
    p_mw_f2 = float(stats.mannwhitneyu(f2_pods, or36_pods, alternative="two-sided").pvalue)
    p_wsr_f1 = float(stats.wilcoxon(f1_pods).pvalue)
    p_wsr_f2 = float(stats.wilcoxon(f2_pods).pvalue)
    print(f"  Egg pods mean +/- SD: Figure 1 (AU4:AU11)={f1_pods.mean():.5f} +/- {f1_pods.std(ddof=1):.5f} | Figure 2 (A92:A99)={f2_pods.mean():.5f} +/- {f2_pods.std(ddof=1):.5f} (delta={f2_pods.mean() - f1_pods.mean():+.5f})")
    print(f"  One-sample Wilcoxon signed-rank vs 0: Figure 1 p={p_wsr_f1:.6f} | Figure 2 p={p_wsr_f2:.6f}")
    print(f"  WT vs LmOR36-/- (Figure 2!C92:C99) two-sided Mann-Whitney U: Figure 1 p={p_mw_f1:.5f} | Figure 2 p={p_mw_f2:.5f}")
    print(f"  WT vs LmOR36-/- (Figure 2!C92:C99) two-sided Student t-test: Figure 1 p={p_t_f1:.5f} | Figure 2 p={p_t_f2:.5f}")
    print()

    # ------------------------------------------------------------------
    # Observation 5: Identical 19-timepoint column in Figure 4 Panel B
    # ------------------------------------------------------------------
    print("=" * 84)
    print("6. OBSERVATION 5: IDENTICAL 19-TIMEPOINT COLUMN IN Figure 4 PANEL B ('Solitarious-eggs (%)')")
    print("=" * 84)
    ev_ns, en_ns, _ = compare_series(raw3, "Figure 4", "N", 3, "Figure 4", "S", 3, 19)
    n_vals = [f4[f"N{r}"]["v"] for r in range(3, 22)]
    print(f"  Figure 4!N3:N21 (Replicate 1) vs Figure 4!S3:S21 (Replicate 6): raw XML <v> exact = {ev_ns}/19, numeric exact = {en_ns}/19")
    print(f"  Shared 19-point sequence: {n_vals}")
    print()
    print("VERIFICATION COMPLETED SUCCESSFULLY (EXIT 0).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
