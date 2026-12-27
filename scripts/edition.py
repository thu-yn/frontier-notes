"""整理期刊和目录数据。保持历史锚点与收藏 ID 的规则一致。"""

import hashlib
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

WEEKDAYS = "一二三四五六日"
KANJI_DIGITS = "〇一二三四五六七八九"


def _kanji_md(n: int) -> str:
    """月/日数字转汉字纪年写法(1-31,不带前导零),如 7→七、10→十、21→二十一。"""
    if n < 10:
        return KANJI_DIGITS[n]
    if n == 10:
        return "十"
    tens, ones = divmod(n, 10)
    s = "十" if tens == 1 else KANJI_DIGITS[tens] + "十"
    return s + (KANJI_DIGITS[ones] if ones else "")


# 领域 id → (显示名, 标签色)。与 prompts/summarize.md 的领域体系保持一致
DOMAINS = {
    "ai": ("AI·大模型", "#2440b3"),
    "embodied": ("具身智能", "#0d7a68"),
    "chip": ("半导体", "#8a5a12"),
    "bio": ("生物医学", "#a83a52"),
    "quantum": ("量子计算", "#6b3fa0"),
    "ai4s": ("AI4Science", "#0b6f8a"),
    "energy": ("新能源", "#3f7d20"),
    "space": ("商业航天", "#4a5a8a"),
}


# 多条目栏目在期刊 JSON 中的字段名、英文短标题。
FEEDS = {
    "ideas": ("research_ideas", "Ideas"),
    "papers": ("papers", "Papers"),
    "repos": ("repos", "Repos"),
    "news": ("news", "News"),
}

# 专栏目录、跨期索引与阅读页共用栏目名和归档地址。
COLUMNS = {
    "ideas": ("研究点", "research"),
    "theorem": ("每日一理", "math"),
    "crossover": ("思想碰撞", "crossover"),
    "story": ("故事里的原理", "stories"),
    "papers": ("论文", "papers"),
    "repos": ("开源", "repos"),
    "news": ("资讯", "news"),
}


def item_id(item: dict, section: str, date: str) -> str:
    """给每条内容生成稳定 ID:{date}:{section}:{url 的 sha1 前 10 位}(url 缺失时用标题)。"""
    key = (
        item.get("url")
        or item.get("title")
        or item.get("title_zh")
        or item.get("name")
        or ""
    )
    h = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]
    return f"{date}:{section}:{h}"


def web_link(value) -> str:
    """外部来源只使用 HTTP(S) 链接。站内 URL 直接由模板生成。"""
    try:
        parsed = urlsplit(str(value))
        if parsed.scheme in {"https", "http"} and parsed.hostname:
            return str(value)
    except ValueError:
        pass
    return ""


def prepare_issue(issue: dict, number: int) -> None:
    day = date.fromisoformat(issue["date"])
    issue["issue_no"] = number
    issue["weekday"] = "星期" + WEEKDAYS[day.weekday()]
    issue["date_cn_kanji"] = (
        "".join(KANJI_DIGITS[int(c)] for c in str(day.year))
        + "年" + _kanji_md(day.month) + "月" + _kanji_md(day.day) + "日"
    )
    counts = {}
    leads = {}
    seen = set()
    issue["feed_domains"] = {}
    for anchor, (key, _) in FEEDS.items():
        entries = issue.get(key) or []
        if not entries:
            continue
        used = set()
        domains = set()
        for position, item in enumerate(entries, 1):
            domain = item.get("domain")
            item["domain"] = domain if domain in DOMAINS else "ai"
            item["id"] = item_id(item, anchor, issue["date"])
            # 同一来源可能在同一栏目出现两次。保留首条的历史收藏 ID。
            if item["id"] in used:
                item["id"] += f"-{position}"
            used.add(item["id"])
            item["headline"] = item.get("title_zh") or item.get("title") or item.get("name")
            domains.add(item["domain"])
        seen.update(domains)
        issue["feed_domains"][anchor] = [domain for domain in DOMAINS if domain in domains]
        counts[anchor] = len(entries)
        leads[anchor] = entries[0]["headline"]
    if issue.get("math_note"):
        counts["theorem"] = 1
        leads["theorem"] = issue["math_note"].get("name", "")
    if issue.get("crossover"):
        counts["crossover"] = len(issue["crossover"].get("angles") or [])
        leads["crossover"] = issue["crossover"].get("theory", "")
    if issue.get("story"):
        counts["story"] = 1
        leads["story"] = issue["story"]["title"]
    issue["leads"] = leads
    issue["sections"] = [(key, label, counts[key]) for key, (label, _) in COLUMNS.items() if key in counts]
    issue["domains"] = [domain for domain in DOMAINS if domain in seen]


def archive_titles(issue: dict) -> list[tuple[str, str]]:
    """搜索结果能直接跳转到对应条目，目录不用复制整期正文。"""
    titles = []
    for anchor, _, _ in issue["sections"]:
        if anchor not in FEEDS:
            titles.append((anchor, issue["leads"][anchor]))
        else:
            titles.extend((item["id"], item["headline"]) for item in issue[FEEDS[anchor][0]])
    return titles


def load_issues(folder: Path) -> list[dict]:
    issues = []
    for path in sorted(folder.glob("*.json")):
        issue = json.loads(path.read_text(encoding="utf-8"))
        if issue.get("date") != path.stem:
            raise ValueError(f"{path}: 期刊日期与文件名不一致")
        prepare_issue(issue, len(issues) + 1)
        issues.append(issue)
    return issues
