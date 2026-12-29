"""
循证洞察台 · 本地评论采集伴侣模板（可选高阶扩展）

用途：
  当研究小组需要在自己电脑上使用持久化登录态（已有账号合法访问）批量归档评论时，
  可将原始采集结果规范为下方 JSON 格式，直接拖入 InsightBench 网页端导入。

合规说明：
  本模板仅规范本地数据结构，不绕过任何平台登录校验、验证码或反爬限制。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List


def save_insightbench_json(
    output_path: Path,
    source_title: str,
    platform: str,
    url: str,
    comments: List[Dict],
) -> Path:
    payload = {
        "source": source_title,
        "title": source_title,
        "platform": platform,
        "url": url,
        "extracted_at": datetime.now().isoformat(timespec="seconds"),
        "items": [
            {
                "platform": c.get("platform", platform),
                "level": c.get("level", "主评"),
                "author": str(c.get("author", "")),
                "date": str(c.get("date", "")),
                "region": str(c.get("region", "")),
                "likes": int(c.get("likes", 0) or 0),
                "text": str(c.get("text", "")).strip(),
            }
            for c in comments
            if str(c.get("text", "")).strip()
        ],
    }
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


if __name__ == "__main__":
    sample = [
        {"author": "示例用户A", "likes": 18, "level": "主评", "text": "敏感肌用起来很温和不刺痛，就是价格稍微贵了点"},
        {"author": "示例用户B", "likes": 2, "level": "主评", "text": "请问油痘肌夏天用会不会闷痘呀？"},
    ]
    out = save_insightbench_json(
        Path("sample_export.json"),
        source_title="小红书示例笔记",
        platform="小红书",
        url="https://www.xiaohongshu.com/",
        comments=sample,
    )
    print(f"已生成标准导入包: {out.resolve()}")
