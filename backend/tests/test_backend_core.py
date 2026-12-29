from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient

# Point tests to an isolated temporary SQLite database
TEST_DATA_DIR = Path(__file__).resolve().parent / ".test_data"
os.environ["INSIGHTBENCH_DATA_DIR"] = str(TEST_DATA_DIR)

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import QIANWEN_TEMPLATE_ID
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_qianwen_golden_template_exact_metrics(client: TestClient):
    r = client.get(f"/api/projects/{QIANWEN_TEMPLATE_ID}", headers={"X-Session-Id": "sess-test-1"})
    assert r.status_code == 200
    bundle = r.json()
    proj = bundle["project"]
    assert proj["is_template"] is True
    assert len(bundle["reports"]) == 6
    assert len(bundle["claims"]) == 108

    metrics = proj["metrics"]
    assert metrics["n_total"] == 753
    assert metrics["overall"]["pos"] == 253
    assert metrics["overall"]["neg"] == 75
    assert metrics["overall"]["neu"] == 425
    assert metrics["brand_organic"]["n"] == 136
    assert metrics["brand_organic"]["neu_pct"] == 73.5
    assert metrics["promo_suspect"]["n"] == 286
    assert metrics["promo_suspect"]["pos_pct"] == 61.9
    assert metrics["category_ref"]["n"] == 331

    pp_all = {x["category"]: x["mentions"] for x in metrics["painpoints_all"]}
    pp_org = {x["category"]: x["mentions"] for x in metrics["painpoints_brand_organic"]}
    assert pp_all["近视配镜"] == 72
    assert pp_org["近视配镜"] == 16
    assert len(bundle["warnings"]) >= 5


def test_all_strategy_evidence_ids_resolve(client: TestClient):
    bundle = client.get(f"/api/projects/{QIANWEN_TEMPLATE_ID}").json()
    strategy = bundle["project"]["strategy"]
    codes = set()

    def collect(obj):
        if isinstance(obj, dict):
            if obj.get("evidence_id"):
                codes.add(obj["evidence_id"])
            for x in obj.get("evidence_ids") or []:
                codes.add(x)
            for v in obj.values():
                collect(v)
        elif isinstance(obj, list):
            for it in obj:
                collect(it)

    collect(strategy)
    assert len(codes) >= 12
    for code in codes:
        ev_r = client.get(f"/api/projects/{QIANWEN_TEMPLATE_ID}/evidence/{code}")
        assert ev_r.status_code == 200, f"Failed to resolve evidence {code}"
        ev = ev_r.json()
        assert ev["kind"] in ("report_claim", "report_page", "comment")
        if ev["kind"] == "report_claim":
            assert len(ev["page_text"]) > 20


def test_session_isolation_and_clone_and_simulation(client: TestClient):
    # Read-only template allows live simulation without mutating DB
    sim_r = client.post(
        f"/api/projects/{QIANWEN_TEMPLATE_ID}/analysis/recompute",
        json={"threshold": 0.25, "question_deweight": False, "simulate": True},
        headers={"X-Session-Id": "sess-a"},
    )
    assert sim_r.status_code == 200
    assert sim_r.json()["simulated"] is True
    assert sim_r.json()["metrics"]["threshold"] == 0.25

    # Clone into session A
    clone_r = client.post(f"/api/projects/{QIANWEN_TEMPLATE_ID}/clone", json={"name": "我的千问实验"}, headers={"X-Session-Id": "sess-a"})
    assert clone_r.status_code == 200
    cid = clone_r.json()["project"]["id"]
    assert clone_r.json()["project"]["is_template"] is False

    # Session B cannot view session A's private clone
    r_b = client.get(f"/api/projects/{cid}", headers={"X-Session-Id": "sess-b"})
    assert r_b.status_code == 404


def test_end_to_end_new_category_project_and_exports(client: TestClient, tmp_path: Path):
    headers = {"X-Session-Id": "sess-beauty"}
    cr = client.post(
        "/api/projects",
        json={"name": "国潮美妆敏感肌精华洞察", "category": "美妆护肤", "brand_name": "清颜实验室"},
        headers=headers,
    )
    assert cr.status_code == 200
    pid = cr.json()["project"]["id"]

    # Create a real 2-page PDF in tmp_path and upload
    pdf_path = tmp_path / "美妆行业研报2026.pdf"
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "2026 China Sensitive Skin Skincare Report: market grew 28.5% to 420B RMB.")
    p2 = doc.new_page()
    p2.insert_text((72, 72), "Forecast 2028 market size 680B RMB, return rate 18% due to irritation.")
    doc.save(str(pdf_path))
    doc.close()

    with pdf_path.open("rb") as f:
        up = client.post(
            f"/api/projects/{pid}/reports/upload",
            files={"files": ("2026美妆研报.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert up.status_code == 200
    assert up.json()["uploaded"][0]["page_count"] == 2

    # Paste Bookmarklet-style JSON comments
    bm_json = json.dumps(
        {
            "source": "小红书敏感肌实测笔记",
            "platform": "小红书",
            "url": "https://www.xiaohongshu.com/explore/demo",
            "items": [
                {"author": "小敏", "likes": 88, "level": "主评", "text": "敏感肌用着很温和不刺痛，吸收也清爽，已经回购第二瓶"},
                {"author": "油皮小王", "likes": 12, "level": "主评", "text": "请问油痘肌夏天用会不会闷痘呀？多少钱一瓶？"},
                {"author": "真实测评", "likes": 65, "level": "主评", "text": "有点搓泥而且价格太贵，用完轻微泛红已退货避雷"},
                {"author": "路人甲", "likes": 3, "level": "主评", "text": "成分表很干净没有酒精香精，不错"},
            ],
        },
        ensure_ascii=False,
    )
    pr = client.post(
        f"/api/projects/{pid}/comments/paste",
        json={"source_name": "小红书敏感肌", "platform": "小红书", "sample_group": "brand_organic", "raw_text": bm_json},
        headers=headers,
    )
    assert pr.status_code == 200
    assert pr.json()["ingested_count"] == 4

    # Human review override on first comment
    cmts = client.get(f"/api/projects/{pid}/comments", headers=headers).json()["items"]
    assert len(cmts) == 4
    rev = client.post(
        f"/api/projects/{pid}/comments/{cmts[0]['id']}/review",
        json={"human_label": "正", "human_note": "高赞真实回购，人工复核确认正面"},
        headers=headers,
    )
    assert rev.status_code == 200

    # Generate baseline strategy
    st = client.post(f"/api/projects/{pid}/strategy/generate", json={"focus_instruction": "聚焦敏感肌温和验证"}, headers=headers)
    assert st.status_code == 200
    assert st.json()["ok"] is True

    # Test Copilot SSE chat in offline algorithmic mode
    chat_r = client.post(f"/api/projects/{pid}/chat", json={"message": "把情感阈值调到 0.20 重算一下"}, headers=headers)
    assert chat_r.status_code == 200
    assert "recompute_sentiment" in chat_r.text

    # Export Word .docx and Markdown
    docx_r = client.get(f"/api/projects/{pid}/export?fmt=docx&include_audit=true", headers=headers)
    assert docx_r.status_code == 200
    assert len(docx_r.content) > 15000

    md_r = client.get(f"/api/projects/{pid}/export?fmt=md&include_audit=true", headers=headers)
    assert md_r.status_code == 200
    assert "研究方法论、样本防控评与数据口径说明" in md_r.text


def test_v2_demo_packs_autopilot_and_inline_refine(client: TestClient):
    headers = {"X-Session-Id": "sess-v2-demo"}
    packs_r = client.get("/api/demo-packs", headers=headers)
    assert packs_r.status_code == 200
    packs = packs_r.json()["packs"]
    assert len(packs) >= 2

    # Create personal sandbox project from built-in Tea Demo Pack
    cr = client.post("/api/projects/from-demo/demo-tea-launch", headers=headers)
    assert cr.status_code == 200
    bundle = cr.json()["bundle"]
    pid = bundle["project"]["id"]
    assert len(bundle["reports"]) == 1
    assert bundle["project"]["metrics"]["n_total"] >= 50
    assert bundle["project"]["metrics"]["promo_suspect"]["n"] >= 20

    # Run SSE Autopilot pipeline end-to-end
    ap_r = client.post(f"/api/projects/{pid}/autopilot", headers=headers)
    assert ap_r.status_code == 200
    assert "event: step_done" in ap_r.text
    assert "event: done" in ap_r.text

    # Verify strategy generated & inline section refine works
    ref_r = client.post(
        f"/api/projects/{pid}/strategy/refine",
        json={"section": "differentiated_strategy", "instruction": "重点加强小红书达人低因实测种草"},
        headers=headers,
    )
    assert ref_r.status_code == 200
    assert ref_r.json()["ok"] is True
    assert "小红书" in json.dumps(ref_r.json()["bundle"]["project"]["strategy"], ensure_ascii=False)


def test_v2_omni_ingest_docx_auto_classify_and_bookmarklet_origin(client: TestClient, tmp_path: Path):
    from docx import Document

    headers = {"X-Session-Id": "sess-v2-omni"}
    cr = client.post(
        "/api/projects",
        json={"name": "轻食代餐新品洞察", "category": "通用消费品", "brand_name": "绿源轻食"},
        headers=headers,
    )
    assert cr.status_code == 200
    pid = cr.json()["project"]["id"]

    # Build a real .docx brief + a commercial-header CSV with promo-like short spam
    docx_path = tmp_path / "2026轻食代餐行业简报.docx"
    d = Document()
    d.add_heading("2026 中国轻食代餐市场洞察", level=1)
    d.add_paragraph("2025 年轻食代餐市场规模达到 520 亿元，同比增长 18.4%，一二线白领渗透率达 34%。")
    d.add_paragraph("预计 2028 年规模有望突破 820 亿元，高蛋白低卡与口感还原成为核心复购因素。")
    d.save(str(docx_path))

    promo_csv = "评论人,笔记评论,获赞数\n" + "\n".join(
        f"水军号{i},太好吃了冲！,{10 + i}" for i in range(1, 21)
    )
    csv_path = tmp_path / "新红导出_热搜评论.csv"
    csv_path.write_text(promo_csv, encoding="utf-8-sig")

    with docx_path.open("rb") as f1, csv_path.open("rb") as f2:
        res = client.post(
            f"/api/projects/{pid}/ingest/auto",
            files=[
                ("files", ("2026轻食代餐行业简报.docx", f1, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
                ("files", ("新红导出_热搜评论.csv", f2, "text/csv")),
            ],
            headers=headers,
        )
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 2
    rpt_item = next(x for x in items if x["kind"] == "report")
    cmt_item = next(x for x in items if x["kind"] == "comments")
    assert rpt_item["page_count"] >= 1
    assert cmt_item["count"] == 20
    assert cmt_item["sample_group"] == "promo_suspect"
    assert cmt_item["promo_warning"] is True

    # Delete comment source & report cleanly
    del_src = client.delete(f"/api/projects/{pid}/comment-sources/{cmt_item['id']}", headers=headers)
    assert del_src.status_code == 200
    del_rpt = client.delete(f"/api/projects/{pid}/reports/{rpt_item['id']}", headers=headers)
    assert del_rpt.status_code == 200

    # Dynamic origin injection in v2 bookmarklet
    bm_r = client.get("/api/bookmarklet?origin=https://demo.insightbench.app")
    assert bm_r.status_code == 200
    assert bm_r.json()["origin"] == "https://demo.insightbench.app"
    assert "https://demo.insightbench.app" in bm_r.json()["source_code"]
    assert "IB_COMMENT_PAYLOAD" in bm_r.json()["source_code"]
