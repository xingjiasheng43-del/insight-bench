from __future__ import annotations

import json
import urllib.parse
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent.llm_client import resolve_llm_context, test_llm_connection
from .agent.orchestrator import stream_autopilot_pipeline, stream_copilot_turn
from .agent.tools import execute_tool, recompute_project_comments, refine_strategy_section
from .config import (
    APP_NAME,
    APP_VERSION,
    FRONTEND_DIST_DIR,
    LLM_PROVIDER_PRESETS,
    PROJECT_ROOT,
    SESSION_TTL_HOURS,
    UPLOADS_DIR,
)
from .db import (
    cleanup_expired_sessions,
    clone_project,
    create_project,
    delete_project,
    get_conn,
    get_project,
    get_project_bundle,
    init_db,
    list_projects,
    new_id,
    now_iso,
    resolve_evidence,
    update_project_fields,
)
from .demo_packs import get_demo_pack, list_demo_packs_meta
from .engines.calibration import run_calibration_gate
from .engines.pdf_parser import (
    extract_baseline_claims,
    parse_docx_file,
    parse_pdf_file,
    parse_text_document,
)
from .engines.report_exporter import build_markdown_report, export_project_report
from .engines.sentiment_nlp import (
    CATEGORY_TOPIC_PRESETS,
    auto_classify_comment_batch,
    classify_raw_text_kind,
    compute_metrics,
    default_analysis_config,
    detect_platform_hint,
    detect_promo_heuristics,
    parse_pasted_text,
    parse_uploaded_comments,
    score_single_comment,
)
from .seed_qianwen import seed_qianwen_template


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    seed_qianwen_template(force=False)
    cleanup_expired_sessions()
    yield


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _sid(x_session_id: Optional[str]) -> str:
    s = (x_session_id or "guest-default").strip()[:64]
    return s or "guest-default"


def _client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "").strip()
    if xff:
        return xff.split(",")[0].strip()
    xri = request.headers.get("x-real-ip", "").strip()
    if xri:
        return xri
    return request.client.host if request.client else ""


def _require_project(project_id: str, session_id: str, writable: bool = False) -> Dict[str, Any]:
    proj = get_project(project_id, session_id=session_id)
    if not proj:
        raise HTTPException(status_code=404, detail="研究项目不存在或无访问权限")
    if writable and proj["is_template"]:
        raise HTTPException(status_code=403, detail="当前为官方样板间，请先点击「复制为我的项目」再保存修改")
    return proj


# ---------- Pydantic Schemas ----------

class CreateProjectReq(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    category: str = Field(default="3C数码", max_length=40)
    brand_name: str = Field(default="", max_length=60)
    description: str = Field(default="", max_length=400)


class CloneProjectReq(BaseModel):
    name: Optional[str] = None


class PasteCommentsReq(BaseModel):
    source_name: str = Field(default="粘贴导入评论", max_length=120)
    platform: str = Field(default="小红书", max_length=30)
    sample_group: str = Field(default="brand_organic")
    source_url: str = Field(default="")
    raw_text: str = Field(..., min_length=2)


class RecomputeReq(BaseModel):
    threshold: Optional[float] = None
    question_deweight: Optional[bool] = None
    question_factor: Optional[float] = None
    exclude_promo: Optional[bool] = None
    pos_lexicon: Optional[Dict[str, float]] = None
    neg_lexicon: Optional[Dict[str, float]] = None
    topic_lexicon: Optional[Dict[str, List[str]]] = None
    simulate: bool = False


class HumanReviewReq(BaseModel):
    human_label: Optional[str] = None  # "正" | "中" | "负" | None(清除人工覆盖)
    human_note: str = ""


class UpdateSourceGroupReq(BaseModel):
    sample_group: str  # "brand_organic" | "promo_suspect" | "category_ref"


class ChatReq(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)


class StrategyGenReq(BaseModel):
    focus_instruction: str = ""


class StrategyRefineReq(BaseModel):
    section: str  # "personas" | "swot" | "competitors" | "differentiated_strategy"
    instruction: str = Field(..., min_length=1, max_length=600)


class TestLLMReq(BaseModel):
    base_url: str
    api_key: str
    model: str = "deepseek-chat"


# ---------- Health & Config ----------

@app.get("/api/health")
def health():
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION, "retention_days": max(1, SESSION_TTL_HOURS // 24)}


@app.get("/api/config/llm")
def get_llm_config(
    request: Request,
    x_session_id: Optional[str] = Header(default=None),
    x_llm_base_url: Optional[str] = Header(default=None),
    x_llm_api_key: Optional[str] = Header(default=None),
    x_llm_model: Optional[str] = Header(default=None),
):
    ctx = resolve_llm_context(
        _sid(x_session_id),
        x_llm_base_url or "",
        x_llm_api_key or "",
        x_llm_model or "",
        client_ip=_client_ip(request),
    )
    return {
        "active": ctx.to_public_dict(),
        "presets": LLM_PROVIDER_PRESETS,
        "category_presets": list(CATEGORY_TOPIC_PRESETS.keys()),
        "retention_days": max(1, SESSION_TTL_HOURS // 24),
    }


@app.post("/api/config/llm/test")
async def test_llm_endpoint(req: TestLLMReq):
    return await test_llm_connection(req.base_url, req.api_key, req.model)


@app.get("/api/bookmarklet")
def get_bookmarklet(request: Request, origin: Optional[str] = Query(default=None)):
    js_path = PROJECT_ROOT / "tools" / "bookmarklet" / "extractor.js"
    if js_path.exists():
        raw_js = js_path.read_text(encoding="utf-8")
    else:
        raw_js = "alert('请检查 tools/bookmarklet/extractor.js');"

    target_origin = (origin or "").strip().rstrip("/")
    if not target_origin:
        scheme = request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
        host = request.headers.get("x-forwarded-host") or request.headers.get("host") or "127.0.0.1:8000"
        target_origin = f"{scheme}://{host}"
    raw_js = raw_js.replace("__INSIGHTBENCH_ORIGIN__", target_origin)

    # Minify single-line comments safely for bookmarklet URI
    lines = []
    for ln in raw_js.splitlines():
        stripped = ln.strip()
        if not stripped or stripped.startswith("//"):
            continue
        lines.append(stripped)
    compact = " ".join(lines)
    uri = "javascript:" + urllib.parse.quote(compact, safe="();:,.={}[]'\"+-*/!?_<>|&")
    return {
        "origin": target_origin,
        "bookmarklet_uri": uri,
        "source_code": raw_js,
        "instructions": [
            "按住上方蓝色按钮拖进浏览器书签栏（若书签栏隐藏，按 Ctrl+Shift+B 显示；也可点击复制代码手动新建书签）。",
            "打开已登录的小红书、微博、抖音、知乎或电商评价页，向下滚动加载更多评论。",
            "点击书签栏里的「循证一键抓评」，再点击浮层中「🚀 一键送入循证洞察台」即可跨窗直传并自动隔离控评！",
            "若浏览器拦截新窗口，系统已自动复制数据包——切回洞察台直接按 Ctrl+V 即可秒导入。",
        ],
    }


@app.get("/api/demo-packs")
def api_list_demo_packs():
    return {"packs": list_demo_packs_meta()}


@app.post("/api/projects/from-demo/{demo_id}")
def api_create_project_from_demo(
    demo_id: str,
    x_session_id: Optional[str] = Header(default=None),
):
    pack = get_demo_pack(demo_id)
    if not pack:
        raise HTTPException(status_code=404, detail="示例素材包不存在")
    sid = _sid(x_session_id)
    cfg = default_analysis_config(pack["category"])
    proj = create_project(
        session_id=sid,
        name=pack["name"],
        category=pack["category"],
        brand_name=pack["brand_name"],
        description=pack["tagline"],
        analysis_config=cfg,
        is_template=False,
    )
    pid = proj["id"]
    ts = now_iso()

    # Load demo report with page anchors
    rpt = pack["report"]
    rid = new_id("rpt")
    rcode = "R01"
    claims = extract_baseline_claims(rcode, rpt["institution"], rpt["pages"], max_claims=14)
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO reports (
                id, project_id, code, filename, institution, title, publish_date,
                page_count, report_nature, extract_note, readable_ratio, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid, pid, rcode, rpt["filename"], rpt["institution"], rpt["title"],
                rpt["publish_date"], len(rpt["pages"]), f"示例行业简报（{len(rpt['pages'])} 页）",
                "内置体验示例包完整提取", 1.0, ts,
            ),
        )
        conn.executemany(
            "INSERT INTO report_pages (id, report_id, page_no, content) VALUES (?, ?, ?, ?)",
            [(new_id("pg"), rid, p["page_no"], p["content"]) for p in rpt["pages"]],
        )
        conn.executemany(
            """
            INSERT INTO report_claims (
                id, project_id, report_id, evidence_code, institution, page_no,
                claim_type, topic, text, dedup_group, is_primary, conflict_note,
                errata_original, errata_corrected
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    new_id("clm"), pid, rid, c["evidence_code"], c["institution"],
                    c["page_no"], c["claim_type"], c["topic"], c["text"], c["dedup_group"],
                    c["is_primary"], c["conflict_note"], c["errata_original"], c["errata_corrected"],
                )
                for c in claims
            ],
        )

    # Load demo multi-layer comment sources
    for src in pack["comment_sources"]:
        _ingest_comment_items(
            pid,
            src["source_name"],
            src["platform"],
            src["sample_group"],
            "",
            [
                {
                    "author": it["author"],
                    "likes": it.get("likes", 0),
                    "text": it["text"],
                    "platform": src["platform"],
                    "level": "主评",
                    "date": "",
                    "region": "",
                }
                for it in src["items"]
            ],
        )

    run_calibration_gate(pid)
    return {"demo_id": demo_id, "bundle": get_project_bundle(pid, session_id=sid)}


# ---------- Projects CRUD ----------

@app.get("/api/projects")
def api_list_projects(x_session_id: Optional[str] = Header(default=None)):
    items = list_projects(_sid(x_session_id))
    return {"projects": items}


@app.post("/api/projects")
def api_create_project(req: CreateProjectReq, x_session_id: Optional[str] = Header(default=None)):
    cfg = default_analysis_config(req.category)
    proj = create_project(
        session_id=_sid(x_session_id),
        name=req.name.strip(),
        category=req.category.strip() or "通用消费品",
        brand_name=req.brand_name.strip() or req.name.strip(),
        description=req.description.strip(),
        analysis_config=cfg,
        is_template=False,
    )
    run_calibration_gate(proj["id"])
    return get_project_bundle(proj["id"], session_id=_sid(x_session_id))


@app.post("/api/projects/{project_id}/clone")
def api_clone_project(
    project_id: str,
    req: Optional[CloneProjectReq] = None,
    x_session_id: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=False)
    cloned = clone_project(project_id, sid, new_name=req.name if req else None)
    return get_project_bundle(cloned["id"], session_id=sid)


@app.delete("/api/projects/{project_id}")
def api_delete_project(project_id: str, x_session_id: Optional[str] = Header(default=None)):
    ok = delete_project(project_id, _sid(x_session_id))
    if not ok:
        raise HTTPException(status_code=404, detail="项目不存在或为只读模板不可删除")
    return {"deleted": True}


@app.get("/api/projects/{project_id}")
def api_get_project(project_id: str, x_session_id: Optional[str] = Header(default=None)):
    bundle = get_project_bundle(project_id, session_id=_sid(x_session_id))
    if not bundle:
        raise HTTPException(status_code=404, detail="项目不存在或无访问权限")
    return bundle


# ---------- Reports Upload & Page Viewer ----------

@app.post("/api/projects/{project_id}/reports/upload")
async def api_upload_reports(
    project_id: str,
    files: List[UploadFile] = File(...),
    x_session_id: Optional[str] = Header(default=None),
    x_llm_base_url: Optional[str] = Header(default=None),
    x_llm_api_key: Optional[str] = Header(default=None),
    x_llm_model: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=True)
    proj_dir = UPLOADS_DIR / project_id / "reports"
    proj_dir.mkdir(parents=True, exist_ok=True)

    with get_conn() as conn:
        existing_cnt = conn.execute("SELECT COUNT(*) FROM reports WHERE project_id = ?", (project_id,)).fetchone()[0]

    uploaded_reports = []
    ts = now_iso()

    for idx, up in enumerate(files, start=1):
        fname = up.filename or f"report_{idx}.pdf"
        raw = await up.read()
        save_path = proj_dir / f"{new_id('f')}_{fname}"
        save_path.write_bytes(raw)

        if fname.lower().endswith(".pdf"):
            parsed = parse_pdf_file(save_path)
        else:
            text_content = raw.decode("utf-8", errors="ignore")
            parsed = {
                "filename": fname,
                "institution": Path(fname).stem[:16],
                "title": Path(fname).stem,
                "publish_date": "",
                "page_count": 1,
                "readable_ratio": 1.0,
                "extract_note": "文本文件完整导入",
                "pages": [{"page_no": 1, "content": text_content}],
            }

        rcode = f"R{existing_cnt + idx:02d}"
        rid = new_id("rpt")
        claims = extract_baseline_claims(rcode, parsed["institution"], parsed["pages"], max_claims=14)

        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO reports (
                    id, project_id, code, filename, institution, title, publish_date,
                    page_count, report_nature, extract_note, readable_ratio, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid, project_id, rcode, fname, parsed["institution"], parsed["title"],
                    parsed["publish_date"], parsed["page_count"], f"PDF 研报（{parsed['page_count']} 页）",
                    parsed["extract_note"], parsed["readable_ratio"], ts,
                ),
            )
            conn.executemany(
                "INSERT INTO report_pages (id, report_id, page_no, content) VALUES (?, ?, ?, ?)",
                [(new_id("pg"), rid, p["page_no"], p["content"]) for p in parsed["pages"]],
            )
            conn.executemany(
                """
                INSERT INTO report_claims (
                    id, project_id, report_id, evidence_code, institution, page_no,
                    claim_type, topic, text, dedup_group, is_primary, conflict_note,
                    errata_original, errata_corrected
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        new_id("clm"), project_id, rid, c["evidence_code"], c["institution"],
                        c["page_no"], c["claim_type"], c["topic"], c["text"], c["dedup_group"],
                        c["is_primary"], c["conflict_note"], c["errata_original"], c["errata_corrected"],
                    )
                    for c in claims
                ],
            )
        uploaded_reports.append({"id": rid, "code": rcode, "filename": fname, "page_count": parsed["page_count"], "claims_extracted": len(claims)})

    # If LLM is available, optionally enrich with structured extraction if caller wants (baseline already instant!)
    run_calibration_gate(project_id)
    bundle = get_project_bundle(project_id, session_id=sid)
    return {"uploaded": uploaded_reports, "bundle": bundle}


@app.get("/api/projects/{project_id}/reports/{report_id}/pages/{page_no}")
def api_get_report_page(project_id: str, report_id: str, page_no: int, x_session_id: Optional[str] = Header(default=None)):
    _require_project(project_id, _sid(x_session_id), writable=False)
    with get_conn() as conn:
        rpt = conn.execute("SELECT * FROM reports WHERE id = ? AND project_id = ?", (report_id, project_id)).fetchone()
        if not rpt:
            raise HTTPException(status_code=404, detail="研报不存在")
        pg = conn.execute("SELECT * FROM report_pages WHERE report_id = ? AND page_no = ?", (report_id, page_no)).fetchone()
    return {
        "report": dict(rpt),
        "page_no": page_no,
        "content": pg["content"] if pg else "",
    }


# ---------- Comments Ingestion, Listing, Human Review & Recompute ----------

def _ingest_comment_items(
    project_id: str,
    source_name: str,
    platform: str,
    sample_group: str,
    source_url: str,
    items: List[Dict[str, Any]],
) -> Dict[str, Any]:
    proj = get_project(project_id)
    assert proj is not None
    cfg = proj.get("analysis_config") or default_analysis_config(proj["category"])
    short_pct, promo_warn = detect_promo_heuristics(items)
    if promo_warn and sample_group == "brand_organic":
        # Keep user selection but raise bright promo_warning for Calibration Gate!
        pass

    sid = new_id("src")
    ts = now_iso()

    with get_conn() as conn:
        existing_max = conn.execute("SELECT COUNT(*) FROM comments WHERE project_id = ?", (project_id,)).fetchone()[0]
        conn.execute(
            """
            INSERT INTO comment_sources (
                id, project_id, name, platform, sample_group, source_url,
                raw_count, valid_count, short_reply_pct, promo_warning, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (sid, project_id, source_name, platform, sample_group, source_url, len(items), len(items), short_pct, 1 if promo_warn else 0, ts),
        )

        to_insert = []
        for idx, it in enumerate(items, start=1):
            ev_code = f"C-{existing_max + idx:03d}"
            scored = score_single_comment(it["text"], cfg)
            to_insert.append(
                (
                    new_id("cmt"),
                    project_id,
                    sid,
                    ev_code,
                    it.get("platform") or platform,
                    it.get("level") or "主评",
                    it.get("author") or f"用户{idx:03d}",
                    it.get("date") or "",
                    it.get("region") or "",
                    int(it.get("likes") or 0),
                    it["text"],
                    sample_group,
                    scored["snownlp_score"],
                    scored["base_score"],
                    scored["final_score"],
                    scored["final_label"],
                    scored["method"],
                    scored["lex_hits"],
                    scored["question_adjusted"],
                    json.dumps(scored["topics"], ensure_ascii=False),
                    None,
                    "",
                    None,
                )
            )
        conn.executemany(
            """
            INSERT INTO comments (
                id, project_id, source_id, evidence_code, platform, level, author, date,
                region, likes, text, sample_group, snownlp_score, base_score, final_score,
                final_label, method, lex_hits, question_adjusted, topics_json,
                human_label, human_note, human_reviewed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            to_insert,
        )

    recompute_project_comments(project_id, persist=True)
    return {"source_id": sid, "ingested_count": len(items), "short_reply_pct": short_pct, "promo_warning": promo_warn}


@app.post("/api/projects/{project_id}/comments/upload")
async def api_upload_comments(
    project_id: str,
    file: UploadFile = File(...),
    platform: str = Form(default="小红书"),
    sample_group: str = Form(default="brand_organic"),
    x_session_id: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=True)
    raw = await file.read()
    fname = file.filename or "comments.csv"
    items = parse_uploaded_comments(fname, raw, default_platform=platform)
    if not items:
        raise HTTPException(status_code=400, detail="未能从文件中解析出有效评论，请检查编码或字段格式")
    info = _ingest_comment_items(project_id, fname, platform, sample_group, "", items)
    return {**info, "bundle": get_project_bundle(project_id, session_id=sid)}


@app.post("/api/projects/{project_id}/comments/paste")
def api_paste_comments(
    project_id: str,
    req: PasteCommentsReq,
    x_session_id: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=True)
    items = parse_pasted_text(req.raw_text, default_platform=req.platform)
    if not items:
        raise HTTPException(status_code=400, detail="粘贴文本中未识别出有效评论，请确保每条评论占一行或粘贴小书签 JSON")
    # Check if Bookmarklet JSON carried source metadata
    sname = req.source_name
    surl = req.source_url
    plat = req.platform
    if req.raw_text.strip().startswith("{"):
        try:
            obj = json.loads(req.raw_text)
            if isinstance(obj, dict):
                sname = obj.get("title") or obj.get("source") or sname
                surl = obj.get("url") or surl
                plat = obj.get("platform") or plat
        except Exception:
            pass
    info = _ingest_comment_items(project_id, sname, plat, req.sample_group, surl, items)
    return {**info, "bundle": get_project_bundle(project_id, session_id=sid)}


@app.get("/api/projects/{project_id}/comments")
def api_list_comments(
    project_id: str,
    sample_group: Optional[str] = Query(default=None),
    label: Optional[str] = Query(default=None),
    topic: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort: str = Query(default="likes"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    x_session_id: Optional[str] = Header(default=None),
):
    _require_project(project_id, _sid(x_session_id), writable=False)
    where = ["c.project_id = ?"]
    params: List[Any] = [project_id]
    if sample_group and sample_group != "all":
        where.append("c.sample_group = ?")
        params.append(sample_group)
    if label and label != "all":
        where.append("c.final_label = ?")
        params.append(label)
    if topic and topic != "all":
        where.append("c.topics_json LIKE ?")
        params.append(f"%{topic}%")
    if search:
        where.append("(c.text LIKE ? OR c.author LIKE ? OR c.evidence_code LIKE ?)")
        like_q = f"%{search}%"
        params.extend([like_q, like_q, like_q])

    order_sql = {
        "likes": "c.likes DESC, c.final_score ASC",
        "score_asc": "c.final_score ASC, c.likes DESC",
        "score_desc": "c.final_score DESC, c.likes DESC",
        "uncertain": "ABS(c.final_score) ASC, c.likes DESC",
    }.get(sort, "c.likes DESC")

    where_sql = " AND ".join(where)
    with get_conn() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM comments c WHERE {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT c.*, s.name AS source_name
            FROM comments c
            LEFT JOIN comment_sources s ON c.source_id = s.id
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        d["topics"] = json.loads(d.pop("topics_json") or "[]")
        d["question_adjusted"] = bool(d["question_adjusted"])
        items.append(d)
    return {"total": total, "items": items}


@app.post("/api/projects/{project_id}/comments/{comment_id}/review")
def api_review_comment(
    project_id: str,
    comment_id: str,
    req: HumanReviewReq,
    x_session_id: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=True)
    if req.human_label is not None and req.human_label not in ("正", "中", "负"):
        raise HTTPException(status_code=400, detail="人工标签仅支持 正 / 中 / 负")
    ts = now_iso() if req.human_label else None
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE comments SET human_label = ?, human_note = ?, human_reviewed_at = ? WHERE id = ? AND project_id = ?",
            (req.human_label, req.human_note.strip()[:200], ts, comment_id, project_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="评论不存在")
    recompute_project_comments(project_id, persist=True)
    return {"ok": True, "bundle": get_project_bundle(project_id, session_id=sid)}


@app.patch("/api/projects/{project_id}/comment-sources/{source_id}")
def api_update_source_group(
    project_id: str,
    source_id: str,
    req: UpdateSourceGroupReq,
    x_session_id: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=True)
    if req.sample_group not in ("brand_organic", "promo_suspect", "category_ref"):
        raise HTTPException(status_code=400, detail="无效的样本分组")
    with get_conn() as conn:
        conn.execute("UPDATE comment_sources SET sample_group = ? WHERE id = ? AND project_id = ?", (req.sample_group, source_id, project_id))
        conn.execute("UPDATE comments SET sample_group = ? WHERE source_id = ? AND project_id = ?", (req.sample_group, source_id, project_id))
    recompute_project_comments(project_id, persist=True)
    return {"ok": True, "bundle": get_project_bundle(project_id, session_id=sid)}


@app.post("/api/projects/{project_id}/analysis/recompute")
def api_recompute_analysis(
    project_id: str,
    req: RecomputeReq,
    x_session_id: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    proj = _require_project(project_id, sid, writable=False)
    patch = req.model_dump(exclude={"simulate"}, exclude_none=True)
    persist = (not req.simulate) and (not proj["is_template"])
    result = recompute_project_comments(project_id, config_patch=patch, persist=persist)
    return result


# ---------- Omni-Dropzone Auto Ingestion & Asset Deletion ----------

def _store_parsed_report(project_id: str, parsed: Dict[str, Any], nature_label: str) -> Dict[str, Any]:
    with get_conn() as conn:
        existing_cnt = conn.execute("SELECT COUNT(*) FROM reports WHERE project_id = ?", (project_id,)).fetchone()[0]
    rcode = f"R{existing_cnt + 1:02d}"
    rid = new_id("rpt")
    ts = now_iso()
    claims = extract_baseline_claims(rcode, parsed["institution"], parsed["pages"], max_claims=14)
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO reports (
                id, project_id, code, filename, institution, title, publish_date,
                page_count, report_nature, extract_note, readable_ratio, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid, project_id, rcode, parsed["filename"], parsed["institution"], parsed["title"],
                parsed["publish_date"], parsed["page_count"], nature_label,
                parsed["extract_note"], parsed["readable_ratio"], ts,
            ),
        )
        conn.executemany(
            "INSERT INTO report_pages (id, report_id, page_no, content) VALUES (?, ?, ?, ?)",
            [(new_id("pg"), rid, p["page_no"], p["content"]) for p in parsed["pages"]],
        )
        conn.executemany(
            """
            INSERT INTO report_claims (
                id, project_id, report_id, evidence_code, institution, page_no,
                claim_type, topic, text, dedup_group, is_primary, conflict_note,
                errata_original, errata_corrected
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    new_id("clm"), project_id, rid, c["evidence_code"], c["institution"],
                    c["page_no"], c["claim_type"], c["topic"], c["text"], c["dedup_group"],
                    c["is_primary"], c["conflict_note"], c["errata_original"], c["errata_corrected"],
                )
                for c in claims
            ],
        )
    return {
        "kind": "report",
        "id": rid,
        "code": rcode,
        "name": parsed["filename"],
        "page_count": parsed["page_count"],
        "claims_extracted": len(claims),
        "reason": f"自动识别为行业文档，已建 {parsed['page_count']} 页原文锚点并抽取 {len(claims)} 条论点",
    }


@app.post("/api/projects/{project_id}/ingest/auto")
async def api_ingest_auto(
    project_id: str,
    files: Optional[List[UploadFile]] = File(default=None),
    raw_text: str = Form(default=""),
    source_name: str = Form(default=""),
    platform_hint: str = Form(default=""),
    sample_group: str = Form(default="auto"),
    x_session_id: Optional[str] = Header(default=None),
):
    """
    Zero-config Omni-Dropzone endpoint:
    Accepts mixed files (.pdf/.docx/.md/.txt/.csv/.xlsx/.json) and/or pasted raw text,
    auto-routes documents vs comments, and auto-stratifies comments into brand_organic / promo_suspect / category_ref.
    """
    sid = _sid(x_session_id)
    proj = _require_project(project_id, sid, writable=True)
    proj_dir = UPLOADS_DIR / project_id / "uploads"
    proj_dir.mkdir(parents=True, exist_ok=True)
    brand = proj.get("brand_name") or proj.get("name") or ""
    results: List[Dict[str, Any]] = []

    def _has_organic() -> bool:
        with get_conn() as conn:
            cnt = conn.execute(
                "SELECT COUNT(*) FROM comment_sources WHERE project_id = ? AND sample_group = 'brand_organic'",
                (project_id,),
            ).fetchone()[0]
            return cnt > 0

    # 1. Process uploaded files
    for idx, up in enumerate(files or [], start=1):
        fname = up.filename or f"upload_{idx}"
        ext = Path(fname).suffix.lower()
        raw = await up.read()
        if not raw:
            continue
        save_path = proj_dir / f"{new_id('f')}_{fname}"
        save_path.write_bytes(raw)

        if ext == ".pdf":
            parsed = parse_pdf_file(save_path)
            results.append(_store_parsed_report(project_id, parsed, f"PDF 研报（{parsed['page_count']} 页）"))
        elif ext == ".docx":
            parsed = parse_docx_file(save_path)
            results.append(_store_parsed_report(project_id, parsed, f"Word 文档（{parsed['page_count']} 逻辑页）"))
        elif ext in (".csv", ".xlsx", ".xls", ".json"):
            items = parse_uploaded_comments(fname, raw, default_platform=platform_hint or "小红书")
            if not items:
                results.append({"kind": "error", "name": fname, "reason": "未解析出有效评论行，请检查表头是否包含评论正文列"})
                continue
            plat = detect_platform_hint(fname, items, fallback=platform_hint or "小红书")
            auto = auto_classify_comment_batch(fname, items, brand_name=brand, has_existing_organic=_has_organic())
            final_grp = auto["sample_group"] if sample_group in ("", "auto") else sample_group
            info = _ingest_comment_items(project_id, fname, plat, final_grp, "", items)
            results.append({
                "kind": "comments",
                "id": info["source_id"],
                "name": fname,
                "platform": plat,
                "sample_group": final_grp,
                "count": info["ingested_count"],
                "short_reply_pct": info["short_reply_pct"],
                "promo_warning": info["promo_warning"],
                "reason": auto["reason"],
            })
        else:
            text_content = raw.decode("utf-8-sig", errors="ignore")
            kind = classify_raw_text_kind(fname, text_content)
            if kind == "report":
                parsed = parse_text_document(fname, text_content)
                results.append(_store_parsed_report(project_id, parsed, f"行业文本文档（{parsed['page_count']} 逻辑页）"))
            else:
                items = parse_pasted_text(text_content, default_platform=platform_hint or "小红书")
                if not items:
                    results.append({"kind": "error", "name": fname, "reason": "文本中未提取出有效评论内容"})
                    continue
                plat = detect_platform_hint(fname, items, fallback=platform_hint or "小红书")
                auto = auto_classify_comment_batch(fname, items, brand_name=brand, has_existing_organic=_has_organic())
                final_grp = auto["sample_group"] if sample_group in ("", "auto") else sample_group
                info = _ingest_comment_items(project_id, fname, plat, final_grp, "", items)
                results.append({
                    "kind": "comments",
                    "id": info["source_id"],
                    "name": fname,
                    "platform": plat,
                    "sample_group": final_grp,
                    "count": info["ingested_count"],
                    "short_reply_pct": info["short_reply_pct"],
                    "promo_warning": info["promo_warning"],
                    "reason": auto["reason"],
                })

    # 2. Process pasted raw text (bookmarklet JSON, raw comments, or pasted brief)
    if raw_text and raw_text.strip():
        stripped = raw_text.strip()
        sname = source_name.strip() or "粘贴资料导入"
        surl = ""
        plat = platform_hint.strip() or "小红书"
        if stripped.startswith("{"):
            try:
                obj = json.loads(stripped)
                if isinstance(obj, dict):
                    sname = obj.get("title") or obj.get("source") or sname
                    surl = obj.get("url") or ""
                    plat = obj.get("platform") or plat
            except Exception:
                pass
        kind = classify_raw_text_kind(sname, stripped)
        if kind == "report":
            parsed = parse_text_document(f"{sname}.md", stripped)
            results.append(_store_parsed_report(project_id, parsed, f"粘贴行业资料（{parsed['page_count']} 逻辑页）"))
        else:
            items = parse_pasted_text(stripped, default_platform=plat)
            if not items:
                raise HTTPException(status_code=400, detail="未能从粘贴文本中识别出有效内容，请确认每条评论占一行或粘贴完整数据包")
            plat = detect_platform_hint(sname, items, source_url=surl, fallback=plat)
            auto = auto_classify_comment_batch(sname, items, brand_name=brand, has_existing_organic=_has_organic())
            final_grp = auto["sample_group"] if sample_group in ("", "auto") else sample_group
            info = _ingest_comment_items(project_id, sname, plat, final_grp, surl, items)
            results.append({
                "kind": "comments",
                "id": info["source_id"],
                "name": sname,
                "platform": plat,
                "sample_group": final_grp,
                "count": info["ingested_count"],
                "short_reply_pct": info["short_reply_pct"],
                "promo_warning": info["promo_warning"],
                "reason": auto["reason"],
            })

    if not results:
        raise HTTPException(status_code=400, detail="请先拖入文件或粘贴内容")

    run_calibration_gate(project_id)
    return {"items": results, "bundle": get_project_bundle(project_id, session_id=sid)}


@app.delete("/api/projects/{project_id}/reports/{report_id}")
def api_delete_report(project_id: str, report_id: str, x_session_id: Optional[str] = Header(default=None)):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=True)
    with get_conn() as conn:
        conn.execute("DELETE FROM report_claims WHERE report_id = ? AND project_id = ?", (report_id, project_id))
        cur = conn.execute("DELETE FROM reports WHERE id = ? AND project_id = ?", (report_id, project_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="研报不存在")
    run_calibration_gate(project_id)
    return {"deleted": True, "bundle": get_project_bundle(project_id, session_id=sid)}


@app.delete("/api/projects/{project_id}/comment-sources/{source_id}")
def api_delete_comment_source(project_id: str, source_id: str, x_session_id: Optional[str] = Header(default=None)):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=True)
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM comment_sources WHERE id = ? AND project_id = ?", (source_id, project_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="评论来源不存在")
    recompute_project_comments(project_id, persist=True)
    run_calibration_gate(project_id)
    return {"deleted": True, "bundle": get_project_bundle(project_id, session_id=sid)}


# ---------- Calibration, Strategy, Autopilot, Evidence Drawer ----------

@app.post("/api/projects/{project_id}/calibrate")
def api_calibrate(project_id: str, x_session_id: Optional[str] = Header(default=None)):
    sid = _sid(x_session_id)
    proj = _require_project(project_id, sid, writable=False)
    if proj["is_template"]:
        bundle = get_project_bundle(project_id, session_id=sid)
        return {"warnings": bundle["warnings"] if bundle else []}
    warnings = run_calibration_gate(project_id)
    return {"warnings": warnings, "bundle": get_project_bundle(project_id, session_id=sid)}


@app.post("/api/projects/{project_id}/strategy/generate")
async def api_generate_strategy(
    project_id: str,
    req: StrategyGenReq,
    request: Request,
    x_session_id: Optional[str] = Header(default=None),
    x_llm_base_url: Optional[str] = Header(default=None),
    x_llm_api_key: Optional[str] = Header(default=None),
    x_llm_model: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=True)
    llm_ctx = resolve_llm_context(
        sid, x_llm_base_url or "", x_llm_api_key or "", x_llm_model or "",
        consume_quota=True, client_ip=_client_ip(request),
    )
    res = await execute_tool("synthesize_strategy", {"focus_instruction": req.focus_instruction}, project_id, llm_ctx)
    return {**res, "bundle": get_project_bundle(project_id, session_id=sid)}


@app.post("/api/projects/{project_id}/strategy/refine")
async def api_refine_strategy(
    project_id: str,
    req: StrategyRefineReq,
    request: Request,
    x_session_id: Optional[str] = Header(default=None),
    x_llm_base_url: Optional[str] = Header(default=None),
    x_llm_api_key: Optional[str] = Header(default=None),
    x_llm_model: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=True)
    llm_ctx = resolve_llm_context(
        sid, x_llm_base_url or "", x_llm_api_key or "", x_llm_model or "",
        consume_quota=True, client_ip=_client_ip(request),
    )
    res = await refine_strategy_section(project_id, req.section, req.instruction, llm_ctx)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "局部微调失败"))
    return {**res, "bundle": get_project_bundle(project_id, session_id=sid)}


@app.post("/api/projects/{project_id}/autopilot")
async def api_run_autopilot(
    project_id: str,
    request: Request,
    x_session_id: Optional[str] = Header(default=None),
    x_llm_base_url: Optional[str] = Header(default=None),
    x_llm_api_key: Optional[str] = Header(default=None),
    x_llm_model: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=True)
    llm_ctx = resolve_llm_context(
        sid, x_llm_base_url or "", x_llm_api_key or "", x_llm_model or "",
        consume_quota=True, client_ip=_client_ip(request),
    )
    return StreamingResponse(
        stream_autopilot_pipeline(project_id, llm_ctx),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/projects/{project_id}/evidence/{code}")
def api_resolve_evidence(project_id: str, code: str, x_session_id: Optional[str] = Header(default=None)):
    _require_project(project_id, _sid(x_session_id), writable=False)
    ev = resolve_evidence(project_id, code)
    if not ev:
        raise HTTPException(status_code=404, detail=f"未找到证据编号：{code}")
    return ev


# ---------- Copilot SSE Chat ----------

@app.post("/api/projects/{project_id}/chat")
async def api_chat(
    project_id: str,
    req: ChatReq,
    request: Request,
    x_session_id: Optional[str] = Header(default=None),
    x_llm_base_url: Optional[str] = Header(default=None),
    x_llm_api_key: Optional[str] = Header(default=None),
    x_llm_model: Optional[str] = Header(default=None),
):
    sid = _sid(x_session_id)
    _require_project(project_id, sid, writable=False)
    llm_ctx = resolve_llm_context(
        sid, x_llm_base_url or "", x_llm_api_key or "", x_llm_model or "",
        consume_quota=True, client_ip=_client_ip(request),
    )
    return StreamingResponse(
        stream_copilot_turn(project_id, req.message, llm_ctx),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------- Report Preview & Export ----------

@app.get("/api/projects/{project_id}/report-preview")
def api_report_preview(
    project_id: str,
    include_audit: bool = Query(default=True),
    x_session_id: Optional[str] = Header(default=None),
):
    bundle = get_project_bundle(project_id, session_id=_sid(x_session_id))
    if not bundle:
        raise HTTPException(status_code=404, detail="项目不存在")
    md = build_markdown_report(bundle, include_audit=include_audit)
    return {"markdown": md}


@app.get("/api/projects/{project_id}/export")
def api_export_report(
    project_id: str,
    fmt: str = Query(default="docx", pattern="^(docx|md)$"),
    include_audit: bool = Query(default=True),
    x_session_id: Optional[str] = Header(default=None),
):
    _require_project(project_id, _sid(x_session_id), writable=False)
    path, download_name = export_project_report(project_id, fmt=fmt, include_audit=include_audit)
    media = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if fmt == "docx"
        else "text/markdown; charset=utf-8"
    )
    return FileResponse(path=str(path), media_type=media, filename=download_name)


# ---------- Single-Container Static Frontend Hosting ----------

if FRONTEND_DIST_DIR.exists() and (FRONTEND_DIST_DIR / "index.html").exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = FRONTEND_DIST_DIR / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))
