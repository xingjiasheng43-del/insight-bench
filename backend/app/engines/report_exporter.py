from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

from ..config import EXPORTS_DIR
from ..db import get_project_bundle

# Editorial Paper Palette (matches frontend design tokens)
PAPER_BG = "#F7F6F1"
CARD_BG = "#FFFFFF"
INK = "#14150F"
INK_MUTED = "#5A5B52"
SIGNAL_BLUE = "#1B3FC4"
RISK_RED = "#AE3A28"
OK_GREEN = "#17604A"
PROMO_PURPLE = "#7A6B93"
CAT_GOLD = "#B0862B"
NEU_GRAY = "#B8B6AC"


def _configure_cjk_font() -> str:
    candidates = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans CJK SC",
        "Noto Sans SC",
        "PingFang SC",
        "WenQuanYi Zen Hei",
        "Source Han Sans SC",
        "SimSun",
    ]
    available = {f.name for f in font_manager.fontManager.ttflist}
    chosen = "DejaVu Sans"
    for c in candidates:
        if c in available:
            chosen = c
            break
    plt.rcParams["font.sans-serif"] = [chosen, "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    return chosen


def generate_report_charts(bundle: Dict[str, Any], out_dir: Path) -> Dict[str, Path]:
    """Render 300 DPI publication-grade charts in Editorial Paper palette."""
    _configure_cjk_font()
    out_dir.mkdir(parents=True, exist_ok=True)
    metrics = bundle["project"].get("metrics") or {}
    charts: Dict[str, Path] = {}

    # Chart 1: Three-layer sample sentiment comparison
    groups = metrics.get("by_sample_group") or []
    if groups:
        fig, ax = plt.subplots(figsize=(7.6, 3.6), dpi=300)
        fig.patch.set_facecolor(PAPER_BG)
        ax.set_facecolor(CARD_BG)

        labels = [f"{g['name']}\n(n={g['n']})" for g in groups]
        pos_v = [g["pos_pct"] for g in groups]
        neu_v = [g["neu_pct"] for g in groups]
        neg_v = [g["neg_pct"] for g in groups]
        y = list(range(len(groups)))

        ax.barh(y, pos_v, color=OK_GREEN, height=0.52, label="正面 (%)")
        ax.barh(y, neu_v, left=pos_v, color=NEU_GRAY, height=0.52, label="中性 (%)")
        left_neg = [p + n for p, n in zip(pos_v, neu_v)]
        ax.barh(y, neg_v, left=left_neg, color=RISK_RED, height=0.52, label="负面 (%)")

        for i in y:
            if pos_v[i] >= 8:
                ax.text(pos_v[i] / 2, i, f"{pos_v[i]:.1f}%", va="center", ha="center", color="white", fontsize=9, fontweight="bold")
            if neu_v[i] >= 10:
                ax.text(pos_v[i] + neu_v[i] / 2, i, f"{neu_v[i]:.1f}%", va="center", ha="center", color=INK, fontsize=9)
            if neg_v[i] >= 6:
                ax.text(left_neg[i] + neg_v[i] / 2, i, f"{neg_v[i]:.1f}%", va="center", ha="center", color="white", fontsize=9, fontweight="bold")

        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=9.5, color=INK)
        ax.set_xlim(0, 100)
        ax.set_xlabel("情感占比 (%)", fontsize=9, color=INK_MUTED)
        ax.set_title("图 1｜分层样本情感结构对比（严禁控评与自然讨论混算）", fontsize=11, color=INK, fontweight="bold", pad=12, loc="left")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color("#D5D3C8")
        ax.spines["bottom"].set_color("#D5D3C8")
        ax.legend(frameon=False, loc="upper right", ncol=3, fontsize=8.5, bbox_to_anchor=(1.0, 1.13))
        ax.invert_yaxis()
        fig.tight_layout()
        p1 = out_dir / "fig1_sample_sentiment.png"
        fig.savefig(p1, dpi=300, facecolor=PAPER_BG)
        plt.close(fig)
        charts["fig1"] = p1

    # Chart 2: Score distribution histogram with threshold lines
    hist = metrics.get("score_histogram") or []
    if hist and any(h["count"] > 0 for h in hist):
        fig, ax = plt.subplots(figsize=(7.6, 3.6), dpi=300)
        fig.patch.set_facecolor(PAPER_BG)
        ax.set_facecolor(CARD_BG)

        tau = float(metrics.get("threshold", 0.15))
        xs = [(h["bin_start"] + h["bin_end"]) / 2 for h in hist]
        counts = [h["count"] for h in hist]
        colors = [RISK_RED if x <= -tau else (OK_GREEN if x >= tau else NEU_GRAY) for x in xs]
        ax.bar(xs, counts, width=0.088, color=colors, edgecolor=CARD_BG, linewidth=0.5)
        ax.axvline(-tau, color=RISK_RED, linestyle="--", linewidth=1.2, label=f"负面阈值 (-{tau:.2f})")
        ax.axvline(tau, color=OK_GREEN, linestyle="--", linewidth=1.2, label=f"正面阈值 (+{tau:.2f})")
        ax.set_xlim(-1.05, 1.05)
        ax.set_xlabel("修正后情感得分 [-1.0, +1.0]", fontsize=9, color=INK_MUTED)
        ax.set_ylabel("评论条数", fontsize=9, color=INK_MUTED)
        within_02 = metrics.get("within_02_pct", 0.0)
        ax.set_title(f"图 2｜全样本情感得分分布（±0.2 集中度 {within_02}%，阈值 ±{tau:.2f}）", fontsize=11, color=INK, fontweight="bold", pad=12, loc="left")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.legend(frameon=False, fontsize=8.5, loc="upper left")
        fig.tight_layout()
        p2 = out_dir / "fig2_score_dist.png"
        fig.savefig(p2, dpi=300, facecolor=PAPER_BG)
        plt.close(fig)
        charts["fig2"] = p2

    # Chart 3: Top pain-points (all vs brand organic)
    pp_all = (metrics.get("painpoints_all") or [])[:8]
    if pp_all:
        org_map = {x["category"]: x["mentions"] for x in (metrics.get("painpoints_brand_organic") or [])}
        fig, ax = plt.subplots(figsize=(7.6, 4.0), dpi=300)
        fig.patch.set_facecolor(PAPER_BG)
        ax.set_facecolor(CARD_BG)

        cats = [x["category"] for x in pp_all]
        all_cnt = [x["mentions"] for x in pp_all]
        org_cnt = [org_map.get(c, 0) for c in cats]
        y = list(range(len(cats)))

        ax.barh(y, all_cnt, color="#D5DAE8", height=0.58, label="全样本提及次数")
        ax.barh(y, org_cnt, color=SIGNAL_BLUE, height=0.58, label="品牌自然讨论提及次数")

        max_x = max(all_cnt) if all_cnt else 1
        for i in y:
            ax.text(all_cnt[i] + max_x * 0.02, i, f"总 {all_cnt[i]} / 自然 {org_cnt[i]}", va="center", ha="left", fontsize=8.5, color=INK)

        ax.set_yticks(y)
        ax.set_yticklabels(cats, fontsize=9.5, color=INK)
        ax.set_xlim(0, max_x * 1.32)
        ax.set_xlabel("议题提及频次（条）", fontsize=9, color=INK_MUTED)
        ax.set_title("图 3｜核心用户痛点与关注议题排行（全样本 vs 品牌自然讨论）", fontsize=11, color=INK, fontweight="bold", pad=12, loc="left")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.legend(frameon=False, loc="lower right", fontsize=8.5)
        ax.invert_yaxis()
        fig.tight_layout()
        p3 = out_dir / "fig3_painpoints.png"
        fig.savefig(p3, dpi=300, facecolor=PAPER_BG)
        plt.close(fig)
        charts["fig3"] = p3

    return charts


def build_markdown_report(bundle: Dict[str, Any], include_audit: bool = True) -> str:
    proj = bundle["project"]
    reports = bundle["reports"]
    claims = bundle["claims"]
    sources = bundle["comment_sources"]
    warnings = bundle["warnings"]
    strategy = proj.get("strategy") or {}
    metrics = proj.get("metrics") or {}
    chats = bundle["chats"]
    reviewed = bundle["reviewed_comments"]

    lines: List[str] = []
    lines.append(f"# {proj['name']} — 商业用户洞察与营销策略报告")
    lines.append("")
    lines.append(f"> **分析标的**：{proj['brand_name'] or proj['name']}（品类：{proj['category']}）  ")
    lines.append(f"> **生成平台**：循证洞察台 · InsightBench  ")
    lines.append(f"> **导出时间**：{datetime.now().strftime('%Y-%m-%d %H:%M')}  ")
    lines.append(f"> **实证底座**：{len(reports)} 份行业研报（{len(claims)} 条页码溯源论点） × {metrics.get('n_total', 0)} 条有效用户评论")
    lines.append("")

    # Executive summary
    diff = strategy.get("differentiated_strategy") or {}
    if diff.get("headline"):
        lines.append("## 执行摘要与核心主张")
        lines.append("")
        lines.append(f"### 核心主张：「{diff['headline']}」")
        if diff.get("subheadline"):
            lines.append(f"*{diff['subheadline']}*")
        lines.append("")
        if diff.get("summary"):
            lines.append(diff["summary"])
            lines.append("")

    # Calibration warnings upfront
    if warnings:
        lines.append("## 阅读前提：主控校验口径边界与红线警告")
        lines.append("")
        for i, w in enumerate(warnings, 1):
            sev_cn = {"high": "高危红线", "medium": "口径提醒", "info": "提示"}.get(w["severity"], "提醒")
            refs = " ".join(f"`[{r}]`" for r in w.get("evidence_refs", []))
            lines.append(f"{i}. **【{sev_cn}】{w['title']}**：{w['detail']} {refs}")
        lines.append("")

    # Chapter 1: Reports
    lines.append("## 一、行业研报交叉分析与趋势研判")
    lines.append("")
    if reports:
        lines.append("### 1.1 研报来源档案")
        lines.append("")
        lines.append("| 编号 | 机构 | 报告标题 | 发布日期 | 页数 | 观察视角/提取说明 |")
        lines.append("|---|---|---|---|---|---|")
        for r in reports:
            lines.append(f"| {r['code']} | {r['institution']} | {r['title']} | {r['publish_date'] or '—'} | {r['page_count']} | {r['report_nature'] or r['extract_note']} |")
        lines.append("")

    if claims:
        lines.append("### 1.2 核心证据台账（区分事实 / 机构测算 / 远期预测）")
        lines.append("")
        lines.append("| 证据编号 | 机构与页码 | 类型 | 主题 | 核心内容 | 口径/勘误说明 |")
        lines.append("|---|---|---|---|---|---|")
        type_cn = {"fact": "报告事实", "estimate": "机构测算/观点", "forecast": "远期预测"}
        for c in claims[:45]:
            note = c.get("conflict_note") or ""
            if c.get("errata_corrected"):
                note = f"勘误：{c['errata_original']} → {c['errata_corrected']}"
            elif c.get("dedup_group") and not c.get("is_primary"):
                note = f"同源归并：{c['dedup_group']}"
            lines.append(
                f"| `{c['evidence_code']}` | {c['institution']} P{c['page_no']} | {type_cn.get(c['claim_type'], c['claim_type'])} | {c['topic']} | {c['text'].replace('|', '｜')} | {note or '—'} |"
            )
        lines.append("")

    # Chapter 2: Sentiment & Pain points
    lines.append("## 二、社交媒体评论情感分析与核心痛点挖掘")
    lines.append("")
    cfg = proj.get("analysis_config") or {}
    lines.append(
        f"- **Python 实证分析参数**：正负阈值 `±{cfg.get('threshold', 0.15)}`；"
        f"疑问句降权 `{'开启' if cfg.get('question_deweight', True) else '关闭'}`（生效 {metrics.get('question_adjusted_count', 0)} 条）；"
        f"人工复核纠偏 `{metrics.get('human_reviewed_count', 0)}` 条；"
        f"±0.2 得分集中度 `{metrics.get('within_02_pct', 0)}%`。"
    )
    lines.append("")
    if metrics.get("by_sample_group"):
        lines.append("### 2.1 三层样本情感结构对比")
        lines.append("")
        lines.append("| 样本分层 | 有效条数 (n) | 正面 (%) | 中性 (%) | 负面 (%) | 均分 | 中位数 |")
        lines.append("|---|---|---|---|---|---|---|")
        for g in metrics["by_sample_group"]:
            lines.append(
                f"| {g['name']} | {g['n']} | {g['pos']} ({g['pos_pct']}%) | {g['neu']} ({g['neu_pct']}%) | {g['neg']} ({g['neg_pct']}%) | {g['mean']} | {g['median']} |"
            )
        lines.append("")

    if metrics.get("painpoints_all"):
        lines.append("### 2.2 核心痛点与关注议题排行")
        lines.append("")
        org_map = {x["category"]: x["mentions"] for x in (metrics.get("painpoints_brand_organic") or [])}
        lines.append("| 议题类别 | 全样本提及 | 品牌自然讨论提及 | 负面提及占比 | 最高赞数 | 代表原话 |")
        lines.append("|---|---|---|---|---|---|")
        for p in metrics["painpoints_all"][:10]:
            q = (p.get("sample_quotes") or [{}])[0]
            q_txt = f"「{q.get('text', '')[:45]}…」({q.get('author', '')} 👍{q.get('likes', 0)} `[{q.get('evidence_code', '')}]`)" if q else "—"
            lines.append(
                f"| {p['category']} | {p['mentions']} ({p['share_all_pct']}%) | {org_map.get(p['category'], 0)} | {p['neg_share_pct']}% | {p['max_likes']} | {q_txt} |"
            )
        lines.append("")

    # Chapter 3: Personas, SWOT, Competitors, Strategy
    lines.append("## 三、用户画像、SWOT、竞品对标与差异化营销策略")
    lines.append("")
    personas = strategy.get("personas") or []
    if personas:
        lines.append("### 3.1 分证据来源的用户画像")
        lines.append("")
        for p in personas:
            refs = " ".join(f"`[{e}]`" for e in p.get("evidence_ids", []))
            lines.append(f"#### {p.get('code', '')}｜{p.get('name', '')}（证据来源：{p.get('source_scope', '—')}）")
            lines.append(f"- **典型人群**：{p.get('demographics', '')}")
            lines.append(f"- **核心诉求 (JTBD)**：{p.get('jtbd', '')}")
            lines.append(f"- **关键痛点与阻力**：{'；'.join(p.get('pain_points', []))}")
            lines.append(f"- **触达渠道**：{'、'.join(p.get('channels', []))}")
            if refs:
                lines.append(f"- **溯源证据**：{refs}")
            lines.append("")

    swot = strategy.get("swot") or {}
    if swot:
        lines.append("### 3.2 SWOT 循证分析")
        lines.append("")
        for key, label in (("S", "优势 (Strengths)"), ("W", "劣势 (Weaknesses)"), ("O", "机会 (Opportunities)"), ("T", "威胁 (Threats)")):
            items = swot.get(key) or []
            if items:
                lines.append(f"**{label}**")
                for it in items:
                    refs = " ".join(f"`[{e}]`" for e in it.get("evidence_ids", []))
                    lines.append(f"- **{it.get('title', '')}**：{it.get('detail', '')} {refs}")
                lines.append("")
        cross = swot.get("cross_strategies") or {}
        if cross:
            lines.append("**SWOT 交叉策略矩阵**")
            for ck in ("SO", "ST", "WO", "WT"):
                if cross.get(ck):
                    lines.append(f"- **{ck}**：{cross[ck]}")
            lines.append("")

    comps = strategy.get("competitors") or []
    if comps:
        lines.append("### 3.3 竞品对标与差异化壁垒")
        lines.append("")
        lines.append("| 品牌/竞品 | 代表产品与定位 | 关键参数/成本 | 差异化短板与不可复制性 | 溯源证据 |")
        lines.append("|---|---|---|---|---|")
        for cp in comps:
            refs = " ".join(f"`[{e}]`" for e in cp.get("evidence_ids", []))
            lines.append(f"| {cp.get('name', '')} | {cp.get('positioning', '')} | {cp.get('specs', '')} | {cp.get('gap', '')} | {refs} |")
        lines.append("")

    if diff:
        lines.append("### 3.4 可验证差异化营销策略与落地动作")
        lines.append("")
        if diff.get("target_audience"):
            lines.append(f"- **优先目标人群**：{diff['target_audience']}")
        if diff.get("excluded_route"):
            lines.append(f"- **明确排除路线**：{diff['excluded_route']}")
        if diff.get("actions"):
            lines.append("")
            lines.append("| 渠道/触点 | 核心落地动作 | 衡量与验证指标 | 溯源证据 |")
            lines.append("|---|---|---|---|")
            for act in diff["actions"]:
                refs = " ".join(f"`[{e}]`" for e in act.get("evidence_ids", []))
                lines.append(f"| {act.get('channel', '')} | {act.get('action', '')} | {act.get('kpi', '')} | {refs} |")
            lines.append("")

    # Appendix: Methodology & Data Governance Notes
    if include_audit:
        lines.append("## 附录：研究方法论、样本防控评与数据口径说明")
        lines.append("")
        lines.append("### A.1 评论数据源与疑似控评隔离日志")
        lines.append("")
        for s in sources:
            flag = "⚠️ 疑似投放/控评样本（已隔离）" if (s["promo_warning"] or s["sample_group"] == "promo_suspect") else "✅ 正常样本"
            lines.append(f"- `{s['name']}`（{s['platform']}｜{s['sample_group']}）：有效 {s['valid_count']} 条，短句率 {s['short_reply_pct']}% —— {flag}")
        lines.append("")

        if reviewed:
            lines.append("### A.2 高赞/争议评论人工复核修正记录")
            lines.append("")
            lines.append("| 评论编号 | 作者 | 点赞 | 评论原文 | 最终标签 | 复核方式/说明 |")
            lines.append("|---|---|---|---|---|---|")
            for rv in reviewed[:15]:
                lines.append(f"| `{rv['evidence_code']}` | {rv['author']} | {rv['likes']} | {rv['text'][:55].replace('|', '｜')} | {rv['final_label']} | {rv.get('human_note') or rv.get('method')} |")
            lines.append("")

        if chats:
            lines.append("### A.3 AI 副驾驶对话与工具调用流水账")
            lines.append("")
            for m in chats[-12:]:
                role_cn = "研究者指令" if m["role"] == "user" else "AI 副驾驶响应"
                tcs = ", ".join(tc.get("name", "") for tc in m.get("tool_calls", []))
                tc_suffix = f"（调用工具：`{tcs}`）" if tcs else ""
                lines.append(f"- **[{role_cn}]**{tc_suffix}：{m['content'][:220].replace(chr(10), ' ')}")
            lines.append("")

    return "\n".join(lines)


def _set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color.lstrip("#")}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_table_borders(table, border_color: str = "D6D3C8") -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{border_color}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="14150F"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _style_run(run, size_pt: float = 10.5, bold: bool = False, color_hex: str = INK, font_name: str = "Microsoft YaHei") -> None:
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.font.name = font_name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), font_name)
    rfonts.set(qn("w:ascii"), font_name)
    rfonts.set(qn("w:hAnsi"), font_name)
    h = color_hex.lstrip("#")
    run.font.color.rgb = RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _add_heading_styled(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(5)
    run = p.add_run(text)
    if level == 1:
        _style_run(run, size_pt=14.5, bold=True, color_hex=SIGNAL_BLUE)
    elif level == 2:
        _style_run(run, size_pt=12.0, bold=True, color_hex=INK)
    else:
        _style_run(run, size_pt=10.8, bold=True, color_hex=INK_MUTED)


def _add_body(doc: Document, text: str, bold_prefix: str = "", color_hex: str = INK) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.35
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        _style_run(r0, size_pt=10.0, bold=True, color_hex=color_hex)
    r1 = p.add_run(text)
    _style_run(r1, size_pt=10.0, bold=False, color_hex=color_hex)


def _add_styled_table(doc: Document, headers: List[str], rows: List[List[str]]) -> None:
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(table)
    hdr_cells = table.rows[0].cells
    for j, h in enumerate(headers):
        _set_cell_bg(hdr_cells[j], "EFECE3")
        p = hdr_cells[j].paragraphs[0]
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(h)
        _style_run(r, size_pt=9.0, bold=True, color_hex=INK)
    for i, row_vals in enumerate(rows):
        cells = table.rows[i + 1].cells
        bg = "FFFFFF" if i % 2 == 0 else "FAF9F5"
        for j, val in enumerate(row_vals):
            _set_cell_bg(cells[j], bg)
            p = cells[j].paragraphs[0]
            p.paragraph_format.space_before = Pt(2.5)
            p.paragraph_format.space_after = Pt(2.5)
            r = p.add_run(str(val))
            _style_run(r, size_pt=8.8, bold=(j == 0), color_hex=INK)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def export_project_report(
    project_id: str,
    fmt: str = "docx",
    include_audit: bool = True,
) -> Tuple[Path, str]:
    """Export project into a styled .docx (with 300DPI charts) or .md report."""
    bundle = get_project_bundle(project_id)
    if not bundle:
        raise ValueError("Project not found")

    proj = bundle["project"]
    safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_", "·") else "_" for ch in proj["name"])[:40]
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    work_dir = EXPORTS_DIR / f"{project_id}_{ts}"
    work_dir.mkdir(parents=True, exist_ok=True)

    if fmt == "md":
        md_content = build_markdown_report(bundle, include_audit=include_audit)
        md_path = work_dir / f"{safe_name}_调研报告.md"
        md_path.write_text(md_content, encoding="utf-8")
        return md_path, f"{safe_name}_调研报告.md"

    # Build styled Word .docx
    charts = generate_report_charts(bundle, work_dir / "charts")
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.8)
        sec.bottom_margin = Inches(0.8)
        sec.left_margin = Inches(0.85)
        sec.right_margin = Inches(0.85)

    # Title block
    p_kicker = doc.add_paragraph()
    rk = p_kicker.add_run("循证洞察台 · INSIGHTBENCH  |  商业用户洞察与营销策略报告")
    _style_run(rk, size_pt=8.5, bold=True, color_hex=SIGNAL_BLUE)

    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_after = Pt(4)
    rt = p_title.add_run(proj["name"])
    _style_run(rt, size_pt=20.0, bold=True, color_hex=INK)

    metrics = proj.get("metrics") or {}
    strategy = proj.get("strategy") or {}
    diff = strategy.get("differentiated_strategy") or {}
    _add_body(
        doc,
        f"标的：{proj['brand_name'] or proj['name']}（{proj['category']}）  |  "
        f"研报：{len(bundle['reports'])} 份（{len(bundle['claims'])} 条溯源论点）  |  "
        f"有效评论：{metrics.get('n_total', 0)} 条  |  导出：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        color_hex=INK_MUTED,
    )

    if diff.get("headline"):
        box = doc.add_table(rows=1, cols=1)
        box.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = box.rows[0].cells[0]
        _set_cell_bg(cell, "EEF2FB")
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(4)
        r_lbl = p.add_run("核心差异化主张：")
        _style_run(r_lbl, size_pt=10.5, bold=True, color_hex=SIGNAL_BLUE)
        r_hl = p.add_run(f"「{diff['headline']}」")
        _style_run(r_hl, size_pt=12.5, bold=True, color_hex=INK)
        if diff.get("summary"):
            p2 = cell.add_paragraph()
            p2.paragraph_format.space_after = Pt(6)
            _style_run(p2.add_run(diff["summary"]), size_pt=9.5, color_hex=INK_MUTED)
        doc.add_paragraph().paragraph_format.space_after = Pt(2)

    # Warnings callout
    warnings = bundle["warnings"]
    if warnings:
        _add_heading_styled(doc, "0. 主控校验口径红线与阅读前提", level=1)
        for i, w in enumerate(warnings, 1):
            sev = "【红线】" if w["severity"] == "high" else "【提醒】"
            _add_body(doc, w["detail"], bold_prefix=f"{i}. {sev}{w['title']}：", color_hex=RISK_RED if w["severity"] == "high" else INK)

    # Chapter 1: Reports
    _add_heading_styled(doc, "一、行业研报交叉分析与口径对照", level=1)
    if bundle["reports"]:
        _add_styled_table(
            doc,
            ["编号", "机构", "报告标题", "页数", "观察视角/提取说明"],
            [[r["code"], r["institution"], r["title"][:28], str(r["page_count"]), (r["report_nature"] or r["extract_note"])[:36]] for r in bundle["reports"]],
        )
    if bundle["claims"]:
        _add_heading_styled(doc, "1.1 核心页码溯源论点与勘误表（节选）", level=2)
        type_cn = {"fact": "事实", "estimate": "测算/观点", "forecast": "预测"}
        claim_rows = []
        for c in bundle["claims"][:28]:
            note = c.get("conflict_note") or ""
            if c.get("errata_corrected"):
                note = f"勘误:{c['errata_original']}→{c['errata_corrected']}"
            claim_rows.append([c["evidence_code"], f"{c['institution']} P{c['page_no']}", type_cn.get(c["claim_type"], c["claim_type"]), c["text"][:64], note[:28] or "—"])
        _add_styled_table(doc, ["编号", "出处", "类型", "原文要点", "口径/勘误"], claim_rows)

    # Chapter 2: Sentiment & Pain Points
    _add_heading_styled(doc, "二、社交媒体评论情感分析与核心痛点挖掘", level=1)
    cfg = proj.get("analysis_config") or {}
    _add_body(
        doc,
        f"本次分析基于 Python 实证引擎完成：有效样本 {metrics.get('n_total', 0)} 条，正负划分阈值 ±{cfg.get('threshold', 0.15)}，"
        f"疑问句降权{'开启' if cfg.get('question_deweight', True) else '关闭'}（修正 {metrics.get('question_adjusted_count', 0)} 条），"
        f"高赞/争议人工复核 {metrics.get('human_reviewed_count', 0)} 条，全样本得分 ±0.2 集中度 {metrics.get('within_02_pct', 0)}%。",
    )
    if metrics.get("by_sample_group"):
        _add_styled_table(
            doc,
            ["样本分层", "样本量 n", "正面 (%)", "中性 (%)", "负面 (%)", "均分"],
            [[g["name"], str(g["n"]), f"{g['pos']} ({g['pos_pct']}%)", f"{g['neu']} ({g['neu_pct']}%)", f"{g['neg']} ({g['neg_pct']}%)", str(g["mean"])] for g in metrics["by_sample_group"]],
        )

    for key in ("fig1", "fig2", "fig3"):
        if key in charts and charts[key].exists():
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.add_run().add_picture(str(charts[key]), width=Inches(6.35))

    pp_all = metrics.get("painpoints_all") or []
    if pp_all:
        _add_heading_styled(doc, "2.1 核心用户痛点与代表原话", level=2)
        org_map = {x["category"]: x["mentions"] for x in (metrics.get("painpoints_brand_organic") or [])}
        pp_rows = []
        for p in pp_all[:10]:
            q = (p.get("sample_quotes") or [{}])[0]
            q_str = f"「{q.get('text', '')[:42]}」({q.get('author', '')} 👍{q.get('likes', 0)} [{q.get('evidence_code', '')}])" if q else "—"
            pp_rows.append([p["category"], str(p["mentions"]), str(org_map.get(p["category"], 0)), f"{p['neg_share_pct']}%", q_str])
        _add_styled_table(doc, ["痛点议题", "全样本", "自然讨论", "负面占比", "典型原话与溯源"], pp_rows)

    # Chapter 3: Strategy
    _add_heading_styled(doc, "三、用户画像、SWOT、竞品对标与差异化策略", level=1)
    for p in (strategy.get("personas") or []):
        _add_heading_styled(doc, f"{p.get('code', '')}｜{p.get('name', '')}  （证据域：{p.get('source_scope', '')}）", level=2)
        _add_body(doc, p.get("demographics", ""), bold_prefix="人群特征：")
        _add_body(doc, p.get("jtbd", ""), bold_prefix="核心诉求 (JTBD)：")
        _add_body(doc, "；".join(p.get("pain_points", [])), bold_prefix="核心阻力：")
        if p.get("evidence_ids"):
            _add_body(doc, " ".join(f"[{e}]" for e in p["evidence_ids"]), bold_prefix="绑定证据：", color_hex=SIGNAL_BLUE)

    swot = strategy.get("swot") or {}
    if swot:
        _add_heading_styled(doc, "3.2 SWOT 循证矩阵", level=2)
        sw_rows = []
        for key, lbl in (("S", "S 优势"), ("W", "W 劣势"), ("O", "O 机会"), ("T", "T 威胁")):
            for it in (swot.get(key) or []):
                refs = " ".join(f"[{e}]" for e in it.get("evidence_ids", []))
                sw_rows.append([lbl, it.get("title", ""), it.get("detail", ""), refs])
        if sw_rows:
            _add_styled_table(doc, ["维度", "要点", "循证说明", "证据编号"], sw_rows)

    comps = strategy.get("competitors") or []
    if comps:
        _add_heading_styled(doc, "3.3 竞品对标与不可复制壁垒", level=2)
        _add_styled_table(
            doc,
            ["品牌/竞品", "定位与路线", "关键参数", "结构性短板/对比结论", "证据"],
            [[c.get("name", ""), c.get("positioning", ""), c.get("specs", ""), c.get("gap", ""), " ".join(f"[{e}]" for e in c.get("evidence_ids", []))] for c in comps],
        )

    if diff.get("actions"):
        _add_heading_styled(doc, "3.4 差异化营销落地与验收指标", level=2)
        _add_styled_table(
            doc,
            ["渠道/阵地", "核心落地动作", "量化验证指标", "证据"],
            [[a.get("channel", ""), a.get("action", ""), a.get("kpi", ""), " ".join(f"[{e}]" for e in a.get("evidence_ids", []))] for a in diff["actions"]],
        )

    # Appendix
    if include_audit:
        _add_heading_styled(doc, "附录：研究方法论、样本防控评与数据口径说明", level=1)
        _add_body(
            doc,
            "本附录由系统自动归档，透明披露数据源控评检测、Python 情感分析可复现参数、高赞人工复核轨迹与分析记录，确保每一项商业结论均可审计、可复盘。",
            color_hex=INK_MUTED,
        )
        if bundle["comment_sources"]:
            _add_styled_table(
                doc,
                ["评论来源文件", "平台", "样本层", "有效数", "短句率", "控评体检"],
                [
                    [s["name"][:32], s["platform"], s["sample_group"], str(s["valid_count"]), f"{s['short_reply_pct']}%", "疑似控评(已隔离)" if s["promo_warning"] else "正常"]
                    for s in bundle["comment_sources"]
                ],
            )
        if bundle["reviewed_comments"]:
            _add_heading_styled(doc, "A.2 高赞/争议评论人工复核清单", level=2)
            _add_styled_table(
                doc,
                ["编号", "作者", "点赞", "评论内容", "标签", "复核方式"],
                [[rv["evidence_code"], rv["author"][:16], str(rv["likes"]), rv["text"][:48], rv["final_label"], rv.get("human_note") or rv.get("method")] for rv in bundle["reviewed_comments"][:12]],
            )

    docx_path = work_dir / f"{safe_name}_调研报告.docx"
    doc.save(str(docx_path))
    return docx_path, f"{safe_name}_调研报告.docx"
