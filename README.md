# paper-lint

**English** | [中文](README.zh.md)

An open-source, neutral numerical and structural linter for scientific Source Data spreadsheets (`.xlsx`, `.csv`, `.tsv`) — like `ruff` or `eslint` for supplementary tables.

> **Scope & Neutrality Notice — Signal, Not Verdict:** `paper-lint` computes deterministic, independently reproducible numerical and structural signals directly from tabular spreadsheet files (`.xlsx`, `.csv`, `.tsv`). Every reported signal is backed by an executable verification script (`verify.py`), paired with systematic tests of plausible procedural or workflow explanations and strictly impersonal technical notes. This project makes no claim regarding motives, authorship actions, or editorial outcomes.

---

## Why `paper-lint`?

Scientific supplementary workbooks frequently contain multi-block layouts, merged headers, mixed formulas, raw IEEE-754 OOXML values, and cross-panel tables assembled across multiple analysis tools. Subtle spreadsheet errors—accidental drag-fills, misaligned pastes, stale formula caches, silent sample-size (`n`) drops, or cross-sheet mismatches—easily slip past visual inspection.

`paper-lint` serves three primary workflows:

1. **Pre-Submission Lab QC:** Authors and PIs run `paper-lint audit ./source_data` locally before manuscript submission to catch copy-paste slips, broken formulas, precision mismatches, and summary-table discrepancies early.
2. **Peer Review & Editorial Screening:** Reviewers and journal data editors inspect tabular consistency, raw OOXML `<v>`/`<f>` integrity, and counterfactual model sensitivity in minutes.
3. **Reproducible Post-Publication Technical Verification:** Independent readers reproduce numerical observations directly on unmodified public Source Data using standalone zero-dependency `verify.py` scripts and cryptographic `SHA-256` provenance.

---

## 3-Layer Architecture

`paper-lint` avoids brittle per-journal regex parsers by combining zero-key acquisition, a domain-agnostic 6-stage audit playbook, and a mandatory deterministic code-execution gate:

```mermaid
flowchart LR
    subgraph L1["1. Ingest & Blind Sandbox"]
        A["Local Lab Folder OR Public DOI\n(Crossref · PubMed · Europe PMC ·\nNature ESM · Zenodo · Figshare · Dryad · Mendeley)"] --> B["Isolated Blind Workspace\nOpaque filenames (file_01.xlsx)\nMetadata blocked · Secrets stripped"]
    end

    subgraph L2["2. Playbook-Guided Agent"]
        C["docs/AUDIT_SKILL.md\n6-Stage Spreadsheet Audit Playbook"] --> D["3-Tool Python Sandbox Agent\nrun_python · read_file · write_artifact\n(Any OpenAI-Compatible Endpoint)"]
        B --> D
    end

    subgraph L3["3. Verification Gate & Portal"]
        D --> E["0-Token Deterministic Gate\npython verify.py (exit 0)\n+ Pydantic audit.json check"]
        E --> F["Adversarial Skeptic Pass\nBenign & Assembly-Error Calibration"]
        F --> G["FastAPI SSE Web Portal\n+ SQLite History"]
    end
```

- **6-Stage Audit Coverage ([`docs/AUDIT_SKILL.md`](docs/AUDIT_SKILL.md)):** (1) Multi-block & hidden-object layout discovery, (2) Cross-file/cross-sheet homologous block alignment, (3) Localized digit-edit & shared-decimal-tail diagnostics, (4) Selective missingness (MNAR) & `n` integrity, (5) Formula/XML & duplicate-series inspection, and (6) Counterfactual summary & curve-fit sensitivity inversion.
- **Calibration by Design:** Pure mechanical errors (`systematic_assembly_error`, such as whole-column reversals or misaligned pastes) are explicitly separated from composite localized signals (`selective_or_reuse_signal`) and capped at `medium` (`tier_2`).
- **Full Design Details:** See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Quickstart

### 1. Install (Python 3.11+ & `uv`)

```bash
git clone https://github.com/bakapiano/paper-lint.git
cd paper-lint
uv sync
```

### 2. Configure an LLM Provider (`.env`)

Copy [`.env.example`](.env.example) to `.env` and configure any OpenAI-compatible Chat Completions endpoint (OpenAI, OpenRouter, DeepSeek, Gemini-compatible, Ollama/vLLM/LiteLLM, etc.):

```bash
cp .env.example .env
```

```env
PAPER_LINT_API_KEY=your-api-key-here
PAPER_LINT_BASE_URL=https://api.openai.com/v1
PAPER_LINT_MODEL=gpt-4.1
PAPER_LINT_CONTACT_EMAIL=your-project-or-lab@example.org
```

*(Standard `OPENAI_API_KEY` and `OPENAI_BASE_URL` environment variables are automatically honored as fallbacks.)*

### 3. Run `paper-lint`

```bash
# Pre-submission lab QC: lint a local folder of .xlsx / .csv / .tsv files (blind mode on by default)
uv run paper-lint audit path/to/source_data_dir --blind

# Fetch publicly downloadable Source Data for a DOI (zero-key multi-journal routing)
uv run paper-lint fetch 10.1038/s41586-026-10164-9

# Run a 6-stage blind audit on a fetched DOI
uv run paper-lint audit 10.1038/s41586-026-10164-9 --blind

# Launch the local FastAPI SSE Web Portal (http://127.0.0.1:8000)
uv run paper-lint serve

# Global multi-journal batch screening with a hard USD budget cap
uv run paper-lint batch --name recent_batch --journal Nature --count 10 --days 30 --max-budget-usd 5.0

# Verify configured endpoint models or run the offline unit test suite
uv run paper-lint models
uv run pytest -v
```

> **Note on Optional Read-Only PubPeer Lookup:** Post-audit PubPeer status checks (`--pubpeer` / `paper-lint pubpeer-check`) are **disabled by default**, strictly read-only with polite rate limiting (`>= 3.5s`), never authenticate, and never post comments.

---

## Public Technical Notes (`cases/`)

This repository also archives curated, independently reproducible technical notes derived exclusively from publicly downloadable Source Data spreadsheets. **No third-party publisher spreadsheets are redistributed** — every case bundles a standalone `verify.py` script (requiring only [`requirements.txt`](requirements.txt)) and cryptographic `SHA-256` checksums in `provenance.json`.

| Archive Batch | Scope | Provenanced Public Files | Standalone Verification | Master Index |
| :--- | :--- | :---: | :---: | :--- |
| **Batch 1** | `11` `C4 · Tier 1A` notes (`6` *Science*, `4` *Nature*, `1` *Cell*; 2026) | `23` files (`Dryad`, `Zenodo`, `Springer Nature ESM`, `Elsevier`) | `11 / 11` `verify.py` exit `0` | [`cases/README.md`](cases/README.md) · [`cases/README.zh.md`](cases/README.zh.md) |

To reproduce any archived note without installing the full agent stack:

```bash
pip install -r requirements.txt
python cases/2026-science-ady4727/verify.py --file path/to/downloaded_source_data.xlsx
```

---

## Documentation & Skills

| Document | Purpose |
| :--- | :--- |
| [`docs/AUDIT_SKILL.md`](docs/AUDIT_SKILL.md) | Domain-agnostic 6-stage spreadsheet audit playbook and reference Python OOXML/statistical primitives |
| [`docs/PUBLIC_REPORT_SKILL.md`](docs/PUBLIC_REPORT_SKILL.md) | Neutral, third-person bilingual public technical note standard and automated lexical lint gate |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Detailed 3-layer system architecture, blind sandbox design, evaluation protocol, and env var reference |
| [`cases/README.md`](cases/README.md) | Master index of Batch 1 public technical notes with clickable DOIs, metrics, and reproduction guide |

---

## Contributing & License

- **Factual Updates & Corrections:** To record an upstream Source Data revision (new `SHA-256`), link an official publisher Correction/Addendum, or report a bug in any verification script, open a GitHub Issue or Pull Request.
- **Code & Playbook Contributions:** Pull requests adding clean unit tests, ingest adapters for open data repositories, or improved statistical diagnostics in `docs/AUDIT_SKILL.md` are welcome. Ensure `uv run pytest -v` passes with zero errors and all public text adheres to the neutral terminology standard in [`docs/PUBLIC_REPORT_SKILL.md`](docs/PUBLIC_REPORT_SKILL.md).
- **License:** Released under the [MIT License](LICENSE).
