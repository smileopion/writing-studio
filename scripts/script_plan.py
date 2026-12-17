#!/usr/bin/env python3
"""
Script planner for the writing-studio script writer.

Detects the script genre, extracts explicit constraints, and emits a beat
skeleton. This module produces a deterministic plan only; it does not write
final dialogue, narration, or scene descriptions, and performs no guard
evaluation.

Genres: video / speech / narration / dialogue / generic.

Usage:
    python script_plan.py --text "写一条 60 秒短视频口播脚本，面向新手车主，语气活泼"
    python script_plan.py --text "准备一份发布会演讲稿" --genre speech
"""

import argparse
import json
import re
import sys

GENRE_SIGNALS = {
    "video": ["短视频", "口播", "带货", "抖音", "视频号", "种草视频", "视频脚本",
              "短视频脚本", "直播脚本", "带货脚本"],
    "speech": ["演讲稿", "发言稿", "演讲", "致辞", "汇报发言", "发布会讲稿", "讲话稿"],
    "narration": ["旁白", "解说词", "配音稿", "纪录片解说", "旁白稿", "解说稿"],
    "dialogue": ["剧情", "对话脚本", "短剧", "情景剧", "分镜剧本", "角色对话", "剧本", "对白"],
}

BEATS = [
    {"id": "hook", "name": "开场钩子", "purpose": "前 3–5 秒/第一段抓住注意力",
     "fields": ["画面/场景", "台词/旁白", "动作/提示", "时长"]},
    {"id": "setup", "name": "背景/痛点/目标", "purpose": "交代对象、场景与要解决的问题",
     "fields": ["画面/场景", "台词/旁白", "动作/提示", "时长"]},
    {"id": "body", "name": "主体展开", "purpose": "论证、卖点、情节或知识点分层展开",
     "fields": ["画面/场景", "台词/旁白", "动作/提示", "时长"]},
    {"id": "turn", "name": "转折/高潮/记忆点", "purpose": "反差、案例、金句或情绪峰值",
     "fields": ["画面/场景", "台词/旁白", "动作/提示", "时长"]},
    {"id": "cta", "name": "收尾/行动号召", "purpose": "总结要点、引导互动或明确下一步",
     "fields": ["画面/场景", "台词/旁白", "动作/提示", "时长"]},
]

CONSTRAINT_PATTERNS = {
    "audience": [r"面向[^，。；,]*", r"受众[^，。；,]*", r"给[^，。；,]*看"],
    "length": [r"\d+\s*(秒|分钟|字|分钟内|秒内)", r"时长[^，。；,]*", r"篇幅[^，。；,]*"],
    "tone": [r"风格[^，。；,]*", r"语气[^，。；,]*", r"正式|活泼|专业|亲切|严谨|简洁|口语化"],
    "speaker": [r"角色[^，。；,]*", r"第一人称|第二人称|第三人称"],
}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def detect_genre(text: str, hint: str | None = None) -> tuple[str, list[str]]:
    if hint and hint in GENRE_SIGNALS:
        return hint, [hint]
    normalized = _normalize(text)
    signals: dict[str, list[str]] = {}
    for genre, words in GENRE_SIGNALS.items():
        hits = [w for w in words if w.lower() in normalized]
        if hits:
            signals[genre] = hits
    if not signals:
        return "generic", []
    genre = max(signals, key=lambda g: len(signals[g]))
    return genre, signals[genre]


def extract_constraints(text: str) -> dict:
    constraints: dict[str, list[str]] = {}
    for key, patterns in CONSTRAINT_PATTERNS.items():
        hits: list[str] = []
        for pat in patterns:
            hits.extend(re.findall(pat, text))
        if hits:
            constraints[key] = sorted(set(hits))
    return constraints


def plan_script(text: str, genre_hint: str | None = None) -> dict:
    if not text.strip():
        return {"genre": "generic", "signals": [], "constraints": {},
                "beats": [], "note": "empty request"}

    genre, signals = detect_genre(text, genre_hint)
    constraints = extract_constraints(text)
    beats = [dict(beat) for beat in BEATS]

    note = ""
    if genre == "generic":
        note = "体裁信号不足；按通用脚本骨架处理，成稿前向用户确认体裁与篇幅。"
    elif "length" not in constraints:
        note = "未指定时长/篇幅；按体裁默认篇幅规划，成稿前核对。"

    return {
        "genre": genre,
        "signals": signals,
        "constraints": constraints,
        "beats": beats,
        "note": note,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Writing-studio script planner")
    parser.add_argument("--text", required=True, help="Script request")
    parser.add_argument("--genre", choices=list(GENRE_SIGNALS) + ["generic"],
                        help="Override detected genre")
    args = parser.parse_args()
    print(json.dumps(plan_script(args.text, args.genre), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
