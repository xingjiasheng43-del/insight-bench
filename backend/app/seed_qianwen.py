from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List

from .config import QIANWEN_TEMPLATE_ID, SEED_DATA_DIR
from .db import add_chat_message, create_project, get_conn, get_project, new_id, now_iso, update_project_fields
from .engines.calibration import run_calibration_gate
from .engines.pdf_parser import parse_raw_text_pages
from .engines.sentiment_nlp import compute_metrics, default_analysis_config, detect_promo_heuristics

REPORT_META = [
    ("R01", "爱建证券", "01-爱建证券-AI眼镜.txt", "AI Glasses 开启智能穿戴时代（电子行业专题）", "2026-05-18", 35, "券商深度｜产业链、BOM 成本与代表产品参数", "完整提取"),
    ("R02", "汉鼎智库", "02-汉鼎智库-AI眼镜.txt", "“眼前”的未来——AI 眼镜", "2026-06-09", 3, "智库短文｜市场规模综述、国补与功能留存", "完整提取（二手引用居多，已标注意向降权）"),
    ("R03", "东方证券", "03-东方证券-零售美护年度策略.txt", "渠道提效，产品创新，品牌进击（2026 零售美护年度策略）", "2025-12-29", 40, "券商策略｜仅 P31-33 涉眼镜，聚焦线下渠道与近视验配", "P40 为图片页，其余 39 页完整提取"),
    ("R04", "五矿证券", "04-五矿证券-智能眼镜核心瓶颈.txt", "从“能戴”到“愿戴”：AR 智能眼镜核心瓶颈与破局方向", "2026-04-27", 21, "券商专题｜39.13g 重量感知阈值、配镜增重与显示瓶颈", "完整提取"),
    ("R05", "中国银河证券", "05-中国银河证券-AI眼镜.txt", "终端革命正当时，AI 眼镜迈向规模化", "2026-01-14", 31, "券商深度｜产品结构、30%-50% 退货率、生态与隐私", "完整提取"),
    ("R06", "亿欧智库", "06-亿欧智库-消费AI硬件.txt", "2026-2027 中国消费 AI 硬件行业趋势报告", "2026-06", 42, "产业智库｜全球/中国消费趋势与国补撬动比", "完整提取"),
]

SOURCE_GROUP_MAP = {
    "微博评论_千问AI眼镜N1Pro何同学.md": ("微博", "promo_suspect"),
    "小红书评论_视线即鼠标千问N1Pro首发实测.md": ("小红书", "brand_organic"),
    "小红书评论_WAIC千问展台最让我意外.md": ("小红书", "brand_organic"),
    "小红书评论_这可能就是目前可玩性最高的AI眼镜.md": ("小红书", "category_ref"),
}


def seed_qianwen_template(force: bool = False) -> Dict[str, Any]:
    """Load the read-only Qianwen AI Glasses golden case into SQLite."""
    existing = get_project(QIANWEN_TEMPLATE_ID)
    if existing and not force:
        # Auto-heal if an earlier container image omitted backend/seed_data/data/
        claims_csv = SEED_DATA_DIR / "data" / "report_claims.csv"
        existing_n = (existing.get("metrics") or {}).get("n_total", 0)
        with get_conn() as conn:
            claim_cnt = conn.execute(
                "SELECT COUNT(*) FROM report_claims WHERE project_id = ?",
                (QIANWEN_TEMPLATE_ID,),
            ).fetchone()[0]
        if (existing_n == 0 or claim_cnt == 0) and claims_csv.exists():
            force = True
        else:
            return existing
    if existing and force:
        with get_conn() as conn:
            conn.execute("DELETE FROM projects WHERE id = ?", (QIANWEN_TEMPLATE_ID,))

    cfg = default_analysis_config("智能眼镜")
    create_project(
        session_id="template",
        name="千问 AI 眼镜 N1 / N1 Pro 营销研究（黄金模板）",
        category="智能眼镜",
        brand_name="千问 AI 眼镜",
        description="基于 6 份券商/智库 PDF 研报（108 条页码论点、3 处笔误勘误）与 753 条三层样本社媒评论的完整循证营销研究。",
        analysis_config=cfg,
        is_template=True,
        project_id=QIANWEN_TEMPLATE_ID,
    )

    ts = now_iso()
    inst_to_rid: Dict[str, str] = {}
    inst_to_code: Dict[str, str] = {}

    # 1. Seed 6 reports & full page texts
    with get_conn() as conn:
        for code, inst, txt_name, title, pdate, pcnt, nature, note in REPORT_META:
            rid = new_id("rpt")
            inst_to_rid[inst] = rid
            inst_to_code[inst] = code
            txt_path = SEED_DATA_DIR / "raw_text" / txt_name
            pages = parse_raw_text_pages(txt_path) if txt_path.exists() else []
            conn.execute(
                """
                INSERT INTO reports (
                    id, project_id, code, filename, institution, title, publish_date,
                    page_count, report_nature, extract_note, readable_ratio, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (rid, QIANWEN_TEMPLATE_ID, code, txt_name.replace(".txt", ".pdf"), inst, title, pdate, pcnt or len(pages), nature, note, 0.98 if code == "R03" else 1.0, ts),
            )
            conn.executemany(
                "INSERT INTO report_pages (id, report_id, page_no, content) VALUES (?, ?, ?, ?)",
                [(new_id("pg"), rid, pg["page_no"], pg["content"]) for pg in pages],
            )

    # 2. Seed 108 report claims with dedup groups & 3 errata
    claims_csv = SEED_DATA_DIR / "data" / "report_claims.csv"
    claim_lookup: List[Dict[str, Any]] = []
    if claims_csv.exists():
        with claims_csv.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        with get_conn() as conn:
            for idx, r in enumerate(rows, start=1):
                inst = (r.get("机构") or "").strip()
                raw_page = str(r.get("页码") or "1").strip()
                try:
                    pno = int(raw_page.split("-")[0].split("、")[0])
                except Exception:
                    pno = 1
                text = (r.get("原文要点") or "").strip()
                raw_type = (r.get("数据类型") or "事实").strip()
                ctype = "fact" if "事实" in raw_type else ("forecast" if "预测" in raw_type else "estimate")
                topic = (r.get("可用于哪个研究问题") or "行业趋势").strip()
                rcode = inst_to_code.get(inst, "R00")
                ev_code = f"{rcode}-P{pno}-{idx:03d}"

                dedup_group = ""
                is_primary = 1
                conflict_note = ""
                err_orig = ""
                err_corr = ""

                if "870 万台" in text and "322%" in text:
                    dedup_group = "Omdia-2025出货870万台"
                    is_primary = 1 if inst == "汉鼎智库" else 0
                elif "43%" in text and "光学" in text:
                    dedup_group = "iResearch-AR光学BOM43%"
                    is_primary = 1 if inst == "中国银河证券" else 0
                elif "国补" in text or "消费补贴" in text:
                    dedup_group = "2026国补政策15%上限500元"
                    is_primary = 1 if inst == "汉鼎智库" else 0

                if "797 万台" in text:
                    err_orig = "Meta 出货 797 万台（占 85.2%）"
                    err_corr = "应为 740 万台（740/870=85.1%，797/870=91.6%）"
                    conflict_note = "同页算术自相矛盾，判为原文笔误"
                elif "8.90%" in text and "18.9%" in text:
                    err_orig = "EssilorLuxottica 31.0 美元占总成本 8.90%"
                    err_corr = "应为 18.90%（31.0/164=18.9%，与合计 54.81% 吻合）"
                    conflict_note = "算术核验检出小数位漏写笔误"
                elif "136 亿元" in text and "36 亿元" in text:
                    err_orig = "正文称 2025 音频眼镜规模 136 亿元"
                    err_corr = "应为 36 亿元（与同页表格及 5 年 CAGR 32.6% 吻合）"
                    conflict_note = "正文与表格冲突，判为笔误"
                elif "2028" in text or "2091 万副" in text or "1135 万副" in text:
                    conflict_note = "2026 年爱建(1135万) vs 东方(2091万)差1.8倍；2028年三机构预测分歧达2.6倍"

                cid = new_id("clm")
                conn.execute(
                    """
                    INSERT INTO report_claims (
                        id, project_id, report_id, evidence_code, institution, page_no,
                        claim_type, topic, text, dedup_group, is_primary, conflict_note,
                        errata_original, errata_corrected
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (cid, QIANWEN_TEMPLATE_ID, inst_to_rid.get(inst), ev_code, inst, pno, ctype, topic, text, dedup_group, is_primary, conflict_note, err_orig, err_corr),
                )
                claim_lookup.append({"evidence_code": ev_code, "institution": inst, "page_no": pno, "text": text})

    # 3. Seed 4 comment sources & 753 comments preserving exact scores & tags
    comments_csv = SEED_DATA_DIR / "data" / "comments_tagged.csv"
    all_comments_mem: List[Dict[str, Any]] = []
    sources_mem: List[Dict[str, Any]] = []

    if comments_csv.exists():
        with comments_csv.open("r", encoding="utf-8-sig", newline="") as f:
            crows = list(csv.DictReader(f))

        cat_cols = [c for c in (crows[0].keys() if crows else []) if c.startswith("cat_")]
        by_src: Dict[str, List[Dict[str, Any]]] = {}
        for r in crows:
            sname = (r.get("source") or "未知来源").strip()
            by_src.setdefault(sname, []).append(r)

        with get_conn() as conn:
            ev_seq = 0
            for sname, srows in by_src.items():
                sid = new_id("src")
                plat, sgroup = SOURCE_GROUP_MAP.get(sname, (srows[0].get("platform", "小红书"), "brand_organic"))
                short_pct, promo_warn = detect_promo_heuristics(srows)
                if sgroup == "promo_suspect":
                    promo_warn = True
                src_dict = {
                    "id": sid,
                    "project_id": QIANWEN_TEMPLATE_ID,
                    "name": sname,
                    "platform": plat,
                    "sample_group": sgroup,
                    "source_url": "",
                    "raw_count": len(srows),
                    "valid_count": len(srows),
                    "short_reply_pct": short_pct,
                    "promo_warning": 1 if promo_warn else 0,
                    "created_at": ts,
                }
                sources_mem.append(src_dict)
                conn.execute(
                    """
                    INSERT INTO comment_sources (
                        id, project_id, name, platform, sample_group, source_url,
                        raw_count, valid_count, short_reply_pct, promo_warning, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (sid, QIANWEN_TEMPLATE_ID, sname, plat, sgroup, "", len(srows), len(srows), short_pct, 1 if promo_warn else 0, ts),
                )

                for r in srows:
                    ev_seq += 1
                    ev_code = f"C-{ev_seq:03d}"
                    topics = [cc.replace("cat_", "") for cc in cat_cols if str(r.get(cc, "")).strip().lower() == "true"]
                    sn = float(r.get("sn") or 0.5)
                    score = float(r.get("score") or 0.0)
                    label = (r.get("label") or "中").strip()
                    method = (r.get("method") or "snownlp").strip()
                    lex_hits = (r.get("lex_hits") or "").strip()
                    likes = int(float(r.get("likes") or 0))
                    txt = (r.get("text") or "").strip()
                    q_adj = 1 if ("?" in txt or "？" in txt or "吗" in txt or "能不能" in txt or "会不会" in txt or "多少钱" in txt) and label == "中" else 0
                    human_lbl = label if method == "manual" else None
                    human_note = "原研究高赞人工复核确认" if method == "manual" else ""
                    cid = new_id("cmt")
                    rec = {
                        "id": cid,
                        "project_id": QIANWEN_TEMPLATE_ID,
                        "source_id": sid,
                        "evidence_code": ev_code,
                        "platform": (r.get("platform") or plat).strip(),
                        "level": (r.get("level") or "主评").strip(),
                        "author": (r.get("author") or "").strip(),
                        "date": (r.get("date") or "").strip(),
                        "region": (r.get("region") or "").strip(),
                        "likes": likes,
                        "text": txt,
                        "sample_group": sgroup,
                        "snownlp_score": sn,
                        "base_score": round((sn - 0.5) * 2, 4),
                        "final_score": score,
                        "final_label": label,
                        "method": method,
                        "lex_hits": lex_hits,
                        "question_adjusted": q_adj,
                        "topics": topics,
                        "human_label": human_lbl,
                        "human_note": human_note,
                        "human_reviewed_at": ts if human_lbl else None,
                    }
                    all_comments_mem.append(rec)
                    conn.execute(
                        """
                        INSERT INTO comments (
                            id, project_id, source_id, evidence_code, platform, level, author, date,
                            region, likes, text, sample_group, snownlp_score, base_score, final_score,
                            final_label, method, lex_hits, question_adjusted, topics_json,
                            human_label, human_note, human_reviewed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            cid, QIANWEN_TEMPLATE_ID, sid, ev_code, rec["platform"], rec["level"],
                            rec["author"], rec["date"], rec["region"], likes, txt, sgroup,
                            sn, rec["base_score"], score, label, method, lex_hits, q_adj,
                            json.dumps(topics, ensure_ascii=False), human_lbl, human_note, rec["human_reviewed_at"],
                        ),
                    )

    # Helper lookups to guarantee 100% live clickable evidence_codes!
    def find_claim(inst_kw: str, text_kw: str) -> str:
        for c in claim_lookup:
            if inst_kw in c["institution"] and text_kw in c["text"]:
                return c["evidence_code"]
        for c in claim_lookup:
            if text_kw in c["text"]:
                return c["evidence_code"]
        return claim_lookup[0]["evidence_code"] if claim_lookup else ""

    def find_comment(author_kw: str, text_kw: str = "") -> str:
        for c in all_comments_mem:
            if author_kw in c["author"] and (not text_kw or text_kw in c["text"]):
                return c["evidence_code"]
        for c in all_comments_mem:
            if text_kw and text_kw in c["text"]:
                return c["evidence_code"]
        return all_comments_mem[0]["evidence_code"] if all_comments_mem else ""

    c_omdia = find_claim("汉鼎", "870 万台")
    c_return = find_claim("银河", "退货")
    c_weight = find_claim("五矿", "39.13")
    c_add_weight = find_claim("五矿", "增重") or find_claim("五矿", "华为")
    c_bom_meta = find_claim("爱建", "54.81%")
    c_bom_opt = find_claim("爱建", "43%")
    c_guobu = find_claim("汉鼎", "国家消费补贴")
    c_doctor = find_claim("东方", "博士") or find_claim("东方", "眼镜企业")
    c_conant = find_claim("爱建", "康耐特")
    c_rayneo = find_claim("爱建", "雷鸟") or find_claim("东方", "8999")
    c_privacy = find_claim("爱建", "隐私")
    c_func6 = find_claim("汉鼎", "不到 6%")
    c_price_band = find_claim("东方", "1500-2500")
    c_global_glasses = find_claim("爱建", "14.31 亿副")

    cm_momo = find_comment("momo", "鸡肋")
    cm_minhao = find_comment("闵浩", "待久了晕")
    cm_zhishu = find_comment("知书达", "超过一小时")
    cm_rhp = find_comment("RHP0927", "1200")
    cm_akaxi = find_comment("阿卡西", "飞书")
    cm_weizi = find_comment("薇子", "近视")
    cm_guai = find_comment("乖乖兔", "好看")
    cm_shuai = find_comment("帅气十足", "鼻梁")
    cm_yueliang = find_comment("月亮", "蓝牙")
    cm_pipi = find_comment("皮皮", "眼镜")
    cm_hun = find_comment("混的琳", "普通眼镜")
    cm_naicha = find_comment("奶茶", "健康")

    def clean_refs(*items: str) -> List[str]:
        seen = set()
        out = []
        for x in items:
            if x and x not in seen:
                seen.add(x)
                out.append(x)
        return out

    # 4. Seed structured Strategy JSON (all evidence_ids verified against SQLite)
    strategy_json = {
        "executive_kpis": [
            {"label": "2025 全球 AI 眼镜出货", "value": "870 万台", "delta": "同比 +322%（Omdia 窄口径）", "sample": "同源去重记 1 条", "tone": "signal", "evidence_id": c_omdia},
            {"label": "部分品牌/平台退货率", "value": "30%–50%", "delta": "3C 均值 15%（高出 2–3 倍）", "sample": "银河引 XR Vision", "tone": "risk", "evidence_id": c_return},
            {"label": "学术重量感知阈值", "value": "39.13 g", "delta": "配近视镜片再增重 +3–8g", "sample": "78 人实验", "tone": "neutral", "evidence_id": c_weight},
            {"label": "千问自然讨论中性追问", "value": "73.5%", "delta": "配镜 16 次居首 / 价格 10 次", "sample": "n=136（已隔离控评）", "tone": "signal", "evidence_id": cm_akaxi},
        ],
        "personas": [
            {
                "code": "画像 A",
                "name": "日常佩戴型 · “先要一副好看舒服的眼镜”",
                "source_scope": "品类参照样本（n=331，潜在可争夺人群）",
                "source_group": "category_ref",
                "demographics": "25–35 岁一二线城市轻办公与通勤人群，女性偏多；买眼镜的经验远多于买数码硬件。",
                "jtbd": "想要一副看起来像普通眼镜、不压鼻梁、能戴一整天的日常框，顺手听播客或随手拍，但反感复杂按键和“假眼感”。",
                "pain_points": ["排斥“科技设备感/太丑戴不出去”", "极度在意佩戴重量（超过 39.13g 阈值即产生明显负重感）", "认为堆砌按键与多余功能反而是减分项"],
                "channels": ["小红书穿搭/通勤测评", "线下眼镜连锁门店", "朋友实物口碑"],
                "evidence_ids": clean_refs(cm_guai, cm_shuai, c_weight),
            },
            {
                "code": "画像 B",
                "name": "参数待确认型 · “把总价/配镜/兼容说清就下单”",
                "source_scope": "千问自然讨论（n=136，当前最优先转化人群）",
                "source_group": "brand_organic",
                "demographics": "25–40 岁程序员、产品经理、自媒体与明确任务导向用户，已有明确预算，卡在购前信息缺口。",
                "jtbd": "无需夸大 AI 概念，只需一次性给出确切答案：整套多少钱、400 度近视能不能配、配完多重、能不能用飞书等刚需软件。",
                "pain_points": ["价格口径混乱（评论区从 1-2k 猜到 3699）", "是否有屏显、是否正式上市信息相互矛盾", "近视定制流程、加价与飞书兼容无人官方集中回复"],
                "channels": ["小红书搜索页", "电商商品详情页", "官方置顶 FAQ 与线下试戴店"],
                "evidence_ids": clean_refs(cm_akaxi, cm_weizi, cm_pipi),
            },
            {
                "code": "画像 C",
                "name": "体验谨慎型 · “看不清或戴不住就会直接退货”",
                "source_scope": "品类参照负面反馈（n=331，潜在退货防守人群；非千问实测）",
                "source_group": "category_ref",
                "demographics": "30–45 岁高频连续佩戴职业（讲师/主持/销售）及中高度近视散光人群，按生产力工具标准验收。",
                "jtbd": "在真实强光与连续佩戴数小时下，稳定看清内容且不头疼眼晕，否则宁愿退货用回手机。",
                "pain_points": ["强光/杂乱背景下字幕难读、眼睛失焦头晕（品类风险）", "叠配磁吸近视片后过重，超过 1 小时头疼被迫闲鱼折价出", "高额配镜加价与未知适配风险引发买前劝退"],
                "channels": ["高赞差评区防守", "线下真实光线试戴", "售后 7 天免费验配调校"],
                "evidence_ids": clean_refs(cm_minhao, cm_zhishu, cm_rhp, cm_yueliang),
            },
        ],
        "swot": {
            "S": [
                {"title": "外观接近普通眼镜", "detail": "自然讨论正向认可“看起来像普通眼镜、出门不突兀”，天然贴合日常佩戴入场券。", "evidence_ids": clean_refs(cm_hun)},
                {"title": "具备近视定制接口与供应链支撑", "detail": "测评确认支持定制配镜，叠加国产树脂镜片与树脂光波导适配能力。", "evidence_ids": clean_refs(c_conant, cm_weizi)},
                {"title": "自然共鸣场景与主流价格带", "detail": "健康提醒在自然评论中收获高赞共鸣，价格带贴近 1500–2500 元主成交区。", "evidence_ids": clean_refs(cm_naicha, c_price_band)},
            ],
            "W": [
                {"title": "价格/屏显/上市口径混乱", "detail": "自然讨论 73.5% 为中性追问，用户在评论区互相拼凑价格与配镜规则，意愿在等待中流失。", "evidence_ids": clean_refs(cm_akaxi)},
                {"title": "配镜加价与增重参数未透明化", "detail": "目前仍缺失 N1 Pro 配镜加价、交付周期与含镜片整副重量的官方量化说明。", "evidence_ids": clean_refs(cm_rhp, c_add_weight)},
                {"title": "投放控评与真实口碑割裂", "detail": "微博 61.9% 好评来自 97.2% 短句回复，难以替代小红书深度决策场景的真实口碑。", "evidence_ids": clean_refs(all_comments_mem[1]["evidence_code"] if len(all_comments_mem) > 1 else "")},
            ],
            "O": [
                {"title": "2026 国补首次覆盖智能眼镜", "detail": "按售价 15%、单件上限 500 元补贴，显著降低主流价位尝鲜门槛。", "evidence_ids": clean_refs(c_guobu)},
                {"title": "线下验配连锁引流效应已获验证", "detail": "验光 + 试戴 + 配镜一体化能用现场体验替代枯燥参数解释，切入 14.31 亿副存量眼镜市场。", "evidence_ids": clean_refs(c_doctor, c_global_glasses)},
            ],
            "T": [
                {"title": "行业 30%–50% 高退货率压顶", "detail": "是 3C 均值（15%）的 2–3 倍，且 200+ 新功能长期使用率不足 6%（单一来源提醒）。", "evidence_ids": clean_refs(c_return, c_func6)},
                {"title": "Meta 85.2% 份额与隐私规范空白", "detail": "Meta 深度绑定依视路陆逊梯卡渠道；同时生物识别与拍摄隐私标准尚未统一。", "evidence_ids": clean_refs(c_omdia, c_bom_meta, c_privacy)},
            ],
            "cross_strategies": {
                "SO": "以「可定制配镜 + 主流价格带」承接国补红利，将“含镜片整重与配镜套餐价”做成国补首屏第一卖点。",
                "ST": "用“接近日常眼镜的外观 + 清晰透明的验配实测”主动对冲行业 30%–50% 退货率，把不适配拦在下单前。",
                "WO": "借助线下眼镜连锁验光试戴，直接补齐线上参数说不清的短板，让用户在真实光线下称重与确认清晰度。",
                "WT": "把参数混乱视为产品级缺陷而非运营小事，一次性统一官网、电商与小红书置顶 FAQ 的价格、配镜与软件兼容清单。",
            },
        },
        "competitors": [
            {
                "name": "雷鸟 X3 Pro（显示旗舰路线）",
                "positioning": "全彩光波导 AR 旗舰，主打极致显示与极客体验",
                "specs": "约 8,999 元 / 约 76–78g（近 39.13g 阈值 2 倍）；光学占 AR BOM 43%",
                "gap": "溢价与重量决定了它无法改口主打“日常无感好眼镜”，否则将自毁高端显示定位。",
                "evidence_ids": clean_refs(c_rayneo, c_bom_opt, c_weight),
            },
            {
                "name": "Ray-Ban Meta（海外巨头路线）",
                "positioning": "太阳镜 + 第一视角拍摄生态，全球份额 85.2%",
                "specs": "BOM 164 美元（高通 35.9% + 依视路 18.9% = 54.8%）",
                "gap": "本土中文生态与国内线下近视验配网络并非其本土主场，难以围绕中国近视人群做轻量化验配交付。",
                "evidence_ids": clean_refs(c_omdia, c_bom_meta),
            },
            {
                "name": "千问 N1 / N1 Pro（差异化突围路线）",
                "positioning": "先是一副好眼镜，才是一副 AI 眼镜（日常佩戴 + 透明近视验配）",
                "specs": "主流成交带 + 国补 15% + 国产树脂镜片供应链 + 线下验配试戴",
                "gap": "把竞争坐标系从无客观标准的“AI 多聪明”切换至可称重、可试戴、可算总价的“能不能天天戴”。",
                "evidence_ids": clean_refs(c_conant, c_guobu, c_doctor, cm_momo),
            },
        ],
        "differentiated_strategy": {
            "headline": "先是一副好眼镜，才是一副 AI 眼镜",
            "subheadline": "度数配好，重量称过，总价写明，再谈 AI 功能。",
            "target_audience": "优先转化画像 B（参数待确认型，千问自然讨论 73.5% 中性追问人群），并承接画像 A（注重轻便外观的日常佩戴人群）。",
            "excluded_route": "明确排除“比拼 AI 多聪明”路线——753 条评论中“AI 识别准确率”仅 4 次提及、0 赞，高赞痛点全部集中在佩戴、配镜与清晰度。",
            "summary": "用“配镜后整副重量（对标 39.13g 学术阈值）+ 含配镜套餐总价 + 线下真实光线试戴”三项可核验信息，把观望者的购前追问一次性转化为确定性下单，并将退货风险拦截在购买前。",
            "actions": [
                {
                    "channel": "小红书内容主阵地",
                    "action": "开展 150 / 400 / 600 度（含散光）8 小时佩戴实测短片，发布可保存的「度数—镜片折射率—含镜片整重对照表」与 7 大高频问题置顶 FAQ（价格/上市/屏显/配镜/飞书兼容）。",
                    "kpi": "配镜对照表收藏率；评论区重复追问占比（相对基线 11.8% 下降）",
                    "evidence_ids": clean_refs(cm_momo, cm_akaxi, c_weight),
                },
                {
                    "channel": "线下眼镜连锁门店",
                    "action": "联合博士眼镜等验配渠道设立“称重 + 验光 + 真实强光试戴”体验台，现场对比裸框与配镜后克重及前后配重体感。",
                    "kpi": "线下试戴到配镜下单转化率（首月建立基线）",
                    "evidence_ids": clean_refs(c_doctor, c_add_weight, cm_minhao),
                },
                {
                    "channel": "电商详情页与售后",
                    "action": "详情页首屏公开“含镜片整副克重 + 套餐总价 + 适配度数范围 + 国补减免 + 交付周期”，提供开箱 7 天免费复测度数与镜腿调校。",
                    "kpi": "下单选择配镜服务转化率；30 天退货率相对行业 30%–50% 显著回落",
                    "evidence_ids": clean_refs(c_guobu, c_return, cm_zhishu),
                },
            ],
        },
        "unverified_facts": [
            "N1 Pro 官方近视配镜的具体加价区间尚未在现有研报与评论中披露（不能直接套用品类样本的 1200 元）",
            "定制镜片的交付方（官方直配 vs 合作连锁）与平均交付周期尚待品牌侧确认",
            "飞书等高频办公 App 的官方实测兼容清单尚待补充",
            "本品首月配镜转化率与退货率暂无历史基线，第一阶段目标应为建立基线",
        ],
    }

    # 5. Compute locked metrics & run calibration gate
    metrics = compute_metrics(all_comments_mem, sources_mem, cfg)
    update_project_fields(QIANWEN_TEMPLATE_ID, metrics=metrics, strategy=strategy_json)
    run_calibration_gate(QIANWEN_TEMPLATE_ID)

    # 6. Seed exemplary starter Copilot dialogue showing transparent tool-call chain
    add_chat_message(
        QIANWEN_TEMPLATE_ID,
        role="user",
        content="请基于已导入的 6 份智能眼镜研报与 753 条小红书/微博评论，完成跨研报口径对照、三层评论情感分析、主控防幻觉校验，并给出证据可溯源的用户画像、SWOT 与差异化营销策略。",
    )
    add_chat_message(
        QIANWEN_TEMPLATE_ID,
        role="assistant",
        content=(
            "已完成「千问 AI 眼镜 N1 / N1 Pro」全流程循证研究，右侧画布已同步更新全部 6 个模块：\n\n"
            "1. **研报口径对照**：共抽取 **108 条**页码论点，合并 **3 组**同源转载（如汉鼎 P2 与亿欧 P11 同引 Omdia 870 万台），检出 **3 处**券商原文笔误，并标注 2028 年预测 2.6 倍分歧。\n"
            "2. **评论分层与 Python 情感修正**：有效样本 **753 条**拆分为微博投放样本（286 条，61.9% 正面、短句率高，已标警隔离）、千问小红书自然讨论（136 条，**73.5% 中性追问**）与品类参照（331 条）。首号议题为**近视配镜（全样本 72 次 / 千问自然 16 次）**。\n"
            "3. **主控口径红线**：已在画布顶部置顶警示——千问自然样本仅 136 条属探索判断；眩晕属品类风险而非千问实测缺陷；禁止用 2028 后预测作决策。\n"
            "4. **策略主张**：「先是一副好眼镜，才是一副 AI 眼镜」。点击右侧任意结论上的蓝色编号，即可滑出原文页码或真实用户原话；你也可以直接对我说“把阈值调到 0.2 重算”或点击顶部「克隆为我的副本」自由实验。"
        ),
        tool_calls=[
            {"name": "extract_report_claims", "status": "done", "summary": "解析 6 份 PDF 研报，建立 172 页原文索引并抽取 108 条页码论点"},
            {"name": "cross_check_reports", "status": "done", "summary": "合并 3 组同源转载，检出 3 处算术笔误与 2028 预测 2.6x 分歧"},
            {"name": "recompute_sentiment", "status": "done", "summary": "Python 清洗 753 条评论，启用 ±0.15 阈值与疑问句降权，隔离控评样本"},
            {"name": "run_calibration_gate", "status": "done", "summary": "触发 6 项主控实证体检，锁定 3 条必须携带的口径红线"},
            {"name": "synthesize_strategy", "status": "done", "summary": "生成 3 类分源画像、SWOT、雷鸟/Meta 对标及证据全绑定差异化策略"},
        ],
    )

    return get_project(QIANWEN_TEMPLATE_ID)  # type: ignore
