# Public Technical Communication & Legal-Safety Skill (`PUBLIC_REPORT_SKILL.md`)

A **100% domain-agnostic** playbook for converting internal `paper-lint` technical audit outputs (`audit.json`, `report.md`, `verify.py`, and raw public Source Data files) into **legally safe, strictly neutral, PubPeer- and journal-correspondence-grade bilingual (EN + ZH) public technical verification packages** accompanied by a **standalone third-party verification script (`verify_public.py`)**.

Applicable to any scientific discipline (biology, electrophysiology, ecology/toxicology, materials science, physics, chemistry, clinical medicine, psychology, etc.) and any public tabular dataset (`.xlsx`, `.csv`, `.tsv`).

---

## 0. Core Operating Principle: Verifiable Facts Only, Zero Intent Inference

Public scientific correspondence (PubPeer comments, editorial inquiries, or Letters to the Editor) operates under stricter legal, ethical, and evidentiary standards than internal screening reports:

1. **Report Publicly Verifiable Numbers, Never Motives.** Describe only what is mathematically observable inside publicly downloadable files. Never speculate on how, why, or by whom a discrepancy occurred, and never make accusatory or intent-based claims.
2. **Strip All Internal Audit Jargon.** Never copy internal pipeline labels (`overall_risk: high`, `tier_1a`, `selective_or_reuse_signal`), local file paths, or speculative low-confidence signals into public deliverables. Present only deterministic, self-evident observations that any reader can verify in two minutes.
3. **Every Number Must Come From `verify_public.py`.** No manual rounding, mental arithmetic, or unverified copy-pasting from internal notes. Every coordinate, raw `<v>` string, SHA-256 hash, count, and p-value in both `public_report_en.md` and `public_report_zh.md` must match `verify_public.py` stdout bit-for-bit.
4. **Always Present Benign Procedural Explanations & Impersonal Open Technical Points.** Every public report must explicitly enumerate realistic non-intentional causes (copy-paste/fill-down errors, database export bugs, template reuse, software rounding, re-indexing) and close with strictly impersonal, third-person **Open Technical Questions / Points Warranting Verification** — never first-person voice (`I`/`we`/`我们`) and never direct requests or interrogation addressed to the authors.

---

## 1. Inputs & Output Contract

### 1.1 Expected Inputs
- Internal technical audit outputs for a paper: `audit.json`, `report.md`, `verify.py` (if available).
- The original, unmodified public Source Data file(s) downloaded from the publisher or public repository (e.g., journal supplementary `.xlsx`/`.csv`/`.tsv`, Zenodo, Figshare, Dryad, OSF, GitHub release).
- Public bibliographic metadata: Article title, DOI, journal, publication date, and exact public download URL(s) for each inspected dataset.

### 1.2 Mandatory Outputs
Write exactly **three synchronized files** into `reports/public/<doi_slug>/` (where `<doi_slug>` is a filesystem-safe lowercase identifier derived from the DOI, e.g., `10.1234_journal.abcd1234` with `/` replaced by `_`):

```text
reports/public/<doi_slug>/
├── verify_public.py      # Standalone zero-internal-dependency reproduction script
├── public_report_en.md   # Neutral English public technical note (PubPeer / editor ready)
└── public_report_zh.md   # Neutral Chinese public technical note (exact 1:1 parity with EN)
```

*(Archived repository case notes under `cases/<case_id>/` follow this same four-part neutral structure and zero-hit lexical lint gate, bundling `provenance.json`, `verify.py`, `verify_output.txt`, `report.en.md`, and `report.zh.md`.)*

---

## 2. Strict Legal-Safety & Defamation-Avoidance Protocol (PubPeer Compliant)

### 2.1 Hard-Banned Vocabulary Blacklist

The following words and phrases are **strictly prohibited** across `public_report_en.md`, `public_report_zh.md`, AND `verify_public.py` (including comments, docstrings, variable names, and printed output):

- **English (EN) Banned Terms (case-insensitive):**
  `fraud`, `fraudulent`, `fabricated`, `fabrication`, `falsified`, `falsification`, `manipulated`, `manipulation`, `tampered`, `tampering`, `faked`, `fake`, `cheated`, `forged`, `misconduct`, `deliberately`, `intentionally`, `doctored`, `dishonest`, `made up`, `cherry-picked`, `scandal`
  > **Disclaimer Policy (EN):** Never use any of these terms to describe findings, data patterns, files, or author actions. Even inside the scope disclaimer, prefer strictly neutral zero-hit wording (e.g., *"This technical note documents verifiable numerical observations in publicly available files and makes no inference regarding data-generation intent, authorship actions, or editorial outcomes."*) so that automated zero-hit linting passes cleanly.

- **Chinese (ZH) Banned Terms:**
  `造假`, `学术不端`, `篡改`, `伪造`, `作假`, `故意`, `刻意`, `主观`, `编造`, `欺骗`, `舞弊`, `动手脚`, `学术丑闻`, `恶意`, `人为操纵`
  > **Disclaimer Policy (ZH):** Never use any of these terms to describe findings, data patterns, or authors. Even inside the scope disclaimer, avoid intent/accusatory vocabulary altogether — use strictly neutral phrasing such as:
  > *"本技术说明仅基于公开发布的数据文件记录可复核的客观数值与结构差异，不对数据生成过程、人员动机或学术性质作任何推断或定性。"*
  > (Note: Do **not** include the word `主观` even inside a negative disclaimer so that automated zero-hit linting passes cleanly.)

### 2.2 Approved Neutral Factual Replacement Table

Translate every internal audit finding into purely descriptive mathematical language before writing a single public sentence:

| Avoid (Accusatory / Intent-Implying) | Use Instead (EN — Neutral Factual) | 避免使用（带意图或定性色彩） | 建议改用（ZH — 客观中性表述） |
| :--- | :--- | :--- | :--- |
| manipulated leading digit / doctored value | differs in the leading digit while preserving *N* identical trailing decimal digits | 篡改首位数字 / 动手脚 | 首位数字不同，但小数点后保留了 *N* 位完全一致的尾数 |
| fake duplicate rows / fabricated replicates | identical numerical profiles across rows labeled with distinct conditions/samples | 伪造重复行 / 编造样本 | 标注为不同条件/样本的行中出现了完全一致的数值序列 |
| cherry-picked deletion / deliberately removed points | unexplained blank cells concentrated in a specific numerical or axis range | 刻意删除 / 故意筛选剔除 | 在特定数值或坐标轴区间内集中出现的未说明空白单元格 |
| falsified scaled copy / faked curve | values in Series B equal Series A multiplied by a constant factor *k* (within `1e-6`) | 造假缩放曲线 / 作假数据 | 序列 B 的数值在 `1e-6` 容差内等于序列 A 乘以常数系数 *k* |
| tampered formula / deliberately hardcoded override | cell contains a static numeric literal rather than the formula used in adjacent rows | 篡改公式 / 恶意写死数值 | 该单元格存储为静态常数，而同列相邻单元格均使用计算公式 |
| manipulated summary stats / dishonest average | reported summary value differs from the arithmetic mean recomputed from listed raw cells | 编造均值 / 欺骗性统计 | 表格报告的汇总值与基于同表原始单元格重新计算的算术均值存在差异 |
| faked sample size / cheated on *n* | non-empty numeric cell count at condition *X* is *n₁*, whereas the table header states *n₂* | 虚报样本量 / 样本量造假 | 条件 *X* 下非空数值单元格计数为 *n₁*，与表头标注的 *n₂* 不一致 |
| hidden evidence of tampering | additional numeric table located in a hidden worksheet / hidden columns | 隐藏的篡改证据 | 在隐藏工作表/隐藏列中存在另一组数值表格 |
| fraudulent shift to hit target / boundary | differing cells shift closer to boundary value *T* (*k* of *m* cells; exact binomial *p* = ...) | 人为操纵逼近目标值 | 存在差异的单元格数值更接近边界值 *T*（*m* 个中有 *k* 个；精确二项检验 *p* = ...） |
| fabricated synthetic sequence | consecutive replicates differ by an exact constant integer/decimal increment | 编造等差序列 | 相邻重复样本的数值呈现精确的等差递增/平移关系 |
| paper is a scandal / authors should retract | raw instrument records or data-compilation documentation would resolve the origin of these numerical discrepancies | 学术丑闻 / 应当撤稿 | 结合原始仪器记录或数据汇编说明可为上述数值差异的独立复核提供依据 |
| we ask / could the authors clarify / please explain | whether *X* reflects a table-compilation artifact or shared calibration records remains an open technical question resolvable via raw records | 提请作者澄清 / 请作者说明 / 我们希望作者 | 该现象是否源于表格汇编、导出复用或共享校准记录，仍有待结合原始仪器记录进一步核实 |

### 2.3 Zero Ad Hominem, Zero Institutional Attacks & Strictly Impersonal Third-Person Tone
- **Identify the publication strictly by bibliographic facts:** Article Title, DOI, Journal, Publication Date, and Public Dataset URL/Filename.
- **Strictly impersonal third-person voice throughout:** Refer neutrally to *"the published Source Data"*, *"the workbook"*, *"the supplementary table"*, or *"the published study"*.
- **Zero first-person voice & zero author-addressed interrogation:**
  - **NEVER** use first-person pronouns (`I`, `we`, `our`, `ours`, `us`, `我`, `我们`, `本人`) anywhere in `public_report_en.md`, `public_report_zh.md`, or `verify_public.py`.
  - **NEVER** address, interrogate, request, or instruct the authors directly — explicitly prohibited phrases include:
    * **EN:** `we ask`, `we request`, `we urge`, `we invite`, `could the authors`, `can the authors`, `would the authors`, `authors should`, `please clarify`, `please explain`, `please provide`, `questions for the authors`
    * **ZH:** `提请作者澄清`, `请作者说明`, `请作者澄清`, `请作者提供`, `我们希望作者`, `希望作者`, `建议作者`, `要求作者`, `呼吁作者`
  - Frame every open point as an objective, impersonal analytical observation (e.g., *"Whether the identical numerical profiles reflect shared underlying measurements or a table-assembly duplication remains an open technical question resolvable via raw instrument records."* / *"上述完全一致的数值序列是否源于同一次测量的重复录入或表格汇编复用，仍有待结合原始仪器记录进一步核实。"*).
- **Do not reference institutions, funding agencies, author seniority, prior unrelated papers, or editorial/retraction demands.**
- **Do not expose local or internal artifacts:** Never mention local disk paths (e.g., Windows drive paths or Unix home directories), internal repository names, internal risk tiers, or unpublished analyses.

### 2.4 Finding Selection Gate (What Belongs in a Public Technical Note)
When distilling an internal `audit.json` / `report.md` into a public report:
1. **Include:** Deterministically reproducible, unambiguous numerical or structural discrepancies directly visible in the public Source Data (exact/transformed duplications, shared-tail raw XML `<v>` discrepancies, formula-vs-value mismatches, selective/asymmetric missingness with exact counts and statistical tests, verified summary-stat or `n` discrepancies, hidden-sheet contradictions).
2. **Summarize cleanly:** If a pattern spans dozens or hundreds of cells, report exact totals and distribution statistics plus a clear representative table (and have `verify_public.py` print the full enumeration or exact summary so nothing is hidden).
3. **Exclude:** Weak, noisy, or non-deterministic signals (e.g., marginal digit-distribution p-values without a direct cell pair, minor export rounding `<= 1e-4`, empty formatting quirks, or speculative interpretations).

---

## 3. Mandatory Four-Part Neutral Structure (EN & ZH)

Both `public_report_en.md` and `public_report_zh.md` **MUST** follow the exact four-section architecture below with 1:1 structural and numerical parity.

### Section 1: Public Data Provenance & Scope Disclaimer
Must contain:
- **Publication Identification:** Title, Journal, Publication Date, DOI (clickable `https://doi.org/...` link).
- **Public Dataset Inventory Table:** Exact filename(s), public source URL (publisher supplement / repository DOI), file size in bytes, and **exact SHA-256 checksum** computed directly from the unmodified public file.
- **Inspection Method Note:** Brief factual statement that all values were extracted directly from raw OOXML `<v>`/`<f>` elements (or raw `.csv`/`.tsv` strings) and verified programmatically via `verify_public.py`.
- **Explicit Neutral Scope Disclaimer (`Signal, Not Verdict`):**
  - **EN standard block:**
    > *Scope Disclaimer: This technical note records objective, reproducible numerical and structural observations derived exclusively from publicly downloadable Source Data files associated with the publication listed above. It documents verifiable numerical observations for open scientific verification only and makes no inference regarding data-generation intent, authorship actions, or editorial outcomes.*
  - **ZH standard block:**
    > *范围声明：本技术说明仅基于上述公开发表论文附带的公开原始数据文件（Source Data），记录可独立复核的客观数值与结构差异。本文仅用于学术交流与数据核实，不对数据生成过程、人员动机或学术性质作任何推断或定性。*

### Section 2: Factual Quantitative Observations
Organize into numbered observations (`Observation 1`, `Observation 2`, ... / `观察 1`, `观察 2`, ...) matching across EN and ZH:
- For every observation, state:
  1. **Exact Location:** Filename, exact worksheet name, Excel `A1` coordinate(s) or range(s), and exact row/column sample or condition labels as written in the sheet.
  2. **Verbatim Raw Values:** Exact raw OOXML `<v>` strings (and `<f>` formulas where relevant) in Markdown tables — never silently rounded floats!
  3. **Deterministic Quantitative Metrics:** Exact counts (`k / N`), deltas, ratios, shared trailing decimal digit lengths, edit distances, exact test statistics and p-values (specifying the exact test used, e.g., two-sided Mann-Whitney U, exact binomial test), and counterfactual summary-statistic comparisons (e.g., reported mean/SD vs. recomputed mean/SD) where applicable.
- **Zero speculation** inside Section 2. Every sentence must be a verifiable statement about numbers or cell structures.

### Section 3: Plausible Procedural / Benign Explanations
Explicitly list realistic, non-intentional technical or workflow causes relevant to the observed patterns — for example:
- **Spreadsheet Copy-Paste / Auto-Fill / Drag-Fill Errors:** Accidental pasting of a source block into an adjacent tab/panel, or Excel auto-fill incrementing/repeating values during table assembly.
- **Database / Script Join & Export Bugs:** Key-mapping, pivot, or merge errors when exporting processed tables from laboratory software, R/Python scripts, or LIMS databases into Excel workbooks.
- **Template & Workbook Reuse:** Reusing a prior experiment's or figure's spreadsheet template where previous columns, formulas, or hidden sheets were only partially overwritten.
- **Software Rounding, Unit Scaling & Display-Format Artifacts:** Differences between displayed precision and stored IEEE-754 floats, unit conversions, or plotting-software export defaults (e.g., Prism, Origin, Clampfit, GraphPad).
- **Sample Re-Indexing, Re-Measurement, or Version-Control Mix-Ups:** Uploading an intermediate working version of Source Data instead of the final archived dataset, or mismatched sample IDs across linked supplementary files.

For each plausible explanation, briefly and neutrally note which aspects of Section 2 it could account for and which specific numerical details (if any) would benefit from raw-record confirmation (e.g., *"While template reuse can produce verbatim column duplication, clarifying how cells sharing identical 6-digit decimal tails arose would help confirm the table assembly workflow."*).

### Section 4: Open Technical Questions / Points Warranting Verification
(ZH section heading: **潜在中性技术问题 / 待进一步核实的技术要点**)

Provide 3–6 concise, numbered, strictly impersonal third-person analytical statements of open technical points (exact 1:1 correspondence between EN and ZH) referencing exact sheets and coordinates. **Do NOT use first-person pronouns or address/interrogate the authors.** Example templates:
1. **Origin of Identical Numerical Profiles (EN):** Whether the identical numerical sequences observed in `<Sheet A>` (`<Range>`) and `<Sheet B>` (`<Range>`) represent repeated entries of the same underlying measurements or distinct experimental samples remains an open technical question resolvable via raw instrument records.
   *(ZH: `<Sheet A>`（`<Range>`）与 `<Sheet B>`（`<Range>`）中出现的完全一致数值序列，究竟源于同一次底层测量的重复录入还是独立实验样本，仍有待结合原始仪器记录进一步核实。)*
2. **Relationship Between Cells Sharing Trailing Decimal Digits (EN):** How the values at `<Sheet>` (`<Coords>`) relate to `<Reference Sheet>` (`<Coords>`) — specifically why leading digits differ while *N* trailing decimal digits remain identical — cannot be determined from the published workbook alone and warrants verification against original analysis logs or unformatted exports.
   *(ZH: `<Sheet>`（`<Coords>`）与 `<Reference Sheet>`（`<Coords>`）之间首位数字不同但保留 *N* 位相同小数尾数的对应关系，仅凭公开表格本身无法确定其产生机制，需结合原始分析日志或未经格式化的导出文件进一步核实。)*
3. **Missingness Criteria and Effective Sample Size (EN):** What technical or quality-control criteria account for the blank cells concentrated at `<Sheet>` (`<Coords>`), and how the resulting per-condition effective sample size (*n*) relates to the reported summary metrics, remains an open point verifiable from the underlying data-processing pipeline.
   *(ZH: `<Sheet>`（`<Coords>`）中集中出现空白单元格所对应的技术或质控筛选标准，以及由此形成的各条件实际有效样本量（*n*）与已报告汇总指标之间的对应关系，仍有待结合原始数据处理流程予以核实。)*
4. **Reconciliation With Raw Instrument Exports and Summary Metrics (EN):** Whether discrepancies between reported summary statistics and values recomputed directly from `<Sheet>` (`<Range>`) reflect an intermediate workbook revision, an undocumented filtering rule, or a software export setting remains resolvable through archived raw exports or analysis scripts.
   *(ZH: 表格报告的汇总统计量与基于 `<Sheet>`（`<Range>`）原始数值重新计算结果之间的差异，是否源于工作表中间版本混用、未说明的筛选规则或软件导出设置，仍有待借助归档原始导出文件或分析脚本进一步核实。)*

End both reports with a concise **Reproducibility** footer giving the exact command to run `verify_public.py` on the unmodified public file(s).

---

## 4. Standalone Third-Party Reproducibility Contract (`verify_public.py`)

`verify_public.py` is designed to be inspected and executed by **any independent peer reviewer, journal editor, PubPeer reader, or author** on a clean Python environment with zero knowledge of any internal repository.

### 4.1 Hard Technical Requirements
1. **Zero Internal Dependencies:**
   - **NEVER** import `paper_lint` or any local/project-specific module.
   - **Allowed imports:** Python standard library (`argparse`, `csv`, `decimal`, `hashlib`, `json`, `math`, `pathlib`, `posixpath`, `statistics`, `sys`, `xml.etree.ElementTree`, `zipfile`) + `openpyxl` (optional if stdlib OOXML XML reader already covers everything, or used for cell/formula cross-checks) + optional `numpy`/`scipy` **only** when statistical tests or curve fits cited in the report cannot be written cleanly in stdlib.
   - Prefer stdlib `xml.etree.ElementTree` over `lxml` so third parties do not need extra C-extension installs.
2. **CLI Interface (`argparse`):**
   - Single-file dataset: accept `--file <path>` (required or with clear help text).
   - Multi-file dataset: accept `--dir <path>` (and/or named file arguments) with clear filename matching and helpful error messages if a file is missing.
   - Never hardcode local machine paths as defaults.
3. **Cryptographic Provenance Output:**
   - Compute and print the exact **filename, byte size, and SHA-256 hex digest** of every inspected file at the top of stdout.
4. **Raw OOXML `<v>` Extraction (Not Rounded Floats):**
   - For `.xlsx` files, read exact `<v>` (and `<f>` when relevant) strings directly from `xl/worksheets/sheet*.xml` inside the ZIP archive. Never rely solely on `str(float_val)` or `pandas` display formatting when reporting raw cell strings.
   - For `.csv`/`.tsv` files, read raw text tokens via Python's `csv.reader` before converting to `float`/`Decimal`.
5. **100% Numeric Coverage & Parity:**
   - Print every single coordinate, sheet name, sample/condition label, raw `<v>` string, count, diff, statistical test value, and summary statistic cited in `public_report_en.md` and `public_report_zh.md`.
6. **Auditability & Neutrality:**
   - Keep the script clean, modular, well-commented, and concise enough for a reviewer to read end-to-end in ~2 minutes (typically ~100–250 lines).
   - All comments, docstrings, identifiers, and printed labels MUST obey the **Section 2.1 Hard-Banned Vocabulary Blacklist** (strictly neutral technical language only).
   - Exit with status code `0` on successful verification; exit non-zero with a clear error message if required files/sheets are absent.

### 4.2 Reference Zero-Dependency OOXML Reader Pattern
Use this stdlib-only pattern inside `verify_public.py` to read raw `<v>` strings, formulas `<f>`, and shared strings cleanly without external XML libraries:

```python
import hashlib
import posixpath
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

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
    """Return {sheet_name: {A1_coord: {'v': raw_v, 'f': raw_f, 't': cell_type, 'text': resolved_text}}}."""
    out: dict[str, dict[str, dict[str, str | None]]] = {}
    with zipfile.ZipFile(path, "r") as zf:
        # 1. Load shared strings table if present
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sst_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sst_root.findall(f"{{{NS_MAIN}}}si"):
                parts = [t.text or "" for t in si.iter(f"{{{NS_MAIN}}}t")]
                shared_strings.append("".join(parts))

        # 2. Resolve workbook sheet names -> worksheet XML paths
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

        # 3. Extract raw <v> and <f> strings per worksheet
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
```

---

## 5. Bilingual Parity Rules (EN ↔ ZH)

Before finalizing `public_report_en.md` and `public_report_zh.md`, verify strict 1:1 correspondence:
1. **Identical Structure:** Same 4 top-level sections, same observation numbering (`Observation 1..K` ↔ `观察 1..K`), same table count and row count, same impersonal open-point numbering (`Point 1..m` / `Question 1..m` ↔ `要点 1..m` / `问题 1..m`).
2. **Identical Untranslated Identifiers:** Keep exact filenames, worksheet names, Excel `A1` cell coordinates, sample/column IDs as printed in the workbook, raw XML `<v>` strings, SHA-256 hashes, DOIs, and CLI commands verbatim in both languages.
3. **Identical Quantitative Values:** Every integer count, percentage, ratio, mean, SD/SEM, diff, tail-digit count, and p-value must appear with identical numerical precision in both reports and in `verify_public.py` stdout.
4. **Natural, Formal Scientific Tone in Both Languages:** Avoid literal word-for-word awkwardness in ZH; write clean, publication-grade academic Chinese while preserving 100% factual equivalence.

---

## 6. Mandatory Pre-Completion Self-Audit Gate

Before completing the deliverable, the Agent **MUST** run all four automated checks below and achieve **0 errors**:

### 6.1 Automated Lexical Lint, Dependency & Parity Verification Script
Run the following self-check command against `reports/public/<doi_slug>/` and the raw public dataset (adapt `--file` vs `--dir` to match `verify_public.py`):

```bash
python - <<'PY'
import ast
import re
import subprocess
import sys
from pathlib import Path

PUBLIC_DIR = Path("reports/public/<doi_slug>")  # replace <doi_slug>
VERIFY_ARGS = ["--file", "<path_to_public_source_data>"]  # or ["--dir", "<dir>"]

EN_BANNED = [
    "fraud", "fraudulent", "fabricated", "fabrication", "falsified",
    "falsification", "manipulated", "manipulation", "tampered", "tampering",
    "faked", "fake", "cheated", "forged", "misconduct", "deliberately",
    "intentionally", "doctored", "dishonest", "made up", "cherry-picked",
    "scandal",
]
ZH_BANNED = [
    "造假", "学术不端", "篡改", "伪造", "作假", "故意", "刻意", "主观",
    "编造", "欺骗", "舞弊", "动手脚", "学术丑闻", "恶意", "人为操纵",
]
INTERNAL_LEAK_PATTERNS = [
    r"(?i)\b(tier_1a|tier_1b|tier_2|selective_or_reuse_signal|systematic_assembly_error|overall_risk)\b",
    r"(?i)\bfrom\s+paper_lint\b|\bimport\s+paper_lint\b",
    r"[A-Za-z]:\\[^\s`\"']+|/(?:Users|home)/[^\s`\"']+",
]
IMPERSONAL_TONE_PATTERNS = [
    # EN first-person voice & author-addressed interrogation/requests
    r"(?i)\b(?:we|our|ours)\b",
    r"(?<!\d\s)\bus\b",
    r"\bI\s+(?:am|have|had|was|found|observed|checked|ran|computed|ask|request|note|report|verified|examined)\b",
    r"(?i)\b(?:we\s+(?:ask|request|urge|invite)|(?:could|can|would)\s+the\s+authors|authors\s+should|please\s+(?:clarify|explain|provide)|questions\s+for\s+(?:the\s+)?authors)\b",
    # ZH first-person voice & author-addressed interrogation/requests
    r"我们|本人|提请作者澄清|请作者说明|请作者澄清|请作者提供|希望作者|建议作者|要求作者|呼吁作者",
]
ALLOWED_THIRD_PARTY = {"openpyxl", "numpy", "scipy"}

files = [
    PUBLIC_DIR / "verify_public.py",
    PUBLIC_DIR / "public_report_en.md",
    PUBLIC_DIR / "public_report_zh.md",
]
errors = []

# 1. Verify all 3 required files exist
for f in files:
    if not f.is_file():
        errors.append(f"MISSING FILE: {f}")

if errors:
    print("\n".join(errors))
    sys.exit(1)

# 2. Lexical lint (EN + ZH banned terms + internal leaks) across all 3 files
en_regex = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in EN_BANNED) + r")\b", re.IGNORECASE)
zh_regex = re.compile("|".join(re.escape(w) for w in ZH_BANNED))

for f in files:
    for lineno, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        for m in en_regex.finditer(line):
            errors.append(f"EN BANNED TERM in {f.name}:{lineno}: {m.group(0)!r} -> {line.strip()}")
        for m in zh_regex.finditer(line):
            errors.append(f"ZH BANNED TERM in {f.name}:{lineno}: {m.group(0)!r} -> {line.strip()}")
        for pat in INTERNAL_LEAK_PATTERNS:
            m = re.search(pat, line)
            if m:
                errors.append(f"INTERNAL LEAK in {f.name}:{lineno}: {m.group(0)!r} -> {line.strip()}")
        for pat in IMPERSONAL_TONE_PATTERNS:
            m = re.search(pat, line)
            if m:
                errors.append(f"NON-IMPERSONAL / AUTHOR-ADDRESSED TONE in {f.name}:{lineno}: {m.group(0)!r} -> {line.strip()}")

# 3. AST import check on verify_public.py (zero internal dependencies)
verify_src = (PUBLIC_DIR / "verify_public.py").read_text(encoding="utf-8")
tree = ast.parse(verify_src)
stdlib_names = set(sys.stdlib_module_names)
for node in ast.walk(tree):
    mods = []
    if isinstance(node, ast.Import):
        mods = [alias.name.split(".")[0] for alias in node.names]
    elif isinstance(node, ast.ImportFrom) and node.module:
        mods = [node.module.split(".")[0]]
    for mod in mods:
        if mod not in stdlib_names and mod not in ALLOWED_THIRD_PARTY:
            errors.append(f"DISALLOWED IMPORT in verify_public.py: {mod}")

# 4. Execute verify_public.py and lint its stdout too
proc = subprocess.run(
    [sys.executable, str(PUBLIC_DIR / "verify_public.py"), *VERIFY_ARGS],
    capture_output=True,
    text=True,
)
if proc.returncode != 0:
    errors.append(f"verify_public.py exited with {proc.returncode}:\n{proc.stderr}")
else:
    stdout = proc.stdout
    for lineno, line in enumerate(stdout.splitlines(), 1):
        for m in en_regex.finditer(line):
            errors.append(f"EN BANNED TERM in verify_public.py stdout:{lineno}: {m.group(0)!r}")
        for m in zh_regex.finditer(line):
            errors.append(f"ZH BANNED TERM in verify_public.py stdout:{lineno}: {m.group(0)!r}")
        for pat in IMPERSONAL_TONE_PATTERNS:
            m = re.search(pat, line)
            if m:
                errors.append(f"NON-IMPERSONAL TONE in verify_public.py stdout:{lineno}: {m.group(0)!r}")

    # 5. SHA-256 & Excel A1 coordinate sync check between stdout, EN, and ZH
    en_text = (PUBLIC_DIR / "public_report_en.md").read_text(encoding="utf-8")
    zh_text = (PUBLIC_DIR / "public_report_zh.md").read_text(encoding="utf-8")

    sha_re = re.compile(r"\b[0-9a-f]{64}\b")
    shas_out = set(sha_re.findall(stdout))
    shas_en = set(sha_re.findall(en_text))
    shas_zh = set(sha_re.findall(zh_text))
    if not shas_out:
        errors.append("SHA-256 missing from verify_public.py stdout")
    if shas_out != shas_en or shas_out != shas_zh:
        errors.append(f"SHA-256 MISMATCH: stdout={shas_out}, en={shas_en}, zh={shas_zh}")

    # Check high-precision decimals (>= 4 decimal places) cited in EN/ZH appear verbatim in stdout
    dec_re = re.compile(r"(?<![A-Za-z0-9_])-?\d+\.\d{4,}(?![A-Za-z0-9_])")
    decs_out = set(dec_re.findall(stdout))
    decs_en = set(dec_re.findall(en_text))
    decs_zh = set(dec_re.findall(zh_text))
    if decs_en != decs_zh:
        errors.append(f"EN/ZH HIGH-PRECISION NUMBER DIFF: en_only={decs_en - decs_zh}, zh_only={decs_zh - decs_en}")
    missing_from_out = (decs_en | decs_zh) - decs_out
    if missing_from_out:
        errors.append(f"REPORT NUMBERS NOT IN verify_public.py STDOUT: {sorted(missing_from_out)[:20]}")

if errors:
    print("SELF-AUDIT FAILED:")
    for e in errors:
        print(" -", e)
    sys.exit(1)

print("SELF-AUDIT PASSED: zero banned terms, zero internal imports, exit code 0, SHA-256 and numeric parity verified.")
PY
```

### 6.2 Final Manual Checklist
Confirm every item before publishing or handing off the package:
- [ ] All 3 files exist in `reports/public/<doi_slug>/`: `verify_public.py`, `public_report_en.md`, `public_report_zh.md`.
- [ ] Automated lexical lint passes with **0 banned EN/ZH hits**, **0 internal leakage hits**, and **0 first-person or author-addressed interrogation hits** across all 3 files and `verify_public.py` stdout.
- [ ] `verify_public.py` runs cleanly with exit code `0` using only Python stdlib + `openpyxl` (and optional `numpy`/`scipy`), with zero internal project imports.
- [ ] Every SHA-256 hash, sheet name, Excel `A1` coordinate, sample label, raw `<v>` string, count, and p-value matches 100% across `verify_public.py` stdout, `public_report_en.md`, and `public_report_zh.md`.
- [ ] Both reports contain all 4 mandatory neutral sections: (1) Public Data Provenance & Scope Disclaimer, (2) Factual Quantitative Observations, (3) Plausible Procedural / Benign Explanations, (4) Open Technical Questions / Points Warranting Verification (`潜在中性技术问题 / 待进一步核实的技术要点`).
- [ ] Strictly impersonal third-person tone throughout: zero first-person voice (`I`/`we`/`我们`), zero direct requests or interrogation addressed to the authors, zero ad hominem commentary, zero institutional attacks, zero speculation on motive, and zero editorial/retraction demands.
