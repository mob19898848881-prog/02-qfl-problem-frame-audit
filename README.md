# qfl-problem-frame-audit

**问题框架层（Question Frame Layer, QFL）：在决策之前审计问题本身**

> 问题错了，正题再精彩、反题再犀利、裁决再英明，
> 都只是在错误的问题上做精确的工作。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](src/)
[![Evidence: mixed](https://img.shields.io/badge/evidence-mixed%2F%E8%B4%9F%E6%9D%90%E4%B8%8D%E9%87%8D-orange.svg)](docs/RESULTS.md)


[![CI](https://github.com/mob19898848881-prog/02-qfl-problem-frame-audit/actions/workflows/ci.yml/badge.svg)](https://github.com/mob19898848881-prog/02-qfl-problem-frame-audit/actions/workflows/ci.yml)

**仓库**：<https://github.com/mob19898848881-prog/02-qfl-problem-frame-audit>
**项目**：QFL 问题框架审计 · 本项目为 L3 可验证研究层的一部分，全部结论可被第三方独立复现。
---

## 1. 问题

多数 AI 决策系统的链路是：

```
用户问题（自然语言） → 提示词 → 模型推理 → 输出 → 人工/自动裁决
```

**上游从未被审计。** 回显闸门（echo gate）校验的是
「编译过程有没有偷偷加东西」，但不校验「用户的问题本身合格吗」。

一个真实例子：

> 「我们**是不是应该**放弃番茄那条线？」

这句话在进入协商的那一刻，已经替提问者做了三件事：

1. **预设了价值立场**（「应该」= 规范判断已被预设）
2. **封闭了可能性空间**（是非问只允许「是/否」）
3. **指认了缺失输入**（无替代线试跑数据、无历史曝光数据）

于是正方和反方会非常专业地在「是/否」两条路上做方案与攻击——
路线越优化，离真相越远。

## 2. 方法

QFL 把议题从一段文本升级为**可审计的四元组**：

```json
{
  "raw":         "真我原话（逐字留档，永不改写）",
  "core":        "判定型内核（剥引导词，可被证伪的最小命题）",
  "openness":    { "status": "closed|open|mixed|statement|neutral", ... },
  "presup":      { "items": [...], "anchors": [...] },
  "alternatives": { "A": "...", "B": "...", "C": "..." },
  "missing":     { "items": [...] },
  "gate":        { "score": 7, "verdict": "block" }
}
```

五条判定规则与各自的外部依据：

| 规则 | 机制 | 依据 |
|---|---|---|
| 预设探测 | 9 组正则，命中「是不是应该 / 只能 / 必然 / 显然」等 → 列为待裁决项，**不自动删除、不自动改写** | Loftus & Palmer 1974 |
| 锚点提取 | 抓取数字/时间/比例 → 要求「独立估计后再对照，顺序不可颠倒」 | Lee & Morewedge 2021 |
| 开放性判定 | 先判是否疑问句；疑问句才检查封闭框架 | 封闭框架结构上无法容纳多种可能 |
| 陈述句识别 | 非疑问句且无开放信号 → `status=statement`，判「不存在可判定 core」 | 工程正确性 |
| 三路可能性空间 | 固定 3 条，要求机制互异，**明确不鼓励穷举** | Klein RPDM 反证；premortem 只测「原因数量」非「质量」 |

闸门压力分：`presup +2 / anchors +1 / closed +4 / mixed +3 / statement +2 / missing +1`
→ `score ≥ 4` 硬拦截（block），`≥ 2` 附条件（conditional），否则放行（pass）。

退出码承载档位（block→4 / conditional→2 / pass→0），使 shell 脚本可直接编排。

## 3. 复现

```bash
# 自检（用反例证伪规则，而不是演示它能跑）
python src/qframe.py --selftest

# 单条审计
python src/qframe.py --raw "我们是不是应该放弃番茄那条线？"

# 外部交叉验证：与 Loftus & Palmer 1974 的措辞梯度对照
python src/exp01_loftus_palmer.py
```

零第三方依赖，仅用 Python 标准库。

## 4. 本项目的诚实结论：能力边界（负结果）

**这是本项目最重要的产出，不是缺陷。**

我们用 Loftus & Palmer (1974) 的经典范式做了交叉验证：
对同一个真实业务议题，用其五个动词（smashed / collided / bumped / hit / contacted）
构造语义等价的五个改写，测量 QFL 判定分是否随该论文报告的速度估计梯度变化。

**结果：未检出相关。**

| 统计量 | 值 |
|---|---|
| Spearman ρ（压力分 vs L&P 速度估计） | **0.0** |
| 精确置换检验 p（5! = 120 全枚举） | **1.0** |
| 拦截召回 | 5/5（100%） |
| 压力分取值数 | **1**（零区分度） |

**解读**：QFL 是**二元结构闸门**，不是连续强度计。
它能可靠拦截结构封闭的问题（召回 100%），但无法区分
「强预设」与「弱预设」——因为它检测的是**显式语言学标记**
（是不是/应该/只能/显然），而 L&P 测的是**隐含语义强度**
（动词承载的严重程度）。

### 能力映射表

| L&P (1974) 的发现 | QFL 对应物 | 可测？ | 实测结论 |
|---|---|---|---|
| 实验一：措辞改变回答（response bias） | closed 判定 + 压力分 | ✅ 可测**拦截** | 5/5 全拦，但零区分度 |
| 实验二：措辞改变记忆（memory change） | 无对应能力 | ❌ 不可测 | QFL 是文本审计，不含记忆状态 |
| 隐含语义强度梯度 | 预设探测（9 组显式标记） | ❌ 不可测 | 预设命中恒为 0，ρ=0.0 |

**结论**：QFL 的承重主张应精确改写为——

> 「QFL 能拦截**结构封闭**的问题，且能检出**显式语言学标记型**预设。」
> ~~「QFL 能感知措辞的语义强度。」~~

### 可复现的判据（供其他实现自检）

> 凡主张「感知语义强度」的问题审计实现，
> 必须在 Loftus & Palmer 措辞梯度下测得 ρ > 0 且 p < 0.05。

## 5. 另一项发现：单源真相违反

审计过程中发现本机存在**两份同名 `qframe.py` 且行为不同**：

| 版本 | 位置 | 预设词表 | 开放性计分 | 行为 |
|---|---|---|---|---|
| 权威版 | `triune_v2/qframe.py`（543 行） | 9 组显式正则 | closed=+4 / mixed=+3 / statement=+2 | 符合文档描述 |
| 简化版 | `~/.workbuddy/triune/qframe.py`（128 行） | 「问题/需求/目标/原因」等 | **openness=+4**（语义与权威版相反） | 行为不一致 |

两者并存**违反本机「单源真相：禁止规则多处复制」铁律**。
本项目通过 `importlib` 按显式文件路径加载权威版，避免同名歧义。

**这本身是一个可复现的发现**：同名模块分叉是「单源真相」铁律
最常见的违反形式，且**不会被任何自检发现**——因为两份代码各自都能通过自己的测试。

## 6. 目录

```
src/
  qframe.py                     权威实现（零第三方依赖）
  exp01_loftus_palmer.py        外部交叉验证实验（可复现）
docs/
  RESULTS.md                    全部实验数据
  LIMITATIONS.md                边界
LICENSE, CITATION.cff
```

## 7. 证据等级与边界

- **代码存在性**：可由任何第三方直接查验（打开文件运行）→ A
- **QFL 8/8 自检**：本机自测 → A（存在性）/ C（外部有效性）
- **Loftus & Palmer 交叉验证**：本机自测，负结果 → A（存在性）
- **心理学承重证据**（Loftus & Palmer 1974 / Lee & Morewedge 2021 /
  Forscher 2019 / Lewis 2018）：第三方可查 → A

**边界**：
- L&P 实验二（记忆改变）需要真人被试，本项目不可测
- 本项目测「判定对措辞的敏感方向」，不是复现心理学效应量
- 压力分权重（+2/+1/+4/+3/+2/+1）是工程选择，**未做权重优化**
- 「三路可能性空间」为固定 3 条，来自 Klein RPDM 反证，
  但**未验证 3 条优于 2 条或 4 条**

## 8. 引用

```bibtex
@software{qfl_problem_frame_audit,
  title  = {qfl-problem-frame-audit: 在决策之前审计问题本身},
  author = {{Li Zisheng}},
  year   = {2026},
  note   = {外部交叉验证实验见 src/exp01_loftus_palmer.py}
}
```
