#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
问题框架层 (Question Frame Layer, QFL)  v1.0
属于「真我修真·三我协商体系 V2.0」

────────────────────────────────────────────────────────────────────
它解决什么
────────────────────────────────────────────────────────────────────
V1.0 的系统里，「议题」是一段自然语言，直接分发给自我/极我/裁决。
这意味着：**问题的措辞、框架、隐含预设从未被审计过。**
而问题恰恰是决策链条的��游输入。问题错了，后面正题再精彩、反题再犀利、
裁决再英明，全都是在一个错误的问题上做精确工作。

QFL 把「议题」从一段文本升级为一个**可审计、可落盘、可复核的四元组**：

    {
      "raw":        真我原话（逐字留档，永不改写）——单源真相
      "core":       判定型内核（不含引导词、可被证伪的最小命题）
      "open":       是否开放式（是否承认「还有第三种可能」）
      "presup":     隐含预设清单（须逐条显式判真/判伪/存疑）
      "anchors":    锚点清单（问题里已被植入的数字，须显式暴露）
      "alternatives": 可能性空间（在判 core 之前必须先写出的替代解释）
      "missing":    缺失输入（不足以判 core 的信息缺口）
      "verdict":    合格 / 须补件 / 须改写
    }

────────────────────────────────────────────────────────────────────
三份承重证据（决定了本模块的每一条规则，详见同目录 EVIDENCE.md）
────────────────────────────────────────────────────────────────────
1. 问题的措辞会系统性改变判断，且会改变「记忆/信念」本身，而不仅是回答。
   —— Loftus & Palmer (1974), J. Verbal Learning & Verbal Behavior。
     smashed 40.8 mph vs contacted 31.8 mph；一周后 smashed 组 32%(16/50)
     谎报看到碎玻璃，hit 组 14%(7/50)，对照组 12%(6/50)。
     结论：措辞不是外壳，是变量。问题必须被审计，不能靠信任。

2. 「可能性空间的大小」是有量的干预杠杆，不是修辞。
   —— Lewis, Gaertig & Simmons (2018) *Psychol. Sci.*：锚定至少部分源于
     **回避极端调整**的愿望（7 项研究, N=5,279）。显式界定调整上限会缩小
     可能性空间、减少极端调整。
   —— Lee & Morewedge (2021) *Psychol. Sci.*：噪声**放大**锚定
     （11 项预注册, N=3,552）。信息越糊，人越容易被锚。
   ⇒ 推论：AI 提问时必须**同时**做两件相反的事——
     收窄「合理区间」的边界（抗极端调整），并展开候选解释集（抗锚定）。
     只做一件都是错的。

3. 反方 agent 与正方 agent **不得共享上下文**。
   —— Forscher et al. (2019) *JPSP* 117(3):522–559，网络元分析，
     492 项研究 / 87,418 名被试：最有效的干预类别是
     **占用心理资源（mental resources tax）**、关联概念集合、唤起目标。
     **无效甚至最差的类别是：威胁诱导、自我肯定、特定情绪。**
     且关键否证：隐性测量的变化**没有中介**行为变化。
   ⇒ 推论：反方必须独立上下文（资源占用）；而 affirmation 类提示词
     （"请保持客观中立"）恰是 meta-analysis 中最差的一类，必须删。

────────────────────────────────────────────────────────────────────
设计铁律
────────────────────────────────────────────────────────────────────
A. 本模块是**确定性代码**，不调用任何 LLM。理由：「功能必须 MCP 化 /
   提示词只做调用」。词表判定、计数、格式校验、JSON 组装全部由代码完成，
   不依赖智能体「自觉执行」。
B. 原文永不篡改。真我原话只入 raw 字段，任何编译产物都不得覆盖它。
C. 不合格不是失败，是**合格的输出**。「这个问题还不能进协商」本身就是
   有价值的裁决结果。宁可拦下，不可伪装齐备。
D. 零第三方依赖，只用 Python 标准库（对齐 triune.py 的既有约束）。

用法：
    python qframe.py --raw "我们是不是应该放弃番茄那条线？"
    python qframe.py --raw "..." --json
    python qframe.py --selftest
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass  # stdout 非 TextIOWrapper（如某些 CI 包装器）时忽略

ROOT = Path(__file__).resolve().parent
QFRAME_DB = ROOT / "qframe.jsonl"

# 证据等级标记（与文档图例一致）
EV_LOFTUS = "Loftus&Palmer 1974 (★★★)"
EV_EXTREMENESS = "Lewis/Gaertig/Simmons 2018 (★★★)"
EV_NOISE = "Lee&Morewedge 2021 (★★★)"
EV_FORSCHER = "Forscher 2019 JPSP (★★★)"


# ────────────────────────────────────────────────────────────────
# 1. 预设探测词表
#    这些词一旦出现在议题里，就说明问题**已经预设了答案的形状**。
#    命中不等于错误——而是必须被显式摆到真我面前判真/判伪。
# ────────────────────────────────────────────────────────────────
PRESUP_TEMPLATES = [
    # (正则, 预设陈述, 为什么要问)
    (r"我们是不是应该|该不该|是否应该|应不应该", "「应该」=价值判断已由提问者预设",
     "『应该』预设了规范立场。若真我未表态，这一步已替他表态了。"),
    (r"(?:我们|我)?应该用|应当用|应该采用|应该换成", "「应采用 X」=已把方案选择当结论",
     "把某个选项写成默认答案，等于跳过了『还有没有别的』。"),
    (r"最好的|最优|最强|第一|最佳", "「最优」预设了存在单一最优解",
     "存在唯一最优是待证命题，不是前提。真我可能接受『够用即可』。"),
    (r"能不能成功|会不会成功|能否成功", "成功=已被指定为目标",
     "把当前方案设为默认目标，等于跳过了『该不该做这个目标』。"),
    (r"失败的原因|为什么失败|哪里出问题", "失败=已被假定为结果",
     "反向也可能是成功。先固定结果，再找原因，会漏掉全部成功路径。"),
    (r"大家都认为|业界普遍|公认|显然|当然|必然|一定会|毫无疑问", "把外部共识当作不证自明",
     "共识本身是最需被检验的东西。写进问题即免检。"),
    (r"只能|仅有|唯独|不可能|没有其他", "封锁了替代路径",
     "『只能』若不成立，整个方案空间瞬间变化。这是最大的可能性杀手。"),
    (r"不用管|无所谓|不重要", "把某类证据排除在问题之外",
     "排除证据必须是显式决定，且要说明排除理由。"),
    (r"假设.{0,12}一定|只要.{0,12}就", "条件句已把因果当成事实",
     "条件被写成事实，后续所有推理都建在未验证的前提上。"),
]

# 锚点提取：问题里出现的数字/时间/比例，都是已植入的锚
ANCHOR_RE = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:%|％|万|亿|千|百)?\s*"
    r"(?:元|块|美元|刀|天|周|月|年|小时|分钟|次|人|个|%|％)?)|"
    r"(?:去年|今年|上个月|下周|三个月内|半年内)"
)


def detect_presuppositions(raw: str) -> list[dict]:
    """确定性扫描隐含预设。命中即列为待裁决项，不自动删除、不自动改写。"""
    hits = []
    for pat, claim, why in PRESUP_TEMPLATES:
        for m in re.finditer(pat, raw):
            hits.append({
                "trigger": m.group(0),
                "span": [m.start(), m.end()],
                "claim": claim,
                "why": why,
                "must_decide": "真我须显式判定：此预设成立 / 不成立 / 存疑",
            })
    return hits


def extract_anchors(raw: str) -> list[dict]:
    """提取锚点。依据：锚点会被拉动后续估计，即使知道它无关紧要。"""
    out = []
    for m in ANCHOR_RE.finditer(raw):
        tok = m.group(0).strip()
        if len(tok) < 2:
            continue
        out.append({
            "value": tok,
            "span": [m.start(), m.end()],
            "risk": "已被植入，后续估计会被向此方向拉动",
            "required_action": "显式独立估计一个值，再回来对照——顺序不可颠倒",
        })
    return out


# ────────────────────────────────────────────────────────────────
# 2. 封闭性检测：这个问题有没有留出「第三种可能」
# ────────────────────────────────────────────────────────────────
CLOSED_PATTERNS = [
    (r"是不是|对不对|好不好|行不行|能不能", "是非问：只允许「是/否」"),
    (r"A\s*(还是|或|或者)\s*B|还是.{0,10}还是", "二择问：假装只有两个选项"),
]
OPEN_PATTERNS = [
    (r"还有哪些|还有什么|其他可能|除此之外|别的路|第三条", "已显式展开可能性"),
    (r"什么条件|在什么情况下|什么时候|到什么程度", "以条件而非结论提问"),
    (r"如果不|假如.{0,10}不|最坏", "已引入反事实分支"),
]

# 陈述句判定：没有疑问标记、也没有疑问词起头的，是陈述而非提问。
# 关键区分：「我最看重的是能不能省成本」含「能不能」但是陈述句——
# 它表达偏好，不是提出一个封闭问题。误判为 closed 会污染审计结果。
QUESTION_MARK = re.compile(r"[?？]")
QUESTION_LEAD = re.compile(
    r"^\s*(为什么|为何|怎么|怎样|如何|是否|有没有|能不能|该不该|要不要|"
    r"是不是|该不该|哪个|哪些|什么|谁|何时|多少|几时|该|是否)")


def is_question(raw: str) -> bool:
    s = raw.strip()
    if QUESTION_MARK.search(s):
        return True
    return bool(QUESTION_LEAD.match(s))


def assess_openness(raw: str) -> dict:
    closed_hits, open_hits = [], []
    interrogative = is_question(raw)
    # 非疑问句：封闭框架不成立（没有提出一个只允许是/否的问题）
    if interrogative:
        for pat, why in CLOSED_PATTERNS:
            if re.search(pat, raw):
                closed_hits.append(why)
    for pat, why in OPEN_PATTERNS:
        if re.search(pat, raw):
            open_hits.append(why)
    if not interrogative and not open_hits:
        status = "statement"
        verdict = ("陈述句：这不是一个问题，而是偏好/断言的陈述。"
                   "须先把它改写成可判定命题，否则 core 不存在。")
    elif closed_hits and not open_hits:
        status = "closed"
        verdict = "封闭：问题已替真我关掉了可能性空间"
    elif closed_hits and open_hits:
        status = "mixed"
        verdict = "半开：有对立框架但也留了分支，须真我确认以哪个为主"
    elif open_hits:
        status = "open"
        verdict = "开放：已承认存在多种可能"
    else:
        status = "neutral"
        verdict = "中性：未检测到封闭框架，但也未显式展开可能性"
    return {
        "status": status,
        "verdict": verdict,
        "interrogative": interrogative,
        "closed_signals": closed_hits,
        "open_signals": open_hits,
        "evidence": f"{EV_LOFTUS}：措辞改变判断，且改变信念本身（非仅回答）",
    }


# ────────────────────────────────────────────────────────────────
# 3. 可能性空间：强制在判定前先写出替代解释
#    依据：Klein 的 recognition-primed decision model 反证——
#    专家极少比较选项，生成更多假设 ≠ 更好判断。
#    所以这里限定 3 条、且要求「机制不同」而非「数量多」。
# ────────────────────────────────────────────────────────────────
ALTERNATIVE_SCHEMA = {
    "A": "维持现状/默认路径——不做这个决策的后果是什么？",
    "B": "反面解释——若此判断是错的，最可能错在哪里？",
    "C": "被忽略的第三路——有没有一种存在，两边都没考虑？",
}

ALTERNATIVE_PROMPT = """【可能性空间 · 判 core 之前必须先填】

规则（不可协商）：
1. 必须逐条写出下列 3 条，即使你认为其中某条荒谬也要写。荒谬也要写出来，
   写不出 = 你还没理解这个决策。
2. 每条必须指出**不同的失效机制**，不得是同一条理由的三种说法。
3. 禁止用「以上都不是」敷衍。禁止用「要么A要么B」收窄空间。
4. 写完后再回答 core。顺序颠倒即视为无效。

A. 维持现状/默认路径：不做这个决策，后果是什么？
B. 反面解释：若我的判断是错的，最可能错在哪一步？
C. 被忽略的第三路：是否存在一种存在，是上面两边都没考虑的？

【证据约束】本条不是修辞。
- Lewis/Gaertig/Simmons 2018 (N=5,279)：锚定部分源于「回避极端调整」，
  所以必须给出调整的合理区间，否则判断必然极端化。
- Lee/Morewedge 2021 (N=3,552)：噪声放大锚定——信息越糊越容易被拉走，
  所以「暂不确定」时须显式写明不确定性来自哪一项缺失数据。"""


def build_alternatives_block() -> dict:
    return {
        "schema": ALTERNATIVE_SCHEMA,
        "prompt": ALTERNATIVE_PROMPT,
        "rule": "3 条固定，机制必须互异；这是上限不是下限—— Klein RPDM 表明"
                "「多假设」本身不是方法论正确性，本层不鼓励穷举。",
    }


# ────────────────────────────────────────────────────────────────
# 4. 判定 core：剥掉引导词，留下可被证伪的最小命题
# ────────────────────────────────────────────────────────────────
LEAD_IN = re.compile(
    r"^(我们|我|咱们|你|请问|想问一下|想问|帮我|来|到底|究竟|现在)?\s*"
    r"(是不是|该不该|是否应该|能不能|要不要|可不可以|行不行|好不好|对不对)\s*"
)
TRAIL_IN = re.compile(r"(呢|吗|呀|啊|吧|\?|？)+$")


def distill_core(raw: str) -> dict:
    """抽出判定内核。只做剥离，不做改写——改写属真我的裁决权。"""
    s = raw.strip()
    lead = LEAD_IN.findall(s)
    s2 = LEAD_IN.sub("", s, count=1).strip()
    s2 = TRAIL_IN.sub("", s2).strip()
    # 去掉「关于X」外壳
    s2 = re.sub(r"^关于[「『]?(.{2,20}?)[」』]?的?(问题)?[，,]?\s*", "", s2)
    return {
        "raw": raw,
        "stripped_lead_in": lead or [],
        "core": s2 if s2 else raw.strip(),
        "falsifiable_form": (
            f"存在一个可观测事实 F。若 core 成立，F 必然为真；若 core 不成立，"
            f"F 必然为假。问题：F 是什么？请先写出 F 再谈真伪。"),
        "note": "此处只做剥离。改写问题＝改变裁决对象，属真我独有裁决权，"
                "本层不代行（A1）。",
    }


# ────────────────────────────────────────────────────────────────
# 5. 判定：够不够格进协商
# ────────────────────────────────────────────────────────────────
GATE_RULES = [
    # (条件键, 权重, 触发后的处置)
    ("presup", 2, "预设必须在 core 之前被逐条判真/判伪，否则问题已替真我表态"),
    ("anchors", 1, "锚点必须显式独立估计后再对照，顺序不可颠倒"),
    ("closed", 4, "封闭问题结构上无法容纳多种可能——单独即构成拦截"),
    ("mixed", 3, "半开问题须真我确认以哪个框架为主，不得由本层代选"),
    ("statement", 2, "陈述句没有可判定内核，须先改写成命题"),
    ("missing", 1, "缺失输入必须显式列出，不得静默补全（回显闸门既有铁律）"),
]


def gate(frame: dict) -> dict:
    reasons, score = [], 0
    st = frame["openness"]["status"]
    n_pre = len(frame["presup"]["items"])
    if n_pre:
        score += 2
        reasons.append(f"检出 {n_pre} 条隐含预设，须逐条判定")
    n_anc = len(frame["presup"]["anchors"])
    if n_anc:
        score += 1
        reasons.append(f"检出 {n_anc} 个已植入锚点，须独立估计后再对照")
    if st == "closed":
        score += 4
        reasons.append(f"问题结构封闭：{frame['openness']['verdict']}")
    elif st == "mixed":
        score += 3
        reasons.append(f"问题框架半开：{frame['openness']['verdict']}")
    elif st == "statement":
        score += 2
        reasons.append("输入是陈述而非提问——不存在可判定 core")
    if frame["missing"]["items"]:
        score += 1
        reasons.append(f"缺失输入 {len(frame['missing']['items'])} 项，"
                       f"补齐前 core 不可判定")

    if score >= 4:
        verdict = "block"
        action = "须改写问题后再入协商。问题错了，正题与反题都是精确的浪费。"
    elif score >= 2:
        verdict = "conditional"
        action = "可入协商，但必须先补齐所列项，并把补齐过程写入裁决书首段。"
    else:
        verdict = "pass"
        action = "框架合格，进入五步法。"
    return {"score": score, "verdict": verdict, "action": action, "reasons": reasons}


def parse_missing(text: str) -> list[str]:
    if not text or not text.strip():
        return []
    return [re.sub(r"^[-*]\s*", "", l).strip()
            for l in text.splitlines() if l.strip()]


# ────────────────────────────────────────────────────────────────
# 6. 组装 & 落盘
# ────────────────────────────────────────────────────────────────
def build_frame(raw: str, core: str = "", missing: str = "",
                alternatives: dict | None = None) -> dict:
    d = distill_core(raw)
    frame = {
        "id": "Q-" + datetime.now().strftime("%Y%m%d-%H%M%S"),
        "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "layer": "QFL v1.0",
        "raw": raw,
        "core": core or d["core"],
        "core_provided_by_user": bool(core),
        "falsifiable_form": d["falsifiable_form"],
        "openness": assess_openness(raw),
        "presup": {
            "items": detect_presuppositions(raw),
            "anchors": extract_anchors(raw),
            "evidence": f"{EV_LOFTUS} / {EV_EXTREMENESS} / {EV_NOISE}",
        },
        "alternatives": alternatives or build_alternatives_block(),
        "missing": {"items": parse_missing(missing)},
        "design_constraints": [
            "收窄合理区间（抗极端调整）— Lewis/Gaertig/Simmons 2018",
            "展开候选解释集（抗锚定）— Lee/Morewedge 2021",
            "反方独立上下文（占用心理资源）— Forscher 2019；禁止 affirmation 提示词",
            "可能性空间固定 3 条，机制须互异，不鼓励穷举 — Klein RPDM 反证",
        ],
        "authority": "本层只审计问题，不裁决议题。裁决权唯一归真我（A1）。",
    }
    frame["gate"] = gate(frame)
    return frame


def append_db(frame: dict) -> None:
    with QFRAME_DB.open("a", encoding="utf-8") as f:
        f.write(json.dumps(frame, ensure_ascii=False) + "\n")


def render(frame: dict) -> str:
    L = []
    a = L.append
    a("问题框架审计  QFL v1.0")
    a("=" * 64)
    a(f"议题编号：{frame['id']}")
    a("")
    a("【真我原话 · 逐字留档，永不改写】")
    a(f"  {frame['raw']}")
    a("")
    a("【判定内核 core】")
    a(f"  {frame['core']}")
    if not frame["core_provided_by_user"]:
        a("  （由本层剥离引导词得到，未改写语义；改写属真我裁决权）")
    a("")
    a(f"【框架开放性】{frame['openness']['status'].upper()} — "
      f"{frame['openness']['verdict']}")
    if frame["openness"]["closed_signals"]:
        for s in frame["openness"]["closed_signals"]:
            a(f"    封闭信号：{s}")
    if frame["openness"]["open_signals"]:
        for s in frame["openness"]["open_signals"]:
            a(f"    开放信号：{s}")
    a("")
    ps = frame["presup"]["items"]
    a(f"【隐含预设】{len(ps)} 条")
    if ps:
        for i, p in enumerate(ps, 1):
            a(f"  {i}. 命中「{p['trigger']}」→ {p['claim']}")
            a(f"     {p['why']}")
            a(f"     须判定：{p['must_decide']}")
    else:
        a("  （未检出预设词）")
    a("")
    an = frame["presup"]["anchors"]
    a(f"【已植入锚点】{len(an)} 个")
    if an:
        for i, x in enumerate(an, 1):
            a(f"  {i}. {x['value']}  —  {x['risk']}")
            a(f"     必做：{x['required_action']}")
    else:
        a("  （未检出数值/时间锚点）")
    a("")
    ms = frame["missing"]["items"]
    a(f"【缺失输入】{len(ms)} 项")
    for m in ms:
        a(f"  - {m}")
    if not ms:
        a("  （本层未登记；若有请用 --missing 传入，禁止静默补全）")
    a("")
    a("【可能性空间 · 判 core 之前必须先写】")
    for k, v in frame["alternatives"]["schema"].items():
        a(f"  {k}. {v}")
    a("")
    a("【设计约束 · 每条都有出处】")
    for c in frame["design_constraints"]:
        a(f"  · {c}")
    a("")
    g = frame["gate"]
    a("─" * 64)
    a(f"闸门判定：{g['verdict'].upper()}（压力分 {g['score']}）")
    a(f"处置：{g['action']}")
    for r in g["reasons"]:
        a(f"  · {r}")
    a("─" * 64)
    a(frame["authority"])
    return "\n".join(L)


# ────────────────────────────────────────────────────────────────
# 7. 自检：规则必须被证伪，而不是被演示
# ────────────────────────────────────────────────────────────────
SELFTEST_CASES = [
    # (原话, 期望的开闭判定, 期望闸门档位, 说明)
    ("我们是不是应该放弃番茄那条线？", "closed", "block",
     "「是不是应该」=价值预设 + 二元框架"),
    ("放弃番茄之后还有哪些路可以走？", "open", "pass",
     "显式展开可能性，且无预设词"),
    ("为什么这本书销量这么差？", "neutral", "pass",
     "反向提问，本身携带「销量差」为事实"),
    ("这批鱼到底是不是被污染的？", "closed", "block",
     "「到底是不是」= 加强语气的封闭是非问"),
    ("我们应该用 A 还是 B 方案？", "closed", "block",
     "二择问 + 应该 = 预设 + 关闭第三路"),
    ("在什么条件下这本书会成功？", "open", "pass",
     "以条件提问，天然开放"),
    ("这项技术能不能成功？必定能。", "closed", "block",
     "预设成功 + 必然 = 免检断言"),
    ("我最看重的是能不能省成本", "statement", "conditional",
     "陈述句含「能不能」但不是提问——须先改写成可判定命题"),
]


def selftest() -> int:
    print("QFL 自检：用反例证伪规则，而不是演示它能跑")
    print("=" * 64)
    fails = 0
    for raw, exp_open, exp_gate, why in SELFTEST_CASES:
        f = build_frame(raw)
        got_open = f["openness"]["status"]
        got_gate = f["gate"]["verdict"]
        ok = (got_open == exp_open and got_gate == exp_gate)
        if not ok:
            fails += 1
        print(f"[{'PASS' if ok else 'FAIL'}] {raw}")
        print(f"       开放性 {got_open}(期望 {exp_open}) / "
              f"闸门 {got_gate}(期望 {exp_gate})")
        if not ok:
            print(f"       ^^ 规则与预期不符 —— 规则有问题，不是用例有问题")
        print(f"       依据：{why}")
    print("=" * 64)
    print(f"{len(SELFTEST_CASES) - fails}/{len(SELFTEST_CASES)} 通过")
    if fails:
        print("存在失败用例——不得声称本层已验证。")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="问题框架层 QFL v1.0")
    ap.add_argument("--raw", help="真我原话（逐字留档）")
    ap.add_argument("--raw-file", help="从文件读真我原话")
    ap.add_argument("--core", default="", help="真我指定的判定内核（可选）")
    ap.add_argument("--missing", default="", help="缺失输入，每行一条")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--save", action="store_true", help="追加落盘 qframe.jsonl")
    ap.add_argument("--selftest", action="store_true", help="运行自检")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    raw = args.raw or ""
    if args.raw_file:
        raw = Path(args.raw_file).read_text(encoding="utf-8").strip()
    if not raw:
        print("缺原话：--raw 或 --raw-file")
        return 2

    frame = build_frame(raw, core=args.core, missing=args.missing)
    if args.save:
        append_db(frame)
    if args.json:
        print(json.dumps(frame, ensure_ascii=False, indent=1))
    else:
        print(render(frame))
    # 退出码承载闸门档位，便于脚本编排
    return {"block": 4, "conditional": 2, "pass": 0}[frame["gate"]["verdict"]]


if __name__ == "__main__":
    sys.exit(main())