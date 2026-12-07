#!/usr/bin/env python3
"""Standalone verification script for 10.1126/science.adz2894 (Data_S1/S2/S3.csv).

Reads unmodified public CSV files directly using Python's csv module and
reproduces all index-adjacency agreement statistics, permutation and detrended
controls, effective sample size / sensitivity checks, and cross-file count
comparisons.
Dependencies: Python 3.10+ standard library, numpy, scipy.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import stats
from scipy.optimize import minimize


def sha256_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]], int]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        rows: list[dict[str, str]] = []
        empty_cells = 0
        for row in reader:
            if not row:
                continue
            empty_cells += sum(1 for cell in row if cell == "")
            rows.append(dict(zip(header, row)))
    return header, rows, empty_cells


def find_candidate(base: Path, names: list[str]) -> Path:
    for name in names:
        cand = base / name
        if cand.is_file():
            return cand
    for name in names:
        matches = sorted(base.rglob(name))
        if matches:
            return matches[0]
    raise FileNotFoundError(f"Required file not found in directory (expected one of {names}).")


def fit_logit(t_vals: np.ndarray, y_vals: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    x_mat = np.column_stack([np.ones_like(t_vals, dtype=float), t_vals.astype(float)])

    def nll(beta: np.ndarray) -> float:
        z = x_mat @ beta
        return float(np.sum(np.logaddexp(0.0, z) - y_vals * z))

    res = minimize(nll, [0.0, 0.01], method="BFGS")
    b = res.x
    p = 1.0 / (1.0 + np.exp(-(x_mat @ b)))
    w = p * (1.0 - p)
    hess = x_mat.T @ (w[:, None] * x_mat)
    cov = np.linalg.inv(hess)
    se = np.sqrt(np.diag(cov))
    z_stat = b / se
    p_val = 2.0 * (1.0 - stats.norm.cdf(np.abs(z_stat)))
    return b, se, z_stat, p_val


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify numerical patterns in Data_S1/S2/S3.csv for 10.1126/science.adz2894."
    )
    parser.add_argument(
        "--dir",
        required=True,
        help="Directory containing unmodified Data_S1.csv (or Data_S1_2.csv), Data_S2.csv, and Data_S3.csv",
    )
    args = parser.parse_args()

    base = Path(args.dir)
    if not base.is_dir():
        print("ERROR: Supplied --dir path is not an existing directory.", file=sys.stderr)
        return 1

    try:
        p1 = find_candidate(base, ["Data_S1_2.csv", "Data_S1.csv"])
        p2 = find_candidate(base, ["Data_S2.csv"])
        p3 = find_candidate(base, ["Data_S3.csv"])
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print("=" * 76)
    print("DATASET PROVENANCE & CSV INVENTORY")
    print("=" * 76)
    print("DOI      : 10.1126/science.adz2894")
    print("Source   : Dryad (10.5061/dryad.b8gtht7qt)")
    h1, rows1, nulls1 = read_csv_rows(p1)
    h2, rows2, nulls2 = read_csv_rows(p2)
    h3, rows3, nulls3 = read_csv_rows(p3)

    for p, hdr, rows, n_empty in [(p1, h1, rows1, nulls1), (p2, h2, rows2, nulls2), (p3, h3, rows3, nulls3)]:
        digest, size_bytes = sha256_file(p)
        print(f"Filename : {p.name}")
        print(f"  Bytes  : {size_bytes}")
        print(f"  SHA-256: {digest}")
        print(f"  Layout : rows={len(rows)}, cols={hdr}, empty_cells={n_empty}")

    # -------------------------------------------------------------------------
    # Observation 1: Sequential Index-Adjacent Choice Agreement in Data_S2.csv
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 1: Index-Adjacent Choice Agreement & Distance Decay (Data_S2.csv)")
    print("=" * 76)

    # Parse numeric training trials (1..200) per beeID (1..20), recording CSV line numbers
    bee_trials: dict[int, dict[int, tuple[int, str, int]]] = defaultdict(dict)
    bee_meta: dict[int, dict[str, str]] = {}
    for line_no, r in enumerate(rows2, start=2):
        bid = int(r["beeID"])
        if bid not in bee_meta:
            bee_meta[bid] = {
                "colony": r["colony"],
                "setting": r["setting"],
                "testseq": r["testseq"],
            }
        if r["trial"].isdigit():
            t = int(r["trial"])
            bee_trials[bid][t] = (line_no, r["pattern"], int(r["choice"]))

    mat_ch = np.array(
        [[bee_trials[b][t][2] for t in range(1, 201)] for b in range(1, 21)],
        dtype=int,
    )
    mat_pat = np.array(
        [[bee_trials[b][t][1] for t in range(1, 201)] for b in range(1, 21)],
        dtype=object,
    )
    assert mat_ch.shape == (20, 200)

    dists: list[int] = []
    agrs: list[float] = []
    for i in range(20):
        for j in range(i + 1, 20):
            dists.append(abs(i - j))
            agrs.append(float(np.mean(mat_ch[i] == mat_ch[j])))
    rho_dist, p_dist = stats.spearmanr(dists, agrs)
    print(f"Training trials matrix: 20 subjects (beeID 1..20) x 200 numeric trials (4000 rows)")
    print(f"Spearman(|beeID_i - beeID_j|, choice_agreement) across 190 pairs: rho={rho_dist:.4f}, p={p_dist:.3e}")

    print("\nAgreement & Pearson r by index distance d = |i - j|:")
    r_by_d: dict[int, float] = {}
    for d in range(1, 11):
        d_agrs = [float(np.mean(mat_ch[i] == mat_ch[i + d])) for i in range(20 - d)]
        d_rs = [float(stats.pearsonr(mat_ch[i], mat_ch[i + d])[0]) for i in range(20 - d)]
        r_by_d[d] = float(np.mean(d_rs))
        print(
            f"  d={d:2d} (n={len(d_agrs):2d}): mean_agree={np.mean(d_agrs):.4f} "
            f"[{np.min(d_agrs):.3f}, {np.max(d_agrs):.3f}] | "
            f"mean_r={r_by_d[d]:+.4f} | r(1)^d={r_by_d[1]**d:+.4f}"
        )

    print("\nAll 19 adjacent subject pairs (beeID i vs beeID i+1):")
    sig_200 = 0
    sig_60 = 0
    for i in range(19):
        a, b = mat_ch[i], mat_ch[i + 1]
        tab200 = [
            [int(np.sum((a == 1) & (b == 1))), int(np.sum((a == 1) & (b == 0)))],
            [int(np.sum((a == 0) & (b == 1))), int(np.sum((a == 0) & (b == 0)))],
        ]
        or200, p200 = stats.fisher_exact(tab200)
        a60, b60 = a[:60], b[:60]
        tab60 = [
            [int(np.sum((a60 == 1) & (b60 == 1))), int(np.sum((a60 == 1) & (b60 == 0)))],
            [int(np.sum((a60 == 0) & (b60 == 1))), int(np.sum((a60 == 0) & (b60 == 0)))],
        ]
        _, p60 = stats.fisher_exact(tab60)
        if p200 < 0.0001:
            sig_200 += 1
        if p60 < 0.01:
            sig_60 += 1
        eq = (a == b).astype(int)
        max_run, cur, span = 0, 0, (0, 0)
        for t_idx, v in enumerate(eq):
            if v == 1:
                cur += 1
                if cur > max_run:
                    max_run = cur
                    span = (t_idx - cur + 2, t_idx + 1)
            else:
                cur = 0
        c1, c2 = bee_meta[i + 1]["colony"], bee_meta[i + 2]["colony"]
        cross = "COL1->COL2" if c1 != c2 else f"col{c1}"
        print(
            f"  b{i+1:02d}-b{i+2:02d} ({cross:10s}): agree={int(eq.sum()):3d}/200 ({eq.mean():.3f}) | "
            f"OR={or200:6.2f}, p={p200:.3e} | t1-60={int(np.sum(a60==b60)):2d}/60 (p={p60:.2e}) | "
            f"max_run={max_run:2d} (t{span[0]}..{span[1]})"
        )
    print(f"  Adjacent pairs with Fisher p < 1e-4 (t1..200): {sig_200}/19 | p < 0.01 (t1..60): {sig_60}/19")

    # Show exact CSV line spans for two representative exact identical runs
    b10_start_line = bee_trials[10][55][0]
    b10_end_line = bee_trials[10][83][0]
    b11_start_line = bee_trials[11][55][0]
    b11_end_line = bee_trials[11][83][0]
    b10_str = "".join(str(bee_trials[10][t][2]) for t in range(55, 84))
    b11_str = "".join(str(bee_trials[11][t][2]) for t in range(55, 84))
    assert b10_str == b11_str and len(b10_str) == 29

    b16_start_line = bee_trials[16][98][0]
    b16_end_line = bee_trials[16][141][0]
    b17_start_line = bee_trials[17][98][0]
    b17_end_line = bee_trials[17][141][0]
    b16_str = "".join(str(bee_trials[16][t][2]) for t in range(98, 142))
    b17_str = "".join(str(bee_trials[17][t][2]) for t in range(98, 142))
    assert b16_str == b17_str and len(b16_str) == 44

    print("\nExact CSV row spans for two representative identical choice runs:")
    print(
        f"  b10-b11 (Colony 1 -> Colony 2, t55..83, 29 trials): "
        f"Data_S2.csv L{b10_start_line}..L{b10_end_line} == L{b11_start_line}..L{b11_end_line} | seq={b10_str}"
    )
    print(
        f"  b16-b17 (Colony 2, t98..141, 44 trials): "
        f"Data_S2.csv L{b16_start_line}..L{b16_end_line} == L{b17_start_line}..L{b17_end_line} | seq={b16_str}"
    )

    # -------------------------------------------------------------------------
    # Observation 2: Controls (Mantel Permutation, Trial-Mean Detrending, Early Trials, Covariates)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 2: Learning-Curve, Schedule, and Covariate Controls (Data_S2.csv)")
    print("=" * 76)
    rng = np.random.default_rng(42)
    adj_obs = float(np.mean([np.mean(mat_ch[i] == mat_ch[i + 1]) for i in range(19)]))
    non_adj_obs = float(
        np.mean([np.mean(mat_ch[i] == mat_ch[j]) for i in range(20) for j in range(i + 2, 20)])
    )
    n_perm = 10000
    perm_adj = np.empty(n_perm, dtype=float)
    for k in range(n_perm):
        p_idx = rng.permutation(20)
        perm_adj[k] = np.mean([np.mean(mat_ch[p_idx[i]] == mat_ch[p_idx[i + 1]]) for i in range(19)])
    p_mantel = float((np.sum(perm_adj >= adj_obs) + 1) / (n_perm + 1))
    print(f"Mantel permutation test (n={n_perm}, seed=42):")
    print(
        f"  Adjacent mean agreement: {adj_obs:.4f} vs non-adjacent {non_adj_obs:.4f} "
        f"(diff={adj_obs - non_adj_obs:+.4f})"
    )
    print(
        f"  Permutation null: mean={perm_adj.mean():.4f}, sd={perm_adj.std():.4f}, "
        f"max={perm_adj.max():.4f}, p={p_mantel:.6f}"
    )

    p_t = mat_ch.mean(axis=0)
    resid = mat_ch - p_t[None, :]
    adj_r_res = [float(stats.pearsonr(resid[i], resid[i + 1])[0]) for i in range(19)]
    non_adj_r_res = [
        float(stats.pearsonr(resid[i], resid[j])[0]) for i in range(20) for j in range(i + 2, 20)
    ]
    u_res, p_res = stats.mannwhitneyu(adj_r_res, non_adj_r_res, alternative="greater")
    print("Exact trial-mean detrended residual correlation:")
    print(
        f"  Adjacent mean r={np.mean(adj_r_res):+.4f} vs non-adjacent mean r={np.mean(non_adj_r_res):+.4f} "
        f"| one-sided Mann-Whitney U={u_res:.1f}, p={p_res:.3e}"
    )

    early = mat_ch[:, :60]
    adj_early = [float(np.mean(early[i] == early[i + 1])) for i in range(19)]
    adj_early_r = [float(stats.pearsonr(early[i], early[i + 1])[0]) for i in range(19)]
    print(
        f"Early trials (t=1..60, overall accuracy={early.mean():.4f}): "
        f"adjacent mean agreement={np.mean(adj_early):.4f}, mean r={np.mean(adj_early_r):+.4f}"
    )

    pat_exact_all = sum(len(set(mat_pat[:, t])) == 1 for t in range(200))
    pat_d1 = float(np.mean([np.mean(mat_pat[i] == mat_pat[i + 1]) for i in range(19)]))
    pat_d10 = float(np.mean([np.mean(mat_pat[i] == mat_pat[i + 10]) for i in range(10)]))
    print(
        f"Stimulus 'pattern' column: {pat_exact_all}/200 trials identical across all 20 bees "
        f"(d=1 agreement={pat_d1:.4f} vs d=10 agreement={pat_d10:.4f})"
    )

    print("Covariate stratification of adjacent choice agreement:")
    for factor in ["colony", "setting", "testseq"]:
        s_adj = [
            float(np.mean(mat_ch[i] == mat_ch[i + 1]))
            for i in range(19)
            if bee_meta[i + 1][factor] == bee_meta[i + 2][factor]
        ]
        d_adj = [
            float(np.mean(mat_ch[i] == mat_ch[i + 1]))
            for i in range(19)
            if bee_meta[i + 1][factor] != bee_meta[i + 2][factor]
        ]
        print(
            f"  {factor:7s}: same={np.mean(s_adj):.4f} (n={len(s_adj)}), "
            f"different={np.mean(d_adj):.4f} (n={len(d_adj)})"
        )

    # -------------------------------------------------------------------------
    # Observation 3: Effective Sample Size & Inferential Sensitivity (Data_S2.csv)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 3: Effective Sample Size & Model Sensitivity (Data_S2.csv)")
    print("=" * 76)
    r_mat = np.corrcoef(mat_ch)
    rho_mean = float(np.mean(r_mat[np.triu_indices(20, k=1)]))
    neff_all = 20.0 / (1.0 + 19.0 * rho_mean)
    print(f"Mean pairwise correlation across all 190 pairs: r={rho_mean:+.4f} -> implied N_eff={neff_all:.2f}/20")

    print("Trial-mean variance inflation across 40-trial blocks:")
    for blk_start in [0, 40, 80, 120, 160]:
        sub = mat_ch[:, blk_start : blk_start + 40]
        emp_var = float(np.var(sub.mean(axis=0), ddof=1))
        bee_ps = sub.mean(axis=1)
        exp_var = float(np.mean(bee_ps * (1.0 - bee_ps)) / 20.0)
        vif = emp_var / exp_var
        print(
            f"  Trials {blk_start+1:3d}-{blk_start+40:3d}: emp_var={emp_var:.5f} vs "
            f"indep_exp={exp_var:.5f} | VIF={vif:.2f}x | N_eff={20.0/vif:.2f}/20"
        )

    t_all = np.tile(np.arange(1, 201, dtype=float), 20)
    y_all = mat_ch.reshape(-1).astype(float)
    b_all, se_all, z_all, p_all = fit_logit(t_all, y_all)
    print(
        f"Logistic regression (all 20 bees, N=4000): "
        f"slope={b_all[1]:.5f}, SE={se_all[1]:.5f}, z={z_all[1]:.2f}, p={p_all[1]:.3e}"
    )
    for offset in range(4):
        bees = [1 + offset + 4 * k for k in range(5)]
        t_sub = np.tile(np.arange(1, 201, dtype=float), 5)
        y_sub = np.concatenate([mat_ch[b - 1] for b in bees]).astype(float)
        b_s, se_s, z_s, p_s = fit_logit(t_sub, y_sub)
        print(
            f"  Spaced 5-bee subset {bees}: slope={b_s[1]:.5f}, SE={se_s[1]:.5f}, "
            f"z={z_s[1]:.2f}, p={p_s[1]:.3e}"
        )

    b10 = mat_ch[:, 180:].mean(axis=1)
    t_naive, p_naive = stats.ttest_1samp(b10, 0.5)
    se_naive = float(np.std(b10, ddof=1) / np.sqrt(20.0))
    se_neff = float(np.std(b10, ddof=1) / np.sqrt(neff_all))
    t_neff = float((b10.mean() - 0.5) / se_neff)
    p_neff = float(2.0 * (1.0 - stats.t.cdf(abs(t_neff), df=neff_all - 1.0)))
    print(f"Final 20-trial block (t181-200) vs 0.50: mean={b10.mean():.4f}, SD={b10.std(ddof=1):.4f}")
    print(f"  Standard (N=20):       SEM={se_naive:.4f}, t={t_naive:.2f}, df=19.00, p={p_naive:.3e}")
    print(f"  N_eff-adj (N={neff_all:.2f}): SEM={se_neff:.4f}, t={t_neff:.2f}, df={neff_all-1.0:.2f}, p={p_neff:.3e}")

    # -------------------------------------------------------------------------
    # Observation 4: Cross-File Landing Count Comparison (Data_S1 vs Data_S3)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 76)
    print("OBSERVATION 4: Cross-File Count Comparison (Data_S1 vs Data_S3, beeID 21..40)")
    print("=" * 76)
    s1_by_bee: dict[int, list[int]] = defaultdict(list)
    for r in rows1:
        if r["exp"] == "irregular":
            s1_by_bee[int(r["beeID"])].append(int(r["choice"]))

    s3_by_bee: dict[int, list[int]] = defaultdict(list)
    durs3: list[float] = []
    for r in rows3:
        durs3.append(float(r["duration"]))
        if r["behavior"].startswith("hover_land"):
            s3_by_bee[int(r["d"])].append(1 if r["behavior"] == "hover_land_CS+" else 0)

    same_tot = 0
    mismatches = []
    for bid in range(21, 41):
        c1_list = s1_by_bee[bid]
        c3_list = s3_by_bee[bid]
        if len(c1_list) == len(c3_list) and sum(c1_list) == sum(c3_list):
            same_tot += 1
        else:
            mismatches.append((bid, len(c1_list), sum(c1_list), len(c3_list), sum(c3_list)))

    tot1_land = sum(len(s1_by_bee[b]) for b in range(21, 41))
    tot1_cs = sum(sum(s1_by_bee[b]) for b in range(21, 41))
    tot3_land = sum(len(s3_by_bee[b]) for b in range(21, 41))
    tot3_cs = sum(sum(s3_by_bee[b]) for b in range(21, 41))

    b1_means = np.array([np.mean(s1_by_bee[b]) for b in range(21, 41)], dtype=float)
    b3_means = np.array([np.mean(s3_by_bee[b]) for b in range(21, 41)], dtype=float)
    t1, p1_val = stats.ttest_1samp(b1_means, 0.5)
    t3, p3_val = stats.ttest_1samp(b3_means, 0.5)

    durs_arr = np.array(durs3, dtype=float)
    dist60 = np.abs(durs_arr * 60.0 - np.round(durs_arr * 60.0))

    print(f"Subjects matching both landing count and CS+ count: {same_tot}/20")
    for bid, n1, c1, n3, c3 in mismatches:
        print(f"  Discrepancy beeID {bid}: Data_S1 n={n1} (CS+={c1}) vs Data_S3 n={n3} (CS+={c3})")
    print(f"Totals across beeID 21..40: Data_S1={tot1_land} landings ({tot1_cs} CS+) vs Data_S3={tot3_land} landings ({tot3_cs} CS+)")
    print(
        f"Group bee-level accuracy (n=20): "
        f"Data_S1 mean={b1_means.mean():.4f}, SD={b1_means.std(ddof=1):.4f}, t={t1:.3f}, p={p1_val:.4e}"
    )
    print(
        f"Group bee-level accuracy (n=20): "
        f"Data_S3 mean={b3_means.mean():.4f}, SD={b3_means.std(ddof=1):.4f}, t={t3:.3f}, p={p3_val:.4e}"
    )
    print(
        f"Data_S3 60-fps duration quantization: {int(np.sum(dist60 <= 0.05))}/{len(durs_arr)} rows "
        f"within 0.05 frames (max err={dist60.max():.4f} frames)"
    )

    assert sig_200 == 19
    assert same_tot == 17 and len(mismatches) == 3

    print("\nALL VERIFICATION CHECKS PASSED (exit 0).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
