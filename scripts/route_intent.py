#!/usr/bin/env python3
"""
Deterministic intent router for the writing-studio orchestrator.

Classifies a request into summarize / create / polish / chain and suggests the
pipeline stages. This module performs no writing and no guard evaluation; it
only exposes keyword signals and a conservative default so the orchestrator can
confirm the route against context.

Pipeline stages:
    summarize -> ["summarize"]
    create    -> ["create"]
    polish    -> ["polish"]
    chain     -> ["summarize", "create", "polish"]

Usage:
    python route_intent.py --text "先总结材料，再写一篇推文，最后润色定稿"
"""

import argparse
import json
import re
import sys

KEYWORDS = {
    "summarize": [
        "总结", "摘要", "归纳", "提炼", "精简", "概括", "纪要要点", "会议结论",
        "待办", "划重点", "压缩成要点", "要点",
    ],
    "create": [
        "写一篇", "写一份", "写一条", "写个", "创作", "生成", "起草", "种草笔记",
        "推文", "公众号文章", "邮件", "演讲稿", "发言稿", "短视频脚本", "视频脚本",
        "口播", "口播稿", "短剧", "文案", "标题",
    ],
    "polish": [
        "润色", "修改", "打磨", "改写", "优化表达", "改通顺", "纠错", "语病",
        "调整语气", "换风格", "正式化", "活泼化", "专业化", "精简语句", "对照修改",
    ],
}

CHAIN_CUES = [
    "先", "再", "最后", "根据这些材料", "出定稿", "初稿", "成稿", "一条龙", "全套",
    "从素材到成稿", "写完再改",
]

# Tie-break priority when scores are equal.
PRIORITY = ["chain", "polish", "create", "summarize"]

PIPELINES = {
    "summarize": ["summarize"],
    "create": ["create"],
    "polish": ["polish"],
    "chain": ["summarize", "create", "polish"],
    "unknown": [],
}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _matched(text: str, words: list[str]) -> list[str]:
    return [w for w in words if w.lower() in text]


def classify(text: str) -> dict:
    normalized = _normalize(text)
    if not normalized:
        return {"intent": "unknown", "scores": {}, "signals": {},
                "pipeline": PIPELINES["unknown"], "note": "empty request"}

    signals = {intent: _matched(normalized, words) for intent, words in KEYWORDS.items()}
    scores = {intent: len(words) for intent, words in signals.items()}

    chain_hits = _matched(normalized, CHAIN_CUES)
    has_create = scores["create"] > 0
    has_source = scores["summarize"] > 0
    has_polish = scores["polish"] > 0

    # Chain: explicit multi-step cue spanning at least two stages, or a source
    # plus a finished-draft goal.
    is_chain = bool(chain_hits) and ((has_source and has_create) or
                                     (has_create and has_polish) or
                                     (has_source and has_polish))
    if not is_chain and ("定稿" in normalized or "成稿" in normalized) and has_create:
        is_chain = True

    if is_chain:
        intent = "chain"
    else:
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], PRIORITY.index(kv[0])))
        intent = ranked[0][0] if ranked[0][1] > 0 else "unknown"

    note = ""
    if intent == "unknown":
        note = "信号不足；按保守单步处理并向用户确认方向。"
    elif intent == "chain":
        note = "多步链路：提炼锚点 → 初稿创作 → 润色定稿。"

    return {
        "intent": intent,
        "scores": scores,
        "signals": signals,
        "chain_cues": chain_hits,
        "pipeline": PIPELINES[intent],
        "note": note,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Writing-studio intent router")
    parser.add_argument("--text", required=True, help="User request")
    args = parser.parse_args()
    print(json.dumps(classify(args.text), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
