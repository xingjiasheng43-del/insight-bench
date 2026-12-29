from __future__ import annotations

import csv
import io
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from snownlp import SnowNLP

# Default lexicons (editable per project in UI & via Copilot)
DEFAULT_POS_LEXICON: Dict[str, float] = {
    "好用": 0.45, "方便": 0.40, "便利": 0.35, "不错": 0.40, "喜欢": 0.40,
    "好看": 0.45, "舒服": 0.45, "贴心": 0.45, "厉害": 0.35, "清晰": 0.35,
    "流畅": 0.35, "丝滑": 0.40, "实用": 0.40, "真香": 0.50, "太香了": 0.50,
    "惊艳": 0.50, "拉满": 0.45, "黑科技": 0.35, "轻便": 0.40, "值": 0.30,
    "推荐": 0.40, "安排": 0.25, "期待": 0.25, "可以": 0.15, "哇塞": 0.35,
    "神器": 0.45, "绝了": 0.45, "满意": 0.45, "通透": 0.35, "温和": 0.35,
    "好喝": 0.45, "回购": 0.45, "闭眼入": 0.45, "不踩雷": 0.40, "清爽": 0.35,
}

DEFAULT_NEG_LEXICON: Dict[str, float] = {
    "太重": -0.55, "贼重": -0.60, "超重": -0.55, "压鼻梁": -0.50, "头晕": -0.55,
    "晕": -0.40, "头疼": -0.55, "头痛": -0.55, "模糊": -0.45, "看不清": -0.50,
    "退了": -0.65, "退货": -0.55, "避雷": -0.65, "鸡肋": -0.55, "智商税": -0.70,
    "垃圾": -0.70, "失望": -0.55, "太丑": -0.50, "丑": -0.35, "太贵": -0.45,
    "贵": -0.25, "坑": -0.50, "难受": -0.50, "断连": -0.55, "卡顿": -0.50,
    "发热": -0.40, "烫": -0.40, "没电": -0.40, "续航差": -0.55, "翻车": -0.60,
    "难用": -0.55, "广子": -0.45, "广告": -0.30, "糊弄": -0.55, "差劲": -0.60,
    "刺痛": -0.55, "过敏": -0.60, "闷痘": -0.55, "难喝": -0.55, "太甜": -0.35,
    "假滑": -0.45, "拔干": -0.45, "踩雷": -0.60, "亏了": -0.45, "不行": -0.45,
}

CATEGORY_TOPIC_PRESETS: Dict[str, Dict[str, List[str]]] = {
    "智能眼镜": {
        "近视配镜": ["近视", "配镜", "度数", "镜片", "散光", "验光", "老花", "屈光", "磁吸镜片", "定制镜片"],
        "显示清晰度": ["显示", "字幕", "清晰", "像素", "屏", "绿光", "光波导", "强光", "看不清", "对焦", "亮度", "模糊"],
        "佩戴舒适与重量": ["重", "轻", "重量", "压鼻", "鼻梁", "压耳", "戴久", "舒适", "舒服", "夹头", "克"],
        "价格敏感": ["价格", "多少钱", "多钱", "贵", "便宜", "预算", "国补", "加价", "性价比", "块", "元"],
        "眩晕与视觉疲劳": ["晕", "头晕", "眩晕", "头疼", "头痛", "疲劳", "眼花", "目眩", "累眼"],
        "App生态与兼容": ["飞书", "微信", "软件", "app", "APP", "兼容", "联网", "导航", "高德", "支付", "翻译", "生态"],
        "隐私与偷拍顾虑": ["隐私", "偷拍", "作弊", "考场", "指示灯", "录像", "合规"],
        "功能实用性存疑": ["鸡肋", "实用", "用不上", "过度产品", "过渡产品", "堆叠", "杀手级", "必要", "场景"],
        "续航与发热": ["续航", "电量", "没电", "充电", "发热", "发烫", "电池", "分钟"],
        "AI识别准确率": ["识别", "准确率", "胡说", "装死", "误触", "灵敏", "语音识别", "AI"],
        "售后品控": ["退货", "退了", "售后", "断连", "品控", "质保", "维修", "坏了", "闲鱼"],
        "社交尴尬感": ["丑", "好看", "突兀", "外观", "假眼", "戴出去", "颜值", "普通眼镜"],
        "音质与通话": ["音质", "通话", "漏音", "听歌", "播客", "接电话", "降噪", "人声"],
    },
    "美妆护肤": {
        "敏感肌与温和度": ["敏感肌", "刺激", "刺痛", "泛红", "过敏", "温和", "烂脸", "屏障", "不刺激"],
        "肤感与质地": ["油腻", "黏腻", "清爽", "吸收", "搓泥", "厚重", "轻薄", "假滑", "拔干", "水润"],
        "功效与见效": ["美白", "抗老", "淡纹", "祛痘", "闭口", "保湿", "补水", "提亮", "没效果", "有用"],
        "价格与性价比": ["贵", "便宜", "性价比", "平替", "毫升", "小样", "活动", "多少钱", "预算"],
        "成分与安全": ["成分", "酒精", "香精", "防腐剂", "烟酰胺", "视黄醇", "A醇", "孕妇", "致痘"],
        "包装与品控": ["漏液", "泵头", "包装", "正品", "真假", "日期", "变质", "味道", "香味"],
        "妆效与持妆": ["卡粉", "暗沉", "脱妆", "斑驳", "服帖", "遮瑕", "持妆", "氧化", "色号"],
    },
    "新式茶饮": {
        "甜度与口感": ["太甜", "不甜", "少糖", "腻", "清爽", "顺滑", "茶味", "奶味", "好喝", "难喝", "苦涩"],
        "配料与真材实料": ["小料", "珍珠", "奶盖", "鲜奶", "植脂末", "香精", "水果", "新鲜", "料足"],
        "价格与优惠": ["贵", "便宜", "涨价", "券", "团购", "性价比", "多少钱", "块"],
        "出餐与配送体验": ["排队", "慢", "洒了", "化了", "融化", "打包", "态度", "等了"],
        "健康与热量负担": ["热量", "长胖", "减脂", "失眠", "睡不着", "拉肚子", "反胃", "卡路里", "轻负担"],
        "联名与周边包装": ["联名", "周边", "杯子", "徽章", "好看", "袋子", "打卡", "包装"],
    },
    "3C数码": {
        "性能与流畅度": ["性能", "卡顿", "流畅", "芯片", "跑分", "掉帧", "内存", "响应"],
        "续航与发热": ["续航", "电池", "充电", "快充", "发热", "发烫", "掉电"],
        "屏幕与显示": ["屏幕", "刷新率", "护眼", "频闪", "亮度", "清晰", "色彩"],
        "价格与性价比": ["价格", "贵", "性价比", "国补", "降价", "背刺", "多少钱", "预算"],
        "外观与手感": ["重量", "轻薄", "手感", "颜值", "做工", "质感", "太重", "厚"],
        "系统与生态兼容": ["系统", "bug", "生态", "互联", "广告", "兼容", "更新"],
        "品控与售后": ["售后", "退货", "翻车", "品控", "保修", "换货", "坏了"],
    },
}

QUESTION_PATTERNS = re.compile(
    r"([？?]|吗\s*$|么\s*$|呢\s*$|呀\s*$|啊\s*$|能不能|会不会|可不可以|有没有|多少钱|多钱|怎么配|能配|能装|能用|求问|请问|啥时候|什么时候|哪个好|怎么样|靠谱吗)"
)


def default_analysis_config(category: str = "智能眼镜") -> Dict[str, Any]:
    topics = CATEGORY_TOPIC_PRESETS.get(category)
    if not topics:
        for k, v in CATEGORY_TOPIC_PRESETS.items():
            if k in category or category in k:
                topics = v
                break
    if not topics:
        topics = CATEGORY_TOPIC_PRESETS["3C数码"]
    return {
        "threshold": 0.15,
        "question_deweight": True,
        "question_factor": 0.35,
        "exclude_promo": False,
        "pos_lexicon": dict(DEFAULT_POS_LEXICON),
        "neg_lexicon": dict(DEFAULT_NEG_LEXICON),
        "topic_lexicon": {k: list(v) for k, v in topics.items()},
    }


def score_single_comment(
    text: str,
    config: Dict[str, Any],
    cached_snownlp: Optional[float] = None,
    human_label: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute white-box sentiment score, question adjustment, and multi-label topics."""
    clean = (text or "").strip()
    if cached_snownlp is not None:
        sn = float(cached_snownlp)
    else:
        try:
            sn = float(SnowNLP(clean).sentiments) if clean else 0.5
        except Exception:
            sn = 0.5

    base_score = round((sn - 0.5) * 2.0, 4)

    pos_lex: Dict[str, float] = config.get("pos_lexicon") or DEFAULT_POS_LEXICON
    neg_lex: Dict[str, float] = config.get("neg_lexicon") or DEFAULT_NEG_LEXICON
    lex_hits: List[str] = []
    lex_delta = 0.0

    for w, weight in pos_lex.items():
        if w and w in clean:
            lex_hits.append(w)
            lex_delta += float(weight)
    for w, weight in neg_lex.items():
        if w and w in clean:
            lex_hits.append(w)
            lex_delta += float(weight)  # negative float

    if lex_hits:
        # Blend SnowNLP base score and bounded lexicon signal
        blended = 0.45 * base_score + 0.55 * max(-1.0, min(1.0, lex_delta))
        method = "lexicon+snownlp"
    else:
        blended = base_score
        method = "snownlp"

    # Question de-weighting: prevent pre-purchase inquiries from being flagged as negative complaints
    question_adjusted = False
    if config.get("question_deweight", True) and QUESTION_PATTERNS.search(clean):
        # Strong negative/emotional inquiries (not explicit post-purchase returns) get dampened toward neutral
        strong_complaint = any(k in clean for k in ("退了", "退货", "避雷", "智商税", "垃圾", "差得没法看"))
        if not strong_complaint:
            factor = float(config.get("question_factor", 0.35))
            blended = blended * factor
            question_adjusted = True
            method = f"{method}+q_deweight"

    final_score = round(max(-1.0, min(1.0, blended)), 4)
    threshold = float(config.get("threshold", 0.15))
    if final_score >= threshold:
        label = "正"
    elif final_score <= -threshold:
        label = "负"
    else:
        label = "中"

    if human_label in ("正", "中", "负"):
        label = human_label
        method = "manual"

    # Multi-label topic extraction
    topic_lex: Dict[str, List[str]] = config.get("topic_lexicon") or {}
    topics: List[str] = []
    lower_clean = clean.lower()
    for tname, kws in topic_lex.items():
        if any(kw.lower() in lower_clean for kw in kws if kw):
            topics.append(tname)

    return {
        "snownlp_score": round(sn, 4),
        "base_score": base_score,
        "final_score": final_score,
        "final_label": label,
        "method": method,
        "lex_hits": "|".join(lex_hits[:8]),
        "question_adjusted": 1 if question_adjusted else 0,
        "topics": topics,
    }


def detect_promo_heuristics(comments: List[Dict[str, Any]]) -> Tuple[float, bool]:
    """Check short-reply ratio (<=10 chars) and extreme like concentration."""
    if not comments:
        return 0.0, False
    replies = [c for c in comments if c.get("level") == "回复"]
    pool = replies if len(replies) >= 15 else comments
    short_cnt = sum(1 for c in pool if len(re.sub(r"\s+", "", c.get("text", ""))) <= 10)
    short_pct = round(short_cnt / len(pool) * 100, 1) if pool else 0.0
    likes_list = [int(c.get("likes", 0) or 0) for c in comments]
    likes_sum = sum(likes_list)
    top1_share = (max(likes_list) / likes_sum * 100) if likes_sum > 0 else 0.0
    warning = (short_pct >= 80.0 and len(comments) >= 15) or (short_pct >= 70.0 and top1_share >= 85.0)
    return short_pct, warning


def _summarize_group(name: str, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {"name": name, "n": 0, "pos": 0, "neg": 0, "neu": 0, "pos_pct": 0.0, "neg_pct": 0.0, "neu_pct": 0.0, "mean": 0.0, "median": 0.0}
    pos = sum(1 for r in rows if r["final_label"] == "正")
    neg = sum(1 for r in rows if r["final_label"] == "负")
    neu = sum(1 for r in rows if r["final_label"] == "中")
    scores = sorted(float(r["final_score"]) for r in rows)
    mean_v = round(sum(scores) / n, 3)
    mid = n // 2
    median_v = round((scores[mid] if n % 2 else (scores[mid - 1] + scores[mid]) / 2), 3)
    return {
        "name": name,
        "n": n,
        "pos": pos,
        "neg": neg,
        "neu": neu,
        "pos_pct": round(pos / n * 100, 1),
        "neg_pct": round(neg / n * 100, 1),
        "neu_pct": round(neu / n * 100, 1),
        "mean": mean_v,
        "median": median_v,
    }


def _compute_painpoints(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    n_rows = len(rows)
    if n_rows == 0:
        return []
    bucket: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        topics = r.get("topics")
        if isinstance(topics, str):
            try:
                topics = json.loads(topics)
            except Exception:
                topics = []
        for t in (topics or []):
            bucket[t].append(r)

    total_mentions = sum(len(v) for v in bucket.values()) or 1
    out: List[Dict[str, Any]] = []
    for cat, items in bucket.items():
        m = len(items)
        likes = sorted(int(x.get("likes", 0) or 0) for x in items)
        neg_m = sum(1 for x in items if x["final_label"] == "负")
        mid = m // 2
        med_likes = likes[mid] if m % 2 else (likes[mid - 1] + likes[mid]) / 2
        top_quotes = sorted(items, key=lambda x: (-int(x.get("likes", 0) or 0), float(x.get("final_score", 0))))[:3]
        out.append(
            {
                "category": cat,
                "mentions": m,
                "share_all_pct": round(m / n_rows * 100, 1),
                "share_of_mentions_pct": round(m / total_mentions * 100, 1),
                "avg_likes": round(sum(likes) / m, 2),
                "median_likes": round(med_likes, 1),
                "max_likes": max(likes),
                "neg_mentions": neg_m,
                "neg_share_pct": round(neg_m / m * 100, 1),
                "sample_quotes": [
                    {
                        "evidence_code": q["evidence_code"],
                        "author": q["author"],
                        "likes": q["likes"],
                        "label": q["final_label"],
                        "sample_group": q["sample_group"],
                        "text": q["text"][:140],
                    }
                    for q in top_quotes
                ],
            }
        )
    out.sort(key=lambda x: (-x["mentions"], -x["max_likes"]))
    return out


def compute_metrics(
    comments: List[Dict[str, Any]],
    sources: List[Dict[str, Any]],
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Build LockedMetricsJSON from scored comments."""
    exclude_promo = bool(config.get("exclude_promo", False))
    active_rows = [c for c in comments if not (exclude_promo and c["sample_group"] == "promo_suspect")]

    source_name_map = {s["id"]: s["name"] for s in sources}
    group_labels = {
        "brand_organic": "品牌自然讨论",
        "promo_suspect": "投放/控评样本",
        "category_ref": "品类参照样本",
    }

    by_group_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_platform_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_source_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for r in comments:
        by_group_map[r["sample_group"]].append(r)
        by_platform_map[r["platform"]].append(r)
        by_source_map[source_name_map.get(r["source_id"], r["source_id"])].append(r)

    by_sample_group = [
        {"group_key": gk, **_summarize_group(group_labels.get(gk, gk), by_group_map[gk])}
        for gk in ("brand_organic", "promo_suspect", "category_ref")
        if by_group_map.get(gk)
    ]
    by_platform = [_summarize_group(p, rows) for p, rows in sorted(by_platform_map.items(), key=lambda kv: -len(kv[1]))]
    by_source = [_summarize_group(sn, rows) for sn, rows in sorted(by_source_map.items(), key=lambda kv: -len(kv[1]))]

    # Histogram: 20 bins from -1.0 to +1.0 (width 0.1)
    bins = [0] * 20
    within_02 = 0
    for r in active_rows:
        sc = float(r["final_score"])
        if abs(sc) <= 0.2:
            within_02 += 1
        idx = min(19, max(0, int(math.floor((sc + 1.0) * 10))))
        bins[idx] += 1
    histogram = [
        {"bin_start": round(-1.0 + i * 0.1, 1), "bin_end": round(-0.9 + i * 0.1, 1), "count": bins[i]}
        for i in range(20)
    ]

    organic_rows = by_group_map.get("brand_organic", [])
    promo_rows = by_group_map.get("promo_suspect", [])
    cat_rows = by_group_map.get("category_ref", [])

    likes_all = [int(r.get("likes", 0) or 0) for r in active_rows]
    question_adj = sum(1 for r in active_rows if r.get("question_adjusted"))
    human_rev = sum(1 for r in comments if r.get("human_label") or r.get("method") == "manual")

    return {
        "n_total": len(comments),
        "n_active": len(active_rows),
        "exclude_promo_active": exclude_promo,
        "threshold": float(config.get("threshold", 0.15)),
        "question_deweight_active": bool(config.get("question_deweight", True)),
        "overall": _summarize_group("当前分析全样本" if not exclude_promo else "剔除控评后样本", active_rows),
        "brand_organic": _summarize_group("品牌自然讨论", organic_rows),
        "promo_suspect": _summarize_group("投放/控评样本", promo_rows),
        "category_ref": _summarize_group("品类参照样本", cat_rows),
        "by_sample_group": by_sample_group,
        "by_platform": by_platform,
        "by_source": by_source,
        "score_histogram": histogram,
        "within_02_pct": round(within_02 / len(active_rows) * 100, 1) if active_rows else 0.0,
        "painpoints_all": _compute_painpoints(active_rows),
        "painpoints_brand_organic": _compute_painpoints(organic_rows),
        "likes_sum": sum(likes_all),
        "top1_likes": max(likes_all) if likes_all else 0,
        "likes_ge50": sum(1 for x in likes_all if x >= 50),
        "question_adjusted_count": question_adj,
        "human_reviewed_count": human_rev,
    }


# ---------- Multi-format Comment Parsers ----------

def parse_uploaded_comments(
    filename: str,
    raw_bytes: bytes,
    default_platform: str = "小红书",
) -> List[Dict[str, Any]]:
    ext = Path(filename).suffix.lower()
    if ext == ".json":
        data = json.loads(raw_bytes.decode("utf-8-sig", errors="ignore"))
        items = data.get("items", data) if isinstance(data, dict) else data
        return _normalize_comment_dicts(items, default_platform=data.get("platform", default_platform) if isinstance(data, dict) else default_platform)
    if ext == ".csv":
        text = raw_bytes.decode("utf-8-sig", errors="ignore")
        reader = csv.DictReader(io.StringIO(text))
        return _normalize_comment_dicts(list(reader), default_platform=default_platform)
    if ext in (".xlsx", ".xls"):
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        headers = [str(h).strip() if h is not None else f"col_{i}" for i, h in enumerate(next(rows_iter, []))]
        dicts = [dict(zip(headers, r)) for r in rows_iter]
        wb.close()
        return _normalize_comment_dicts(dicts, default_platform=default_platform)
    # Markdown or raw text
    text = raw_bytes.decode("utf-8-sig", errors="ignore")
    return parse_pasted_text(text, default_platform=default_platform)


def parse_pasted_text(raw_text: str, default_platform: str = "小红书") -> List[Dict[str, Any]]:
    """Parse Bookmarklet JSON, Xiaohongshu/Weibo Markdown dumps, or raw pasted comment text."""
    stripped = raw_text.strip()
    if not stripped:
        return []

    # 1. Try JSON payload (e.g. copied directly from our Bookmarklet!)
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            obj = json.loads(stripped)
            items = obj.get("items", obj) if isinstance(obj, dict) else obj
            plat = obj.get("platform", default_platform) if isinstance(obj, dict) else default_platform
            if isinstance(items, list) and items:
                return _normalize_comment_dicts(items, default_platform=plat)
        except Exception:
            pass

    # 2. Try structured Markdown comment pattern (e.g. `1. **作者** (👍12): 正文` or `### 作者` / `- **作者**`)
    md_items: List[Dict[str, Any]] = []
    # Pattern A: list items like `- **昵称**（2026-xx | 👍12）：正文` or `1. **昵称** ...`
    pat_bold = re.compile(
        r"^(?:[-*]|\d+\.)\s+\*\*(?P<author>[^*]{1,40})\*\*(?:[^:：\n]{0,60}?)(?:👍\s*(?P<likes>\d+))?[^:：\n]*[:：]\s*(?P<text>.+)$"
    )
    # Pattern B: table rows `| 作者 | ... | 正文 |`
    for line in stripped.splitlines():
        ln = line.strip()
        if not ln or ln.startswith("#") or ln.startswith("---") or ln.startswith(">"):
            continue
        m = pat_bold.match(ln)
        if m:
            md_items.append(
                {
                    "author": m.group("author").strip(),
                    "likes": int(m.group("likes") or 0),
                    "text": m.group("text").strip(),
                    "platform": default_platform,
                    "level": "回复" if ln.startswith("  ") or "回复" in ln[:16] else "主评",
                }
            )
    if len(md_items) >= 3:
        return _dedup_and_clean(md_items)

    # 3. Fallback: line-by-line smart raw text extraction
    noise = {"回复", "赞", "展开更多回复", "收起", "作者", "置顶", "热评", "评论", "分享", "收藏"}
    raw_items: List[Dict[str, Any]] = []
    for idx, line in enumerate(stripped.splitlines(), start=1):
        ln = re.sub(r"^[-*•\d.\s]+", "", line).strip()
        if len(ln) < 2 or ln in noise:
            continue
        if re.fullmatch(r"[\d\-/:.\s]+", ln):
            continue
        # Extract inline author if "昵称：评论内容"
        author = f"用户{idx:03d}"
        text = ln
        if "：" in ln[:22]:
            left, right = ln.split("：", 1)
            if 1 <= len(left.strip()) <= 18 and len(right.strip()) >= 2:
                author, text = left.strip(), right.strip()
        raw_items.append(
            {
                "author": author,
                "text": text,
                "likes": 0,
                "platform": default_platform,
                "level": "主评",
            }
        )
    return _dedup_and_clean(raw_items)


def _normalize_comment_dicts(rows: List[Any], default_platform: str = "小红书") -> List[Dict[str, Any]]:
    text_keys = (
        "text", "content", "评论", "评论内容", "正文", "内容", "comment", "body",
        "笔记评论", "评价内容", "评论正文", "用户评价", "追评", "初评", "弹幕内容", "回复内容", "发言内容",
    )
    author_keys = (
        "author", "user", "nickname", "作者", "昵称", "用户名", "用户",
        "评论人", "用户昵称", "买家昵称", "发表人", "账号名", "评论者",
    )
    likes_keys = (
        "likes", "like_count", "点赞", "点赞数", "赞", "digg_count",
        "获赞数", "点赞量", "有用数", "赞同数", "互动数", "热度",
    )
    plat_keys = ("platform", "平台", "来源平台", "渠道", "来源")
    level_keys = ("level", "层级", "类型", "is_reply", "评论类型")
    date_keys = ("date", "time", "created_at", "日期", "时间", "发布时间", "评论时间")
    region_keys = ("region", "location", "ip", "地区", "IP属地", "属地")

    def pick(d: Dict[str, Any], keys: Tuple[str, ...], fallback: Any = "") -> Any:
        lower_map = {str(k).strip().lower(): v for k, v in d.items() if k is not None}
        for k in keys:
            if k in d and d[k] not in (None, ""):
                return d[k]
            if k.lower() in lower_map and lower_map[k.lower()] not in (None, ""):
                return lower_map[k.lower()]
        return fallback

    out: List[Dict[str, Any]] = []
    for idx, r in enumerate(rows, start=1):
        if not isinstance(r, dict):
            continue
        txt = str(pick(r, text_keys, "")).strip()
        if not txt:
            continue
        raw_likes = pick(r, likes_keys, 0)
        try:
            likes_int = int(float(str(raw_likes).replace(",", "").strip() or 0))
        except Exception:
            likes_int = 0
        raw_level = str(pick(r, level_keys, "主评")).strip()
        level = "回复" if raw_level in ("回复", "reply", "True", "true", "1", "楼中楼") else "主评"
        out.append(
            {
                "author": str(pick(r, author_keys, f"用户{idx:03d}")).strip()[:60],
                "text": txt,
                "likes": max(0, likes_int),
                "platform": str(pick(r, plat_keys, default_platform)).strip() or default_platform,
                "level": level,
                "date": str(pick(r, date_keys, "")).strip()[:30],
                "region": str(pick(r, region_keys, "")).strip()[:30],
            }
        )
    return _dedup_and_clean(out)


def _dedup_and_clean(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    cleaned: List[Dict[str, Any]] = []
    for it in items:
        txt = re.sub(r"\s+", " ", str(it.get("text", ""))).strip()
        # Skip empty or pure punctuation/emoji-less noise
        if not txt or len(re.sub(r"[\W_]+", "", txt)) == 0:
            continue
        key = (it.get("author", ""), txt)
        if key in seen:
            continue
        seen.add(key)
        it["text"] = txt
        cleaned.append(it)
    return cleaned


def detect_platform_hint(source_name: str, items: List[Dict[str, Any]], source_url: str = "", fallback: str = "小红书") -> str:
    """Infer platform automatically from URL, filename, or comment items."""
    haystack = f"{source_url} {source_name}".lower()
    if any(k in haystack for k in ("xiaohongshu", "xhs", "小红书", "新红", "千瓜")):
        return "小红书"
    if any(k in haystack for k in ("weibo", "微博", "热搜")):
        return "微博"
    if any(k in haystack for k in ("douyin", "抖音", "蝉妈妈", "飞瓜")):
        return "抖音"
    if any(k in haystack for k in ("bilibili", "b站", "哔哩")):
        return "B站"
    if any(k in haystack for k in ("zhihu", "知乎")):
        return "知乎"
    if any(k in haystack for k in ("taobao", "tmall", "jd.com", "淘宝", "天猫", "京东", "电商", "商品评价")):
        return "电商评价"
    plats = [str(it.get("platform") or "").strip() for it in items if it.get("platform")]
    if plats:
        top = Counter(plats).most_common(1)[0][0]
        if top:
            return top
    return fallback


def auto_classify_comment_batch(
    source_name: str,
    items: List[Dict[str, Any]],
    brand_name: str = "",
    has_existing_organic: bool = False,
) -> Dict[str, Any]:
    """
    Zero-config sample stratification for Omni-Dropzone:
    automatically classifies an incoming comment batch into
    `promo_suspect`, `brand_organic`, or `category_ref` with an explainable reason.
    """
    n = len(items)
    if n == 0:
        return {"sample_group": "brand_organic", "reason": "默认归入品牌自然讨论", "short_reply_pct": 0.0, "promo_warning": False}

    short_pct, promo_warn = detect_promo_heuristics(items)
    # Also detect repetitive template praise / very short exclamations
    norm_texts = [re.sub(r"[\s！!。,.，~～]+", "", str(it.get("text", ""))) for it in items]
    short_12_pct = round(sum(1 for t in norm_texts if len(t) <= 12) / n * 100, 1)
    freq = Counter(norm_texts)
    dup_ratio = round(sum(c for _, c in freq.items() if c >= 2) / n * 100, 1)
    sname_l = (source_name or "").lower()

    if (
        promo_warn
        or (n >= 15 and short_12_pct >= 78.0)
        or (n >= 15 and dup_ratio >= 30.0)
        or any(k in sname_l for k in ("控评", "水军", "投放", "广子", "达人带货", "热搜首发", "promo"))
    ):
        return {
            "sample_group": "promo_suspect",
            "reason": f"检测到短句/刷屏占比达 {max(short_pct, short_12_pct):.1f}%，疑似控评或集中投放，已自动隔离防稀释",
            "short_reply_pct": short_pct,
            "promo_warning": True,
        }

    # Check if source explicitly signals category / competitor benchmark
    if any(k in sname_l for k in ("横评", "对比", "竞品", "品类", "合集", "大盘", "category")):
        return {
            "sample_group": "category_ref",
            "reason": "来源标题含横向对比/品类参照特征，自动归入品类与竞品参照组",
            "short_reply_pct": short_pct,
            "promo_warning": False,
        }

    # Check brand mention ratio
    brand_tokens = [tok.strip() for tok in re.split(r"[\s/·\-、,，()（）]+", brand_name or "") if len(tok.strip()) >= 2]
    if brand_tokens:
        if any(tok in source_name for tok in brand_tokens):
            return {
                "sample_group": "brand_organic",
                "reason": f"来源标题直接命中目标品牌「{brand_tokens[0]}」，自动归入品牌自然讨论",
                "short_reply_pct": short_pct,
                "promo_warning": False,
            }
        hit_cnt = sum(1 for it in items if any(tok in str(it.get("text", "")) for tok in brand_tokens))
        hit_ratio = hit_cnt / n
        if hit_ratio >= 0.10 or not has_existing_organic:
            return {
                "sample_group": "brand_organic",
                "reason": (
                    f"正文含目标品牌讨论（命中 {hit_cnt} 条）且语料自然，自动归入品牌自然讨论"
                    if hit_cnt > 0
                    else "语料自然度高，作为首批样本自动归入品牌自然讨论（可随时一键调整分组）"
                ),
                "short_reply_pct": short_pct,
                "promo_warning": False,
            }
        return {
            "sample_group": "category_ref",
            "reason": f"正文中未频繁直接提及「{brand_tokens[0]}」，自动归入品类/竞品参照样本",
            "short_reply_pct": short_pct,
            "promo_warning": False,
        }

    return {
        "sample_group": "brand_organic",
        "reason": "语料表达自然，自动归入品牌自然讨论",
        "short_reply_pct": short_pct,
        "promo_warning": False,
    }


def classify_raw_text_kind(filename: str, raw_text: str) -> str:
    """Auto-detect whether a .txt/.md file or pasted text is a structured industry report or social comments."""
    stripped = (raw_text or "").strip()
    if not stripped:
        return "comments"
    if stripped.startswith("{") or stripped.startswith("["):
        return "comments"
    fn = (filename or "").lower()
    if any(k in fn for k in ("研报", "报告", "白皮书", "趋势", "简报", "纪要", "report", "brief")):
        return "report"
    if any(k in fn for k in ("评论", "评价", "留言", "原声", "comment", "review")):
        return "comments"

    lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
    if not lines:
        return "comments"
    # Markdown bold author comments pattern
    bold_comment_lines = sum(1 for ln in lines[:40] if re.match(r"^(?:[-*]|\d+\.)\s+\*\*[^*]{1,35}\*\*", ln))
    if bold_comment_lines >= 3:
        return "comments"
    colon_author_lines = sum(1 for ln in lines[:40] if "：" in ln[:20] and not ln.startswith("#"))
    if len(lines) >= 4 and colon_author_lines / min(len(lines), 40) >= 0.45:
        return "comments"

    avg_len = sum(len(ln) for ln in lines) / len(lines)
    has_report_markers = bool(re.search(r"(=== P\d+ ===|^##\s+|市场规模|同比增长|CAGR|研究院|证券研究|趋势简报)", stripped, re.MULTILINE))
    if (has_report_markers and avg_len >= 45) or (len(stripped) >= 600 and avg_len >= 95 and len(lines) <= 25):
        return "report"
    return "comments"
