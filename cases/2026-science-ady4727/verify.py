#!/usr/bin/env python3
"""Standalone verification script for the public Source Data workbook of
Science (2026), DOI: 10.1126/science.ady4727.

Reads raw OOXML <v>/<f> strings directly from the .xlsx ZIP archive and
cross-checks sheet dimensions via openpyxl. Uses only the Python standard
library and openpyxl (zero internal project dependencies).

Usage:
    python verify.py --file ady4727_Data_2.xlsx
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
import hashlib
import math
from pathlib import Path
import posixpath
import statistics
import sys
import xml.etree.ElementTree as ET
import zipfile

import openpyxl

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

TARGET_SHEET = "Field pesticide_ aging data"
META_COLS = ["A", "B", "C", "D", "E", "F", "G", "H", "I"]
PEST_COLS = [
    "J", "K", "L", "M", "N", "O", "P", "Q", "R",
    "S", "T", "U", "V", "W", "X", "Y", "Z", "AA", "AB",
]
SITES = ["Niushan Lake", "West Liangzi Lake", "East Liangzi Lake"]


def sha256_file(path: Path) -> tuple[str, int]:
    """Compute SHA-256 hex digest and byte size of a file."""
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def read_xlsx_raw_cells(path: Path) -> dict[str, dict[str, dict[str, str | None]]]:
    """Extract raw OOXML <v>, <f>, type, and resolved text per worksheet."""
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


def levenshtein(a: str, b: str) -> int:
    """Compute Levenshtein edit distance between two strings."""
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = curr
    return prev[-1]


def canonical_decimal(s: str) -> str:
    """Normalize a numeric string to plain decimal notation without trailing zeros."""
    try:
        out = format(Decimal(s.strip()), "f")
        if "." in out:
            out = out.rstrip("0").rstrip(".") or "0"
        return out
    except InvalidOperation:
        return s.strip()


def shared_decimal_tail(sa: str, sb: str) -> int:
    """Count identical trailing digits after the decimal point."""
    ca_s, cb_s = canonical_decimal(sa), canonical_decimal(sb)
    if "." not in ca_s or "." not in cb_s:
        return 0
    fa = ca_s.split(".", 1)[1]
    fb = cb_s.split(".", 1)[1]
    n = 0
    for ca, cb in zip(reversed(fa), reversed(fb)):
        if ca == cb:
            n += 1
        else:
            break
    return n


def longest_common_digit_substring(sa: str, sb: str) -> int:
    """Return length of the longest contiguous shared digit substring (ignoring '.')."""
    da = sa.replace(".", "").lstrip("0")
    db = sb.replace(".", "").lstrip("0")
    best = 0
    dp = [0] * (len(db) + 1)
    for ca in da:
        new_dp = [0] * (len(db) + 1)
        for j, cb in enumerate(db, 1):
            if ca == cb:
                new_dp[j] = dp[j - 1] + 1
                if new_dp[j] > best:
                    best = new_dp[j]
        dp = new_dp
    return best


def kruskal_wallis_3groups(groups: list[list[float]]) -> tuple[float, float]:
    """Compute tie-corrected Kruskal-Wallis H and asymptotic chi2(df=2) p-value.

    For k = 3 groups (df = 2), the chi-square survival function is exp(-H / 2).
    """
    all_vals: list[tuple[float, int]] = []
    for gi, g in enumerate(groups):
        for v in g:
            all_vals.append((v, gi))
    all_vals.sort(key=lambda item: item[0])
    n_total = len(all_vals)
    ranks = [0.0] * n_total
    tie_sum = 0
    i = 0
    while i < n_total:
        j = i
        while j < n_total and all_vals[j][0] == all_vals[i][0]:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        for k in range(i, j):
            ranks[k] = avg_rank
        t = j - i
        if t > 1:
            tie_sum += t**3 - t
        i = j

    rank_sums = [0.0] * len(groups)
    ns = [len(g) for g in groups]
    for idx, (_, gi) in enumerate(all_vals):
        rank_sums[gi] += ranks[idx]

    h_stat = (12.0 / (n_total * (n_total + 1))) * sum(
        (r_sum**2) / n for r_sum, n in zip(rank_sums, ns)
    ) - 3.0 * (n_total + 1)
    tie_corr = 1.0 - tie_sum / (n_total**3 - n_total)
    h_stat /= tie_corr
    p_val = math.exp(-h_stat / 2.0)
    return h_stat, p_val


def resolve_input_path(cli_file: str | None, cli_dir: str | None = None) -> Path:
    """Resolve input workbook path from --file, --dir, or standard relative fallbacks."""
    if cli_file:
        return Path(cli_file)
    if cli_dir:
        d = Path(cli_dir)
        for name in ("ady4727_Data_2.xlsx", "ady4727_Data.xlsx"):
            cand = d / name
            if cand.is_file():
                return cand
        return d / "ady4727_Data_2.xlsx"
    candidates = [
        Path("ady4727_Data_2.xlsx"),
        Path("ady4727_Data.xlsx"),
        Path("source_data") / "ady4727_Data_2.xlsx",
        Path("source_data") / "ady4727_Data.xlsx",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    return candidates[0]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Standalone verification script for ady4727_Data_2.xlsx (DOI: 10.1126/science.ady4727)."
    )
    parser.add_argument(
        "--file",
        default=None,
        help="Path to the unmodified public workbook (ady4727_Data_2.xlsx / ady4727_Data.xlsx).",
    )
    parser.add_argument(
        "--dir",
        default=None,
        help="Directory containing the unmodified public workbook (ady4727_Data_2.xlsx / ady4727_Data.xlsx).",
    )
    args = parser.parse_args()

    xlsx_path = resolve_input_path(args.file, args.dir)
    if not xlsx_path.is_file():
        print(f"ERROR: Workbook not found: {xlsx_path}", file=sys.stderr)
        return 1

    sha256, size_bytes = sha256_file(xlsx_path)
    raw_sheets = read_xlsx_raw_cells(xlsx_path)
    wb = openpyxl.load_workbook(xlsx_path, data_only=False)

    print("=" * 84)
    print("1. PUBLIC FILE PROVENANCE & WORKBOOK DIMENSIONS")
    print("=" * 84)
    print("Article DOI : 10.1126/science.ady4727")
    print("Dryad DOI   : 10.5061/dryad.pc866t23m")
    print(f"File name   : {xlsx_path.name}")
    print(f"File size   : {size_bytes} bytes")
    print(f"SHA-256     : {sha256}")
    print(f"Sheets      : {len(wb.sheetnames)}")

    total_formulas = 0
    for sname in wb.sheetnames:
        ws = wb[sname]
        rcells = raw_sheets.get(sname, {})
        f_cnt = sum(1 for cell in rcells.values() if cell["f"] is not None)
        total_formulas += f_cnt
        print(
            f"  - {sname!r}: state={ws.sheet_state}, max_row={ws.max_row}, "
            f"max_column={ws.max_column}, raw_cells={len(rcells)}, formulas={f_cnt}"
        )
    print(f"Total formula cells across all sheets: {total_formulas}")

    if TARGET_SHEET not in raw_sheets or TARGET_SHEET not in wb.sheetnames:
        print(f"ERROR: Expected worksheet {TARGET_SHEET!r} not found.", file=sys.stderr)
        return 1

    ws_target = wb[TARGET_SHEET]
    fc = raw_sheets[TARGET_SHEET]
    max_row = ws_target.max_row
    pest_names = {col: (fc.get(f"{col}1", {}).get("text") or "") for col in PEST_COLS}

    rows: dict[int, tuple[dict[str, str], dict[str, str | None], dict[str, float | None]]] = {}
    non_num_tokens: Counter[str] = Counter()
    numeric_row_count = 0
    fish_ids: list[str] = []

    for r in range(2, max_row + 1):
        meta = {col: (fc.get(f"{col}{r}", {}).get("text") or "") for col in META_COLS}
        fish_ids.append(meta["A"])
        raw_v: dict[str, str | None] = {}
        num_v: dict[str, float | None] = {}
        has_num = False
        for col in PEST_COLS:
            cell = fc.get(f"{col}{r}")
            if cell is not None and cell["t"] == "n" and cell["v"] is not None:
                raw_v[col] = cell["v"]
                num_v[col] = float(cell["v"])
                has_num = True
            else:
                txt = cell["text"] if cell is not None else None
                raw_v[col] = txt
                num_v[col] = None
                if txt is not None:
                    non_num_tokens[txt] += 1
        if has_num:
            numeric_row_count += 1
        rows[r] = (meta, raw_v, num_v)

    print(f"\nTarget sheet summary ({TARGET_SHEET!r}):")
    print(f"  Data rows (Excel 2..{max_row})       : {len(rows)}")
    print(f"  Unique Fish IDs                    : {len(set(fish_ids))}")
    print(f"  Rows with >=1 numeric pesticide    : {numeric_row_count}")
    print(f"  Pesticide columns (J..AB)          : {len(PEST_COLS)}")
    print(f"  Non-numeric tokens in J..AB        : {dict(non_num_tokens)}")

    # Index exact raw OOXML <v> numeric strings across all 19 pesticide columns
    val_map: dict[tuple[str, str], list[int]] = defaultdict(list)
    for r in range(2, max_row + 1):
        _, raw_v, num_v = rows[r]
        for col in PEST_COLS:
            if num_v[col] is not None and raw_v[col] is not None:
                val_map[(col, raw_v[col])].append(r)

    pair_cols: dict[tuple[int, int], list[str]] = defaultdict(list)
    for (col, _val), rlist in val_map.items():
        if len(rlist) > 1:
            for i in range(len(rlist)):
                for j in range(i + 1, len(rlist)):
                    pair_cols[(rlist[i], rlist[j])].append(col)

    chlorp_only_pairs: list[tuple[int, int, int, int]] = []
    exact_19_pairs: list[tuple[int, int, int, int]] = []
    butachlor_only_pairs: list[tuple[int, int, int, int]] = []
    partial_pairs: list[tuple[int, int, list[str]]] = []

    for (r1, r2), matched_cols in sorted(pair_cols.items()):
        if len(matched_cols) < 2:
            continue
        _, raw1, num1 = rows[r1]
        _, raw2, num2 = rows[r2]
        diff_cols = [col for col in PEST_COLS if raw1[col] != raw2[col]]
        n1 = sum(1 for col in PEST_COLS if num1[col] is not None)
        n2 = sum(1 for col in PEST_COLS if num2[col] is not None)
        if len(matched_cols) >= 6:
            if len(diff_cols) == 0:
                exact_19_pairs.append((r1, r2, len(matched_cols), n1))
            elif diff_cols == ["J"]:
                chlorp_only_pairs.append((r1, r2, len(matched_cols), n1))
            elif diff_cols == ["AB"]:
                butachlor_only_pairs.append((r1, r2, len(matched_cols), n1))
        else:
            ordered = [c for c in PEST_COLS if c in matched_cols]
            partial_pairs.append((r1, r2, ordered))

    high_later_rows = {r2 for r1, r2, _, _ in (chlorp_only_pairs + exact_19_pairs + butachlor_only_pairs)}
    partial_later_rows = {r2 for _, r2, _ in partial_pairs}
    all_later_rows = high_later_rows | partial_later_rows
    all_involved_rows = {
        r
        for (r1, r2), cols in pair_cols.items()
        if len(cols) >= 2
        for r in (r1, r2)
    }

    print("\n" + "=" * 84)
    print("2. SUMMARY OF ROW-PAIR CORRESPONDENCES (EXACT RAW OOXML <v> MATCHING)")
    print("=" * 84)
    print(f"Total row pairs sharing >=2 exact numeric pesticide values : {len(chlorp_only_pairs) + len(exact_19_pairs) + len(butachlor_only_pairs) + len(partial_pairs)}")
    print(f"  Observation 1 (18/18 non-J exact; Chlorpyrifos Col J differs) : {len(chlorp_only_pairs)} pairs")
    print(f"  Observation 2 (19/19 pesticide columns identical)             : {len(exact_19_pairs)} pairs")
    print(f"  Observation 3 (18/18 J..AA exact; Butachlor Col AB differs)   : {len(butachlor_only_pairs)} pairs")
    print(f"  Observation 4 (2..4 partial-column exact matches in J/N/O/R)  : {len(partial_pairs)} pairs")
    print(f"Unique later-row entries (high-overlap >=6 cols)                : {len(high_later_rows)}")
    print(f"Unique later-row entries (partial-overlap 2..4 cols)            : {len(partial_later_rows)}")
    print(f"Union of unique later-row entries across all 4 categories       : {len(all_later_rows)}")
    print(f"Total unique rows involved (earlier + later rows)               : {len(all_involved_rows)}")

    print("\n" + "=" * 84)
    print("3. OBSERVATION 1: FULL-PROFILE PAIRS DIFFERING SOLELY IN CHLORPYRIFOS (COL J)")
    print("=" * 84)
    for r1, r2, shared_num, n1 in chlorp_only_pairs:
        m1, rv1, _ = rows[r1]
        m2, rv2, _ = rows[r2]
        s1 = rv1["J"] or ""
        s2 = rv2["J"] or ""
        delta = Decimal(s2) - Decimal(s1)
        d_lev = levenshtein(s1, s2)
        d_lev_digits = levenshtein(s1.replace(".", ""), s2.replace(".", ""))
        tail = shared_decimal_tail(s1, s2)
        lcs = longest_common_digit_substring(s1, s2)
        print(
            f"  J{r1} ({m1['A']}, {m1['B']} {m1['C']} {m1['D']}, {m1['F']}, Age {m1['G']}, RTL={m1['H']}) <-> "
            f"J{r2} ({m2['A']}, {m2['B']} {m2['C']} {m2['D']}, {m2['F']}, Age {m2['G']}, RTL={m2['H']})"
        )
        delta_str = format(delta, "+f").rstrip("0").rstrip(".")
        if delta_str in ("+", "-", ""):
            delta_str = "0"
        print(
            f"    K..AB exact=18/18 (numeric={shared_num}/{n1 - 1}), "
            f"raw J{r1}='{s1}', raw J{r2}='{s2}'"
        )
        print(
            f"    delta={delta_str} ({float(delta):+.4f}), "
            f"d_lev={d_lev}, d_lev_digits={d_lev_digits}, "
            f"shared_dec_tail={tail}, longest_shared_digits={lcs}"
        )

    print("\n" + "=" * 84)
    print("4. OBSERVATION 2: EXACT 19/19 PESTICIDE-PROFILE MATCHES (J:AB)")
    print("=" * 84)
    for idx, (r1, r2, shared_num, _n1) in enumerate(exact_19_pairs, 1):
        m1, rv1, _ = rows[r1]
        m2, rv2, _ = rows[r2]
        print(
            f"  [{idx:02d}] R{r1:4d} ({m1['A']}, {m1['B']} {m1['C']:6s} {m1['D']:17s} {m1['F']} Age {m1['G']}) == "
            f"R{r2:4d} ({m2['A']}, {m2['B']} {m2['C']:6s} {m2['D']:17s} {m2['F']} Age {m2['G']}) | "
            f"numeric={shared_num}/19, raw J='{rv1['J']}', raw R='{rv1['R']}'"
        )

    print("\n" + "=" * 84)
    print("5. OBSERVATION 3: 2023 SUMMER AGE-1 VS AGE-2 PAIRS DIFFERING SOLELY IN BUTACHLOR (COL AB)")
    print("=" * 84)
    for age_label in ("1", "2", "3"):
        age_rows = [
            r
            for r in range(2, max_row + 1)
            if rows[r][0]["B"] == "2023" and rows[r][0]["C"] == "Summer" and rows[r][0]["G"] == age_label
        ]
        buta_num = sum(1 for r in age_rows if rows[r][2]["AB"] is not None)
        buta_mql = sum(1 for r in age_rows if rows[r][1]["AB"] == "＜MQL")
        pct = 100.0 * buta_num / len(age_rows) if age_rows else 0.0
        print(
            f"  2023 Summer Age {age_label} Butachlor summary: total={len(age_rows)}, "
            f"numeric={buta_num} ({pct:.1f}%), '＜MQL'={buta_mql}"
        )

    for idx, (r1, r2, shared_num, _n1) in enumerate(butachlor_only_pairs, 1):
        m1, rv1, _ = rows[r1]
        m2, rv2, _ = rows[r2]
        print(
            f"  [{idx:02d}] R{r1:4d} ({m1['A']}, {m1['B']} {m1['C']} {m1['D']}, {m1['F']}, Age {m1['G']}, "
            f"RTL='{m1['H']}', raw AB{r1}='{rv1['AB']}') <-> "
            f"R{r2:4d} ({m2['A']}, {m2['B']} {m2['C']} {m2['D']}, {m2['F']}, Age {m2['G']}, "
            f"RTL='{m2['H']}', raw AB{r2}='{rv2['AB']}') | J..AA exact=18/18 (numeric={shared_num}), raw J='{rv1['J']}'"
        )

    print("\n" + "=" * 84)
    print("6. OBSERVATION 4: PARTIAL 2..4 PESTICIDE-COLUMN MATCHES (J, N, O, R)")
    print("=" * 84)
    combo_counts = Counter(tuple(cols) for _, _, cols in partial_pairs)
    print("  Matching column combinations (numeric raw <v> exact):")
    for combo, cnt in sorted(combo_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        names = ", ".join(f"{c}={pest_names[c]}" for c in combo)
        print(f"    {list(combo)} ({names}): {cnt} pairs")

    print("\n  Selected {N, O, R} exact pairs where Col J shares 14 trailing decimal digits:")
    for r1, r2 in ((110, 846), (110, 1095), (118, 874), (119, 875)):
        m1, rv1, _ = rows[r1]
        m2, rv2, _ = rows[r2]
        tail_j = shared_decimal_tail(rv1["J"] or "", rv2["J"] or "")
        print(
            f"    R{r1:4d} ({m1['A']}, {m1['B']} {m1['C']} {m1['D']}, {m1['F']}, Age {m1['G']}) <-> "
            f"R{r2:4d} ({m2['A']}, {m2['B']} {m2['C']} {m2['D']}, {m2['F']}, Age {m2['G']}): "
            f"raw J{r1}='{rv1['J']}' vs raw J{r2}='{rv2['J']}' (shared_dec_tail={tail_j}); "
            f"raw N='{rv1['N']}', raw O='{rv1['O']}', raw R='{rv1['R']}'"
        )

    print("\n  Full listing of all 48 partial-column pairs:")
    for idx, (r1, r2, cols) in enumerate(partial_pairs, 1):
        m1, rv1, _ = rows[r1]
        m2, rv2, _ = rows[r2]
        jnor_parts = []
        for col in ("J", "N", "O", "R"):
            if rv1[col] == rv2[col]:
                jnor_parts.append(f"{col}='{rv1[col]}'")
            else:
                jnor_parts.append(f"{col}='{rv1[col]}'/'{rv2[col]}'")
        print(
            f"  [{idx:02d}] R{r1:4d} ({m1['A']}, {m1['B']} {m1['C']:6s} {m1['D']:17s} {m1['F']} Age {m1['G']}) ~ "
            f"R{r2:4d} ({m2['A']}, {m2['B']} {m2['C']:6s} {m2['D']:17s} {m2['F']} Age {m2['G']}) | "
            f"cols={cols} | " + ", ".join(jnor_parts)
        )

    print("\n" + "=" * 84)
    print("7. OBSERVATION 5: COHORT-LEVEL SENSITIVITY SUMMARY (2023 AUTUMN & 2023 WINTER)")
    print("=" * 84)
    for season in ("Autumn", "Winter"):
        print(f"\n  2023 {season} Inter-Lake Comparison (Full Table vs Excluding {len(all_later_rows)} Later-Row Entries):")
        for metric_label, is_total in (("Chlorpyrifos (Col J)", False), ("Summed Detected Pesticides (J:AB)", True)):
            groups_full: list[list[float]] = []
            groups_sub: list[list[float]] = []
            site_lines: list[str] = []
            for site in SITES:
                vf: list[float] = []
                vs: list[float] = []
                for r in range(2, max_row + 1):
                    m, _, nv = rows[r]
                    if m["B"] != "2023" or m["C"] != season or m["D"] != site:
                        continue
                    if is_total:
                        nums = [nv[c] for c in PEST_COLS if nv[c] is not None]
                        val = sum(nums) if nums else None
                    else:
                        val = nv["J"]
                    if val is None:
                        continue
                    vf.append(val)
                    if r not in all_later_rows:
                        vs.append(val)
                groups_full.append(vf)
                groups_sub.append(vs)
                mean_f = statistics.mean(vf)
                mean_s = statistics.mean(vs)
                sem_f = statistics.stdev(vf) / math.sqrt(len(vf))
                sem_s = statistics.stdev(vs) / math.sqrt(len(vs))
                sem_ratio = sem_f / sem_s
                site_lines.append(
                    f"      {site:17s}: n={len(vf):2d}->{len(vs):2d} | "
                    f"mean={mean_f:.4f}->{mean_s:.4f} | "
                    f"SEM={sem_f:.4f}->{sem_s:.4f} (ratio={sem_ratio:.3f})"
                )
            h_full, p_full = kruskal_wallis_3groups(groups_full)
            h_sub, p_sub = kruskal_wallis_3groups(groups_sub)
            p_full_str = f"{p_full:.4f}" if p_full >= 1e-4 else f"{p_full:.2e}"
            p_sub_str = f"{p_sub:.4f}" if p_sub >= 1e-4 else f"{p_sub:.2e}"
            print(
                f"    {metric_label}: Kruskal-Wallis Full H={h_full:.4f} (p={p_full_str}) -> "
                f"Subset H={h_sub:.4f} (p={p_sub_str})"
            )
            for line in site_lines:
                print(line)

    print("\nVERIFICATION COMPLETE (exit code 0).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
