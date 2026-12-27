#!/usr/bin/env python3
"""校验期刊日期、必需栏目和页面渲染所需的基本结构。"""

import argparse
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

if __package__:
    from .edition import web_link
    from .math_topics import check_topic, compact, history
else:
    from edition import web_link
    from math_topics import check_topic, compact, history

ROOT = Path(__file__).resolve().parent.parent
STORY_START = "2026-12-27"


def check_story(data: dict, previous: list[dict]) -> None:
    """旧期不补写故事。新期把揭晓部分与三个自然段分开，目录只取标题和开头。"""
    if data["date"] < STORY_START and "story" not in data:
        return
    story = data.get("story")
    if not isinstance(story, dict):
        raise ValueError("缺少故事里的原理 story")

    def single_line(text) -> bool:
        return isinstance(text, str) and bool(text.strip()) and len(text.splitlines()) == 1

    for key in ("title", "field", "principle", "explanation"):
        if not single_line(story.get(key)):
            raise ValueError(f"story.{key} 必须是一段非空文字")
    paragraphs = story.get("paragraphs")
    if (not isinstance(paragraphs, list) or len(paragraphs) != 3
            or not all(single_line(p) for p in paragraphs)
            or len({p.strip() for p in paragraphs}) != 3):
        raise ValueError("story.paragraphs 必须恰好有三个不同的非空自然段")
    name = compact(story["principle"])
    if not name or any(name in compact(p) for p in [story["title"], data["editor_note"], *paragraphs]):
        raise ValueError("story.principle 必须是有效名称，且只能在故事结尾揭晓")
    if name in (compact(data["math_note"]["name"]), compact(data["crossover"].get("theory") or "")):
        raise ValueError("story 不应与本期每日一理或思想碰撞使用同一原理")
    source = story.get("source")
    if (not isinstance(source, dict) or not single_line(source.get("title"))
            or not web_link(source.get("url"))):
        raise ValueError("story.source 需要出处题名和 HTTP(S) 链接")
    for issue in previous:
        old = issue.get("story")
        if old and compact(old["principle"]) == name:
            raise ValueError(f"story 与 {issue['date']} 的《{old['title']}》原理重复，请换题")


def validate_issue(path: Path, expected_date: str) -> dict:
    date.fromisoformat(expected_date)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("date") != expected_date:
        raise ValueError(f"{path}: date 必须是 {expected_date}")
    for key, kind in (("editor_note", str), ("math_note", dict), ("crossover", dict)):
        if not isinstance(data.get(key), kind) or not data[key]:
            raise ValueError(f"{path}: 缺少或无效的 {key}")
    for key in ("papers", "repos", "news", "research_ideas"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"{path}: {key} 必须是数组")
        if any(not isinstance(item, dict) for item in data[key]):
            raise ValueError(f"{path}: {key} 条目必须是对象")
    if not any(data[key] for key in ("papers", "repos", "news")):
        raise ValueError(f"{path}: 论文、仓库、资讯不能全部为空")

    cx = data["crossover"]
    for key in ("theory", "pc_problem", "bridge", "angles"):
        if not cx.get(key):
            print(f"::warning::crossover 缺 {key}")
    angles = cx.get("angles") or []
    if not isinstance(angles, list) or any(not isinstance(a, dict) for a in angles):
        raise ValueError(f"{path}: crossover.angles 必须是对象数组")
    if not 3 <= len(angles) <= 4:
        print(f"::warning::crossover.angles 有 {len(angles)} 条,规范要求 3-4 条")
    dims = [str(a.get("dim", "")) for a in angles]
    hit = sum(any(core in dim for dim in dims) for core in ("复杂度", "存储", "算法优化"))
    if hit < 2:
        print(f"::warning::crossover.angles 维度 {dims} 只覆盖了 {hit} 个核心维度")
    for i, angle in enumerate(angles, 1):
        if not all(angle.get(key) for key in ("idea", "gain", "cost")):
            print(f"::warning::crossover.angles[{i}] 缺 idea/gain/cost")

    note = data["math_note"]
    previous = history(path.parent, expected_date)
    check_topic(note, previous, cx)
    check_story(data, previous)
    for key in ("name_en", "statement"):
        if not isinstance(note.get(key), str) or not note[key].strip():
            raise ValueError(f"{path}: 缺少或无效的 math_note.{key}")

    components = {"cobweb", "fourier", "gradient", "vectorfield", "riemann"}
    viz = note.get("viz")
    if viz:
        if not isinstance(viz, dict):
            raise ValueError(f"{path}: math_note.viz 必须是对象")
        kind = viz.get("type")
        if kind == "custom":
            if not (viz.get("html") and viz.get("script")):
                print("::warning::math_note.viz 为 custom 但缺 html 或 script")
        elif kind in components:
            if not isinstance(viz.get("params"), dict):
                print(f"::warning::math_note.viz 组件 {kind} 缺 params 字典")
        else:
            print(f"::warning::math_note.viz.type 未知: {kind!r}")
    print(f"✓ 期刊校验通过: {path}")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    today = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    parser.add_argument("--date", default=today)
    args = parser.parse_args()
    try:
        validate_issue(ROOT / "data" / "daily" / f"{args.date}.json", args.date)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
