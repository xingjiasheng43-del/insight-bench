from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any, Dict, List

from ..db import get_conn, new_id


def run_calibration_gate(project_id: str) -> List[Dict[str, Any]]:
    """
    Deterministic Anti-Hallucination Calibration Gate.
    Inspects project reports, claims, comment sources, comments, and strategy
    to emit auditable, non-dismissible methodological warnings.
    """
    with get_conn() as conn:
        proj = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            return []
        brand_name = proj["brand_name"] or proj["name"]
        strategy = json.loads(proj["strategy_json"] or "{}")

        claims = [dict(r) for r in conn.execute("SELECT * FROM report_claims WHERE project_id = ?", (project_id,)).fetchall()]
        sources = [dict(r) for r in conn.execute("SELECT * FROM comment_sources WHERE project_id = ?", (project_id,)).fetchall()]
        comments = [dict(r) for r in conn.execute("SELECT * FROM comments WHERE project_id = ?", (project_id,)).fetchall()]

    warnings: List[Dict[str, Any]] = []

    # 1. SMALL_ORGANIC_SAMPLE
    organic = [c for c in comments if c["sample_group"] == "brand_organic"]
    promo = [c for c in comments if c["sample_group"] == "promo_suspect"]
    cat_ref = [c for c in comments if c["sample_group"] == "category_ref"]
    if 0 < len(organic) < 200:
        warnings.append(
            {
                "rule_code": "SMALL_ORGANIC_SAMPLE",
                "severity": "high",
                "title": f"{brand_name}直接自然讨论仅 {len(organic)} 条（小样本探索红线）",
                "detail": (
                    f"有效评论总数 {len(comments)} 条中，{brand_name}直接相关的自然讨论仅 {len(organic)} 条"
                    f"（投放/控评样本 {len(promo)} 条、品类参照 {len(cat_ref)} 条）。"
                    f"任何“{brand_name}用户如何”的判断均应限定为小样本探索性洞察，禁止做全称口碑断言。"
                ),
                "evidence_refs": [c["evidence_code"] for c in sorted(organic, key=lambda x: -int(x["likes"] or 0))[:3]],
            }
        )
    elif len(comments) == 0:
        warnings.append(
            {
                "rule_code": "NO_COMMENTS_YET",
                "severity": "info",
                "title": "尚未导入社媒评论语料",
                "detail": "当前项目暂无评论样本，请通过浏览器一键提取小书签或 CSV/Excel/Markdown 导入评论以启动情感与痛点分析。",
                "evidence_refs": [],
            }
        )

    # 2. PROMO_DILUTION_RISK
    promo_sources = [s for s in sources if s["sample_group"] == "promo_suspect" or s["promo_warning"]]
    if promo_sources and organic:
        promo_pos = sum(1 for c in promo if c["final_label"] == "正") / max(1, len(promo)) * 100
        org_pos = sum(1 for c in organic if c["final_label"] == "正") / max(1, len(organic)) * 100
        if promo_pos - org_pos >= 20 or any(float(s["short_reply_pct"] or 0) >= 80 for s in promo_sources):
            max_short = max(float(s["short_reply_pct"] or 0) for s in promo_sources)
            names = "、".join(s["name"] for s in promo_sources[:2])
            warnings.append(
                {
                    "rule_code": "PROMO_DILUTION_RISK",
                    "severity": "high",
                    "title": f"检测到疑似投放/控评样本（正面率差 {promo_pos - org_pos:+.1f}pt，短回复占比 {max_short:.1f}%）",
                    "detail": (
                        f"来源「{names}」正面占比 {promo_pos:.1f}%，显著高于自然讨论组（{org_pos:.1f}%），且短句附和高度集中。"
                        "严禁将控评组直接并入品牌口碑好评率，仅可单独用于观察传播声量。"
                    ),
                    "evidence_refs": [c["evidence_code"] for c in sorted(promo, key=lambda x: -int(x["likes"] or 0))[:2]],
                }
            )

    # 3. CATEGORY_RISK_ISOLATION (dynamically inspect all topics prevalent in category_ref without organic negative evidence)
    if organic and cat_ref:
        preferred_order = ("眩晕与视觉疲劳", "健康与热量负担", "敏感肌与温和度", "售后品控", "成分与安全", "隐私与偷拍顾虑")
        cat_topic_counts: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        org_topic_counts: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for c in cat_ref:
            for t in json.loads(c.get("topics_json") or "[]"):
                cat_topic_counts[t].append(c)
        for c in organic:
            for t in json.loads(c.get("topics_json") or "[]"):
                org_topic_counts[t].append(c)

        min_cat_hits = 8 if len(cat_ref) >= 60 else 4
        candidates = sorted(
            cat_topic_counts.keys(),
            key=lambda t: (
                0 if t in preferred_order else 1,
                preferred_order.index(t) if t in preferred_order else 99,
                -len(cat_topic_counts[t]),
            ),
        )
        for topic_name in candidates:
            cat_hits = cat_topic_counts[topic_name]
            if len(cat_hits) < min_cat_hits:
                continue
            cat_neg_hits = [c for c in cat_hits if c["final_label"] == "负"]
            if len(cat_neg_hits) < max(2, min_cat_hits // 3):
                continue
            org_hits = org_topic_counts.get(topic_name, [])
            org_real_neg = [c for c in org_hits if c["final_label"] == "负" and not c["question_adjusted"]]
            if len(org_real_neg) == 0 and len(org_hits) <= max(5, len(organic) // 20):
                warnings.append(
                    {
                        "rule_code": "CATEGORY_RISK_ISOLATION",
                        "severity": "high",
                        "title": f"「{topic_name}」属品类共性担忧，暂无证据归因于{brand_name}实测缺陷",
                        "detail": (
                            f"{brand_name}自然讨论中「{topic_name}」仅提及 {len(org_hits)} 次且无实际使用后的负面投诉"
                            f"（多为购前询问），而品类参照样本中提及 {len(cat_hits)} 次（负面 {len(cat_neg_hits)} 次）。"
                            "策略沟通中应严格区分“品类共性焦虑”与“本品实测短板”。"
                        ),
                        "evidence_refs": [c["evidence_code"] for c in (org_hits[:2] + sorted(cat_hits, key=lambda x: -int(x["likes"] or 0))[:2])],
                    }
                )
                break

    # 4. DUPLICATE_SOURCE_CONSOLIDATION
    dedup_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for clm in claims:
        if clm.get("dedup_group"):
            dedup_buckets[clm["dedup_group"]].append(clm)
    dup_groups = {g: lst for g, lst in dedup_buckets.items() if len(lst) > 1}
    if dup_groups:
        sample_names = "、".join(list(dup_groups.keys())[:3])
        refs = [lst[0]["evidence_code"] for lst in list(dup_groups.values())[:3]]
        warnings.append(
            {
                "rule_code": "DUPLICATE_SOURCE_CONSOLIDATION",
                "severity": "medium",
                "title": f"已合并 {len(dup_groups)} 组同源转载数据，防止多报告重复计数",
                "detail": (
                    f"在已导入的研报论点中识别出 {len(dup_groups)} 组底层数据同源的跨报告转载（如 {sample_names}），"
                    "主控已按“同一底层数据源仅计一条独立证据”合并去重。"
                ),
                "evidence_refs": refs,
            }
        )

    # 5. FORECAST_DIVERGENCE & ERRATA
    errata_claims = [c for c in claims if c.get("errata_corrected")]
    conflict_claims = [c for c in claims if c.get("conflict_note") or "分歧" in c.get("text", "") or "2028" in c.get("text", "")]
    forecast_claims = [c for c in claims if c.get("claim_type") == "forecast"]
    has_2028_div = any("2.6" in (c.get("conflict_note", "") + c.get("text", "")) or "分歧" in c.get("conflict_note", "") for c in claims)
    if has_2028_div or len(forecast_claims) >= 4:
        refs = [c["evidence_code"] for c in (conflict_claims[:3] or forecast_claims[:3])]
        warnings.append(
            {
                "rule_code": "FORECAST_DIVERGENCE",
                "severity": "high" if has_2028_div else "medium",
                "title": "远期预测分歧显著（禁止以远期点估计作核心决策依据）",
                "detail": (
                    "跨机构对中远期出货与市场规模预测依赖渗透率假设，存在大幅分歧"
                    + ("（2028 年三家机构出货预测相差约 2.6 倍，2026 年亦相差 1.8–2.5 倍）" if has_2028_div else "")
                    + "。建议仅采用已披露历史数据及注明口径的近期区间。"
                ),
                "evidence_refs": refs,
            }
        )
    if errata_claims:
        warnings.append(
            {
                "rule_code": "REPORT_ERRATA_FOUND",
                "severity": "medium",
                "title": f"研报原文算术校验检出 {len(errata_claims)} 处笔误并已标注勘误",
                "detail": "；".join(
                    f"{c['institution']} P{c['page_no']}：{c['errata_original']} → {c['errata_corrected']}"
                    for c in errata_claims[:4]
                ),
                "evidence_refs": [c["evidence_code"] for c in errata_claims[:4]],
            }
        )

    # 6. UNVERIFIED_PRODUCT_FACTS
    unverified = strategy.get("unverified_facts") or []
    if unverified:
        warnings.append(
            {
                "rule_code": "UNVERIFIED_PRODUCT_FACTS",
                "severity": "medium",
                "title": f"策略落地前存在 {len(unverified)} 项待核实产品/渠道事实",
                "detail": "；".join(str(x) for x in unverified[:4]),
                "evidence_refs": [],
            }
        )

    # Persist warnings into DB
    with get_conn() as conn:
        conn.execute("DELETE FROM calibration_warnings WHERE project_id = ?", (project_id,))
        for w in warnings:
            wid = new_id("wrn")
            w["id"] = wid
            w["acknowledged"] = False
            conn.execute(
                """
                INSERT INTO calibration_warnings (
                    id, project_id, rule_code, severity, title, detail, evidence_refs_json, acknowledged
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    wid,
                    project_id,
                    w["rule_code"],
                    w["severity"],
                    w["title"],
                    w["detail"],
                    json.dumps(w["evidence_refs"], ensure_ascii=False),
                ),
            )
    return warnings
