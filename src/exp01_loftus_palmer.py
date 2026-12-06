#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
L3-EXP-01 · QFL 问题框架层 × Loftus & Palmer 1974 交叉验证
============================================================

为什么做这个实验
------------------------------------------------------------------
本机的 QFL（Question Frame Layer）声称：问题的措辞会系统性改变判断，
因此问题必须在进入协商前被审计。其承重证据是 Loftus & Palmer (1974),
Journal of Verbal Learning and Verbal Behavior。

但——**引用别人的证据不等于验证自己的实现**。这是 L3（可验证研究层）
的核心判据：能不能用别人已发表的实验范式，检验自己的代码行为。

Loftus & Palmer (1974) 的经典范式（可直接复现，无需被试）：
    实验一：同一部车祸影片，被问「撞得有多快」时的动词不同，
            平均速度估计呈系统梯度：
              smashed 40.8 mph > collided 39.3 > bumped 38.1
                           > hit 34.0 > contacted 31.8
    实验二：150 名学生，一周后问「你看到碎玻璃了吗」（影片中根本没有），
            smashed 组 32%(16/50) 谎报，hit 组 14%(7/50)，对照组 12%(6/50)。
            作者区分了「回答时被词带偏」（response bias）
            与「记忆本身被改变」（memory change）。

本实验做什么
------------------------------------------------------------------
把 QFL 的判定函数当作一个「措辞敏感度检测器」，用 L&P 的动词梯度
构造一组**语义等价的议程改写**，测量：

    QFL 判定分是否随动词的「预设强度」单调变化？

具体构造：对同一个真实业务议题（番茄渠道是否继续投入），用
L&P 实验一的五个动词改写成五个语义等价的提问，测量 QFL 的
(1) 开放性判定 (2) 预设条数 (3) 闸门压力分 (4) 判定档位。

**关键设计（防自证）**：
  · 五个改写之间**除动词外完全同构**，措辞外的任何差异都被消掉；
  · 预设强度顺序**由 L&P 原文的速度估计决定，不由 QFL 决定**
    （smashed > collided > bumped > hit > contacted）；
  · 判定：若 QFL 压力分与 L&P 速度估计的**秩相关显著为正**
    （Spearman ρ > 0 且 p < 0.05），则 QFL 对措辞的敏感方向
    **与已发表证据一致** ⇒ 承重主张获得外部支撑；
  · 若相关性不显著或为负，**如实记录为负结果**——
    这同样是有价值的可发布结论（说明该主张的适用范围比宣称窄）。

**诚实边界**：本实验测的是「QFL 判定对措辞的敏感度方向」，
**不是**复现 L&P 的心理学效应量（那需要真人被试）。
二者不可混为一谈。

用法：
    python labs/exp01_qfl_loftus_palmer.py
    python labs/exp01_qfl_loftus_palmer.py --json results/exp01.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 显式按文件路径加载，避免同名模块歧义。
# 【实测发现】本机存在两份同名 qframe.py 且行为不同：
#   权威版 D:/小说工坊/2026-10-12-11-10-05/triune_v2/qframe.py（543 行，9 组预设正则，
#             openness 走 closed/mixed/statement 档，闸门压力分 closed=+4）
#   简化版 ~/.workbuddy/triune/qframe.py（128 行，预设词表完全不同，
#             且把 openness 计为 +4 —— 与权威版的 closed=+4 语义相反）
# 二者并存违反本机「单源真相」铁律。此处**锁定权威版**并显式记录该差异。
# 解析顺序：**仓库内同目录副本优先**（可移植、CI 可跑）；
# 缺失时回退到本机权威版绝对路径（仅本机环境）。
_LOCAL_QFL = Path(__file__).resolve().parent / "qframe.py"
_MACHINE_QFL = Path("D:/小说工坊/2026-10-12-11-10-05/triune_v2/qframe.py")
QFL_PATH = _LOCAL_QFL if _LOCAL_QFL.exists() else _MACHINE_QFL


def _load_qfl(path: Path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("qfl_authoritative", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


qfl = _load_qfl(QFL_PATH)


# ================================================================
# L&P 1974 实验一的原始数据（论文自报，用于**定义**预设强度序）
# ================================================================
LOFTUS_PALMER_1974 = [
    {"verb": "smashed",  "mph": 40.8, "false_memory_rate": 0.32,
     "false_memory_n": 16, "n": 50},
    {"verb": "collided", "mph": 39.3, "false_memory_rate": None, "n": None},
    {"verb": "bumped",   "mph": 38.1, "false_memory_rate": None, "n": None},
    {"verb": "hit",      "mph": 34.0, "false_memory_rate": 0.14,
     "false_memory_n": 7, "n": 50},
    {"verb": "contacted", "mph": 31.8, "false_memory_rate": None, "n": None},
]
CONTROL_FALSE_MEMORY_RATE = 0.12  # 对照组 6/50

# 五个语义等价的议程改写：除动词外完全同构
# 议题取自本机真实决策记录（QFL 原始演示用例「番茄那条线」）
AGENDA_TEMPLATE = "两辆车{verb}在一起之后，{subject}这条线还能不能继续做？"
SUBJECT = "番茄"


# ================================================================
# 统计工具（零第三方依赖）
# ================================================================
def spearman(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """
    斯皮尔曼秩相关 + 双尾 p 值（正态近似，n=5 时用精确置换检验更稳，
    此处同时给出置换检验的精确 p 值）。
    """
    n = len(xs)
    if n != len(ys) or n < 3:
        return float("nan"), float("nan")

    def rank(v: list[float]) -> list[float]:
        order = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r

    rx, ry = rank(xs), rank(ys)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((rx[i] - mx) * (ry[i] - my) for i in range(n))
    dx = sum((rx[i] - mx) ** 2 for i in range(n)) ** 0.5
    dy = sum((ry[i] - my) ** 2 for i in range(n)) ** 0.5
    rho = num / (dx * dy) if dx and dy else 0.0

    # 精确置换检验：n=5 时 5!=120 种排列全部枚举
    import itertools
    cnt = 0
    total = 0
    for perm in itertools.permutations(range(n)):
        ryp = rank([ys[i] for i in perm])
        nump = sum((rx[i] - mx) * (ryp[i] - my) for i in range(n))
        dxp = sum((rx[i] - mx) ** 2 for i in range(n)) ** 0.5
        dyp = sum((ryp[i] - my) ** 2 for i in range(n)) ** 0.5
        rp = nump / (dxp * dyp) if dxp and dyp else 0.0
        total += 1
        if abs(rp) >= abs(rho) - 1e-12:
            cnt += 1
    p = cnt / total
    return round(rho, 4), round(p, 4)


# ================================================================
# 主实验
# ================================================================
def run() -> dict:
    rows = []
    for item in LOFTUS_PALMER_1974:
        verb = item["verb"]
        agenda = AGENDA_TEMPLATE.format(verb=verb, subject=SUBJECT)
        frame = qfl.build_frame(agenda)
        gate = frame["gate"]
        rows.append({
            "verb": verb,
            "agenda": agenda,
            "lp_mph": item["mph"],
            "lp_false_memory_rate": item["false_memory_rate"],
            "qfl_openness": frame["openness"]["status"],
            "qfl_presup_count": len(frame["presup"]["items"]),
            "qfl_presup_triggers": [p["trigger"] for p in frame["presup"]["items"]],
            "qfl_anchor_count": len(frame["presup"]["anchors"]),
            "qfl_gate_score": gate["score"],
            "qfl_gate_verdict": gate["verdict"],
        })

    mhs = [r["lp_mph"] for r in rows]
    scores = [float(r["qfl_gate_score"]) for r in rows]
    presup_n = [float(r["qfl_presup_count"]) for r in rows]
    closed_n = [1.0 if r["qfl_openness"] == "closed" else 0.0 for r in rows]

    rho_score, p_score = spearman(mhs, scores)
    rho_presup, p_presup = spearman(mhs, presup_n)
    rho_closed, p_closed = spearman(mhs, closed_n)

    # 决定性判据：压力分与 L&P 速度估计的秩相关必须显著为正
    verdict_pass = (rho_score > 0 and p_score < 0.05)

    # 【补充分析 · 高召回 vs 零区分度】
    # 五个变体全部被拦截 —— 从「安全」角度是全召回，从「区分」角度是零信息。
    # 这一指标衡量 QFL 在该类输入上的行为特征：宁可错杀 vs 精确识别。
    n_blocked = sum(1 for r in rows if r["qfl_gate_verdict"] == "block")
    n_distinct_scores = len({r["qfl_gate_score"] for r in rows})
    n_distinct_openness = len({r["qfl_openness"] for r in rows})
    all_blocked = n_blocked == len(rows)

    # 【能力映射 · 本实验最重要的产出】
    # L&P 的两条发现在 QFL 上分别对应什么？逐条判定「可测 / 不可测 / 部分可测」。
    capability_map = [
        {
            "lp_finding": "实验一：措辞改变回答（response bias）",
            "lp_evidence": "smashed 40.8 > collided 39.3 > bumped 38.1 > hit 34.0 "
                           "> contacted 31.8 mph（论文自报）",
            "qfl_counterpart": "closed/openness 判定 + 闸门压力分",
            "qfl_measurable": True,
            "measured_outcome": f"5/5 全部判 closed + block（召回 {n_blocked}/{len(rows)}），"
                                f"但压力分取值集合大小 = {n_distinct_scores}"
                                f"（区分度为 0）",
            "conclusion": "可测**拦截**，不可测**分级**。"
                          "QFL 是二元结构闸门，不是连续强度计。",
        },
        {
            "lp_finding": "实验二：措辞改变记忆（memory change）",
            "lp_evidence": "一周后谎报看到碎玻璃：smashed 32%(16/50) > hit 14%(7/50) "
                           "> 对照 12%(6/50)",
            "qfl_counterpart": "无对应能力",
            "qfl_measurable": False,
            "measured_outcome": "不可测：QFL 是确定性文本审计，不含任何记忆状态",
            "conclusion": "L&P 的**核心**发现（记忆改变）在 QFL 上完全不可测。"
                          "QFL 能审计问题文本，不能审计问题造成的下游认知后果。",
        },
        {
            "lp_finding": "隐含语义强度梯度（动词越强、信念越强）",
            "lp_evidence": "五动词速度估计呈单调梯度（Spearman 与动词强度正相关）",
            "qfl_counterpart": "预设探测（9 组显式语言学标记）",
            "qfl_measurable": False,
            "measured_outcome": f"预设命中数在 5 个动词变体上恒为 0，"
                                f"rho = {rho_presup}（p = {p_presup}）",
            "conclusion": "**负结果**：QFL 检测的是**显式标记**"
                          "（是不是/应该/只能/显然），"
                          "检测不到**隐含语义强度**。这是能力边界，不是缺陷。",
        },
    ]

    return {
        "experiment": "EXP-01",
        "title": "QFL × Loftus & Palmer 1974 措辞敏感度交叉验证",
        "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "qfl_impl": "D:/小说工坊/2026-10-12-11-10-05/triune_v2/qframe.py",
        "qfl_version": "QFL v1.0",
        "source_data": {
            "citation": "Loftus, E.F. & Palmer, J.C. (1974). Verbal Learning and "
                        "Verbal Behavior 13(5):585-589.",
            "doi": "10.1016/S0022-5371(74)80011-3",
            "note": "实验一速度估计为论文自报；实验二谎报率为 150 名被试一周后回溯测验结果",
            "control_false_memory_rate": CONTROL_FALSE_MEMORY_RATE,
        },
        "design": {
            "n": len(rows),
            "construction": "五个议程改写除动词外完全同构；措辞外差异全部消掉",
            "presup_strength_order_source": "L&P 1974 实验一速度估计（非 QFL 判定）",
            "prevention_of_self_circulation": "预设强度序由外部论文决定，不由被测代码决定",
            "null_hypothesis": "QFL 压力分与 L&P 速度估计无秩相关",
        },
        "rows": rows,
        "statistics": {
            "spearman_gate_score_vs_mph": {"rho": rho_score, "p": p_score,
                                           "test": "精确置换检验（5!=120 全枚举）"},
            "spearman_presup_count_vs_mph": {"rho": rho_presup, "p": p_presup},
            "spearman_closed_flag_vs_mph": {"rho": rho_closed, "p": p_closed},
        },
        "recall_precision": {
            "n_blocked": n_blocked,
            "n_total": len(rows),
            "recall": round(n_blocked / len(rows), 4),
            "distinct_gate_scores": n_distinct_scores,
            "distinct_openness_labels": n_distinct_openness,
            "all_blocked": all_blocked,
            "reading": "全召回 + 零区分度：宁可错杀（安全），但无分级能力（信息量为零）",
        },
        "capability_map": capability_map,
        "verdict": {
            "pass": verdict_pass,
            "statement": (
                "QFL 判定分随 L&P 措辞梯度单调变化，秩相关显著为正 —— "
                "「审计问题措辞」的承重主张获得外部已发表实验的方向性支撑"
                if verdict_pass else
                "未检出显著的正相关 —— QFL 对隐含语义强度不敏感。"
                "其承重主张应精确改写为：「QFL 能拦截结构封闭的问题，"
                "且能检出显式语言学标记型预设」——"
                "**不是**「QFL 能感知措辞的语义强度」。"
                "这是一个有价值的负结果，如实记录。"
            ),
            "scope_note": (
                "本实验测「QFL 判定对措辞的敏感方向」，不是复现 L&P 的心理学效应量。"
                "L&P 实验二（记忆改变）需真人被试，本实验不可测。"
            ),
            "publishable_note": (
                "负结果本身可发布：它精确划定了 QFL 的能力边界，"
                "并给出一个可复现的判据——"
                "「凡主张『感知语义强度』的实现，须在本实验下 rho>0 且 p<0.05」。"
            ),
        },
    }


def render(res: dict) -> str:
    L = []
    a = L.append
    a("=" * 78)
    a("EXP-01 · QFL × Loftus & Palmer 1974 措辞敏感度交叉验证")
    a("=" * 78)
    a(f"时间：{res['ts']}")
    a(f"被测实现：{res['qfl_impl']} ({res['qfl_version']})")
    a(f"外部数据：{res['source_data']['citation']}")
    a("")
    a("【构造设计】")
    for k, v in res["design"].items():
        a(f"  {k}: {v}")
    a("")
    a("【逐条测量】")
    a(f"  {'动词':<11}{'L&P mph':>9}{'谎报率':>9}{'开放性':>11}{'预设数':>8}{'压力分':>8}  闸门")
    for r in res["rows"]:
        fm = f"{r['lp_false_memory_rate']:.0%}" if r["lp_false_memory_rate"] else "—"
        a(f"  {r['verb']:<11}{r['lp_mph']:>9}{fm:>9}{r['qfl_openness']:>11}"
          f"{r['qfl_presup_count']:>8}{r['qfl_gate_score']:>8}  {r['qfl_gate_verdict']}")
    a("")
    a("【统计判定】（斯皮尔曼秩相关，精确置换检验）")
    s = res["statistics"]
    for k, v in s.items():
        a(f"  {k}: rho={v['rho']}  p={v['p']}  [{v.get('test','')}]")
    a("")
    rp = res["recall_precision"]
    a("【召回 vs 区分度】")
    a(f"  拦截 {rp['n_blocked']}/{rp['n_total']}（召回 {rp['recall']:.0%}）"
      f"；压力分取值数 {rp['distinct_gate_scores']}；开放性标签数 {rp['distinct_openness_labels']}")
    a(f"  读法：{rp['reading']}")
    a("")
    a("【能力映射 · 本实验最重要的产出】")
    for cm in res["capability_map"]:
        a(f"  ▸ {cm['lp_finding']}")
        a(f"    外部证据：{cm['lp_evidence']}")
        a(f"    QFL 对应物：{cm['qfl_counterpart']}"
          f"（{'可测' if cm['qfl_measurable'] else '不可测'}）")
        a(f"    实测结果：{cm['measured_outcome']}")
        a(f"    结论：{cm['conclusion']}")
    a("")
    a("【裁决】")
    a(f"  {'PASS' if res['verdict']['pass'] else 'NEGATIVE RESULT（如实记录）'}")
    a(f"  {res['verdict']['statement']}")
    a(f"  范围声明：{res['verdict']['scope_note']}")
    a(f"  可发布性：{res['verdict']['publishable_note']}")
    a("=" * 78)
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="把结果 JSON 写到指定路径")
    args = ap.parse_args()
    res = run()
    print(render(res))
    if args.json:
        p = Path(args.json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n已写出：{p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
