from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from ..db import get_conn, get_project, get_project_bundle, new_id, update_project_fields
from ..engines.calibration import run_calibration_gate
from ..engines.pdf_parser import extract_baseline_claims
from ..engines.report_exporter import export_project_report
from ..engines.sentiment_nlp import compute_metrics, default_analysis_config, score_single_comment
from .llm_client import LLMContext, call_chat_completion, safe_parse_json_block

OPENAI_TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "inspect_project_state",
            "description": "读取当前研究项目的锁定统计数字包、研报清单、痛点排行与口径警告。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recompute_sentiment",
            "description": "使用 Python 实证引擎按新参数（阈值、疑问句降权、剔除控评样本、增补正负词典）实时重算全部评论情感与痛点指标。",
            "parameters": {
                "type": "object",
                "properties": {
                    "threshold": {"type": "number", "description": "正负划分阈值，如 0.15 或 0.20"},
                    "question_deweight": {"type": "boolean", "description": "是否开启疑问句防误判降权"},
                    "exclude_promo": {"type": "boolean", "description": "是否剔除疑似控评样本"},
                    "add_pos_words": {"type": "array", "items": {"type": "string"}, "description": "新增领域正向词"},
                    "add_neg_words": {"type": "array", "items": {"type": "string"}, "description": "新增领域负向词"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "extract_report_claims",
            "description": "从项目已上传的 PDF 研报页面中抽取带精确页码的结构化论点（区分事实/机构测算/远期预测）。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cross_check_reports",
            "description": "执行跨研报同源转载去重、预测分歧识别与算术冲突校验。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_topic_lexicon",
            "description": "针对新品类评论样本自动归纳专属议题/痛点关键词词库并更新统计。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_calibration_gate",
            "description": "执行主控 6 项防幻觉实证体检，生成或刷新口径红灯警告。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "synthesize_strategy",
            "description": "严格基于锁定数字包与页码/评论证据生成或修订用户画像、SWOT、竞品对标与差异化营销策略。",
            "parameters": {
                "type": "object",
                "properties": {
                    "focus_instruction": {"type": "string", "description": "本次策略生成或局部修改的重点要求，如新增竞品或聚焦某人群"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "build_report_artifact",
            "description": "生成可下载的完整调研报告（Word .docx 或 Markdown），包含 300DPI 图表、页码引用、口径警告与 AI 过程审计附录。",
            "parameters": {
                "type": "object",
                "properties": {
                    "fmt": {"type": "string", "enum": ["docx", "md"], "description": "导出格式 docx 或 md"},
                },
            },
        },
    },
]


def recompute_project_comments(
    project_id: str,
    config_patch: Optional[Dict[str, Any]] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    """Re-score every comment using cached SnowNLP + updated lexicon/question/threshold rules."""
    proj = get_project(project_id)
    if not proj:
        raise ValueError("Project not found")
    cfg = dict(proj.get("analysis_config") or default_analysis_config(proj["category"]))
    if config_patch:
        for k, v in config_patch.items():
            if v is not None:
                cfg[k] = v

    with get_conn() as conn:
        sources = [dict(s) for s in conn.execute("SELECT * FROM comment_sources WHERE project_id = ?", (project_id,)).fetchall()]
        comments = [dict(c) for c in conn.execute("SELECT * FROM comments WHERE project_id = ?", (project_id,)).fetchall()]

    recomputed: List[Dict[str, Any]] = []
    for c in comments:
        res = score_single_comment(
            text=c["text"],
            config=cfg,
            cached_snownlp=c["snownlp_score"],
            human_label=c["human_label"],
        )
        updated = dict(c)
        updated.update(
            {
                "base_score": res["base_score"],
                "final_score": res["final_score"],
                "final_label": res["final_label"],
                "method": res["method"],
                "lex_hits": res["lex_hits"],
                "question_adjusted": res["question_adjusted"],
                "topics": res["topics"],
            }
        )
        recomputed.append(updated)

    metrics = compute_metrics(recomputed, sources, cfg)

    if persist and not proj["is_template"]:
        with get_conn() as conn:
            conn.executemany(
                """
                UPDATE comments
                SET base_score = ?, final_score = ?, final_label = ?, method = ?,
                    lex_hits = ?, question_adjusted = ?, topics_json = ?
                WHERE id = ?
                """,
                [
                    (
                        r["base_score"],
                        r["final_score"],
                        r["final_label"],
                        r["method"],
                        r["lex_hits"],
                        r["question_adjusted"],
                        json.dumps(r["topics"], ensure_ascii=False),
                        r["id"],
                    )
                    for r in recomputed
                ],
            )
        update_project_fields(project_id, analysis_config=cfg, metrics=metrics)
        run_calibration_gate(project_id)

    return {
        "simulated": (not persist) or proj["is_template"],
        "analysis_config": cfg,
        "metrics": metrics,
    }


def _build_baseline_strategy(bundle: Dict[str, Any], focus_instruction: str = "") -> Dict[str, Any]:
    """Deterministic evidence-grounded strategy draft for zero-Key / brand-new projects."""
    proj = bundle["project"]
    brand = proj["brand_name"] or proj["name"]
    cat = proj["category"] or "消费品"
    metrics = proj.get("metrics") or {}
    claims = bundle["claims"]
    pp_all = metrics.get("painpoints_all") or []
    pp_org = metrics.get("painpoints_brand_organic") or pp_all
    top_p = pp_org[0] if pp_org else None
    sec_p = pp_org[1] if len(pp_org) > 1 else None
    org_stats = metrics.get("brand_organic") or metrics.get("overall") or {}

    claim_refs = [c["evidence_code"] for c in claims[:3]]
    top_q_refs = [q["evidence_code"] for q in (top_p.get("sample_quotes", []) if top_p else [])]
    sec_q_refs = [q["evidence_code"] for q in (sec_p.get("sample_quotes", []) if sec_p else [])]

    top_cat_name = top_p["category"] if top_p else "核心使用痛点"
    sec_cat_name = sec_p["category"] if sec_p else "价格与性价比"

    headline = f"把「{top_cat_name}」从购前疑虑变成可核验的确定承诺"
    if focus_instruction:
        headline = f"围绕「{top_cat_name}」的差异化突围方案"

    kpis = [
        {
            "label": "已归档研报论点",
            "value": f"{len(claims)} 条",
            "delta": f"来自 {len(bundle['reports'])} 份研报（页码可溯源）",
            "sample": "按事实/测算/预测分级",
            "tone": "signal",
            "evidence_id": claim_refs[0] if claim_refs else "",
        },
        {
            "label": "有效社媒评论样本",
            "value": f"{metrics.get('n_total', 0)} 条",
            "delta": f"自然讨论 n={org_stats.get('n', 0)}（中性 {org_stats.get('neu_pct', 0)}%）",
            "sample": f"阈值 ±{metrics.get('threshold', 0.15)}",
            "tone": "neutral",
            "evidence_id": top_q_refs[0] if top_q_refs else "",
        },
        {
            "label": "首要关注/痛点议题",
            "value": top_cat_name,
            "delta": f"提及 {top_p['mentions']} 次（负面占比 {top_p['neg_share_pct']}%）" if top_p else "待导入评论",
            "sample": "多标签议题提取",
            "tone": "risk" if (top_p and top_p["neg_share_pct"] >= 35) else "signal",
            "evidence_id": top_q_refs[0] if top_q_refs else "",
        },
        {
            "label": "主控口径预警数",
            "value": f"{len(bundle['warnings'])} 项",
            "delta": "防幻觉校验闸门自动体检",
            "sample": "已锁定报告口径前提",
            "tone": "risk" if any(w["severity"] == "high" for w in bundle["warnings"]) else "ok",
            "evidence_id": claim_refs[0] if claim_refs else "",
        },
    ]

    return {
        "executive_kpis": kpis,
        "personas": [
            {
                "code": "画像 A",
                "name": f"信息待确认观望型（聚焦{top_cat_name}）",
                "source_scope": f"{brand}自然讨论样本（n={org_stats.get('n', 0)}）",
                "source_group": "brand_organic",
                "demographics": f"{cat}意向购买者，下单前高频搜索真实测评并在评论区追问关键参数。",
                "jtbd": f"在购买前一次性确认「{top_cat_name}」与「{sec_cat_name}」的真实边界，避免踩雷退货。",
                "pain_points": [
                    f"高频提及「{top_cat_name}」（提及 {top_p['mentions']} 次）" if top_p else "缺少客观参数对照",
                    f"次级关注「{sec_cat_name}」（提及 {sec_p['mentions']} 次）" if sec_p else "购买门槛与性价比不清晰",
                ],
                "channels": ["小红书搜索与测评评论区", "电商商品详情页", "官方置顶 FAQ"],
                "evidence_ids": (top_q_refs + sec_q_refs)[:4],
            },
            {
                "code": "画像 B",
                "name": f"体验敏感与退货高风险型（{cat}挑剔用户）",
                "source_scope": f"全样本/品类参照负面反馈（n={metrics.get('n_total', 0)}）",
                "source_group": "category_ref",
                "demographics": f"对{cat}实际体验要求严苛的深度用户，高赞吐槽往往直击核心短板。",
                "jtbd": "希望产品回归核心体验本质，不被夸大宣传误导，不满意时有低成本试错保障。",
                "pain_points": ["宣传口径与实际体感存在落差", "痛点问题未在购前充分提示导致失望退货"],
                "channels": ["高赞差评防守阵地", "线下/试用装体验触点", "售后保障链路"],
                "evidence_ids": (top_q_refs[:2] + claim_refs[:2]),
            },
        ],
        "swot": {
            "S": [
                {"title": "具备真实用户讨论与需求切口", "detail": f"自然样本已明确暴露首要需求「{top_cat_name}」，可直接锚定差异化沟通点。", "evidence_ids": top_q_refs[:2]},
            ],
            "W": [
                {"title": f"「{top_cat_name}」与「{sec_cat_name}」信息缺口明显", "detail": f"自然样本中性占比 {org_stats.get('neu_pct', 0)}%，购前疑问未获得集中透明回复。", "evidence_ids": (top_q_refs[:1] + sec_q_refs[:1])},
            ],
            "O": [
                {"title": "行业研报指向品类增长与结构升级", "detail": claims[0]["text"][:90] if claims else "待补充行业研报论点。", "evidence_ids": claim_refs[:2]},
            ],
            "T": [
                {"title": "品类竞争加剧与预期落差退货风险", "detail": claims[1]["text"][:90] if len(claims) > 1 else "竞品同质化营销导致消费者信任阈值抬高。", "evidence_ids": claim_refs[1:3]},
            ],
            "cross_strategies": {
                "SO": f"紧扣研报趋势切口，将「{top_cat_name}」做成实测可见的首屏卖点。",
                "ST": "用透明实测参数与购前自查对照表，主动拦截预期不符带来的退货风险。",
                "WO": "通过置顶 FAQ、标准参数对比图与低门槛试错体验补齐购前信息差。",
                "WT": "坚决避免空洞宣传话术，先补齐产品基础实测数据再放量投放。",
            },
        },
        "competitors": [
            {
                "name": f"{brand}（目标品牌）",
                "positioning": f"以「{top_cat_name}」透明实测切入的循证差异化路线",
                "specs": f"基于 {metrics.get('n_total', 0)} 条评论与 {len(claims)} 条研报证据校准",
                "gap": "需进一步补齐实测交付参数与竞品逐项横向实测表（接入大模型 Key 后可一键扩写深度竞品矩阵）。",
                "evidence_ids": (top_q_refs[:1] + claim_refs[:1]),
            }
        ],
        "differentiated_strategy": {
            "headline": headline,
            "subheadline": f"直击 {top_cat_name} 与 {sec_cat_name} 两大购前阻力，用可核验实测替代空泛种草。",
            "target_audience": f"优先服务画像 A（正在搜索并追问「{top_cat_name}」的意向观望人群）。",
            "excluded_route": "避免脱离评论真实痛点、盲目跟风行业同质化概念营销。",
            "summary": f"基于 Python 实证统计，{brand}评论区最集中的阻力集中在「{top_cat_name}」。建议以“实测对照表 + 置顶问答 + 低风险试用/试戴”闭环打消下单顾虑。",
            "actions": [
                {
                    "channel": "小红书内容阵地",
                    "action": f"发布围绕「{top_cat_name}」的分档实测对比图与高频问题置顶 FAQ，直接回应高赞原话疑问。",
                    "kpi": "对比图收藏率；评论区同类重复追问占比下降",
                    "evidence_ids": top_q_refs[:2],
                },
                {
                    "channel": "电商详情页与转化场",
                    "action": f"详情页首屏量化公示「{top_cat_name}」与「{sec_cat_name}」核心参数及适配边界，配套透明售后承诺。",
                    "kpi": "详情页转化率提升；首月建立退货率与咨询率基线",
                    "evidence_ids": (sec_q_refs[:1] + claim_refs[:1]),
                },
            ],
        },
        "unverified_facts": [
            f"{brand}官方关于「{top_cat_name}」的完整实测参数与交付成本尚待品牌侧核实",
            "首月转化率与退货率暂无历史基线，建议首阶段先建立观测基线",
        ],
    }


async def execute_tool(
    tool_name: str,
    args: Dict[str, Any],
    project_id: str,
    llm_ctx: LLMContext,
) -> Dict[str, Any]:
    """Execute one of the 8 research tools and return structured summary + refresh flag."""
    proj = get_project(project_id)
    if not proj:
        return {"ok": False, "error": "项目不存在", "canvas_refresh": False}

    if tool_name == "inspect_project_state":
        bundle = get_project_bundle(project_id)
        assert bundle is not None
        m = bundle["project"].get("metrics") or {}
        return {
            "ok": True,
            "canvas_refresh": False,
            "summary": f"读取项目「{proj['name']}」：{len(bundle['reports'])} 份研报（{len(bundle['claims'])} 条论点）、{m.get('n_total', 0)} 条评论、{len(bundle['warnings'])} 条口径预警",
            "data": {
                "project": {"name": proj["name"], "category": proj["category"], "brand_name": proj["brand_name"], "is_template": proj["is_template"]},
                "reports_count": len(bundle["reports"]),
                "claims_count": len(bundle["claims"]),
                "metrics": {
                    "n_total": m.get("n_total", 0),
                    "overall": m.get("overall"),
                    "by_sample_group": m.get("by_sample_group"),
                    "painpoints_all": (m.get("painpoints_all") or [])[:8],
                    "painpoints_brand_organic": (m.get("painpoints_brand_organic") or [])[:8],
                },
                "warnings": [{"title": w["title"], "severity": w["severity"]} for w in bundle["warnings"]],
                "top_claims": [{"code": c["evidence_code"], "inst": c["institution"], "p": c["page_no"], "type": c["claim_type"], "text": c["text"]} for c in bundle["claims"][:15]],
            },
        }

    if tool_name == "recompute_sentiment":
        cfg = dict(proj.get("analysis_config") or default_analysis_config(proj["category"]))
        patch: Dict[str, Any] = {}
        if args.get("threshold") is not None:
            patch["threshold"] = max(0.05, min(0.5, float(args["threshold"])))
        if args.get("question_deweight") is not None:
            patch["question_deweight"] = bool(args["question_deweight"])
        if args.get("exclude_promo") is not None:
            patch["exclude_promo"] = bool(args["exclude_promo"])
        if args.get("add_pos_words"):
            pos = dict(cfg.get("pos_lexicon") or {})
            for w in args["add_pos_words"]:
                pos[str(w)] = 0.40
            patch["pos_lexicon"] = pos
        if args.get("add_neg_words"):
            neg = dict(cfg.get("neg_lexicon") or {})
            for w in args["add_neg_words"]:
                neg[str(w)] = -0.45
            patch["neg_lexicon"] = neg

        res = recompute_project_comments(project_id, config_patch=patch, persist=not proj["is_template"])
        ov = res["metrics"]["overall"]
        sim_tag = "（黄金模板沙盒模拟，克隆后可永久保存）" if res["simulated"] else "（已持久化保存）"
        return {
            "ok": True,
            "canvas_refresh": True,
            "simulated_patch": res if res["simulated"] else None,
            "summary": f"Python 重算完成{sim_tag}：阈值 ±{res['analysis_config']['threshold']}，正面 {ov['pos_pct']}% / 中性 {ov['neu_pct']}% / 负面 {ov['neg_pct']}%",
            "data": res["metrics"],
        }

    if tool_name == "extract_report_claims":
        if proj["is_template"]:
            bundle = get_project_bundle(project_id)
            return {"ok": True, "canvas_refresh": False, "summary": f"千问黄金模板已预置 {len(bundle['claims'])} 条页码溯源论点（只读模板，克隆后可重新抽取）", "data": {"claims_count": len(bundle["claims"])}}
        with get_conn() as conn:
            reports = [dict(r) for r in conn.execute("SELECT * FROM reports WHERE project_id = ?", (project_id,)).fetchall()]
            if not reports:
                return {"ok": False, "canvas_refresh": False, "summary": "当前项目尚未上传研报 PDF", "error": "请先上传至少一份行业研报 PDF"}
            total_added = 0
            conn.execute("DELETE FROM report_claims WHERE project_id = ?", (project_id,))
            for r in reports:
                pages = [dict(p) for p in conn.execute("SELECT page_no, content FROM report_pages WHERE report_id = ? ORDER BY page_no", (r["id"],)).fetchall()]
                extracted = []
                if llm_ctx.tier in ("byok", "hosted"):
                    # Feed compact page excerpts to LLM for structured claim extraction
                    snippets = "\n\n".join(f"[P{p['page_no']}] {p['content'][:650]}" for p in pages[:18] if p["content"])
                    prompt = (
                        f"请从以下「{r['institution']}」研报文本中抽取 8-12 条最具商业决策价值的量化论点与观点。"
                        "严格输出 JSON：{\"claims\": [{\"page_no\": 整数页码, \"claim_type\": \"fact|estimate|forecast\", \"topic\": \"主题\", \"text\": \"不超过90字的精炼要点\", \"dedup_group\": \"若涉知名第三方行业总口径如Omdia/IDC可填组名否则空\", \"conflict_note\": \"\"}]}。"
                        "严禁编造原文没有的数字或页码。\n\n" + snippets[:11000]
                    )
                    try:
                        resp = await call_chat_completion(llm_ctx, [{"role": "user", "content": prompt}], temperature=0.1, json_mode=True)
                        parsed = safe_parse_json_block(resp["choices"][0]["message"].get("content", ""))
                        if parsed and isinstance(parsed.get("claims"), list):
                            for idx, item in enumerate(parsed["claims"], 1):
                                extracted.append(
                                    {
                                        "institution": r["institution"],
                                        "page_no": int(item.get("page_no") or 1),
                                        "claim_type": item.get("claim_type") if item.get("claim_type") in ("fact", "estimate", "forecast") else "fact",
                                        "topic": str(item.get("topic") or "行业趋势")[:30],
                                        "text": str(item.get("text") or "").strip()[:180],
                                        "dedup_group": str(item.get("dedup_group") or "")[:50],
                                        "is_primary": 1,
                                        "conflict_note": str(item.get("conflict_note") or "")[:120],
                                        "errata_original": "",
                                        "errata_corrected": "",
                                        "evidence_code": f"{r['code']}-P{int(item.get('page_no') or 1)}-{idx:02d}",
                                    }
                                )
                    except Exception:
                        extracted = []
                if not extracted:
                    extracted = extract_baseline_claims(r["code"], r["institution"], pages, max_claims=14)
                for c in extracted:
                    if not c["text"]:
                        continue
                    conn.execute(
                        """
                        INSERT INTO report_claims (
                            id, project_id, report_id, evidence_code, institution, page_no,
                            claim_type, topic, text, dedup_group, is_primary, conflict_note,
                            errata_original, errata_corrected
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (new_id("clm"), project_id, r["id"], c["evidence_code"], c["institution"], c["page_no"], c["claim_type"], c["topic"], c["text"], c["dedup_group"], c["is_primary"], c["conflict_note"], c["errata_original"], c["errata_corrected"]),
                    )
                    total_added += 1
        run_calibration_gate(project_id)
        return {"ok": True, "canvas_refresh": True, "summary": f"已从 {len(reports)} 份研报中抽取 {total_added} 条页码溯源论点并刷新校验", "data": {"claims_count": total_added}}

    if tool_name == "cross_check_reports":
        warnings = run_calibration_gate(project_id) if not proj["is_template"] else (get_project_bundle(project_id) or {}).get("warnings", [])
        bundle = get_project_bundle(project_id)
        assert bundle is not None
        errata = [c for c in bundle["claims"] if c.get("errata_corrected")]
        dedup_cnt = len({c["dedup_group"] for c in bundle["claims"] if c.get("dedup_group")})
        return {
            "ok": True,
            "canvas_refresh": True,
            "summary": f"跨研报口径对照完成：已识别 {dedup_cnt} 组同源转载、{len(errata)} 处原文笔误勘误、{len(warnings)} 条口径预警",
            "data": {"dedup_groups": dedup_cnt, "errata_count": len(errata), "errata": errata[:6]},
        }

    if tool_name == "propose_topic_lexicon":
        if proj["is_template"]:
            return {"ok": True, "canvas_refresh": False, "summary": "当前为只读模板，请先点击「克隆为我的副本」再自定义新品类词库"}
        with get_conn() as conn:
            sample_texts = [r["text"] for r in conn.execute("SELECT text FROM comments WHERE project_id = ? ORDER BY likes DESC LIMIT 60", (project_id,)).fetchall()]
        if not sample_texts:
            return {"ok": False, "canvas_refresh": False, "summary": "暂无评论可用于提炼词库"}
        if llm_ctx.tier in ("byok", "hosted"):
            prompt = (
                f"你是消费品舆情研究专家。请根据以下「{proj['category']} / {proj['brand_name']}」真实评论抽样，"
                "归纳 6-8 个核心用户痛点/关注议题，每个议题给出 5-8 个高频中文触发关键词。"
                "严格输出 JSON：{\"topic_lexicon\": {\"议题名\": [\"词1\", \"词2\"]}}。\n\n"
                + "\n".join(f"- {t[:100]}" for t in sample_texts[:45])
            )
            try:
                resp = await call_chat_completion(llm_ctx, [{"role": "user", "content": prompt}], temperature=0.2, json_mode=True)
                parsed = safe_parse_json_block(resp["choices"][0]["message"].get("content", ""))
                if parsed and isinstance(parsed.get("topic_lexicon"), dict):
                    res = recompute_project_comments(project_id, config_patch={"topic_lexicon": parsed["topic_lexicon"]}, persist=True)
                    return {
                        "ok": True,
                        "canvas_refresh": True,
                        "summary": f"已为「{proj['category']}」生成 {len(parsed['topic_lexicon'])} 个专属议题词库并完成全量重算",
                        "data": {"topics": list(parsed["topic_lexicon"].keys()), "metrics": res["metrics"]},
                    }
            except Exception as e:
                return {"ok": False, "canvas_refresh": False, "summary": f"自动提炼词库失败：{e}"}
        return {"ok": True, "canvas_refresh": False, "summary": f"当前为零 Key 模式，已沿用「{proj['category']}」内置议题词库（配置 Key 后可按评论自动归纳定制词库）"}

    if tool_name == "run_calibration_gate":
        warnings = run_calibration_gate(project_id) if not proj["is_template"] else (get_project_bundle(project_id) or {}).get("warnings", [])
        return {
            "ok": True,
            "canvas_refresh": True,
            "summary": f"主控校验闸门完成体检：共检出 {len(warnings)} 条口径边界与红线提示",
            "data": {"warnings": warnings},
        }

    if tool_name == "synthesize_strategy":
        if proj["is_template"]:
            return {"ok": True, "canvas_refresh": False, "summary": "千问黄金模板为只读保护状态；点击右上角「克隆为我的副本」后即可按任意新方向重写策略"}
        bundle = get_project_bundle(project_id)
        assert bundle is not None
        focus = str(args.get("focus_instruction") or "").strip()
        strategy_obj = None

        if llm_ctx.tier in ("byok", "hosted"):
            valid_codes = {c["evidence_code"] for c in bundle["claims"]}
            with get_conn() as conn:
                top_cmts = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT evidence_code, author, likes, sample_group, final_label, text FROM comments WHERE project_id = ? ORDER BY likes DESC LIMIT 25",
                        (project_id,),
                    ).fetchall()
                ]
                for c in top_cmts:
                    valid_codes.add(c["evidence_code"])
            m = bundle["project"].get("metrics") or {}
            ctx_payload = {
                "brand": proj["brand_name"] or proj["name"],
                "category": proj["category"],
                "focus_instruction": focus,
                "locked_metrics": {
                    "n_total": m.get("n_total", 0),
                    "by_sample_group": m.get("by_sample_group", []),
                    "painpoints_all": (m.get("painpoints_all") or [])[:8],
                    "painpoints_brand_organic": (m.get("painpoints_brand_organic") or [])[:8],
                },
                "calibration_warnings": [{"title": w["title"], "detail": w["detail"]} for w in bundle["warnings"]],
                "claims": [{"code": c["evidence_code"], "inst": c["institution"], "p": c["page_no"], "type": c["claim_type"], "text": c["text"]} for c in bundle["claims"][:24]],
                "top_comments": top_cmts[:20],
            }
            prompt = (
                "你是顶级消费品营销研究总监。请严格依据下方 JSON 中的【锁定统计指标】【研报页码论点】【真实评论】生成完整的用户洞察与营销策略。\n"
                "硬性纪律：\n"
                "1. 绝对禁止篡改或编造任何百分比、样本量或参数，必须与 locked_metrics 和 claims 完全一致。\n"
                "2. 每一条画像、SWOT、竞品对比、落地动作都必须填写 evidence_ids 数组，且只能从提供的 code / evidence_code 中选取真实存在的编号。\n"
                "3. 遵守 calibration_warnings 中的口径边界（例如隔离控评、不混淆品类风险与本品缺陷）。\n"
                "严格输出 JSON，结构必须包含：executive_kpis (4项), personas (2-3项, 含 code/name/source_scope/source_group/demographics/jtbd/pain_points/channels/evidence_ids), "
                "swot ({S,W,O,T 各含 title/detail/evidence_ids, cross_strategies:{SO,ST,WO,WT}}), "
                "competitors (含 name/positioning/specs/gap/evidence_ids), "
                "differentiated_strategy ({headline, subheadline, target_audience, excluded_route, summary, actions:[{channel,action,kpi,evidence_ids}]}), "
                "unverified_facts (字符串数组)。\n\n"
                + json.dumps(ctx_payload, ensure_ascii=False)[:14000]
            )
            try:
                resp = await call_chat_completion(llm_ctx, [{"role": "user", "content": prompt}], temperature=0.25, json_mode=True)
                parsed = safe_parse_json_block(resp["choices"][0]["message"].get("content", ""))
                if parsed and parsed.get("differentiated_strategy"):
                    # Sanitize hallucinated evidence_ids against valid_codes!
                    _sanitize_evidence_ids(parsed, valid_codes)
                    strategy_obj = parsed
            except Exception:
                strategy_obj = None

        if not strategy_obj:
            strategy_obj = _build_baseline_strategy(bundle, focus_instruction=focus)

        update_project_fields(project_id, strategy=strategy_obj)
        run_calibration_gate(project_id)
        hl = strategy_obj.get("differentiated_strategy", {}).get("headline", "")
        return {
            "ok": True,
            "canvas_refresh": True,
            "summary": f"策略与画像生成完成：核心主张「{hl}」，所有证据编号已通过真实性校验",
            "data": {"headline": hl, "personas_count": len(strategy_obj.get("personas", []))},
        }

    if tool_name == "build_report_artifact":
        fmt = args.get("fmt") if args.get("fmt") in ("docx", "md") else "docx"
        path, fname = export_project_report(project_id, fmt=fmt, include_audit=True)
        return {
            "ok": True,
            "canvas_refresh": False,
            "summary": f"已编译完整调研报告「{fname}」（含 300DPI 图表、页码引用与 AI 过程审计附录）",
            "data": {"filename": fname, "download_url": f"/api/projects/{project_id}/export?fmt={fmt}&include_audit=true", "size_kb": round(path.stat().st_size / 1024, 1)},
        }

    return {"ok": False, "canvas_refresh": False, "error": f"Unknown tool: {tool_name}"}


def _sanitize_evidence_ids(obj: Any, valid_codes: set[str]) -> None:
    if isinstance(obj, dict):
        if "evidence_ids" in obj and isinstance(obj["evidence_ids"], list):
            obj["evidence_ids"] = [x for x in obj["evidence_ids"] if isinstance(x, str) and x in valid_codes]
        if "evidence_id" in obj and isinstance(obj["evidence_id"], str):
            if obj["evidence_id"] not in valid_codes:
                obj["evidence_id"] = ""
        for v in obj.values():
            _sanitize_evidence_ids(v, valid_codes)
    elif isinstance(obj, list):
        for item in obj:
            _sanitize_evidence_ids(item, valid_codes)


async def refine_strategy_section(
    project_id: str,
    section: str,
    instruction: str,
    llm_ctx: LLMContext,
) -> Dict[str, Any]:
    """
    Inline section-level strategy refinement (`personas` | `swot` | `competitors` | `differentiated_strategy`).
    Preserves all other sections and enforces strict evidence ID validation.
    """
    allowed = ("personas", "swot", "competitors", "differentiated_strategy")
    if section not in allowed:
        return {"ok": False, "error": f"不支持局部微调的板块：{section}"}

    bundle = get_project_bundle(project_id)
    if not bundle:
        return {"ok": False, "error": "项目不存在"}
    proj = bundle["project"]
    if proj["is_template"]:
        return {"ok": False, "error": "当前为官方样板间，请点击顶部「复制为我的项目」后自由改写"}

    strategy = dict(proj.get("strategy") or {})
    if not strategy.get("differentiated_strategy"):
        strategy = _build_baseline_strategy(bundle)

    inst = (instruction or "").strip()
    if not inst:
        return {"ok": False, "error": "请输入微调方向或具体要求"}

    valid_codes = {c["evidence_code"] for c in bundle["claims"]}
    with get_conn() as conn:
        top_cmts = [
            dict(r)
            for r in conn.execute(
                "SELECT evidence_code, author, likes, sample_group, final_label, text FROM comments WHERE project_id = ? ORDER BY likes DESC LIMIT 20",
                (project_id,),
            ).fetchall()
        ]
        for c in top_cmts:
            valid_codes.add(c["evidence_code"])

    updated_section = None
    if llm_ctx.tier in ("byok", "hosted"):
        section_specs = {
            "personas": 'JSON 对象 `{"personas": [{"code","name","source_scope","source_group","demographics","jtbd","pain_points":[],"channels":[],"evidence_ids":[]}]}`',
            "swot": 'JSON 对象 `{"swot": {"S":[{"title","detail","evidence_ids":[]}],"W":[...],"O":[...],"T":[...],"cross_strategies":{"SO":"","ST":"","WO":"","WT":""}}}`',
            "competitors": 'JSON 对象 `{"competitors": [{"name","positioning","specs","gap","evidence_ids":[]}]}`',
            "differentiated_strategy": 'JSON 对象 `{"differentiated_strategy": {"headline","subheadline","target_audience","excluded_route","summary","actions":[{"channel","action","kpi","evidence_ids":[]}]}}`',
        }
        m = proj.get("metrics") or {}
        prompt = (
            f"你是资深消费品商业策略总监。请针对项目「{proj['name']}」（品牌：{proj['brand_name']}，品类：{proj['category']}）"
            f"对 `{section}` 板块按以下用户微调要求进行定向优化：\n"
            f"【微调要求】：{inst}\n\n"
            "硬性规则：\n"
            "1. 所有数字必须与 locked_metrics / claims 完全一致，禁止编造；\n"
            "2. 所有 evidence_ids 必须仅从给定证据池中选取真实编号；\n"
            f"3. 严格输出 {section_specs[section]}。\n\n"
            + json.dumps(
                {
                    "current_section": strategy.get(section),
                    "locked_metrics": {
                        "n_total": m.get("n_total", 0),
                        "by_sample_group": m.get("by_sample_group", []),
                        "painpoints_brand_organic": (m.get("painpoints_brand_organic") or [])[:6],
                    },
                    "claims": [{"code": c["evidence_code"], "inst": c["institution"], "p": c["page_no"], "text": c["text"]} for c in bundle["claims"][:16]],
                    "top_comments": top_cmts[:15],
                },
                ensure_ascii=False,
            )[:11000]
        )
        try:
            resp = await call_chat_completion(llm_ctx, [{"role": "user", "content": prompt}], temperature=0.25, json_mode=True)
            parsed = safe_parse_json_block(resp["choices"][0]["message"].get("content", ""))
            if parsed and section in parsed and parsed[section]:
                _sanitize_evidence_ids(parsed, valid_codes)
                updated_section = parsed[section]
        except Exception:
            updated_section = None

    # Deterministic graceful fallback when offline or LLM fails
    if updated_section is None:
        ev_fallback = [c["evidence_code"] for c in top_cmts[:2]] + [c["evidence_code"] for c in bundle["claims"][:2]]
        ev_fallback = ev_fallback[:3]
        if section == "personas":
            cur_list = list(strategy.get("personas") or [])
            cur_list.append(
                {
                    "code": f"画像 {chr(65 + len(cur_list))}",
                    "name": f"定向深化人群（{inst[:16]}）",
                    "source_scope": f"{proj['brand_name'] or proj['name']}聚焦场景推演",
                    "source_group": "brand_organic",
                    "demographics": f"围绕「{inst}」切入的高潜目标客群，关注真实体验与透明口碑验证。",
                    "jtbd": f"在「{inst}」场景下低成本完成信任验证并果断下单。",
                    "pain_points": [f"针对「{inst}」缺少直击痛点的实测对照信息", "担心宣传口径与实际使用体感存在偏差"],
                    "channels": ["小红书搜索词与测评评论区", "电商商品详情页首屏"],
                    "evidence_ids": ev_fallback,
                }
            )
            updated_section = cur_list
        elif section == "swot":
            cur_swot = dict(strategy.get("swot") or {})
            o_list = list(cur_swot.get("O") or [])
            o_list.append({"title": f"定向突破方向：{inst[:22]}", "detail": f"结合现有实证数据，围绕「{inst}」打造差异化内容与转化触点。", "evidence_ids": ev_fallback})
            cur_swot["O"] = o_list
            cross = dict(cur_swot.get("cross_strategies") or {})
            cross["SO"] = f"聚焦「{inst}」切口，用可核验实测数据放大差异化转化。"
            cur_swot["cross_strategies"] = cross
            updated_section = cur_swot
        elif section == "competitors":
            cur_comps = list(strategy.get("competitors") or [])
            cur_comps.append(
                {
                    "name": f"定向对标视角：{inst[:18]}",
                    "positioning": f"围绕「{inst}」的竞争对照参考",
                    "specs": "基于已上传研报与社媒原声交叉校验（接入云端 AI 模型可展开更深竞品参数对比）",
                    "gap": f"聚焦「{inst}」方向补足实测验证与购前透明沟通，形成差异化心智占位。",
                    "evidence_ids": ev_fallback,
                }
            )
            updated_section = cur_comps
        elif section == "differentiated_strategy":
            cur_diff = dict(strategy.get("differentiated_strategy") or {})
            cur_diff["subheadline"] = f"定向微调聚焦：{inst}"
            acts = list(cur_diff.get("actions") or [])
            short_tag = inst[:10] + ("…" if len(inst) > 10 else "")
            acts.insert(
                0,
                {
                    "channel": f"定向专题 · {short_tag}",
                    "action": f"围绕「{inst}」输出带真实原话回应与量化参数对照的专题内容，并配置低门槛试用/咨询入口。",
                    "kpi": "专题页收藏率与咨询转化率提升；同类购前疑虑重复提问下降",
                    "evidence_ids": ev_fallback,
                },
            )
            cur_diff["actions"] = acts
            updated_section = cur_diff

    strategy[section] = updated_section
    update_project_fields(project_id, strategy=strategy)
    run_calibration_gate(project_id)
    section_cn = {"personas": "目标人群画像", "swot": "SWOT 矩阵", "competitors": "竞品对标", "differentiated_strategy": "差异化营销方案"}[section]
    return {
        "ok": True,
        "section": section,
        "summary": f"已按「{inst[:24]}」完成「{section_cn}」局部微调，所有证据编号均已通过真实性校验",
        "strategy": strategy,
    }
