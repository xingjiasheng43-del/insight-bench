from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

import fitz  # PyMuPDF


def parse_pdf_file(pdf_path: Path) -> Dict[str, Any]:
    """Extract page-by-page text with exact 1-based page numbers and readability stats."""
    doc = fitz.open(str(pdf_path))
    pages: List[Dict[str, Any]] = []
    non_empty = 0
    image_only_pages: List[int] = []

    for idx, page in enumerate(doc, start=1):
        text = page.get_text("text") or ""
        # Normalize excessive blank lines while preserving readable structure
        lines = [ln.rstrip() for ln in text.splitlines()]
        cleaned = "\n".join(lines).strip()
        if len(cleaned) >= 20:
            non_empty += 1
        else:
            image_only_pages.append(idx)
        pages.append({"page_no": idx, "content": cleaned})

    total_pages = len(pages)
    doc.close()
    readable_ratio = round(non_empty / total_pages, 3) if total_pages else 0.0

    # Infer institution / title / date heuristics from first 2 pages + filename
    front_text = "\n".join(p["content"] for p in pages[:2])
    institution = _infer_institution(pdf_path.name, front_text)
    title = _infer_title(pdf_path.stem, pages[0]["content"] if pages else "")
    publish_date = _infer_date(front_text, pdf_path.name)

    note = "完整提取"
    if image_only_pages:
        sample_str = ", ".join(f"P{p}" for p in image_only_pages[:6])
        if len(image_only_pages) > 6:
            sample_str += f" 等共 {len(image_only_pages)} 页"
        note = f"{sample_str} 为图片/少字页，文本提取有限；其余页面完整"

    return {
        "filename": pdf_path.name,
        "institution": institution,
        "title": title,
        "publish_date": publish_date,
        "page_count": total_pages,
        "readable_ratio": readable_ratio,
        "extract_note": note,
        "pages": pages,
    }


def parse_raw_text_pages(txt_path: Path) -> List[Dict[str, Any]]:
    """Parse pre-extracted raw_text/*.txt formatted with `=== P{n} ===` page markers."""
    raw = txt_path.read_text(encoding="utf-8", errors="ignore")
    return split_text_to_pages(raw)


def split_text_to_pages(raw: str, max_chars_per_page: int = 1200) -> List[Dict[str, Any]]:
    """Split markdown/plain text into logical pages by `=== P{n} ===`, headings, or size chunks."""
    marker = re.compile(r"^===\s*P(\d+)\s*===$", re.MULTILINE)
    matches = list(marker.finditer(raw))
    if matches:
        pages: List[Dict[str, Any]] = []
        for i, m in enumerate(matches):
            pno = int(m.group(1))
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
            pages.append({"page_no": pno, "content": raw[start:end].strip()})
        return pages

    cleaned = raw.replace("\r\n", "\n").strip()
    if not cleaned:
        return [{"page_no": 1, "content": ""}]
    if len(cleaned) <= max_chars_per_page:
        return [{"page_no": 1, "content": cleaned}]

    # Split cleanly along markdown headings or blank lines
    blocks = re.split(r"\n(?=#{1,3}\s+)|\n{2,}", cleaned)
    pages = []
    buf: List[str] = []
    cur_len = 0
    for blk in blocks:
        b = blk.strip()
        if not b:
            continue
        if buf and (cur_len + len(b) > max_chars_per_page or (b.startswith("## ") and cur_len > 280)):
            pages.append({"page_no": len(pages) + 1, "content": "\n\n".join(buf)})
            buf = [b]
            cur_len = len(b)
        else:
            buf.append(b)
            cur_len += len(b)
    if buf:
        pages.append({"page_no": len(pages) + 1, "content": "\n\n".join(buf)})
    return pages or [{"page_no": 1, "content": cleaned}]


def parse_docx_file(docx_path: Path) -> Dict[str, Any]:
    """Extract structured paragraphs & tables from a Word .docx document into logical pages."""
    from docx import Document

    doc = Document(str(docx_path))
    chunks: List[str] = []
    for p in doc.paragraphs:
        t = (p.text or "").strip()
        if t:
            chunks.append(t)
    for tbl in doc.tables:
        for row in tbl.rows:
            cells = [re.sub(r"\s+", " ", (c.text or "").strip()) for c in row.cells]
            line = " | ".join(c for c in cells if c)
            if line:
                chunks.append(line)

    full_text = "\n\n".join(chunks).strip()
    pages = split_text_to_pages(full_text)
    front_text = "\n".join(p["content"] for p in pages[:2])
    institution = _infer_institution(docx_path.name, front_text)
    title = _infer_title(docx_path.stem, pages[0]["content"] if pages else "")
    publish_date = _infer_date(front_text, docx_path.name)
    return {
        "filename": docx_path.name,
        "institution": institution,
        "title": title,
        "publish_date": publish_date,
        "page_count": len(pages),
        "readable_ratio": 1.0 if full_text else 0.0,
        "extract_note": f"Word 文档完整提取（切分为 {len(pages)} 个逻辑页锚点）",
        "pages": pages,
    }


def parse_text_document(filename: str, text_content: str) -> Dict[str, Any]:
    """Parse Markdown or plain-text report into multi-page indexed document."""
    pages = split_text_to_pages(text_content)
    front_text = "\n".join(p["content"] for p in pages[:2])
    stem = Path(filename).stem
    return {
        "filename": filename,
        "institution": _infer_institution(filename, front_text),
        "title": _infer_title(stem, pages[0]["content"] if pages else ""),
        "publish_date": _infer_date(front_text, filename),
        "page_count": len(pages),
        "readable_ratio": 1.0 if text_content.strip() else 0.0,
        "extract_note": f"文本文档完整提取（{len(pages)} 个逻辑页锚点）",
        "pages": pages,
    }


def extract_baseline_claims(
    report_code: str,
    institution: str,
    pages: List[Dict[str, Any]],
    max_claims: int = 18,
) -> List[Dict[str, Any]]:
    """Deterministic zero-Key fallback extractor that pulls high-signal quantitative sentences with page numbers."""
    claims: List[Dict[str, Any]] = []
    seen_norm = set()
    num_pat = re.compile(r"(\d+(?:\.\d+)?\s*(?:%|万台|万副|亿副|亿元|亿美元|美元|元|g|克|倍|CAGR))", re.IGNORECASE)
    forecast_pat = re.compile(r"(预计|预测|有望|测算|202[6-9]|203\d|CAGR|未来)")
    opinion_pat = re.compile(r"(认为|建议|判断|趋势|关键|核心瓶颈|需与|取决于)")

    for pg in pages:
        pno = pg["page_no"]
        content = pg["content"]
        if not content:
            continue
        # Split sentences
        sents = re.split(r"[。！？\n]+", content)
        for s in sents:
            s = re.sub(r"\s+", " ", s).strip()
            if len(s) < 18 or len(s) > 150:
                continue
            if not num_pat.search(s):
                continue
            # Filter out TOC/header/disclaimer noise
            if any(bad in s for bad in ("免责声明", "分析师", "证券研究报告", "请务必阅读", "目录", "Table of", "SAC执业", "http://", "www.")):
                continue
            norm = re.sub(r"\W+", "", s)[:36]
            if norm in seen_norm:
                continue
            seen_norm.add(norm)

            if forecast_pat.search(s):
                ctype = "forecast"
            elif opinion_pat.search(s):
                ctype = "estimate"
            else:
                ctype = "fact"

            claims.append(
                {
                    "institution": institution,
                    "page_no": pno,
                    "claim_type": ctype,
                    "topic": _guess_claim_topic(s),
                    "text": s + ("。" if not s.endswith("。") else ""),
                    "dedup_group": "",
                    "is_primary": 1,
                    "conflict_note": "",
                    "errata_original": "",
                    "errata_corrected": "",
                    "evidence_code": f"{report_code}-P{pno}-{len(claims)+1:02d}",
                }
            )
            if len(claims) >= max_claims:
                return claims
    return claims


def _infer_institution(filename: str, front_text: str) -> str:
    known = [
        "爱建证券", "汉鼎智库", "东方证券", "五矿证券", "中国银河证券", "银河证券",
        "亿欧智库", "艾瑞咨询", "中信证券", "中金公司", "国泰君安", "华泰证券",
        "招商证券", "广发证券", "海通证券", "民生证券", "开源证券", "天风证券",
        "国金证券", "兴业证券", "东吴证券", "德勤", "麦肯锡", "弗若斯特沙利文",
    ]
    for k in known:
        if k in filename or k in front_text[:800]:
            return k
    m = re.search(r"([\u4e00-\u9fa5]{2,8}(?:证券|智库|咨询|研究院|研究所))", filename + " " + front_text[:600])
    if m:
        return m.group(1)
    stem = Path(filename).stem
    parts = re.split(r"[-_\s]+", stem)
    return parts[0][:16] if parts else "未知机构"


def _infer_title(stem: str, page1: str) -> str:
    for line in page1.splitlines():
        ln = line.strip()
        if 8 <= len(ln) <= 48 and not any(k in ln for k in ("证券研究报告", "分析师", "SAC", "202", "http")):
            return ln
    return stem


def _infer_date(front_text: str, filename: str) -> str:
    for src in (front_text[:1000], filename):
        m = re.search(r"(202\d[-./年]\d{1,2}(?:[-./月]\d{1,2})?)", src)
        if m:
            raw = m.group(1).replace("年", "-").replace("月", "-").replace(".", "-").replace("/", "-")
            return raw.rstrip("-")
    return ""


def _guess_claim_topic(text: str) -> str:
    if any(k in text for k in ("出货", "市场规模", "渗透率", "同比", "增速", "CAGR", "销量")):
        return "市场规模与增速"
    if any(k in text for k in ("成本", "BOM", "毛利", "芯片", "供应链", "上游", "单价")):
        return "产业链与成本"
    if any(k in text for k in ("退货", "留存", "使用率", "痛点", "体验", "重量", "续航")):
        return "体验与留存瓶颈"
    if any(k in text for k in ("渠道", "门店", "线下", "电商", "验配", "经销")):
        return "渠道与转化"
    if any(k in text for k in ("竞争", "份额", "市占率", "竞品", "品牌", "价格带")):
        return "竞争格局"
    return "行业趋势"
