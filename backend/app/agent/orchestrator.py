from __future__ import annotations

import json
import re
from typing import Any, AsyncGenerator, Dict, List

from ..db import add_chat_message, get_project_bundle
from ..engines.calibration import run_calibration_gate
from .llm_client import LLMContext, call_chat_completion
from .tools import OPENAI_TOOL_SCHEMAS, execute_tool, recompute_project_comments


def _sse(event: str, data: Dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream_autopilot_pipeline(
    project_id: str,
    llm_ctx: LLMContext,
) -> AsyncGenerator[str, None]:
    """
    One-click Autopilot SSE orchestration for Step 2 of the v2.0 Wizard.
    Works seamlessly on reports+comments, reports-only, or comments-only projects.
    """
    bundle = get_project_bundle(project_id)
    if not bundle:
        yield _sse("error", {"message": "项目不存在或无访问权限"})
        return
    proj = bundle["project"]
    if proj["is_template"]:
        yield _sse("error", {"message": "官方样板间已包含完整分析，如需自定义实验请先复制为我的项目"})
        return

    reports_cnt = len(bundle["reports"])
    comments_cnt = int((proj.get("metrics") or {}).get("n_total") or 0)
    if reports_cnt == 0 and comments_cnt == 0:
        yield _sse("error", {"message": "请先在上方投递至少 1 份研报文档或一批社媒评论，再启动全自动分析"})
        return

    yield _sse("meta", {"llm": llm_ctx.to_public_dict(), "reports_count": reports_cnt, "comments_count": comments_cnt})

    # Step 1: Report page indexing & deep claim extraction
    yield _sse("step_start", {"step": 1, "key": "reports", "title": "研报页码锚点与定量论点提炼"})
    if reports_cnt > 0:
        if llm_ctx.tier in ("byok", "hosted"):
            res1 = await execute_tool("extract_report_claims", {}, project_id, llm_ctx)
            msg1 = res1.get("summary") or f"已完成 {reports_cnt} 份研报页码论点抽取"
        else:
            msg1 = f"已完成 {reports_cnt} 份研报逐页建索引，提取 {len(bundle['claims'])} 条定量论点（本地规则模式）"
    else:
        msg1 = "未上传行业研报，已自动切换为「纯用户原声洞察模式」"
    yield _sse("step_done", {"step": 1, "key": "reports", "summary": msg1})

    # Step 2: Dynamic domain painpoint discovery (breaks 4-category hardcoding when LLM is active)
    yield _sse("step_start", {"step": 2, "key": "topics", "title": "专属痛点标签归纳与水军隔离计算"})
    if comments_cnt > 0:
        if llm_ctx.tier in ("byok", "hosted") and comments_cnt >= 12:
            res2 = await execute_tool("propose_topic_lexicon", {}, project_id, llm_ctx)
            msg2 = res2.get("summary") or "已完成品类专属痛点归纳与全量情感重算"
        else:
            res_re = recompute_project_comments(project_id, persist=True)
            m = res_re["metrics"]
            promo_n = (m.get("promo_suspect") or {}).get("n", 0)
            msg2 = f"完成 {m.get('n_total', 0)} 条评论情感与痛点统计" + (f"（已自动识别隔离 {promo_n} 条疑似控评样本）" if promo_n else "")
    else:
        msg2 = "未导入社媒评论，已跳过情感计算（后续随时可补充评论）"
    yield _sse("step_done", {"step": 2, "key": "topics", "summary": msg2})

    # Step 3: 6-rule deterministic anti-hallucination calibration gate
    yield _sse("step_start", {"step": 3, "key": "calibration", "title": "6 项防幻觉口径体检"})
    warnings = run_calibration_gate(project_id)
    hi_cnt = sum(1 for w in warnings if w.get("severity") == "high")
    msg3 = f"口径体检完成：共生成 {len(warnings)} 项透明边界提示" + (f"（含 {hi_cnt} 项重点风险提醒）" if hi_cnt else "，数据健康度良好")
    yield _sse("step_done", {"step": 3, "key": "calibration", "summary": msg3, "warnings_count": len(warnings)})

    # Step 4: Evidence-bound personas, SWOT, competitors & commercial action plan
    yield _sse("step_start", {"step": 4, "key": "strategy", "title": "生成循证画像、SWOT 与商业落地策略"})
    res4 = await execute_tool("synthesize_strategy", {"focus_instruction": proj.get("description") or ""}, project_id, llm_ctx)
    msg4 = res4.get("summary") or "商业洞察与差异化策略生成完成"
    yield _sse("step_done", {"step": 4, "key": "strategy", "summary": msg4})

    final_bundle = get_project_bundle(project_id)
    yield _sse("done", {"ok": True, "summary": msg4, "bundle": final_bundle})


async def stream_copilot_turn(
    project_id: str,
    user_message: str,
    llm_ctx: LLMContext,
) -> AsyncGenerator[str, None]:
    """
    Stream Copilot Canvas execution over SSE.
    - Tier 2/3 (hosted / BYOK): Genuine OpenAI Tool-Calling multi-step loop.
    - Tier 1 (offline zero-Key): Smart intent router executing real Python engines & evidence retrieval.
    """
    bundle = get_project_bundle(project_id)
    if not bundle:
        yield _sse("error", {"message": "项目不存在或无访问权限"})
        return

    proj = bundle["project"]
    if not proj["is_template"]:
        add_chat_message(project_id, "user", user_message)

    yield _sse("meta", {"llm": llm_ctx.to_public_dict()})

    tool_log: List[Dict[str, Any]] = []
    final_reply = ""
    simulated_patch = None

    if llm_ctx.tier in ("byok", "hosted"):
        try:
            async for chunk, state in _run_llm_tool_loop(project_id, user_message, bundle, llm_ctx):
                if chunk:
                    yield chunk
                if state:
                    tool_log = state["tool_log"]
                    final_reply = state["reply"]
                    simulated_patch = state.get("simulated_patch")
        except Exception as e:
            # Graceful fallback to algorithmic copilot with clear notice
            yield _sse("tool_start", {"name": "fallback_engine", "label": "外部模型调用失败，自动切换本地 Python 实证引擎"})
            async for chunk, state in _run_offline_copilot(project_id, user_message, bundle, llm_ctx, fallback_error=str(e)):
                if chunk:
                    yield chunk
                if state:
                    tool_log = state["tool_log"]
                    final_reply = state["reply"]
                    simulated_patch = state.get("simulated_patch")
    else:
        async for chunk, state in _run_offline_copilot(project_id, user_message, bundle, llm_ctx):
            if chunk:
                yield chunk
            if state:
                tool_log = state["tool_log"]
                final_reply = state["reply"]
                simulated_patch = state.get("simulated_patch")

    if not proj["is_template"]:
        add_chat_message(project_id, "assistant", final_reply, tool_calls=tool_log)

    yield _sse(
        "done",
        {
            "content": final_reply,
            "tool_calls": tool_log,
            "simulated_patch": simulated_patch,
        },
    )


async def _run_llm_tool_loop(
    project_id: str,
    user_message: str,
    bundle: Dict[str, Any],
    llm_ctx: LLMContext,
):
    proj = bundle["project"]
    m = proj.get("metrics") or {}
    system_prompt = (
        "你是「循证洞察台 · InsightBench」的 AI 营销研究副驾驶，服务于高校/商业消费品用户洞察与策略生成。\n"
        f"当前项目：{proj['name']}（标的：{proj['brand_name']}，品类：{proj['category']}，只读模板：{'是' if proj['is_template'] else '否'}）。\n"
        f"当前数据概览：{len(bundle['reports'])} 份研报（{len(bundle['claims'])} 条论点），{m.get('n_total', 0)} 条评论，{len(bundle['warnings'])} 条口径预警。\n"
        "工作纪律：\n"
        "1. 凡涉及调参重算、抽取研报、校验口径、生成策略、导出报告，必须调用对应的工具（不要口头假装做了）。\n"
        "2. 所有数字必须严格来自工具返回的锁定统计包与研报原文，严禁编造数字或页码。\n"
        "3. 回答中直接附上真实证据编号（如 `[R04-P4-052]` 或 `[C-412]`），便于用户在右侧溯源抽屉点击核查。\n"
        "4. 全程使用中文，结构清晰、克制专业。"
    )

    history = [
        {"role": msg["role"], "content": msg["content"]}
        for msg in (bundle.get("chats") or [])[-6:]
    ]
    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}, *history, {"role": "user", "content": user_message}]

    tool_log: List[Dict[str, Any]] = []
    simulated_patch = None

    for _round in range(4):
        resp = await call_chat_completion(llm_ctx, messages, tools=OPENAI_TOOL_SCHEMAS, temperature=0.2)
        choice = resp["choices"][0]["message"]
        tcalls = choice.get("tool_calls") or []

        if not tcalls:
            reply = (choice.get("content") or "").strip()
            yield _sse("message", {"content": reply}), {"tool_log": tool_log, "reply": reply, "simulated_patch": simulated_patch}
            return

        messages.append(choice)
        for tc in tcalls:
            fn = tc["function"]["name"]
            try:
                fargs = json.loads(tc["function"].get("arguments") or "{}")
            except Exception:
                fargs = {}
            yield _sse("tool_start", {"name": fn, "args": fargs}), None
            result = await execute_tool(fn, fargs, project_id, llm_ctx)
            entry = {"name": fn, "status": "done" if result.get("ok") else "error", "summary": result.get("summary") or result.get("error", "")}
            tool_log.append(entry)
            if result.get("simulated_patch"):
                simulated_patch = result["simulated_patch"]
            yield _sse("tool_result", {**entry, "canvas_refresh": result.get("canvas_refresh", False), "simulated_patch": result.get("simulated_patch")}), None
            if result.get("canvas_refresh"):
                yield _sse("canvas_refresh", {"source_tool": fn, "simulated_patch": result.get("simulated_patch")}), None
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result.get("data", result), ensure_ascii=False)[:8000],
                }
            )

    # Final synthesis turn after tool rounds
    resp = await call_chat_completion(llm_ctx, messages, temperature=0.2)
    reply = (resp["choices"][0]["message"].get("content") or "已完成全部工具执行，请查看右侧画布更新。").strip()
    yield _sse("message", {"content": reply}), {"tool_log": tool_log, "reply": reply, "simulated_patch": simulated_patch}


async def _run_offline_copilot(
    project_id: str,
    user_message: str,
    bundle: Dict[str, Any],
    llm_ctx: LLMContext,
    fallback_error: str = "",
):
    """Zero-Key intelligent intent router executing real Python engines and evidence lookups."""
    text = user_message.strip()
    tool_log: List[Dict[str, Any]] = []
    simulated_patch = None
    reply_parts: List[str] = []

    if fallback_error:
        reply_parts.append(f"> ⚠️ 外部大模型接口调用失败（`{fallback_error[:100]}`），已自动由本地 Python 实证引擎接管。\n")

    # 1. Detect parameter recomputation intents
    m_thr = re.search(r"阈值[^\d]{0,6}(0\.\d+)", text)
    q_off = any(k in text for k in ("关闭疑问", "取消疑问", "不用疑问", "关掉疑问"))
    q_on = any(k in text for k in ("开启疑问", "打开疑问", "启用疑问"))
    promo_ex = any(k in text for k in ("剔除控评", "排除控评", "去掉微博", "剔除微博", "隔离控评"))
    promo_in = any(k in text for k in ("包含控评", "恢复控评", "保留微博"))

    if m_thr or q_off or q_on or promo_ex or promo_in or ("重算" in text and ("情感" in text or "阈值" in text)):
        args: Dict[str, Any] = {}
        if m_thr:
            args["threshold"] = float(m_thr.group(1))
        if q_off:
            args["question_deweight"] = False
        elif q_on:
            args["question_deweight"] = True
        if promo_ex:
            args["exclude_promo"] = True
        elif promo_in:
            args["exclude_promo"] = False

        yield _sse("tool_start", {"name": "recompute_sentiment", "args": args}), None
        res = await execute_tool("recompute_sentiment", args, project_id, llm_ctx)
        entry = {"name": "recompute_sentiment", "status": "done", "summary": res["summary"]}
        tool_log.append(entry)
        simulated_patch = res.get("simulated_patch")
        yield _sse("tool_result", {**entry, "canvas_refresh": True, "simulated_patch": simulated_patch}), None
        yield _sse("canvas_refresh", {"source_tool": "recompute_sentiment", "simulated_patch": simulated_patch}), None

        m = res["data"]
        ov = m["overall"]
        org = m["brand_organic"]
        reply_parts.append(
            f"已调用 **Python 实证情感引擎** 完成实时重算：\n"
            f"- **当前分析口径**：阈值 `±{m['threshold']}`｜疑问句降权 `{'开' if m['question_deweight_active'] else '关'}`｜剔除控评 `{'是' if m['exclude_promo_active'] else '否'}`\n"
            f"- **全样本结果（n={ov['n']}）**：正面 **{ov['pos_pct']}%**（{ov['pos']} 条） / 中性 **{ov['neu_pct']}%**（{ov['neu']} 条） / 负面 **{ov['neg_pct']}%**（{ov['neg']} 条）\n"
            f"- **品牌自然讨论（n={org['n']}）**：正面 **{org['pos_pct']}%** / 中性 **{org['neu_pct']}%** / 负面 **{org['neg_pct']}%**\n\n"
            + ("当前处于只读黄金模板，已以**实时沙盒模式**刷新右侧图表；点击右上角「克隆为我的副本」即可永久保存你的实验参数。" if res.get("simulated_patch") else "右侧画布图表与口径指标已实时持久化刷新。")
        )

    # 2. Export report intent
    elif any(k in text for k in ("导出", "Word", "docx", "下载报告", "Markdown")):
        fmt = "md" if ("md" in text.lower() or "markdown" in text.lower()) else "docx"
        yield _sse("tool_start", {"name": "build_report_artifact", "args": {"fmt": fmt}}), None
        res = await execute_tool("build_report_artifact", {"fmt": fmt}, project_id, llm_ctx)
        entry = {"name": "build_report_artifact", "status": "done", "summary": res["summary"]}
        tool_log.append(entry)
        yield _sse("tool_result", {**entry, "canvas_refresh": False}), None
        d = res["data"]
        reply_parts.append(
            f"已为你编译完整调研报告 **{d['filename']}**（{d['size_kb']} KB），内含 300 DPI 高清图表、页码引用、主控口径警告与 AI 过程审计附录。\n\n"
            f"你可以直接点击顶部「导出报告」按钮或切换到右侧「⑥ 报告预览」下载文件。"
        )

    # 3. Calibration gate intent
    elif any(k in text for k in ("校验", "红线", "幻觉", "口径", "勘误", "笔误", "冲突")):
        yield _sse("tool_start", {"name": "run_calibration_gate", "args": {}}), None
        res = await execute_tool("run_calibration_gate", {}, project_id, llm_ctx)
        entry = {"name": "run_calibration_gate", "status": "done", "summary": res["summary"]}
        tool_log.append(entry)
        yield _sse("tool_result", {**entry, "canvas_refresh": True}), None
        yield _sse("canvas_refresh", {"source_tool": "run_calibration_gate"}), None
        warns = res["data"]["warnings"]
        lines = [f"主控校验闸门已完成独立体检，共识别 **{len(warns)}** 项必须携带的口径边界：\n"]
        for i, w in enumerate(warns, 1):
            refs = " ".join(f"`[{r}]`" for r in w.get("evidence_refs", []))
            lines.append(f"{i}. **{w['title']}**：{w['detail']} {refs}")
        reply_parts.append("\n".join(lines))

    # 4. Strategy synthesis intent
    elif any(k in text for k in ("生成策略", "画像", "SWOT", "swot", "营销方案", "竞品")):
        proj = bundle["project"]
        if proj["is_template"]:
            st = proj.get("strategy") or {}
            diff = st.get("differentiated_strategy") or {}
            comps = st.get("competitors") or []
            lines = [f"当前黄金模板的核心策略主张为：**「{diff.get('headline', '')}」**\n"]
            lines.append(f"- **目标人群**：{diff.get('target_audience', '')}")
            lines.append(f"- **排除路线**：{diff.get('excluded_route', '')}")
            if comps:
                lines.append("\n**核心竞品壁垒对比**：")
                for cp in comps:
                    refs = " ".join(f"`[{e}]`" for e in cp.get("evidence_ids", []))
                    lines.append(f"- **{cp['name']}**：{cp['specs']} —— {cp['gap']} {refs}")
            lines.append("\n> 提示：点击右上角「克隆为我的副本」并填入 BYOK 大模型 Key，即可让我按你的新角度自由改写策略与扩写任意竞品。")
            reply_parts.append("\n".join(lines))
        else:
            yield _sse("tool_start", {"name": "synthesize_strategy", "args": {"focus_instruction": text}}), None
            res = await execute_tool("synthesize_strategy", {"focus_instruction": text}, project_id, llm_ctx)
            entry = {"name": "synthesize_strategy", "status": "done", "summary": res["summary"]}
            tool_log.append(entry)
            yield _sse("tool_result", {**entry, "canvas_refresh": True}), None
            yield _sse("canvas_refresh", {"source_tool": "synthesize_strategy"}), None
            reply_parts.append(
                f"已基于当前锁定指标与研报证据生成循证基线策略：**「{res['data'].get('headline', '')}」**，右侧「⑤ 画像/SWOT/策略」画布已刷新。\n\n"
                "如需让大模型进行深度个性化策略推演与竞品扩写，可在右上角 ⚙ 模型设置中配置 DeepSeek / 通义千问 / Kimi API Key。"
            )

    # 5. Painpoint / promo impact / channel ideas smart offline Q&A
    elif any(k in text for k in ("痛点", "吐槽", "骂", "差评", "夸", "水军", "种草", "小红书", "转化", "买点", "卖点")):
        yield _sse("tool_start", {"name": "inspect_project_state", "args": {}}), None
        res = await execute_tool("inspect_project_state", {}, project_id, llm_ctx)
        entry = {"name": "inspect_project_state", "status": "done", "summary": res["summary"]}
        tool_log.append(entry)
        yield _sse("tool_result", {**entry, "canvas_refresh": False}), None

        d = res["data"]
        m = d["metrics"]
        org = (m.get("by_sample_group") or [{}])[0]
        promo = next((g for g in (m.get("by_sample_group") or []) if g.get("group_key") == "promo_suspect"), None)
        pps = m.get("painpoints_brand_organic") or m.get("painpoints_all") or []
        lines = [f"基于「{d['project']['name']}」真实评论统计（共 **{m['n_total']} 条**），为你提炼关键商业判断：\n"]
        if promo and promo.get("n", 0) > 0 and org:
            diff_pt = round(promo.get("pos_pct", 0) - org.get("pos_pct", 0), 1)
            lines.append(
                f"- **水军/控评水分诊断**：疑似控评组（n={promo['n']}）好评率高达 **{promo['pos_pct']}%**，"
                f"比品牌自然讨论（{org.get('pos_pct', 0)}%）高出 **{diff_pt:+.1f} 个百分点**，建议在「② 用户原声与痛点」开启“剔除水军控评”查看真实口碑。"
            )
        if pps:
            lines.append("- **真实用户最高频核心痛点 / 关注点 Top 4**：")
            for p in pps[:4]:
                q = (p.get("sample_quotes") or [{}])[0]
                ref = f" `[{q['evidence_code']}]`" if q.get("evidence_code") else ""
                sample_txt = f"——如「{q['text'][:38]}…」" if q.get("text") else ""
                lines.append(f"  - **{p['category']}**：提及 **{p['mentions']} 次**（负面占比 {p['neg_share_pct']}%）{sample_txt}{ref}")
            lines.append(
                f"\n**运营落地建议**：优先围绕「**{pps[0]['category']}**」制作小红书置顶实测对照图与 FAQ，直接回应高赞评论区真实顾虑。"
            )
        else:
            lines.append("- 当前项目尚未导入评论样本，可先在资料区拖入评论表格或粘贴原声文本。")
        reply_parts.append("\n".join(lines))

    # 6. Default evidence-grounded project summary
    else:
        yield _sse("tool_start", {"name": "inspect_project_state", "args": {}}), None
        res = await execute_tool("inspect_project_state", {}, project_id, llm_ctx)
        entry = {"name": "inspect_project_state", "status": "done", "summary": res["summary"]}
        tool_log.append(entry)
        yield _sse("tool_result", {**entry, "canvas_refresh": False}), None

        d = res["data"]
        m = d["metrics"]
        pps = m.get("painpoints_brand_organic") or m.get("painpoints_all") or []
        top3 = "、".join(f"**{p['category']}（{p['mentions']}次）**" for p in pps[:3]) if pps else "暂无（可补充导入评论）"
        reply_parts.append(
            f"已同步「{d['project']['name']}」当前实证数据：\n\n"
            f"- **研报情报**：{d['reports_count']} 份文档，共 **{d['claims_count']} 条**可点击溯源论点。\n"
            f"- **用户原声**：共 **{m['n_total']} 条**有效评论；自然讨论核心焦点：{top3}。\n"
            f"- **口径体检**：当前共有 **{len(d['warnings'])} 项**透明边界提示。\n\n"
            "你可以直接对我发问或下达商业指令：\n"
            "1. `水军和控评对好评率有多大水分？`\n"
            "2. `帮我拆解用户最核心的吐槽痛点和小红书种草切入点`\n"
            "3. `剔除控评样本重新统计真实好评率`\n"
            "4. `一键导出商业版 Word 调研报告`"
        )

    final_reply = "\n".join(reply_parts)
    yield _sse("message", {"content": final_reply}), {"tool_log": tool_log, "reply": final_reply, "simulated_patch": simulated_patch}
