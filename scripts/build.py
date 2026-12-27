#!/usr/bin/env python3
"""将期刊、索引和共享资源构建为可独立访问的静态站点。"""

import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from jinja2 import Environment, FileSystemLoader, select_autoescape

if __package__:
    from .math_topics import topic_aliases, topic_groups, topic_label
    from .edition import COLUMNS, DOMAINS, FEEDS, archive_titles, load_issues, web_link
else:
    from math_topics import topic_aliases, topic_groups, topic_label
    from edition import COLUMNS, DOMAINS, FEEDS, archive_titles, load_issues, web_link

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
STATIC = ROOT / "scripts" / "static"

# 可视化组件目录:每个条目在 /gallery.html 里渲染一块示例,也是给「每日一理」
# 选型的参考清单。新增一个组件 = 在 viz.js 里实现 + 这里补一条示例。
GALLERY_DEMOS = [
    {
        "id": "cobweb",
        "title": "迭代蛛网图",
        "use": "不动点 / 迭代收敛 / 压缩映射。拖动初始点 x₀ 看 xₙ₊₁=f(xₙ) 收敛到不动点。"
        "参数:fn(表达式)、x0(初值)、xmin/xmax(视窗)、iterations(迭代步数)。",
        "params": {"fn": "cos(x)", "x0": 2.5, "xmin": -0.2, "xmax": 3.3, "iterations": 14},
    },
    {
        "id": "fourier",
        "title": "傅里叶级数逼近",
        "use": "傅里叶级数 / 信号分解 / 收敛与吉布斯现象。拖「项数 N」滑块看部分和如何逼近周期波,"
        "跳变处的过冲永不消失。参数:wave(square/sawtooth/triangle)、terms(初始项数)、maxTerms(滑块上限)。",
        "params": {"wave": "square", "terms": 5, "maxTerms": 30},
    },
    {
        "id": "gradient",
        "title": "梯度下降",
        "use": "优化 / 迭代下山 / 学习率的影响。拖起点或调「学习率 η」滑块看轨迹如何滚向极小值,"
        "η 太大就震荡甚至发散。导数用数值差分,任意 fn 都能跑。"
        "参数:fn、x0(起点)、lr(初始学习率)、maxLr(滑块上限)、xmin/xmax、steps(迭代步数)。",
        "params": {"fn": "0.5*x*x - cos(3*x)", "x0": 2.4, "lr": 0.1, "maxLr": 1.2,
                   "xmin": -3, "xmax": 3, "steps": 24},
    },
    {
        "id": "vectorfield",
        "title": "向量场 / 相图",
        "use": "微分方程 / 动力系统 / 相轨迹。示例是带阻尼的单摆相图,拖动种子点看 RK4 积分出的"
        "流线如何盘旋进平衡点。参数:fx、fy(关于 x,y 的分量)、xmin/xmax/ymin/ymax、density(箭头密度)、"
        "seedX/seedY(种子点)、steps/dt(积分步数与步长)。",
        "params": {"fx": "y", "fy": "-sin(x)-0.3*y", "xmin": -3.6, "xmax": 3.6,
                   "ymin": -3, "ymax": 3, "density": 15, "seedX": -2.5, "seedY": 2.5,
                   "steps": 700, "dt": 0.02},
    },
    {
        "id": "riemann",
        "title": "黎曼和 / 定积分",
        "use": "定积分 / 数值积分 / 极限。拖「矩形数 n」滑块看黎曼和如何逼近曲线下面积,"
        "文本实时对比当前和与真积分。参数:fn、a/b(积分区间)、n(初始矩形数)、maxN(滑块上限)、"
        "rule(left/right/mid 取样)、xmin/xmax(视窗)。",
        "params": {"fn": "0.6*sin(x)+1.4", "a": 0, "b": 5, "n": 6, "maxN": 60,
                   "rule": "left", "xmin": -0.4, "xmax": 5.5},
    },
]


def write_assets(target: Path) -> dict[str, str]:
    """同一页只请求一份公共 CSS。根据文件内容更新缓存标记。"""
    shutil.copytree(STATIC, target, dirs_exist_ok=True)
    css = target / "site.css"
    css.write_bytes((ROOT / "tokens.css").read_bytes() + b"\n" + css.read_bytes())
    (target / ".nojekyll").touch()
    return {
        path.name: f"{path.name}?v={hashlib.sha256(path.read_bytes()).hexdigest()[:12]}"
        for path in target.iterdir() if path.suffix in {".css", ".js"}
    }


def pages(issues: list[dict]):
    for index, issue in enumerate(issues):
        latest = index == len(issues) - 1
        context = dict(issue=issue, prev=issues[index - 1] if index else None,
                       next=None if latest else issues[index + 1], is_latest=latest)
        yield f"issues/{issue['date']}.html", "issue", context
        if latest:
            yield "index.html", "issue", context

    newest = issues[::-1]
    yield "archive.html", "archive", {"issues": newest}
    yield "math.html", "archive", {"column": "theorem", "groups": topic_groups(newest)}
    for column in ("story", "papers", "repos", "news"):
        rows = [issue for issue in newest if column in issue["leads"]]
        domains = {d for row in rows for d in row["feed_domains"].get(column, [])}
        yield COLUMNS[column][1] + ".html", "archive", {
            "column": column, "issues": rows, "domains": [key for key in DOMAINS if key in domains],
        }
    ideas = [issue for issue in newest if issue.get("research_ideas")]
    domains = {item["domain"] for issue in ideas for item in issue["research_ideas"]}
    yield "research.html", "research", {
        "idea_issues": ideas, "idea_domains": [key for key in DOMAINS if key in domains],
    }
    yield "crossover.html", "crossover", {
        "cross_issues": [issue for issue in newest if issue.get("crossover")],
    }
    yield "likes.html", "likes", {}
    yield "gallery.html", "gallery", {"demos": GALLERY_DEMOS}


def render(issues: list[dict], target: Path) -> None:
    env = Environment(
        loader=FileSystemLoader(ROOT / "scripts" / "templates"),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["web_link"] = web_link
    available = {key for issue in issues for key in issue["leads"]}
    env.globals.update(DOMAINS=DOMAINS, FEEDS=FEEDS, COLUMNS=COLUMNS, assets=write_assets(target),
                       archive_columns={k: v for k, v in COLUMNS.items() if k in available},
                       topic_aliases=topic_aliases, topic_label=topic_label)
    # 索引仅在归档页首次输入时载入，兼容 file:// 预览。
    titles = {issue["date"]: archive_titles(issue) for issue in issues}
    data = json.dumps(titles, ensure_ascii=False, separators=(",", ":"))
    index_name = "titles-" + hashlib.sha256(data.encode()).hexdigest()[:12] + ".js"
    (target / index_name).write_text(f"window.FN_TITLES={data};", encoding="utf-8")
    env.globals["index_name"] = index_name
    (target / "issues").mkdir()
    for filename, page, context in pages(issues):
        root = "../" if "/" in filename else ""
        html = env.get_template(page + ".html").render(page=page, root=root, **context)
        (target / filename).write_text(html, encoding="utf-8")


def build(folder: Path, output: Path) -> int:
    issues = load_issues(folder)
    if not issues:
        raise SystemExit(f"[build] {folder} 里没有任何一期")
    # 在同一文件系统完成全站渲染，模板出错时保留上次可用的预览。
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as work:
        staged = Path(work) / "new"
        render(issues, staged)
        previous = Path(work) / "previous"
        if output.exists():
            output.rename(previous)
        try:
            staged.rename(output)
        except OSError:
            if previous.exists():
                previous.rename(output)
            raise
    return len(issues)


if __name__ == "__main__":
    count = build(ROOT / "data" / "daily", SITE)
    print(f"[build] {count} 期已生成 -> {SITE}")
