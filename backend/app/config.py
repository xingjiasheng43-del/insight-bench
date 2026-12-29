from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List

APP_NAME = "循证洞察台 · InsightBench"
APP_VERSION = "2.0.0"

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
DATA_DIR = Path(os.getenv("INSIGHTBENCH_DATA_DIR", str(PROJECT_ROOT / "data")))
DB_PATH = DATA_DIR / "insightbench.db"
UPLOADS_DIR = DATA_DIR / "uploads"
EXPORTS_DIR = DATA_DIR / "exports"
SEED_DATA_DIR = BACKEND_DIR / "seed_data"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"

for _d in (DATA_DIR, UPLOADS_DIR, EXPORTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# 3-Tier LLM configuration (Tier 2 optional hosted quota; Tier 3 BYOK via request headers)
DEFAULT_LLM_BASE_URL = os.getenv("DEFAULT_LLM_BASE_URL", "").strip()
DEFAULT_LLM_API_KEY = os.getenv("DEFAULT_LLM_API_KEY", "").strip()
DEFAULT_LLM_MODEL = os.getenv("DEFAULT_LLM_MODEL", "deepseek-chat").strip()
DAILY_FREE_QUOTA = int(os.getenv("DAILY_FREE_QUOTA", "20"))
DAILY_IP_QUOTA = int(os.getenv("DAILY_IP_QUOTA", "80"))
SESSION_TTL_HOURS = int(os.getenv("SESSION_TTL_HOURS", "168"))  # 7 days for public demo sandbox

LLM_PROVIDER_PRESETS: List[Dict[str, str]] = [
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "note": "性价比高，中文研报与推理表现优秀",
    },
    {
        "id": "dashscope",
        "name": "通义千问 (DashScope)",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "default_model": "qwen-plus",
        "note": "阿里云百炼 OpenAI 兼容接口",
    },
    {
        "id": "moonshot",
        "name": "Kimi (Moonshot)",
        "base_url": "https://api.moonshot.cn/v1",
        "default_model": "moonshot-v1-32k",
        "note": "长上下文研报分析稳定",
    },
    {
        "id": "siliconflow",
        "name": "硅基流动 (SiliconFlow)",
        "base_url": "https://api.siliconflow.cn/v1",
        "default_model": "Qwen/Qwen2.5-72B-Instruct",
        "note": "聚合多款开源大模型",
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "note": "官方标准接口",
    },
    {
        "id": "ollama",
        "name": "本地 Ollama",
        "base_url": "http://127.0.0.1:11434/v1",
        "default_model": "qwen2.5:14b",
        "note": "完全离线本地推理",
    },
]

QIANWEN_TEMPLATE_ID = "tpl-qianwen-ai-glasses"
