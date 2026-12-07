# paper-lint Architecture Overview

> **Core Principle — `Signal, Not Verdict`:** `paper-lint` produces deterministic, independently reproducible numerical and structural signals from tabular scientific Source Data spreadsheets (`.xlsx`, `.csv`, `.tsv`). Every finding is paired with executable verification code and systematic testing of benign procedural explanations, leaving interpretation and scientific review to domain experts.

---

## 1. Design Philosophy

Scientific Source Data spreadsheets rarely conform to tidy single-table schemas: a single Excel sheet routinely mixes side-by-side panels, vertically stacked blocks, merged group headers, embedded summary tables, curve-fit parameters, hidden sheets, and raw OOXML precision quirks. Rigid hard-coded parsers break across journals and disciplines.

`paper-lint` adopts a **minimal 3-layer architecture**:
1. **Layer 1 — Zero-Key Multi-Journal Ingest & Blind Sandbox:** Acquires public Source Data (or reads a local lab directory for pre-submission QC) and isolates spreadsheets in an anonymized workspace.
2. **Layer 2 — Domain-Agnostic Audit Playbook (`docs/AUDIT_SKILL.md`) + 3-Tool Agent Loop:** Guides any OpenAI-compatible Coding/Reasoning model through a 6-stage numerical and structural audit using Python (`openpyxl`, `lxml`, `pandas`, `numpy`, `scipy`).
3. **Layer 3 — 0-Token Deterministic Verification Gate, Adversarial Skeptic Pass & Web Portal:** Enforces a strict code-backed output contract (`verify.py` + `audit.json` + `report.md`), tests benign explanations via an independent skeptic pass, and surfaces results in a local FastAPI SSE Web Portal backed by SQLite.

```mermaid
flowchart LR
    subgraph L1["Layer 1: Ingest and Blind Sandbox"]
        IN["Local Lab Folder OR Public DOI\n(Crossref / PubMed / Europe PMC /\nNature ESM / Zenodo / Figshare /\nDryad / Mendeley Data)"] --> SB["Blind Workspace\n(file_01.xlsx, ...)\nMetadata Blocked"]
    end

    subgraph L2["Layer 2: Playbook and 3-Tool Runner"]
        SK["docs/AUDIT_SKILL.md\n6-Stage Spreadsheet Audit Playbook"] --> AG["Native 3-Tool Agent\nrun_python / read_file / write_artifact\n(Any OpenAI-Compatible Model)"]
        SB --> AG
    end

    subgraph L3["Layer 3: Deterministic Gate and Portal"]
        AG --> OUT["Mandatory 3-Artifact Contract\nverify.py + audit.json + report.md"]
        OUT --> GATE["0-Token Verification Gate\npython verify.py (exit 0)\n+ Pydantic Schema Check"]
        GATE --> SKEP["Adversarial Skeptic Pass\nBenign & Assembly-Error Check"]
        SKEP --> DB["SQLite Store + FastAPI SSE Portal\n(Optional Read-Only PubPeer Lookup)"]
    end
```

---

## 2. Layer 1: Multi-Journal Ingest & Blind Sandbox

**Modules:** [`src/paper_lint/ingest.py`](../src/paper_lint/ingest.py), [`src/paper_lint/batch.py`](../src/paper_lint/batch.py), [`src/paper_lint/db.py`](../src/paper_lint/db.py)

### 2.1 Multi-Route Public Source Data Acquisition (Zero-Key First)
For post-publication verification and screening, `paper-lint fetch <doi>` resolves public tabular supplements through an ordered, zero-key-friendly pipeline without bypassing paywalls or anti-bot checks:

| Priority | Route / Source | Typical Coverage | Auth / Rate Limit |
| :--- | :--- | :--- | :--- |
| 1 | **Europe PMC REST API** | Open-access JATS XML & `supplementaryFiles` archives across life sciences | Key-free public REST API |
| 2 | **Publisher Open Source Data Pages** | Publicly accessible `Source Data` Excel files (e.g., *Nature* Portfolio ESM spreadsheets) | Key-free, polite rate limiting (`--delay`) |
| 3 | **Data Availability External Repositories** | **Zenodo**, **Figshare**, **Dryad**, **Mendeley Data**, **OSF / GitHub** datasets referenced in metadata or text | Key-free public read APIs |
| 4 | **Local Directory Mode** | **Pre-submission lab QC** or institutionally licensed local files (`paper-lint audit ./local_dir`) | Offline / local filesystem |

- **Polite HTTP Identification:** Uses `PAPER_LINT_CONTACT_EMAIL` (default `paper-lint-user@example.org`) and `paper-lint/0.1.0` User-Agent for Crossref / NCBI polite pools.
- **Unbiased Global Discovery:** `paper-lint batch` queries PubMed E-utilities globally by default (`country=None`, `affiliation=None`, `author_role="any"`). Standard PubMed bibliometric filters (`--country`, `--affiliation`) are strictly optional.
- **Paywall Respect:** Papers without publicly accessible tabular data are recorded cleanly as unavailable/paywalled; no paywalls or CAPTCHAs are ever bypassed.

### 2.2 Blind-Mode Anonymization (`--blind`, Default Enabled)
To prevent confirmation bias or training-data memorization on published articles:
- Raw tabular files are staged under opaque names (`file_01.xlsx`, `file_02.csv`, ...).
- Bibliographic metadata files (`metadata.json`, `manifest.json`, `blind_map.json`) are blocked from the agent's `read_file` tool.
- Subprocesses spawned by `run_python` strip API credentials (`PAPER_LINT_API_KEY`, `OPENAI_API_KEY`, etc.) from the environment and enforce a 60-second execution timeout.

---

## 3. Layer 2: Domain-Agnostic Playbook & 3-Tool Runner

**Artifacts & Modules:** [`docs/AUDIT_SKILL.md`](AUDIT_SKILL.md), [`src/paper_lint/runner.py`](../src/paper_lint/runner.py)

### 3.1 Six-Stage Systematic Audit (`docs/AUDIT_SKILL.md`)
Rather than hard-coding brittle regexes per journal, `paper-lint` supplies a domain-agnostic playbook executed via Python inside the sandbox:

| Stage | Objective | Primary Quantitative Methods |
| :--- | :--- | :--- |
| **Stage 1: Asset & Layout Discovery** | Map every file, sheet, hidden row/column, merged header, and multi-block layout | `openpyxl` (`data_only=True/False`) + raw OOXML inspection; automatic block segmentation |
| **Stage 2: Cross-File / Cross-Sheet Homology** | Align reused or related blocks across files/sheets regardless of layout or column order | Shared X-axis matching + bipartite optimal column assignment (`linear_sum_assignment`) |
| **Stage 3: Localized Edit Signatures** | Distinguish rounding/rescaling from localized cell-level edits | Raw OOXML `<v>` Levenshtein distance, Longest Common Decimal Tail, binomial pull tests, Iglewicz–Hoaglin MAD `M_i` |
| **Stage 4: Selective Missingness & `n` Integrity** | Test whether asymmetric blank cells are MCAR or MNAR and verify declared `n` | Per-row centered-residual Mann-Whitney U tests, X-range clustering, summary/fit recomputation |
| **Stage 5: Formula/XML & Statistical Checks** | Audit standalone blocks for formula overrides, stale caches, and duplicate series | Formula-template continuity, exact/offset/scaled column-pair scans, variance uniformity, GRIM |
| **Stage 6: Quantitative Impact & Sensitivity** | Quantify whether discrepancies materially alter reported means, dispersion, or fits | Counterfactual comparison (Baseline vs Reported vs True Deletion vs Tail-Truncated) & AIC/BIC refits |

### 3.2 Native 3-Tool Agent Loop
`src/paper_lint/runner.py` exposes only three minimal, auditable tools to any OpenAI-compatible Chat Completions endpoint (`PAPER_LINT_BASE_URL` / `OPENAI_BASE_URL`):
- `run_python(code)`: Executes scientific Python scripts against the staged workspace and returns head+tail truncated stdout/stderr.
- `read_file(path)`: Reads allowed text/artifact files within the workspace (blocking blind metadata files).
- `write_artifact(name, content)`: Writes deliverables (`verify.py`, `audit.json`, `report.md`) within allowed extensions.

### 3.3 Objective Signal Taxonomy
Every audit classifies numerical/structural observations along orthogonal, non-accusatory axes:
- **`signal_class`**: `selective_or_reuse_signal` | `systematic_assembly_error` | `ambiguous` | `none`
- **`evidence_tier`**: `tier_1a` (composite / multi-step / multi-panel signal) | `tier_1b` (single-panel / small-N / statistical signal) | `tier_2` (confirmed mechanical assembly/export error) | `none`
- **`conclusion_impact`**: `material` | `invariant` | `self_harming` | `unknown`
- **`overall_risk`**: `high` | `medium` | `low` (pure `systematic_assembly_error` is strictly capped at `medium` / `tier_2`).

---

## 4. Layer 3: Deterministic Gate, Skeptic Pass & Web Portal

**Modules:** [`src/paper_lint/runner.py`](../src/paper_lint/runner.py), [`src/paper_lint/web/app.py`](../src/paper_lint/web/app.py), [`src/paper_lint/pubpeer.py`](../src/paper_lint/pubpeer.py), [`src/paper_lint/eval_set.py`](../src/paper_lint/eval_set.py)

1. **Mandatory 3-Artifact Contract:** Every completed run writes `verify.py`, `audit.json`, and `report.md`.
2. **0-Token Deterministic Verification Gate:** Before a run is marked complete, the runner independently executes `python verify.py` (requiring exit code `0`) and validates `audit.json` against strict Pydantic models. If verification fails, up to `2` targeted repair turns are permitted; runs failing the gate never report unverified metrics.
3. **Adversarial Skeptic Pass:** High-severity outputs undergo an independent skeptic pass (`skeptic.json`) that challenges each finding against benign procedural explanations (export rounding, shared controls, axis truncation, mechanical paste errors) and calibrates `signal_class` / `evidence_tier`.
4. **Local FastAPI SSE Web Portal (`uv run paper-lint serve`):** Streams live audit tool calls and outputs over Server-Sent Events (SSE), stores run history and token budgets in SQLite (`data/paper_lint.db`), and supports concurrent batch runs (`paper-lint batch --max-budget-usd ...`) as well as distributed worker coordination (`swarm-claim`, `swarm-commit`, `swarm-skeptic-commit`).
5. **Optional Read-Only PubPeer Lookup (`paper-lint pubpeer-check` / `--pubpeer`):** Disabled by default (`--no-pubpeer`), strictly post-audit, read-only via the Zotero plugin v3 API protocol with polite rate limiting (`>= 3.5s` delay). Never authenticates as a user and never posts comments.
6. **Public Technical Communication (`docs/PUBLIC_REPORT_SKILL.md`):** Converts verified findings into strictly neutral, third-person bilingual (`EN` + `ZH`) public technical notes backed by standalone zero-internal-dependency `verify.py` scripts and automated lexical lint checks.

---

## 5. Anti-Contamination Benchmark Protocol (`eval-sync` / `eval-run`)

To measure recall, false-positive rate, and cost across models without memorization bias, `paper-lint` supports a local 3-tier evaluation harness (stored locally under gitignored `data/eval/`):
- **Positive Cases:** Known spreadsheets spanning all 6 signal families (localized digit edits, cross-sheet discrepancies, MNAR blanks, formula overrides, transformed duplicates, summary/fit distortions).
- **Clean Negative Cases:** Random contemporary papers verified clean, measuring Baseline High-Severity FPR.
- **Hard Negative (Benign-Trap) Cases:** Legitimate datasets containing benign surface similarities (explicitly shared controls, documented outlier removal, unit rescaling, axis clipping), stress-testing the benign-explanation gate.

Core metrics tracked in SQLite (`db.get_eval_matrix()`):
1. **Finding Recall** (gated on `verify.py` exit code `0` and coordinate match)
2. **Clean & Hard-Negative High-Severity FPR**
3. **Reproducibility Rate** (`verify.py` exit `0` + valid `audit.json` schema)
4. **Token Cost & End-to-End Latency per Paper**

---

## 6. Repository Layout

```text
paper-lint/
├── README.md                      # Project home (English)
├── README.zh.md                   # Project home (Chinese)
├── pyproject.toml                 # Package metadata & CLI entrypoint (`paper-lint`)
├── requirements.txt               # Minimal dependencies for standalone cases/*/verify.py
├── .env.example                   # Provider-agnostic environment template
├── LICENSE                        # MIT License
├── docs/
│   ├── ARCHITECTURE.md            # System architecture overview (this document)
│   ├── AUDIT_SKILL.md             # Layer 2: Domain-agnostic 6-stage spreadsheet audit playbook
│   └── PUBLIC_REPORT_SKILL.md     # Neutral bilingual public technical note & lint protocol
├── src/paper_lint/
│   ├── __init__.py
│   ├── cli.py                     # Unified CLI (`fetch`, `audit`, `serve`, `batch`, `eval-*`, ...)
│   ├── ingest.py                  # Zero-key multi-journal & repository Source Data fetcher
│   ├── runner.py                  # Native 3-tool blind sandbox agent, 0-token gate & skeptic pass
│   ├── batch.py                   # Global PubMed discovery, streaming batch runner & budget cap
│   ├── db.py                      # SQLite schema & queries (papers, runs, evals, batches)
│   ├── eval_set.py                # Benchmark sync & metric aggregation
│   ├── pubpeer.py                 # Optional read-only post-audit PubPeer lookup
│   └── web/                       # FastAPI SSE Web Portal (`app.py`, `static/index.html`)
├── tests/                         # Self-contained offline unit & repo-hygiene pytest suite
└── cases/                         # Curated Batch 1 public technical notes (zero raw publisher files)
    ├── README.md                  # Master case index (English)
    ├── README.zh.md               # Master case index (Chinese)
    └── <case_id>/                 # provenance.json, verify.py, verify_output.txt, report.{en,zh}.md
```

---

## 7. Environment Variables Reference

| Variable | Default | Description |
| :--- | :--- | :--- |
| `PAPER_LINT_API_KEY` | Fallback: `OPENAI_API_KEY` | API key for any OpenAI-compatible Chat Completions provider |
| `PAPER_LINT_BASE_URL` | Fallback: `OPENAI_BASE_URL`, else `https://api.openai.com/v1` | Base URL for OpenAI, OpenRouter, DeepSeek, Gemini-compatible, or local proxy |
| `PAPER_LINT_MODEL` | `gpt-4.1` | Default chat/reasoning model identifier |
| `PAPER_LINT_CONTACT_EMAIL` | `paper-lint-user@example.org` | Polite pool contact header for Crossref / NCBI / repository HTTP requests |
| `PAPER_LINT_DB_PATH` | `data/paper_lint.db` | Path to local SQLite database |
| `PAPER_LINT_SKILL_PATH` | `docs/AUDIT_SKILL.md` | Path to audit playbook loaded by `runner.py` |
| `PUBPEER_DELAY_SECONDS` | `3.5` | Minimum delay between optional read-only PubPeer API requests |
