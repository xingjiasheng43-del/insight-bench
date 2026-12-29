from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx

from ..config import (
    DAILY_FREE_QUOTA,
    DAILY_IP_QUOTA,
    DEFAULT_LLM_API_KEY,
    DEFAULT_LLM_BASE_URL,
    DEFAULT_LLM_MODEL,
)
from ..db import check_and_increment_quota, get_quota_used


@dataclass
class LLMContext:
    tier: str  # "byok" | "hosted" | "offline"
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    quota_used: int = 0
    quota_limit: int = DAILY_FREE_QUOTA
    note: str = ""

    def to_public_dict(self) -> Dict[str, Any]:
        return {
            "tier": self.tier,
            "model": self.model or ("本地实证统计引擎" if self.tier == "offline" else ""),
            "base_url": self.base_url if self.tier == "byok" else ("hosted" if self.tier == "hosted" else ""),
            "quota_used": self.quota_used,
            "quota_limit": self.quota_limit,
            "note": self.note,
        }


def resolve_llm_context(
    session_id: str,
    byok_base_url: str = "",
    byok_api_key: str = "",
    byok_model: str = "",
    consume_quota: bool = False,
    client_ip: str = "",
) -> LLMContext:
    byok_key = (byok_api_key or "").strip()
    byok_url = (byok_base_url or "").strip().rstrip("/")
    byok_mod = (byok_model or "").strip()

    if byok_key and byok_url:
        return LLMContext(
            tier="byok",
            base_url=byok_url,
            api_key=byok_key,
            model=byok_mod or "deepseek-chat",
            note="自带 API Key 已连接（仅保存在你的浏览器本地，不限额度）",
        )

    used = get_quota_used(session_id)
    ip_key = f"ip:{client_ip.strip()}" if client_ip and client_ip.strip() not in ("", "testclient") else ""
    ip_used = get_quota_used(ip_key) if ip_key else 0

    if DEFAULT_LLM_API_KEY and DEFAULT_LLM_BASE_URL:
        if consume_quota:
            if ip_key and ip_used >= DAILY_IP_QUOTA:
                return LLMContext(
                    tier="offline",
                    quota_used=used,
                    quota_limit=DAILY_FREE_QUOTA,
                    note="当前网络今日体验额度已达上限，已平滑切至本地实证统计引擎；填入自有 API Key 可不限量使用",
                )
            ok, new_used = check_and_increment_quota(session_id, DAILY_FREE_QUOTA)
            if ok:
                if ip_key:
                    check_and_increment_quota(ip_key, DAILY_IP_QUOTA)
                return LLMContext(
                    tier="hosted",
                    base_url=DEFAULT_LLM_BASE_URL.rstrip("/"),
                    api_key=DEFAULT_LLM_API_KEY,
                    model=DEFAULT_LLM_MODEL,
                    quota_used=new_used,
                    quota_limit=DAILY_FREE_QUOTA,
                    note=f"云端托管 AI 模型已就绪（今日已用 {new_used}/{DAILY_FREE_QUOTA} 次）",
                )
            return LLMContext(
                tier="offline",
                quota_used=new_used,
                quota_limit=DAILY_FREE_QUOTA,
                note="今日云端体验额度已用完，已自动切至本地实证引擎；填入自有 Key 可不限量继续深度推理",
            )
        if used < DAILY_FREE_QUOTA and (not ip_key or ip_used < DAILY_IP_QUOTA):
            return LLMContext(
                tier="hosted",
                base_url=DEFAULT_LLM_BASE_URL.rstrip("/"),
                api_key=DEFAULT_LLM_API_KEY,
                model=DEFAULT_LLM_MODEL,
                quota_used=used,
                quota_limit=DAILY_FREE_QUOTA,
                note=f"云端托管 AI 模型开箱即用（今日已用 {used}/{DAILY_FREE_QUOTA} 次）",
            )

    return LLMContext(
        tier="offline",
        quota_used=used,
        quota_limit=DAILY_FREE_QUOTA,
        note="本地实证统计引擎运行中（全量支持文档解析、去水军分析、防幻觉体检与报告导出；配置 AI Key 可解锁深度动态归纳与改写）",
    )


async def call_chat_completion(
    ctx: LLMContext,
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]] = None,
    temperature: float = 0.2,
    json_mode: bool = False,
) -> Dict[str, Any]:
    if ctx.tier == "offline" or not ctx.api_key or not ctx.base_url:
        raise RuntimeError("LLM is in offline mode")

    url = f"{ctx.base_url}/chat/completions"
    payload: Dict[str, Any] = {
        "model": ctx.model,
        "messages": messages,
        "temperature": temperature,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {ctx.api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        return resp.json()


async def test_llm_connection(base_url: str, api_key: str, model: str) -> Dict[str, Any]:
    ctx = LLMContext(tier="byok", base_url=base_url.rstrip("/"), api_key=api_key.strip(), model=model.strip() or "deepseek-chat")
    try:
        data = await call_chat_completion(
            ctx,
            messages=[{"role": "user", "content": "请回复 OK 两个字母，证明连通性正常。"}],
            temperature=0.0,
        )
        reply = data["choices"][0]["message"].get("content", "").strip()
        return {"ok": True, "reply": reply[:60], "model": ctx.model}
    except httpx.HTTPStatusError as e:
        detail = e.response.text[:240]
        return {"ok": False, "error": f"HTTP {e.response.status_code}: {detail}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def safe_parse_json_block(text: str) -> Optional[Dict[str, Any]]:
    raw = (text or "").strip()
    if not raw:
        return None
    if raw.startswith("```"):
        lines = raw.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines).strip()
    try:
        return json.loads(raw)
    except Exception:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(raw[start : end + 1])
            except Exception:
                return None
    return None
