from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Generator, List, Optional

from .config import DB_PATH, SESSION_TTL_HOURS


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def new_id(prefix: str = "") -> str:
    raw = uuid.uuid4().hex[:12]
    return f"{prefix}-{raw}" if prefix else raw


@contextmanager
def get_conn() -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT '通用消费品',
                brand_name TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                is_template INTEGER NOT NULL DEFAULT 0,
                analysis_config_json TEXT NOT NULL DEFAULT '{}',
                metrics_json TEXT NOT NULL DEFAULT '{}',
                strategy_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_projects_session ON projects(session_id);

            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                code TEXT NOT NULL DEFAULT '',
                filename TEXT NOT NULL,
                institution TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL DEFAULT '',
                publish_date TEXT NOT NULL DEFAULT '',
                page_count INTEGER NOT NULL DEFAULT 0,
                report_nature TEXT NOT NULL DEFAULT '',
                extract_note TEXT NOT NULL DEFAULT '',
                readable_ratio REAL NOT NULL DEFAULT 1.0,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_reports_project ON reports(project_id);

            CREATE TABLE IF NOT EXISTS report_pages (
                id TEXT PRIMARY KEY,
                report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
                page_no INTEGER NOT NULL,
                content TEXT NOT NULL DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS idx_report_pages_report ON report_pages(report_id, page_no);

            CREATE TABLE IF NOT EXISTS report_claims (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                report_id TEXT REFERENCES reports(id) ON DELETE SET NULL,
                evidence_code TEXT NOT NULL,
                institution TEXT NOT NULL DEFAULT '',
                page_no INTEGER NOT NULL DEFAULT 1,
                claim_type TEXT NOT NULL DEFAULT 'fact',
                topic TEXT NOT NULL DEFAULT '',
                text TEXT NOT NULL,
                dedup_group TEXT NOT NULL DEFAULT '',
                is_primary INTEGER NOT NULL DEFAULT 1,
                conflict_note TEXT NOT NULL DEFAULT '',
                errata_original TEXT NOT NULL DEFAULT '',
                errata_corrected TEXT NOT NULL DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS idx_report_claims_project ON report_claims(project_id);

            CREATE TABLE IF NOT EXISTS comment_sources (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                platform TEXT NOT NULL DEFAULT '小红书',
                sample_group TEXT NOT NULL DEFAULT 'brand_organic',
                source_url TEXT NOT NULL DEFAULT '',
                raw_count INTEGER NOT NULL DEFAULT 0,
                valid_count INTEGER NOT NULL DEFAULT 0,
                short_reply_pct REAL NOT NULL DEFAULT 0.0,
                promo_warning INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_comment_sources_project ON comment_sources(project_id);

            CREATE TABLE IF NOT EXISTS comments (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                source_id TEXT NOT NULL REFERENCES comment_sources(id) ON DELETE CASCADE,
                evidence_code TEXT NOT NULL,
                platform TEXT NOT NULL DEFAULT '小红书',
                level TEXT NOT NULL DEFAULT '主评',
                author TEXT NOT NULL DEFAULT '',
                date TEXT NOT NULL DEFAULT '',
                region TEXT NOT NULL DEFAULT '',
                likes INTEGER NOT NULL DEFAULT 0,
                text TEXT NOT NULL,
                sample_group TEXT NOT NULL DEFAULT 'brand_organic',
                snownlp_score REAL NOT NULL DEFAULT 0.5,
                base_score REAL NOT NULL DEFAULT 0.0,
                final_score REAL NOT NULL DEFAULT 0.0,
                final_label TEXT NOT NULL DEFAULT '中',
                method TEXT NOT NULL DEFAULT 'snownlp',
                lex_hits TEXT NOT NULL DEFAULT '',
                question_adjusted INTEGER NOT NULL DEFAULT 0,
                topics_json TEXT NOT NULL DEFAULT '[]',
                human_label TEXT,
                human_note TEXT NOT NULL DEFAULT '',
                human_reviewed_at TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_comments_project ON comments(project_id);
            CREATE INDEX IF NOT EXISTS idx_comments_source ON comments(source_id);

            CREATE TABLE IF NOT EXISTS calibration_warnings (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                rule_code TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'medium',
                title TEXT NOT NULL,
                detail TEXT NOT NULL,
                evidence_refs_json TEXT NOT NULL DEFAULT '[]',
                acknowledged INTEGER NOT NULL DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_warnings_project ON calibration_warnings(project_id);

            CREATE TABLE IF NOT EXISTS chat_messages (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                tool_calls_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_chat_project ON chat_messages(project_id, created_at);

            CREATE TABLE IF NOT EXISTS usage_quota (
                session_id TEXT NOT NULL,
                date_str TEXT NOT NULL,
                count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (session_id, date_str)
            );
            """
        )


def _row_to_project(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    return {
        "id": d["id"],
        "session_id": d["session_id"],
        "name": d["name"],
        "category": d["category"],
        "brand_name": d["brand_name"],
        "description": d["description"],
        "is_template": bool(d["is_template"]),
        "analysis_config": json.loads(d["analysis_config_json"] or "{}"),
        "metrics": json.loads(d["metrics_json"] or "{}"),
        "strategy": json.loads(d["strategy_json"] or "{}"),
        "created_at": d["created_at"],
        "updated_at": d["updated_at"],
    }


def list_projects(session_id: str) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM projects
            WHERE is_template = 1 OR session_id = ?
            ORDER BY is_template DESC, updated_at DESC
            """,
            (session_id,),
        ).fetchall()
    return [_row_to_project(r) for r in rows]


def get_project(project_id: str, session_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        return None
    proj = _row_to_project(row)
    if session_id and not proj["is_template"] and proj["session_id"] != session_id:
        return None
    return proj


def create_project(
    session_id: str,
    name: str,
    category: str,
    brand_name: str,
    description: str = "",
    analysis_config: Optional[Dict[str, Any]] = None,
    is_template: bool = False,
    project_id: Optional[str] = None,
) -> Dict[str, Any]:
    pid = project_id or new_id("prj")
    ts = now_iso()
    cfg = analysis_config or {}
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO projects (
                id, session_id, name, category, brand_name, description,
                is_template, analysis_config_json, metrics_json, strategy_json,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '{}', '{}', ?, ?)
            """,
            (
                pid,
                session_id,
                name,
                category,
                brand_name,
                description,
                1 if is_template else 0,
                json.dumps(cfg, ensure_ascii=False),
                ts,
                ts,
            ),
        )
    return get_project(pid)  # type: ignore


def update_project_fields(project_id: str, **fields: Any) -> None:
    allowed = {
        "name": "name",
        "category": "category",
        "brand_name": "brand_name",
        "description": "description",
        "analysis_config": "analysis_config_json",
        "metrics": "metrics_json",
        "strategy": "strategy_json",
    }
    sets = []
    vals: List[Any] = []
    for k, v in fields.items():
        if k not in allowed:
            continue
        col = allowed[k]
        if col.endswith("_json"):
            v = json.dumps(v, ensure_ascii=False)
        sets.append(f"{col} = ?")
        vals.append(v)
    if not sets:
        return
    sets.append("updated_at = ?")
    vals.append(now_iso())
    vals.append(project_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE projects SET {', '.join(sets)} WHERE id = ?", vals)


def delete_project(project_id: str, session_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM projects WHERE id = ? AND session_id = ? AND is_template = 0",
            (project_id, session_id),
        )
        return cur.rowcount > 0


def clone_project(source_id: str, target_session_id: str, new_name: Optional[str] = None) -> Dict[str, Any]:
    src = get_project(source_id)
    if not src:
        raise ValueError("Source project not found")
    target_id = new_id("prj")
    ts = now_iso()
    base_name = src["name"].replace("（黄金模板）", "").strip()
    clone_name = new_name or f"{base_name} · 我的副本"

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO projects (
                id, session_id, name, category, brand_name, description,
                is_template, analysis_config_json, metrics_json, strategy_json,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
            """,
            (
                target_id,
                target_session_id,
                clone_name,
                src["category"],
                src["brand_name"],
                src["description"],
                json.dumps(src["analysis_config"], ensure_ascii=False),
                json.dumps(src["metrics"], ensure_ascii=False),
                json.dumps(src["strategy"], ensure_ascii=False),
                ts,
                ts,
            ),
        )

        # Clone reports and pages
        report_id_map: Dict[str, str] = {}
        reports = conn.execute("SELECT * FROM reports WHERE project_id = ?", (source_id,)).fetchall()
        for r in reports:
            new_rid = new_id("rpt")
            report_id_map[r["id"]] = new_rid
            conn.execute(
                """
                INSERT INTO reports (
                    id, project_id, code, filename, institution, title, publish_date,
                    page_count, report_nature, extract_note, readable_ratio, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_rid, target_id, r["code"], r["filename"], r["institution"], r["title"],
                    r["publish_date"], r["page_count"], r["report_nature"], r["extract_note"],
                    r["readable_ratio"], ts,
                ),
            )
            pages = conn.execute("SELECT * FROM report_pages WHERE report_id = ?", (r["id"],)).fetchall()
            conn.executemany(
                "INSERT INTO report_pages (id, report_id, page_no, content) VALUES (?, ?, ?, ?)",
                [(new_id("pg"), new_rid, p["page_no"], p["content"]) for p in pages],
            )

        # Clone claims
        claims = conn.execute("SELECT * FROM report_claims WHERE project_id = ?", (source_id,)).fetchall()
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
                    new_id("clm"), target_id, report_id_map.get(c["report_id"]),
                    c["evidence_code"], c["institution"], c["page_no"], c["claim_type"],
                    c["topic"], c["text"], c["dedup_group"], c["is_primary"],
                    c["conflict_note"], c["errata_original"], c["errata_corrected"],
                )
                for c in claims
            ],
        )

        # Clone comment sources & comments
        source_id_map: Dict[str, str] = {}
        sources = conn.execute("SELECT * FROM comment_sources WHERE project_id = ?", (source_id,)).fetchall()
        for s in sources:
            new_sid = new_id("src")
            source_id_map[s["id"]] = new_sid
            conn.execute(
                """
                INSERT INTO comment_sources (
                    id, project_id, name, platform, sample_group, source_url,
                    raw_count, valid_count, short_reply_pct, promo_warning, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_sid, target_id, s["name"], s["platform"], s["sample_group"],
                    s["source_url"], s["raw_count"], s["valid_count"],
                    s["short_reply_pct"], s["promo_warning"], ts,
                ),
            )

        comments = conn.execute("SELECT * FROM comments WHERE project_id = ?", (source_id,)).fetchall()
        conn.executemany(
            """
            INSERT INTO comments (
                id, project_id, source_id, evidence_code, platform, level, author, date,
                region, likes, text, sample_group, snownlp_score, base_score, final_score,
                final_label, method, lex_hits, question_adjusted, topics_json,
                human_label, human_note, human_reviewed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    new_id("cmt"), target_id, source_id_map[cm["source_id"]], cm["evidence_code"],
                    cm["platform"], cm["level"], cm["author"], cm["date"], cm["region"],
                    cm["likes"], cm["text"], cm["sample_group"], cm["snownlp_score"],
                    cm["base_score"], cm["final_score"], cm["final_label"], cm["method"],
                    cm["lex_hits"], cm["question_adjusted"], cm["topics_json"],
                    cm["human_label"], cm["human_note"], cm["human_reviewed_at"],
                )
                for cm in comments
            ],
        )

        # Clone warnings
        warnings = conn.execute("SELECT * FROM calibration_warnings WHERE project_id = ?", (source_id,)).fetchall()
        conn.executemany(
            """
            INSERT INTO calibration_warnings (
                id, project_id, rule_code, severity, title, detail, evidence_refs_json, acknowledged
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    new_id("wrn"), target_id, w["rule_code"], w["severity"],
                    w["title"], w["detail"], w["evidence_refs_json"], w["acknowledged"],
                )
                for w in warnings
            ],
        )

        # Clone chat history
        chats = conn.execute("SELECT * FROM chat_messages WHERE project_id = ? ORDER BY created_at ASC", (source_id,)).fetchall()
        conn.executemany(
            """
            INSERT INTO chat_messages (id, project_id, role, content, tool_calls_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [(new_id("msg"), target_id, ch["role"], ch["content"], ch["tool_calls_json"], ch["created_at"]) for ch in chats],
        )

    return get_project(target_id)  # type: ignore


def get_project_bundle(project_id: str, session_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    proj = get_project(project_id, session_id=session_id)
    if not proj:
        return None
    with get_conn() as conn:
        reports = [dict(r) for r in conn.execute("SELECT * FROM reports WHERE project_id = ? ORDER BY code, created_at", (project_id,)).fetchall()]
        claims = [dict(c) for c in conn.execute("SELECT * FROM report_claims WHERE project_id = ? ORDER BY evidence_code", (project_id,)).fetchall()]
        sources = [dict(s) for s in conn.execute("SELECT * FROM comment_sources WHERE project_id = ? ORDER BY created_at", (project_id,)).fetchall()]
        warnings = []
        for w in conn.execute("SELECT * FROM calibration_warnings WHERE project_id = ?", (project_id,)).fetchall():
            wd = dict(w)
            wd["evidence_refs"] = json.loads(wd.pop("evidence_refs_json") or "[]")
            wd["acknowledged"] = bool(wd["acknowledged"])
            warnings.append(wd)
        chats = []
        for m in conn.execute("SELECT * FROM chat_messages WHERE project_id = ? ORDER BY created_at ASC", (project_id,)).fetchall():
            md = dict(m)
            md["tool_calls"] = json.loads(md.pop("tool_calls_json") or "[]")
            chats.append(md)
        reviewed_comments = [
            dict(r)
            for r in conn.execute(
                "SELECT id, evidence_code, author, platform, likes, text, sample_group, final_score, final_label, method, human_label, human_note, human_reviewed_at FROM comments WHERE project_id = ? AND (human_label IS NOT NULL OR method = 'manual') ORDER BY likes DESC",
                (project_id,),
            ).fetchall()
        ]
    return {
        "project": proj,
        "reports": reports,
        "claims": claims,
        "comment_sources": sources,
        "warnings": warnings,
        "chats": chats,
        "reviewed_comments": reviewed_comments,
    }


def add_chat_message(
    project_id: str,
    role: str,
    content: str,
    tool_calls: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    mid = new_id("msg")
    ts = now_iso()
    tc = tool_calls or []
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO chat_messages (id, project_id, role, content, tool_calls_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (mid, project_id, role, content, json.dumps(tc, ensure_ascii=False), ts),
        )
    return {"id": mid, "project_id": project_id, "role": role, "content": content, "tool_calls": tc, "created_at": ts}


def resolve_evidence(project_id: str, code: str) -> Optional[Dict[str, Any]]:
    code = code.strip()
    with get_conn() as conn:
        # 1. Exact claim match by evidence_code or id
        clm = conn.execute(
            "SELECT * FROM report_claims WHERE project_id = ? AND (evidence_code = ? OR id = ?) LIMIT 1",
            (project_id, code, code),
        ).fetchone()
        if clm:
            cd = dict(clm)
            page_text = ""
            report_meta = None
            if cd.get("report_id"):
                rm = conn.execute("SELECT * FROM reports WHERE id = ?", (cd["report_id"],)).fetchone()
                if rm:
                    report_meta = dict(rm)
                pg = conn.execute(
                    "SELECT content FROM report_pages WHERE report_id = ? AND page_no = ?",
                    (cd["report_id"], cd["page_no"]),
                ).fetchone()
                if pg:
                    page_text = pg["content"]
            return {
                "kind": "report_claim",
                "evidence_code": cd["evidence_code"],
                "claim": cd,
                "report": report_meta,
                "page_text": page_text,
            }

        # 2. Match report + page like R01-P2 or "汉鼎智库 P2"
        if "-P" in code.upper():
            parts = code.upper().split("-P", 1)
            rcode = parts[0]
            try:
                pno = int(parts[1].split("-")[0])
            except ValueError:
                pno = 1
            rm = conn.execute(
                "SELECT * FROM reports WHERE project_id = ? AND UPPER(code) = ? LIMIT 1",
                (project_id, rcode),
            ).fetchone()
            if rm:
                pg = conn.execute(
                    "SELECT content FROM report_pages WHERE report_id = ? AND page_no = ?",
                    (rm["id"], pno),
                ).fetchone()
                page_claims = [
                    dict(x)
                    for x in conn.execute(
                        "SELECT * FROM report_claims WHERE project_id = ? AND report_id = ? AND page_no = ?",
                        (project_id, rm["id"], pno),
                    ).fetchall()
                ]
                return {
                    "kind": "report_page",
                    "evidence_code": f"{rm['code']}-P{pno}",
                    "report": dict(rm),
                    "page_no": pno,
                    "page_text": pg["content"] if pg else "",
                    "claims": page_claims,
                }

        # 3. Comment match by evidence_code or id
        cm = conn.execute(
            """
            SELECT c.*, s.name AS source_name
            FROM comments c
            LEFT JOIN comment_sources s ON c.source_id = s.id
            WHERE c.project_id = ? AND (c.evidence_code = ? OR c.id = ?)
            LIMIT 1
            """,
            (project_id, code, code),
        ).fetchone()
        if cm:
            cmd = dict(cm)
            cmd["topics"] = json.loads(cmd.pop("topics_json") or "[]")
            cmd["question_adjusted"] = bool(cmd["question_adjusted"])
            return {
                "kind": "comment",
                "evidence_code": cmd["evidence_code"],
                "comment": cmd,
            }

    return None


def check_and_increment_quota(session_id: str, daily_limit: int) -> tuple[bool, int]:
    today = datetime.now().strftime("%Y-%m-%d")
    with get_conn() as conn:
        row = conn.execute(
            "SELECT count FROM usage_quota WHERE session_id = ? AND date_str = ?",
            (session_id, today),
        ).fetchone()
        used = row["count"] if row else 0
        if used >= daily_limit:
            return False, used
        conn.execute(
            """
            INSERT INTO usage_quota (session_id, date_str, count) VALUES (?, ?, 1)
            ON CONFLICT(session_id, date_str) DO UPDATE SET count = count + 1
            """,
            (session_id, today),
        )
        return True, used + 1


def get_quota_used(session_id: str) -> int:
    today = datetime.now().strftime("%Y-%m-%d")
    with get_conn() as conn:
        row = conn.execute(
            "SELECT count FROM usage_quota WHERE session_id = ? AND date_str = ?",
            (session_id, today),
        ).fetchone()
        return row["count"] if row else 0


def cleanup_expired_sessions() -> int:
    cutoff = (datetime.now(timezone.utc).astimezone() - timedelta(hours=SESSION_TTL_HOURS)).isoformat(timespec="seconds")
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM projects WHERE is_template = 0 AND updated_at < ?",
            (cutoff,),
        )
        return cur.rowcount
