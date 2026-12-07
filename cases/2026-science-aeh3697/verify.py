#!/usr/bin/env python3
"""Standalone verification script for 10.1126/science.aeh3697 (data.xlsx).

Reads raw Office Open XML (<v> and <f>) elements directly from the unmodified
public workbook archive and cross-checks worksheet structure with openpyxl.
Dependencies: Python 3.10+ standard library, openpyxl, numpy.
"""

from __future__ import annotations

import argparse
import hashlib
import posixpath
import sys
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import numpy as np
import openpyxl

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


def round_sig_half_up(x: float, sig: int = 6) -> float:
    d = Decimal(str(x))
    adj = d.adjusted()
    exp = Decimal("1e" + str(adj - sig + 1))
    return float(d.quantize(exp, rounding=ROUND_HALF_UP))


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


def resolve_input_file(file_arg: str | None, dir_arg: str | None) -> Path:
    if file_arg:
        p = Path(file_arg)
        if not p.is_file():
            raise FileNotFoundError(f"Input file not found: {p.name}")
        return p
    if dir_arg:
        d = Path(dir_arg)
        if not d.is_dir():
            raise FileNotFoundError("Input directory not found.")
        cand = d / "data.xlsx"
        if cand.is_file():
            return cand
        matches = sorted(d.rglob("data.xlsx"))
        if matches:
            return matches[0]
        raise FileNotFoundError("data.xlsx not found in supplied directory.")
    raise ValueError("Provide either --file <path_to_data.xlsx> or --dir <source_data_dir>.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify numerical correspondences in data.xlsx for 10.1126/science.aeh3697."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", help="Path to unmodified data.xlsx")
    group.add_argument("--dir", help="Directory containing unmodified data.xlsx")
    args = parser.parse_args()

    try:
        xlsx_path = resolve_input_file(args.file, args.dir)
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    digest, size_bytes = sha256_file(xlsx_path)
    print("=" * 76)
    print("DATASET PROVENANCE & WORKBOOK INVENTORY")
    print("=" * 76)
    print("DOI      : 10.1126/science.aeh3697")
    print("Source   : Zenodo (10.5281/zenodo.20725435)")
    print(f"Filename : {xlsx_path.name}")
    print(f"Bytes    : {size_bytes}")
    print(f"SHA-256  : {digest}")

    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    raw = read_xlsx_raw_cells(xlsx_path)

    total_formulas = 0
    for sname in wb.sheetnames:
        ws = wb[sname]
        n_formulas = sum(1 for cell in raw.get(sname, {}).values() if cell["f"] is not None)
        total_formulas += n_formulas
        print(
            f"  Sheet '{sname}': state={ws.sheet_state}, max_row={ws.max_row}, "
            f"max_col={ws.max_column}, raw_cells={len(raw.get(sname, {}))}, formulas={n_formulas}"
        )
    print(f"Total formulas across all {len(wb.sheetnames)} worksheets: {total_formulas}")

    ws1 = wb["Fig. 1"]
    ws2 = wb["Fig. 2"]
    wsi = wb["SI"]
    raw_f2 = raw["Fig. 2"]
    raw_si = raw["SI"]

    # -------------------------------------------------------------------------
    # Observation 1: Fig. 2D (Fig. 2!F3:H203) vs SI S10 (SI!BD3:BF203)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 1: Fig. 2!F3:H203 (Fig. 2D) vs SI!BD3:BF203 (S10)")
    print("=" * 76)
    print(
        f"Headers Fig. 2 (F1:H2): F1={raw_f2.get('F1', {}).get('text')!r}, "
        f"F2={raw_f2.get('F2', {}).get('text')!r}, G2={raw_f2.get('G2', {}).get('text')!r}, "
        f"H2={raw_f2.get('H2', {}).get('text')!r}"
    )
    print(
        f"Headers SI (AT1, BD2:BF2): AT1={raw_si.get('AT1', {}).get('text')!r}, "
        f"BD2={raw_si.get('BD2', {}).get('text')!r}, BE2={raw_si.get('BE2', {}).get('text')!r}, "
        f"BF2={raw_si.get('BF2', {}).get('text')!r}"
    )

    v_2d = np.array([float(raw_f2[f"F{r}"]["v"]) for r in range(3, 204)], dtype=float)
    v_si = np.array([float(raw_si[f"BD{r}"]["v"]) for r in range(3, 204)], dtype=float)
    g_off = np.array([float(raw_f2[f"G{r}"]["v"]) for r in range(3, 204)], dtype=float)
    h_on = np.array([float(raw_f2[f"H{r}"]["v"]) for r in range(3, 204)], dtype=float)
    be_off = np.array([float(raw_si[f"BE{r}"]["v"]) for r in range(3, 204)], dtype=float)
    bf_on = np.array([float(raw_si[f"BF{r}"]["v"]) for r in range(3, 204)], dtype=float)

    max_v_diff = float(np.max(np.abs(v_2d - v_si)))
    off_ratio = be_off / g_off
    off_max_rel_err = float(np.max(np.abs(off_ratio - 10.0) / 10.0))
    n_off_exact_10x = int(np.sum(np.abs(off_ratio - 10.0) / 10.0 < 1e-12))

    on_ratio = h_on / bf_on
    n_on_exact_5x = int(np.sum(np.abs(on_ratio - 5.0) / 5.0 < 1e-12))
    n_on_round6_fwd = sum(
        1 for h, bf in zip(h_on, bf_on) if abs(h - round_sig_half_up(5.0 * bf, 6)) / abs(h) < 1e-12
    )
    n_on_round6_rev = sum(
        1 for h, bf in zip(h_on, bf_on) if abs(bf - round_sig_half_up(0.2 * h, 6)) / abs(bf) < 1e-12
    )

    nz_v = np.abs(v_2d) > 1e-9
    on_off_2d = h_on[nz_v] / g_off[nz_v]
    on_off_si = bf_on[nz_v] / be_off[nz_v]
    ratio_mult_2d = on_off_2d / on_off_si

    # Specific voltage checkpoints: V = +0.50 V (Row 153) and V = +1.00 V (Row 203)
    idx_05 = 153 - 3
    idx_10 = 203 - 3
    on_off_2d_05 = float(h_on[idx_05] / g_off[idx_05])
    on_off_si_05 = float(bf_on[idx_05] / be_off[idx_05])
    on_off_2d_10 = float(h_on[idx_10] / g_off[idx_10])
    on_off_si_10 = float(bf_on[idx_10] / be_off[idx_10])

    print(f"Row count (V = -1.00 to +1.00 V): 201 rows | max |F - BD| = {max_v_diff:.3e}")
    print(
        f"OFF branch (SI!BE / Fig. 2!G): exact 10.0x on {n_off_exact_10x}/201 rows "
        f"(Fig. 2!G = 0.1 * SI!BE; max rel err = {off_max_rel_err:.3e})"
    )
    print(
        f"ON  branch (Fig. 2!H / SI!BF): exact 5.0x on {n_on_exact_5x}/201 rows; "
        f"round_6sig_half_up(5 * SI!BF) == Fig. 2!H on {n_on_round6_fwd}/201 rows"
    )
    print(
        f"  Reverse check round_6sig_half_up(0.2 * Fig. 2!H) == SI!BF: {n_on_round6_rev}/201 rows"
    )
    print(
        f"ON/OFF ratio (n=200 non-zero V): "
        f"median SI S10={np.median(on_off_si):.4e}, Fig. 2D={np.median(on_off_2d):.4e}"
    )
    print(
        f"ON/OFF ratio at V=+0.50 V (R153): "
        f"SI S10={on_off_si_05:.4e}, Fig. 2D={on_off_2d_05:.4e} (factor={on_off_2d_05/on_off_si_05:.2f}x)"
    )
    print(
        f"ON/OFF ratio at V=+1.00 V (R203): "
        f"SI S10={on_off_si_10:.4e}, Fig. 2D={on_off_2d_10:.4e} (factor={on_off_2d_10/on_off_si_10:.2f}x)"
    )
    print(
        f"ON/OFF ratio max (n=200 non-zero V): "
        f"SI S10={np.max(on_off_si):.4e}, Fig. 2D={np.max(on_off_2d):.4e}"
    )
    print(
        f"ON/OFF ratio factor (Fig. 2D / SI S10): "
        f"min={np.min(ratio_mult_2d):.6f}, max={np.max(ratio_mult_2d):.6f}"
    )

    print("\nRepresentative raw OOXML <v> rows (Fig. 2!F:H vs SI!BD:BF):")
    for r in [3, 85, 103, 153, 203]:
        print(
            f"  R{r:3d} (V={raw_f2[f'F{r}']['v']}): "
            f"SI!BE={raw_si[f'BE{r}']['v']} | Fig.2!G={raw_f2[f'G{r}']['v']} | "
            f"SI!BF={raw_si[f'BF{r}']['v']} | Fig.2!H={raw_f2[f'H{r}']['v']}"
        )

    print("\nAll 11 half-up 6-sig-fig rounding rows (5 * SI!BF -> Fig. 2!H):")
    round_rows = []
    for r in range(3, 204):
        h = float(raw_f2[f"H{r}"]["v"])
        bf = float(raw_si[f"BF{r}"]["v"])
        if abs(h / bf - 5.0) / 5.0 >= 1e-12:
            round_rows.append(r)
            prod = Decimal(raw_si[f"BF{r}"]["v"]) * Decimal("5")
            print(
                f"  R{r:3d} (V={raw_f2[f'F{r}']['v']}): SI!BF={raw_si[f'BF{r}']['v']} | "
                f"5*BF={prod:.7E} | Fig.2!H={raw_f2[f'H{r}']['v']}"
            )
    assert max_v_diff == 0.0
    assert n_off_exact_10x == 201
    assert n_on_round6_fwd == 201
    assert len(round_rows) == 11

    # -------------------------------------------------------------------------
    # Observation 2: Fig. 2E (Fig. 2!J3:K50) vs SI S10 (SI!BH3:BI45)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 2: Fig. 2!J3:K50 (Fig. 2E) vs SI!BH3:BI45 (S10)")
    print("=" * 76)
    print(
        f"Headers Fig. 2 (J1:K2): J1={raw_f2.get('J1', {}).get('text')!r}, "
        f"J2={raw_f2.get('J2', {}).get('text')!r}, K2={raw_f2.get('K2', {}).get('text')!r}"
    )
    print(
        f"Headers SI (BH2:BI2): BH2={raw_si.get('BH2', {}).get('text')!r}, "
        f"BI2={raw_si.get('BI2', {}).get('text')!r}"
    )

    fwd_v_f2 = np.array([float(raw_f2[f"J{r}"]["v"]) for r in range(3, 21)], dtype=float)
    fwd_v_si = np.array([float(raw_si[f"BH{r}"]["v"]) for r in range(3, 21)], dtype=float)
    fwd_k = np.array([float(raw_f2[f"K{r}"]["v"]) for r in range(3, 21)], dtype=float)
    fwd_bi = np.array([float(raw_si[f"BI{r}"]["v"]) for r in range(3, 21)], dtype=float)
    assert np.all(fwd_v_f2 == fwd_v_si)

    fwd_ratio = fwd_bi / fwd_k
    n_fwd_10x = int(np.sum(np.abs(fwd_ratio - 10.0) / 10.0 < 1e-12))
    final_v_f2 = float(raw_f2["J50"]["v"])
    final_v_si = float(raw_si["BH45"]["v"])
    final_ratio = float(raw_si["BI45"]["v"]) / float(raw_f2["K50"]["v"])
    assert final_v_f2 == final_v_si == -5.0

    ret_v_f2 = np.array([float(raw_f2[f"J{r}"]["v"]) for r in range(30, 50)], dtype=float)
    ret_v_si = np.array([float(raw_si[f"BH{r}"]["v"]) for r in range(25, 45)], dtype=float)
    ret_k = np.array([float(raw_f2[f"K{r}"]["v"]) for r in range(30, 50)], dtype=float)
    ret_bi = np.array([float(raw_si[f"BI{r}"]["v"]) for r in range(25, 45)], dtype=float)
    assert np.all(ret_v_f2 == ret_v_si)

    ret_ratio = ret_k / ret_bi
    n_ret_8x_exact = int(np.sum(np.abs(ret_ratio - 8.0) / 8.0 < 1e-12))
    max_ret_rel_err = float(np.max(np.abs(ret_ratio - 8.0) / 8.0))

    on_plateau_2e = np.array([float(raw_f2[f"K{r}"]["v"]) for r in range(30, 48)], dtype=float)
    on_plateau_si = np.array([float(raw_si[f"BI{r}"]["v"]) for r in range(25, 43)], dtype=float)
    med_on_off_2e = float(np.median(on_plateau_2e) / np.median(fwd_k))
    med_on_off_si = float(np.median(on_plateau_si) / np.median(fwd_bi))
    ratio_mult_2e = med_on_off_2e / med_on_off_si

    print(f"Point counts: Fig. 2!J3:K50 = 48 rows (max V = 7 V); SI!BH3:BI45 = 43 rows (max V = 6 V)")
    print(f"Forward OFF branch (V=-5..4 V, R3:R20): SI!BI / Fig. 2!K == 10.0x exact on {n_fwd_10x}/18 rows")
    print(f"Final return OFF point (V=-5 V, Fig. 2!K50 vs SI!BI45): SI!BI / Fig. 2!K = {final_ratio:.15g}x")
    print(
        f"Voltage-aligned return ON/reset branch (V=5.5..-4.5 V, Fig. 2!J30:K49 vs SI!BH25:BI44, n=20):"
    )
    print(
        f"  Fig. 2!K / SI!BI == 8.0x exact on {n_ret_8x_exact}/20 rows; "
        f"max rel err from 8.0 = {max_ret_rel_err:.3e}"
    )
    print(f"Total piecewise-scaled points: 39/43 points of SI!BH3:BI45 (19 at 0.1x, 20 at 8.0x)")
    print(
        f"Median ON/OFF ratio (ON V=5.5..-3.5 V vs OFF V=-5..4 V): "
        f"SI S10={med_on_off_si:.4e}, Fig. 2E={med_on_off_2e:.4e} (factor={ratio_mult_2e:.4f})"
    )

    print("\nRepresentative raw OOXML <v> rows (Fig. 2!J:K vs SI!BH:BI):")
    sample_pairs_2e = [
        (3, 3, "Forward OFF"),
        (10, 10, "Forward OFF"),
        (20, 20, "Forward OFF"),
        (30, 25, "Return ON"),
        (32, 27, "Return ON"),
        (40, 35, "Return ON"),
        (49, 44, "Return reset"),
        (50, 45, "Final OFF"),
    ]
    for rf, rs, seg in sample_pairs_2e:
        jf, kf = raw_f2[f"J{rf}"]["v"], raw_f2[f"K{rf}"]["v"]
        bhs, bis = raw_si[f"BH{rs}"]["v"], raw_si[f"BI{rs}"]["v"]
        r_val = float(kf) / float(bis)
        print(
            f"  [{seg:12s}] Fig.2 R{rf:2d} (V={jf:>4s}) K={kf} | "
            f"SI R{rs:2d} (V={bhs:>4s}) BI={bis} | K/BI={r_val:.6f}"
        )
    assert n_fwd_10x == 18
    assert abs(final_ratio - 10.0) < 1e-12
    assert max_ret_rel_err < 1e-5

    # -------------------------------------------------------------------------
    # Observation 3: SI S11 (SI!BK3:BP404) synchronized tail repeats in BN:BP
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 3: SI!BK3:BP404 (S11) Tail-Block Repetitions in BN, BO, BP")
    print("=" * 76)
    print(f"Header SI!BK1={raw_si.get('BK1', {}).get('text')!r}, BK2={raw_si.get('BK2', {}).get('text')!r}, BL2={raw_si.get('BL2', {}).get('text')!r}")

    for cname in ["BL", "BM", "BN", "BO", "BP"]:
        top_matches = sum(
            1 for k in range(10) if raw_si[f"{cname}{3+k}"]["v"] == raw_si[f"{cname}{13+k}"]["v"]
        )
        bot_matches = sum(
            1 for k in range(11) if raw_si[f"{cname}{383+k}"]["v"] == raw_si[f"{cname}{394+k}"]["v"]
        )
        top_diff = max(
            abs(float(raw_si[f"{cname}{3+k}"]["v"]) - float(raw_si[f"{cname}{13+k}"]["v"]))
            for k in range(10)
        )
        bot_diff = max(
            abs(float(raw_si[f"{cname}{383+k}"]["v"]) - float(raw_si[f"{cname}{394+k}"]["v"]))
            for k in range(11)
        )
        print(
            f"  SI!{cname}: top R3:R12==R13:R22 ({top_matches:2d}/10 raw <v> exact, max|diff|={top_diff:.3e}) | "
            f"bot R383:R393==R394:R404 ({bot_matches:2d}/11 raw <v> exact, max|diff|={bot_diff:.3e})"
        )
        if cname in ("BN", "BO", "BP"):
            assert top_matches == 10 and bot_matches == 11 and top_diff == 0.0 and bot_diff == 0.0
        else:
            assert top_matches == 0 and bot_matches == 0

    print("Total verbatim repeated cells across BN, BO, BP: 30 (top) + 33 (bottom) = 63 cells (max |diff| = 0.000e+00)")
    print("\nRepresentative raw OOXML <v> rows (SI!BK, BN, BO, BP):")
    for r in [3, 4, 5, 13, 14, 15, 383, 384, 394, 395]:
        print(
            f"  R{r:3d} (V={raw_si[f'BK{r}']['v']}): "
            f"BN={raw_si[f'BN{r}']['v']} | BO={raw_si[f'BO{r}']['v']} | BP={raw_si[f'BP{r}']['v']}"
        )

    # -------------------------------------------------------------------------
    # Observation 4: Localized Tabular Assembly Discrepancies
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 4: Localized Tabular Assembly Discrepancies")
    print("=" * 76)
    si_h_vs_f1_a = sum(
        1 for r in range(3, 1027) if abs(ws1.cell(r, 1).value - wsi.cell(r, 8).value) <= 1e-9
    )
    si_i_vs_f1_e = sum(
        1
        for r in range(3, 1027)
        if isinstance(wsi.cell(r, 9).value, (int, float))
        and isinstance(ws1.cell(r, 5).value, (int, float))
        and abs(wsi.cell(r, 9).value - ws1.cell(r, 5).value) <= 1e-9
    )
    si_i_dashes = sum(1 for r in range(3, 1027) if wsi.cell(r, 9).value == "--")
    print(
        f"4a) SI!H3:H1026 (header={raw_si['H2']['text']!r}) == Fig. 1!A3:A1026 "
        f"(header={raw['Fig. 1']['A2']['text']!r}): {si_h_vs_f1_a}/1024 exact"
    )
    print(
        f"    SI!I3:I1026 (header={raw_si['I2']['text']!r}) == Fig. 1!E3:E1026 "
        f"(header={raw['Fig. 1']['E2']['text']!r}): {si_i_vs_f1_e}/1020 numeric exact (+ {si_i_dashes} '--' markers)"
    )

    ar_a = np.array([float(raw_si[f"AR{r}"]["v"]) for r in range(179, 204)], dtype=float)
    ar_b = np.array([float(raw_si[f"AR{r}"]["v"]) for r in range(204, 229)], dtype=float)
    aq_blank = all(f"AQ{r}" not in raw_si for r in range(204, 229))
    ar_max_diff = float(np.max(np.abs(ar_a - ar_b)))
    print(
        f"4b) SI!AR204:AR228 == SI!AR179:AR203 (25 rows, max|diff|={ar_max_diff:.3e}) "
        f"with blank X-axis SI!AQ204:AQ228={aq_blank}"
    )

    n_tail = [raw_f2[f"N{r}"]["v"] for r in range(385, 404)]
    n_unique = sorted(set(n_tail))
    print(
        f"4c) Fig. 2!N385:N403 (Fig. 2G Curve 1, V=-4.1..-5.0 V, 19 consecutive rows): "
        f"unique raw <v> values = {n_unique}"
    )
    assert si_h_vs_f1_a == 1024 and si_i_vs_f1_e == 1020 and si_i_dashes == 4
    assert ar_max_diff == 0.0 and aq_blank
    assert len(n_unique) == 1 and float(n_unique[0]) == 3.06e-10

    print("\nALL VERIFICATION CHECKS PASSED (exit 0).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
