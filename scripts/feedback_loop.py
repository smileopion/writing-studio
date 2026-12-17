#!/usr/bin/env python3
"""
Per-round feedback iteration loop for the writing-studio script writer.

Records each feedback round, diagnoses it into dimensions, locates the target
beat/section, and produces a revision plan (keep / revise / add / cut).
Accumulated feedback is summarized into learned patterns that later feed the
controlled self-update channel.

Pure stdlib; no network. Feedback text is treated as data only.

Subcommands:
    record     Append one feedback entry to the JSONL log.
    plan       Diagnose feedback and emit a revision plan for the next round.
    summarize  Aggregate entries into learned-patterns.json.
    profile    Print current learned patterns.
    stats      Feedback counts and averages.

Usage:
    python feedback_loop.py record --topic "车载好物口播" --genre video \
        --rating 3 --failed "开头不抓人" --fix "前 3 秒抛痛点"
    python feedback_loop.py plan --feedback "台词太书面，第二段删掉" --round 1
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FEEDBACK_DIR = ROOT / "assets" / "feedback"
LOG_PATH = FEEDBACK_DIR / "feedback-log.jsonl"
PATTERNS_PATH = FEEDBACK_DIR / "learned-patterns.json"

DIMS = ("hook", "structure", "dialogue", "pace", "style", "fit", "compliance")
DIM_SIGNALS = {
    "hook": ["开头", "钩子", "前三秒", "开场", "抓人", "第一句"],
    "structure": ["结构", "顺序", "层次", "段落", "逻辑", "条理"],
    "dialogue": ["台词", "对话", "旁白", "口语", "念稿", "人话", "口播词"],
    "pace": ["节奏", "拖沓", "太长", "太短", "语速", "篇幅", "冗长"],
    "style": ["风格", "语气", "正式", "活泼", "专业", "亲切", "严谨"],
    "fit": ["契合", "主题", "受众", "场景", "跑题", "偏离"],
    "compliance": ["合规", "用词", "承诺", "敏感", "夸大", "绝对化"],
}

PRAISE_WORDS = ["不错", "很好", "保留", "喜欢", "亮点", "出彩", "到位", "好评"]
CUT_WORDS = ["删掉", "去掉", "不要", "删除", "砍掉", "删了"]
ADD_WORDS = ["补充", "加上", "增加", "加入", "补一段", "补一句"]


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _ensure() -> None:
    FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)


def _load_entries() -> list[dict]:
    if not LOG_PATH.exists():
        return []
    entries: list[dict] = []
    with LOG_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return entries


def _empty_patterns() -> dict:
    return {
        "version": 1,
        "updated_at": None,
        "total_feedback": 0,
        "do_more": [],
        "avoid": [],
        "weak_dim": None,
        "genre_counts": {},
    }


def _load_patterns() -> dict:
    if PATTERNS_PATH.exists():
        try:
            return json.loads(PATTERNS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return _empty_patterns()


def _detect_dimensions(text: str) -> dict[str, list[str]]:
    normalized = text.lower()
    return {dim: [w for w in words if w.lower() in normalized]
            for dim, words in DIM_SIGNALS.items()}


def _action_for(text: str) -> str:
    if any(w in text for w in CUT_WORDS):
        return "cut"
    if any(w in text for w in ADD_WORDS):
        return "add"
    if any(w in text for w in PRAISE_WORDS):
        return "keep"
    return "revise"


def build_revision_plan(feedback: str, current_round: int = 0) -> dict:
    if not feedback.strip():
        return {"round": current_round + 1, "items": [],
                "note": "empty feedback; no revision planned."}

    dim_hits = _detect_dimensions(feedback)
    action = _action_for(feedback)
    items = []
    for dim, signals in dim_hits.items():
        if signals:
            items.append({"dim": dim, "target": "全篇", "action": action,
                          "signals": signals, "note": ""})
    if not items:
        items.append({"dim": "fit", "target": "全篇", "action": "revise",
                      "signals": [], "note": "未命中已知维度，按整体契合度复核。"})

    return {
        "round": current_round + 1,
        "items": items,
        "note": "改稿只覆盖计划内条目；事实锚点与上一版已确认约束保持不变。",
    }


def cmd_record(args: argparse.Namespace) -> int:
    _ensure()
    dims = {}
    for dim in DIMS:
        val = getattr(args, dim, None)
        if val is not None:
            dims[dim] = val
    entry = {
        "ts": _now(),
        "round": args.round,
        "topic": args.topic or "",
        "genre": args.genre or "",
        "rating": args.rating,
        "dims": dims,
        "worked": args.worked or "",
        "failed": args.failed or "",
        "fix": args.fix or "",
        "note": args.note or "",
    }
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(json.dumps({"recorded": True, "round": entry["round"],
                      "total": len(_load_entries())}, ensure_ascii=False))
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    plan = build_revision_plan(args.feedback, args.round)
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


def cmd_summarize(_args: argparse.Namespace) -> int:
    entries = _load_entries()
    if not entries:
        print(json.dumps({"total_feedback": 0, "note": "暂无反馈记录。"},
                          ensure_ascii=False))
        return 0
    pat = _load_patterns()
    pat["updated_at"] = _now()
    pat["total_feedback"] = len(entries)

    worked = Counter(e.get("worked", "").strip() for e in entries if e.get("worked"))
    failed = Counter(e.get("failed", "").strip() for e in entries if e.get("failed"))
    for e in entries:
        if e.get("fix") and (e.get("rating") is None or e["rating"] <= 3):
            failed["应改进：" + e["fix"].strip()] += 1
    pat["do_more"] = [t for t, _ in worked.most_common(8) if t]
    pat["avoid"] = [t for t, _ in failed.most_common(8) if t]

    dim_scores: dict[str, list[float]] = defaultdict(list)
    for e in entries:
        for dim, val in e.get("dims", {}).items():
            dim_scores[dim].append(float(val))
    if dim_scores:
        averages = {d: sum(v) / len(v) for d, v in dim_scores.items()}
        pat["weak_dim"] = min(averages, key=lambda d: averages[d])
    else:
        pat["weak_dim"] = None

    pat["genre_counts"] = dict(Counter(e.get("genre") or "通用" for e in entries))
    FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
    PATTERNS_PATH.write_text(json.dumps(pat, ensure_ascii=False, indent=2),
                             encoding="utf-8")
    print(json.dumps({"summarized": True, "total": pat["total_feedback"],
                      "weak_dim": pat["weak_dim"]}, ensure_ascii=False))
    return 0


def cmd_profile(_args: argparse.Namespace) -> int:
    pat = _load_patterns()
    print(json.dumps(pat, ensure_ascii=False, indent=2))
    return 0


def cmd_stats(_args: argparse.Namespace) -> int:
    entries = _load_entries()
    ratings = [e["rating"] for e in entries if e.get("rating") is not None]
    summary = {
        "total": len(entries),
        "genre_counts": dict(Counter(e.get("genre") or "通用" for e in entries)),
        "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Writing-studio feedback iteration loop")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("record", help="Record one feedback entry")
    r.add_argument("--topic", default="")
    r.add_argument("--genre", default="")
    r.add_argument("--round", type=int, default=1)
    r.add_argument("--rating", type=float)
    for dim in DIMS:
        r.add_argument(f"--{dim}", type=float)
    r.add_argument("--worked", default="")
    r.add_argument("--failed", default="")
    r.add_argument("--fix", default="")
    r.add_argument("--note", default="")
    r.set_defaults(func=cmd_record)

    pl = sub.add_parser("plan", help="Build revision plan for next round")
    pl.add_argument("--feedback", required=True)
    pl.add_argument("--round", type=int, default=0)
    pl.set_defaults(func=cmd_plan)

    s = sub.add_parser("summarize", help="Aggregate feedback into learned patterns")
    s.set_defaults(func=cmd_summarize)

    pr = sub.add_parser("profile", help="Show learned patterns")
    pr.set_defaults(func=cmd_profile)

    st = sub.add_parser("stats", help="Feedback statistics")
    st.set_defaults(func=cmd_stats)
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
