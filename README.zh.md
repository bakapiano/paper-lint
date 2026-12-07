# paper-lint

[English](README.md) | **中文**

开源、中立的科学论文原始数据表（Source Data，`.xlsx` / `.csv` / `.tsv`）数值与结构自动检查工具——面向科研补充数据表的 `ruff` / `eslint`。

> **范围与中立性声明——仅记录信号，不作定性结论：** `paper-lint` 直接基于电子表格文件（`.xlsx` / `.csv` / `.tsv`）计算确定性、可独立复现的客观数值与结构信号。每一项报告信号均附带可独立执行的验证脚本（`verify.py`），并同步检验合理的流程或技术成因及非人格化的技术说明。本项目不对数据生成过程、人员动机、作者行为或期刊编辑结论作任何推断或定性。

---

## 为什么需要 `paper-lint`？

科研论文附带的原始数据工作簿通常包含复杂的多区块排版、合并表头、混合公式、原始 IEEE-754 OOXML 存储值以及跨图表汇编数据。肉眼核对极易遗漏电子表格中的细微异常，例如意外拖拽填充、错位粘贴、过期的公式缓存、样本量（`n`）静默衰减或跨工作表数值不一致。

`paper-lint` 面向三类核心应用场景：

1. **投稿前实验室自查（Pre-Submission Lab QC）：** 作者与课题组负责人（PI）在投稿前于本地运行 `paper-lint audit ./source_data`，提前发现复制粘贴失误、公式异常、导出精度错配与汇总统计偏差。
2. **同行评审与期刊编辑核查（Peer Review & Editorial Screening）：** 审稿人与期刊数据编辑可在数分钟内复核数据表内部一致性、原始 OOXML `<v>`/`<f>` 结构以及反事实模型敏感性。
3. **发表后可复现技术核验（Reproducible Post-Publication Technical Verification）：** 独立读者可借助零内部依赖的独立 `verify.py` 脚本与 `SHA-256` 密码学校验和，直接基于未修改的公开原始数据文件复现每一项数值观察。

---

## 三层极简架构

`paper-lint` 摒弃脆弱的分期刊硬编码解析器，采用「零密钥多源获取 + 领域无关 6 阶段审计手册 + 零 Token 确定性代码验证门控」三层架构：

```mermaid
flowchart LR
    subgraph L1["1. 数据获取与盲审沙盒"]
        A["本地实验室目录 或 公开 DOI\n(Crossref · PubMed · Europe PMC ·\nNature ESM · Zenodo · Figshare · Dryad · Mendeley)"] --> B["隔离盲审工作区\n匿名文件名 (file_01.xlsx)\n屏蔽元数据 · 剥离密钥环境变量"]
    end

    subgraph L2["2. 手册驱动的沙盒 Agent"]
        C["docs/AUDIT_SKILL.md\n6 阶段数据表审计手册"] --> D["三工具 Python 沙盒 Agent\nrun_python · read_file · write_artifact\n(兼容任意 OpenAI 接口模型)"]
        B --> D
    end

    subgraph L3["3. 确定性验证门控与看板"]
        D --> E["零 Token 确定性门控\npython verify.py (退出码 0)\n+ Pydantic audit.json 校验"]
        E --> F["对抗式复核通道 (Skeptic Pass)\n良性成因与机械汇编错误校准"]
        F --> G["FastAPI SSE 本地看板\n+ SQLite 审计记录库"]
    end
```

- **6 阶段系统核查（[`docs/AUDIT_SKILL.md`](docs/AUDIT_SKILL.md)）：** （1）多区块与隐藏对象版面发现；（2）跨文件/跨工作表同源数据块最优对齐；（3）局部数字差异与共享小数尾数诊断；（4）选择性缺失（MNAR）与样本量 `n` 完整性；（5）公式/XML 与重复序列扫描；（6）反事实汇总量与曲线拟合敏感性反演。
- **内置分级校准机制：** 纯机械组装或导出失误（`systematic_assembly_error`，如整列倒序或错位粘贴）与复合局部信号（`selective_or_reuse_signal`）严格分离，最高限定为 `medium`（`tier_2`）。
- **完整架构设计：** 请参阅 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)。

---

## 快速上手

### 1. 安装（Python 3.11+ 与 `uv`）

```bash
git clone https://github.com/bakapiano/paper-lint.git
cd paper-lint
uv sync
```

### 2. 配置任意兼容 OpenAI 接口的模型服务（`.env`）

将 [`.env.example`](.env.example) 复制为 `.env`，填入任意兼容 OpenAI Chat Completions 接口的服务端配置（如 OpenAI、OpenRouter、DeepSeek、Gemini 兼容接口或本地 Ollama / vLLM / LiteLLM）：

```bash
cp .env.example .env
```

```env
PAPER_LINT_API_KEY=your-api-key-here
PAPER_LINT_BASE_URL=https://api.openai.com/v1
PAPER_LINT_MODEL=gpt-4.1
PAPER_LINT_CONTACT_EMAIL=your-project-or-lab@example.org
```

*（系统同时兼容标准 `OPENAI_API_KEY` 与 `OPENAI_BASE_URL` 环境变量作为自动回退。）*

### 3. 运行 `paper-lint`

```bash
# 投稿前实验室本地自查：检查本地 .xlsx / .csv / .tsv 目录（默认开启盲审匿名模式）
uv run paper-lint audit path/to/source_data_dir --blind

# 拉取公开论文的原始数据表（零密钥多期刊与开放仓储自动路由）
uv run paper-lint fetch 10.1038/s41586-026-10164-9

# 对已拉取的 DOI 执行 6 阶段盲审核查
uv run paper-lint audit 10.1038/s41586-026-10164-9 --blind

# 启动本地 FastAPI SSE Web 看板（默认地址 http://127.0.0.1:8000）
uv run paper-lint serve

# 全球多期刊无偏批量核查（内置保守美元预算熔断上限）
uv run paper-lint batch --name recent_batch --journal Nature --count 10 --days 30 --max-budget-usd 5.0

# 查看当前端点可用模型，或运行全离线单元测试套件
uv run paper-lint models
uv run pytest -v
```

> **关于可选的只读 PubPeer 状态查询：** 审计后的 PubPeer 状态查询功能（`--pubpeer` / `paper-lint pubpeer-check`）**默认关闭**，仅执行礼貌限速（`>= 3.5s`）的公开只读状态查询，绝不登录账户，也绝不自动发帖。

---

## 公开技术说明案例库（`cases/`）

本仓库同时归档了严格基于公开可下载原始数据表生成、可独立复现的技术说明案例。**本仓库不重新分发任何第三方原始数据表格**——每个案例均提供独立 `verify.py` 验证脚本（仅依赖 [`requirements.txt`](requirements.txt)）及 `provenance.json` 中的 `SHA-256` 密码学校验和。

| 归档批次 | 收录范围 | 密码学溯源公开文件 | 独立脚本复现状态 | 总索引入口 |
| :--- | :--- | :---: | :---: | :--- |
| **Batch 1** | `11` 项 `C4 · Tier 1A` 技术说明（`6` 篇 *Science*、`4` 篇 *Nature*、`1` 篇 *Cell*；2026） | `23` 个文件（`Dryad`、`Zenodo`、`Springer Nature ESM`、`Elsevier`） | `11 / 11` 份 `verify.py` 退出码 `0` | [`cases/README.zh.md`](cases/README.zh.md) · [`cases/README.md`](cases/README.md) |

无需安装完整 Agent 环境，仅需两步即可独立复现任意归档案例：

```bash
pip install -r requirements.txt
python cases/2026-science-ady4727/verify.py --file path/to/downloaded_source_data.xlsx
```

---

## 文档与技能手册

| 文档 | 说明 |
| :--- | :--- |
| [`docs/AUDIT_SKILL.md`](docs/AUDIT_SKILL.md) | 领域无关的 6 阶段电子表格审计手册及参考 Python OOXML / 统计原语 |
| [`docs/PUBLIC_REPORT_SKILL.md`](docs/PUBLIC_REPORT_SKILL.md) | 严格中立、第三人称双语公开技术说明规范及自动化词汇审查门控 |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | 详细三层系统架构、盲审沙盒隔离机制、防污染评测框架与环境变量参考 |
| [`cases/README.zh.md`](cases/README.zh.md) | Batch 1 公开技术说明案例总索引（含可点击官方 DOI、复核指标与复现指南） |

---

## 参与贡献与开源协议

- **事实更新与勘误通道：** 如需记录上游公开数据集修订（新的 `SHA-256` 校验和）、关联期刊官方勘误（Correction / Addendum），或报告验证脚本中的问题，欢迎提交 GitHub Issue 或 Pull Request。
- **代码与手册贡献：** 欢迎提交包含离线单元测试、开放数据仓储适配或 `docs/AUDIT_SKILL.md` 统计方法改进的 Pull Request。提交前请确保 `uv run pytest -v` 全部通过，且所有公开文本符合 [`docs/PUBLIC_REPORT_SKILL.md`](docs/PUBLIC_REPORT_SKILL.md) 的客观中立规范。
- **开源协议：** 本项目采用 [MIT License](LICENSE) 开源发布。
