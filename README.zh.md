# paper-lint

[English](README.md) | **中文**

面向公开可下载科学论文原始数据表（Source Data）的可独立复现数值与结构核查技术说明仓库。

> **范围与中立性声明——仅记录信号，不作定性结论：** 本仓库中的每一份技术说明均严格基于公开发表论文附带的可下载原始数据文件（`.xlsx` / `.csv`），记录确定性、可独立复核的客观数值与结构观察。每一项观察仅作为面向公开学术核验的技术信号，并同步列出合理的流程或技术成因及非人格化的潜在中性技术问题。本仓库不对数据生成过程、人员动机或期刊编辑结论作任何推断或定性。

---

## Batch 1 概览

- **收录范围：** 共 `11` 项 `C4 · Tier 1A` 公开可复核数据表技术说明（`6` 篇 *Science*、`4` 篇 *Nature*、`1` 篇 *Cell*；2026 年发表论文）。
- **密码学溯源：** 涉及 `23` 个公开可下载的期刊补充材料与公共仓储文件（`Dryad`、`Zenodo`、`Springer Nature ESM`、`Elsevier Supplemental Data`），均在各案例的 `provenance.json` 中记录精确文件名、字节大小、官方下载链接与 `SHA-256` 校验和。
- **独立脚本复现：** `11 / 11` 份零内部依赖的独立 `verify.py` 脚本仅使用 Python 标准库与 `openpyxl`、`numpy`、`scipy`，均以退出码 `0` 运行通过，且标准输出与入库保存的 `verify_output.txt` 逐字节一致。
- **不重新分发第三方原始文件：** 本仓库不包含任何第三方原始数据表格（`.xlsx`、`.csv`、`.zip`、`.pdf`）；独立复核均直接针对从 `provenance.json` 官方链接下载的未修改原始文件执行。

---

## 案例总索引表

`cases/<case_id>/` 下每个案例目录均包含完全统一的五个文件：`provenance.json`、`report.en.md`、`report.zh.md`、`verify.py` 与 `verify_output.txt`。完整文献著录信息均以中性格式记录于各案例正文报告中。

| 案例编号 | 期刊（日期） | DOI | 信号类型 | 可复核数值观察摘要 | 核查产物 | 状态 |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| `2026-science-ady4727` | *Science* (2026-01-15) | [`10.1126/science.ady4727`](https://doi.org/10.1126/science.ady4727) | 跨批次原始 XML 匹配与共享小数尾数 | `19` 列农药浓度（`J:AB`）中共检出 `92` 组行对（涉及 `78` 个唯一后置行）共享 `>= 2` 个原始 OOXML `<v>` 数值：其中 `7` 组全谱一致但仅 `Chlorpyrifos`（`J` 列）不同且保留 `12–14` 位一致数字、`29` 组 `19/19` 全谱完全一致、`8` 组仅 `Butachlor`（`AB` 列）不同、`48` 组在 `{J, N, O, R}` 部分匹配。 | [EN](cases/2026-science-ady4727/report.en.md) · [ZH](cases/2026-science-ady4727/report.zh.md) · [verify.py](cases/2026-science-ady4727/verify.py) · [output](cases/2026-science-ady4727/verify_output.txt) | `Open Note` |
| `2026-science-aee6177` | *Science* (2026-03-19) | [`10.1126/science.aee6177`](https://doi.org/10.1126/science.aee6177) | 跨实验原始 XML 区块重合与列末均值匹配 | `Sham-CCI-vonFrey` 中 Day 7 与 Day 30 四个数据块的全部 `23 / 23` 单元格与 `Ibo-Col-vonFrey` 逐字节一致；`Nestin-mature EI ratio` 与 `Nestin-newborn EI ratio` 共享 `9 / 9` 完全一致的 `Sham` 序列；`behavior data-rats.xlsx` 中多列末尾单元格等于同列前序单元格的算术均值。 | [EN](cases/2026-science-aee6177/report.en.md) · [ZH](cases/2026-science-aee6177/report.zh.md) · [verify.py](cases/2026-science-aee6177/verify.py) · [output](cases/2026-science-aee6177/verify_output.txt) | `Open Note` |
| `2026-science-adz2894` | *Science* (2026-04-02) | [`10.1126/science.adz2894`](https://doi.org/10.1126/science.adz2894) | 编号相邻试次选择相关性与有效样本量衰减 | `Data_S2.csv`（`20` 只个体 × `200` 试次）中编号相邻个体对（`d = 1`，`n = 19`）的逐试次平均选择一致率达 `0.7592`（`r = +0.5034`），在早期近随机阶段（`t = 1..60`）仍保持 `0.7193` 并随编号距离 `d` 单调衰减，对应有效样本量 `N_eff = 5.65 / 20`；另有 `3 / 20` 个体在 `Data_S1` 与 `Data_S3` 间着陆计数不一致。 | [EN](cases/2026-science-adz2894/report.en.md) · [ZH](cases/2026-science-adz2894/report.zh.md) · [verify.py](cases/2026-science-adz2894/verify.py) · [output](cases/2026-science-adz2894/verify_output.txt) | `Open Note` |
| `2026-science-aef1620` | *Science* (2026-05-14) | [`10.1126/science.aef1620`](https://doi.org/10.1126/science.aef1620) | 相同时间网格与跨曲线高频波动幂律缩放 | 四个不同温度（~30、65、85、100 °C）稳定性工作表共享完全一致的非均匀 `Time (h)` 列；归一化 PCE 曲线的一阶/二阶差分呈高度同步（`Fig. 4D` 与 `Fig. S35A` `Cs8` 零滞后 `r = 0.881596`；`Fig. S35A` `Cs8` 与 `Cs12` 滞后 `+1` 行 `r = 0.970688`、幂律指数 `92.5008`），剔除 30 °C 点后 `Cs8` 的 Arrhenius 加速因子 `AF` 变化 `-35.5%`。 | [EN](cases/2026-science-aef1620/report.en.md) · [ZH](cases/2026-science-aef1620/report.zh.md) · [verify.py](cases/2026-science-aef1620/verify.py) · [output](cases/2026-science-aef1620/verify_output.txt) | `Open Note` |
| `2026-science-aee6277` | *Science* (2026-07-02) | [`10.1126/science.aee6277`](https://doi.org/10.1126/science.aee6277) | 分段定和镜像关系与跨文件列传播 | `Fig3D.xlsx` 全部 `997` 个数值行（`42` 个区段）满足 `Col B + Col C = C_seg`（最大残差 `1.137e-13`，全部 `40 / 40` 个 `>= 3` 点区段内 `r = -1.000000000000000`），且呈正漂移斜率的 `C` 列（`Δt`）原始 OOXML `<v>` 字符串逐字节复现于 `Fig3E.xlsx` `B` 列（`Conductance(μS)`）。 | [EN](cases/2026-science-aee6277/report.en.md) · [ZH](cases/2026-science-aee6277/report.zh.md) · [verify.py](cases/2026-science-aee6277/verify.py) · [output](cases/2026-science-aee6277/verify_output.txt) | `Open Note` |
| `2026-science-aeh3697` | *Science* (2026-09-10) | [`10.1126/science.aeh3697`](https://doi.org/10.1126/science.aeh3697) | 主图与补充材料间的反向常数及分段缩放 | 对比 `Fig. 2`（`Fig. 2D`，`201 / 201` 行）与 `SI`（`S10`），电压轴完全一致，OFF 电流呈 `0.1×` 缩放而 ON 电流呈 `5.0×` 缩放（ON/OFF 开关比放大 `50.00×`，中位数由 `6.6610e+04` 变为 `3.3305e+06`）；`Fig. 2E` 与 `SI S10` 存在分段 `0.1×` OFF / `8.0×` ON 缩放，另见 `SI S11` 三条曲线首尾同步重复。 | [EN](cases/2026-science-aeh3697/report.en.md) · [ZH](cases/2026-science-aeh3697/report.zh.md) · [verify.py](cases/2026-science-aeh3697/verify.py) · [output](cases/2026-science-aeh3697/verify_output.txt) | `Open Note` |
| `2026-nature-10164-9` | *Nature* (2026-02-25) | [`10.1038/s41586-026-10164-9`](https://doi.org/10.1038/s41586-026-10164-9) | 连续原始 XML 区段重合与近整数脉冲幅值 | `MOESM13` 中 `Fig. 3b` 含 `14` 个连续区段与 `Fig. 3a` 逐字节一致（`405 / 442` 个 OFF 基线行来自 `Dry`；`436 / 715` 个 ON 平台行来自 `Fully wet`），且 `Fig. 3e` 存在末尾自重复；`MOESM14` `Fig. 4e` 中 `V3`–`V9` 全部 `33 / 33` 个大幅脉冲（`|V| > 0.5 mV`）均位于精确整数 `±0.097517 mV` 以内；`MOESM12` 存在频数缺口与共享尾数重复。 | [EN](cases/2026-nature-10164-9/report.en.md) · [ZH](cases/2026-nature-10164-9/report.zh.md) · [verify.py](cases/2026-nature-10164-9/verify.py) · [output](cases/2026-nature-10164-9/verify_output.txt) | `Open Note` |
| `2026-nature-10392-z` | *Nature* (2026-04-15) | [`10.1038/s41586-026-10392-z`](https://doi.org/10.1038/s41586-026-10392-z) | 零滞后高频波动同步与对称滤波器耦合 | `Fig. 3j` 重叠区间 `55,566` 个时间点（`B4:C55569`）中，`Assembled` 与 `Spin-coated` 亮度序列的一阶差分在零滞后处达严格极大相关 `r(diff(ln ya), diff(ys)) = 0.981336`（`R^2 = 0.963021`），局部峰值零滞后精确对齐比例达 `68.9%`（`1647 / 2389`），对称 `11` 抽头 FIR 滤波器重构 `R^2 = 0.995914`。 | [EN](cases/2026-nature-10392-z/report.en.md) · [ZH](cases/2026-nature-10392-z/report.zh.md) · [verify.py](cases/2026-nature-10392-z/verify.py) · [output](cases/2026-nature-10392-z/verify_output.txt) | `Open Note` |
| `2026-nature-10869-x` | *Nature* (2026-07-13) | [`10.1038/s41586-026-10869-x`](https://doi.org/10.1038/s41586-026-10869-x) | 耦合多因子精确缩放与整除网格特征 | `Fig.3f` 相邻 `Target` 块（`562` 行）严格位于 `5` 位小数网格且最大公约数为 `1`；而 `Control` 块（`H3:K170`）全部 `168 / 168` 行均满足相对 `5` 位小数原像的精确耦合缩放：`Voc × 1.04`（`168 / 168` 整除 `104`）、`FF × 1.10`（`168 / 168` 整除 `11`）、`Jsc × (1.27 / 1.144)` 与 `PCE × 1.27`（最大残差 `<= 9.313e-10`）。 | [EN](cases/2026-nature-10869-x/report.en.md) · [ZH](cases/2026-nature-10869-x/report.zh.md) · [verify.py](cases/2026-nature-10869-x/verify.py) · [output](cases/2026-nature-10869-x/verify_output.txt) | `Open Note` |
| `2026-nature-11123-0` | *Nature* (2026-09-16) | [`10.1038/s41586-026-11123-0`](https://doi.org/10.1038/s41586-026-11123-0) | 保留 15 位 IEEE-754 小数尾数的整数平移重复值 | `MOESM7` `Figure 4e`（`Col-0 H3K27me3`）中 `B7`/`B9`（差 `-2`）与 `B8`/`B10`（差 `-7`）保留 `15` 位完全一致的原始 IEEE-754 小数尾数；`MOESM12`（`Extended Data Fig. 10`）与 `MOESM7`（`Figure 4u`/`4v`）间 `22 / 22` 个 ChIP-qPCR 重复单元格逐字节一致，相邻重复样本则呈保留小数尾数的精确整数差（`+40`、`+20`、`-20`、`-10`）。 | [EN](cases/2026-nature-11123-0/report.en.md) · [ZH](cases/2026-nature-11123-0/report.zh.md) · [verify.py](cases/2026-nature-11123-0/verify.py) · [output](cases/2026-nature-11123-0/verify_output.txt) | `Open Note` |
| `2026-cell-2026-08-050` | *Cell* (2026-09) | [`10.1016/j.cell.2026.08.050`](https://doi.org/10.1016/j.cell.2026.08.050) | 多百扫描点 GC-MS 色谱逐字节一致与重复列重叠 | `mmc3.xlsx` `Figure 3` 中 Panel E 与 Panel I 全部 `453 / 453` 个 GC-MS 扫描点逐字节一致，且前 `408 / 412` 点与 Panel K 完全一致、仅末尾 `4` 点分化；跨 `Figure 1`、`Figure 3` 与 `Figure S3` 存在多条数百点色谱重合，另见 `8 / 8` 产卵偏好值一致但配对卵囊偏好值存在 `3 / 8` 差异，以及 `Figure 4` Panel B 的 `19 / 19` 完全一致重复列。 | [EN](cases/2026-cell-2026-08-050/report.en.md) · [ZH](cases/2026-cell-2026-08-050/report.zh.md) · [verify.py](cases/2026-cell-2026-08-050/verify.py) · [output](cases/2026-cell-2026-08-050/verify_output.txt) | `Open Note` |

---

## 独立复现指南（两步完成）

任何读者均可基于从官方渠道下载的未修改公开原始数据文件，独立复现仓库内的全部 `SHA-256` 校验和、原始 OOXML `<v>` 字符串、单元格坐标与统计指标：

1. **安装最小运行依赖（Python 3.10+）：**
   ```bash
   pip install -r requirements.txt
   ```
2. **依据 `cases/<case_id>/provenance.json` 中的官方链接下载未修改的原始数据文件，并运行 `verify.py`：**
   ```bash
   # 单文件案例（示例：2026-science-ady4727）
   python cases/2026-science-ady4727/verify.py --file path/to/ady4727_Data_2.xlsx

   # 多文件案例（示例：2026-nature-10164-9）
   python cases/2026-nature-10164-9/verify.py --dir path/to/downloaded_source_data/
   ```
   核对脚本输出的 `SHA-256` 校验和是否与 `cases/<case_id>/provenance.json` 一致，并将标准输出与 `cases/<case_id>/verify_output.txt` 逐项比对。

---

## 状态流转与事实更新渠道

| 状态 | 含义说明 |
| :--- | :--- |
| `Open Note` | 基于当前公开可得原始数据文件记录的确定性数值或结构观察；尚未检索到关联的上游数据更新或官方勘误。 |
| `Upstream Updated` | 期刊或公共数据仓储已替换或修订原始数据文件（生成新的 `SHA-256` 校验和）；已附注重新核验记录。 |
| `Correction Published` | 期刊已公开发布针对相关原始数据的官方勘误（Correction）、补充说明（Addendum）或编辑注记，并已附链接。 |
| `Clarified` | 公开的技术说明文档、原始仪器导出记录或数据处理脚本已对上述单元格级观察作出明确技术阐释。 |

**事实更新渠道：** 如需记录上游数据集修订、补充官方勘误链接，或勘正任一验证脚本或技术说明中的事实性偏差，请提交 GitHub Issue 或 Pull Request，并附注对应 `case_id`、文章 DOI、官方公开链接及所涉文件的精确 `SHA-256` 校验和。
