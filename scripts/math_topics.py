"""每日一理的选题、发布检查和归档共用同一份历史。"""

import argparse
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

DAILY = Path(__file__).resolve().parents[1] / "data" / "daily"


class RepeatedTopic(ValueError):
    """本期数学内容需要换题，其他栏目可以保留。"""


def compact(value: str) -> str:
    text = unicodedata.normalize("NFKD", value.casefold())
    text = re.sub(r"(?<=[a-z])['’]s\b", "", text)
    return "".join(c for c in text if c.isalnum())


# 每组首项是归档显示名。只收录等价称呼，不按共同人名或关键词合并。
ALIAS_GROUPS = [
    ("巴拿赫不动点定理", "巴纳赫不动点定理", "压缩映射原理", "压缩映射定理",
     "Banach fixed point theorem", "Banach contraction principle", "Contraction mapping theorem",
     "Contraction mapping principle"),
    ("中心极限定理", "中心极限法则", "Central limit theorem", "CLT"),
    ("奇异值分解", "矩阵奇异值分解", "奇异值分解定理", "SVD", "Singular value decomposition"),
    ("傅里叶级数", "傅立叶级数", "傅里叶级数展开", "傅里叶级数收敛定理", "Fourier series",
     "傅里叶级数的狄利克雷收敛定理", "狄利克雷收敛定理", "Dirichlet's convergence theorem",
     "Fourier series & Dirichlet's convergence theorem"),
    ("拉格朗日乘子法", "拉格朗日乘数法", "拉格朗日乘子定理", "Lagrange multipliers",
     "Method of Lagrange multipliers"),
    ("皮卡–林德洛夫存在唯一性定理", "皮卡–林德勒夫存在唯一性定理", "皮卡林德洛夫定理",
     "皮卡林德勒夫定理", "Picard–Lindelöf theorem", "Picard–Lindelöf existence–uniqueness theorem"),
    ("牛顿迭代法", "牛顿法", "牛顿拉夫森法", "Newton's method", "Newton method", "Newton–Raphson method"),
    ("高斯散度定理", "散度定理", "高斯公式", "Gauss's divergence theorem", "Divergence theorem",
     "Gauss–Ostrogradsky theorem"),
    ("詹森不等式", "琴生不等式", "延森不等式", "Jensen's inequality", "Jensen inequality"),
    ("柯西–施瓦茨不等式", "柯西–许瓦茨不等式", "Cauchy-Schwarz inequality"),
    ("留数定理", "柯西留数定理", "Cauchy's residue theorem", "Residue theorem"),
    ("泰勒定理", "泰勒公式", "Taylor's theorem", "Taylor theorem"),
    ("佩龙–弗罗贝尼乌斯定理", "佩龙–弗罗贝纽斯定理", "Perron–Frobenius theorem"),
    ("李雅普诺夫稳定性定理", "李雅普诺夫直接法", "李雅普诺夫第二法", "Lyapunov stability theorem",
     "Lyapunov's second method", "Lyapunov's direct method"),
    ("香农采样定理", "奈奎斯特香农采样定理", "Nyquist–Shannon sampling theorem"),
    ("约翰逊–林登斯特劳斯引理", "JL 引理", "Johnson–Lindenstrauss lemma"),
    ("霍夫丁不等式", "Hoeffding 不等式", "Hoeffding's inequality"),
    ("拉奥–布莱克韦尔定理", "拉奥布莱克威尔定理", "Rao–Blackwell theorem", "Rao-Blackwellization"),
    ("可选停时定理", "可选停止定理", "Doob 可选停时定理", "Optional stopping theorem",
     "Doob's optional stopping theorem"),
    ("格林公式", "格林定理", "Green's theorem"),
    ("布劳威尔不动点定理", "布劳尔不动点定理", "Brouwer fixed-point theorem"),
]
ALIASES = {compact(alias): group[0] for group in ALIAS_GROUPS for alias in group}


def topic_keys(note: dict) -> set[str]:
    """中文名、英文名任一匹配即可。限定同名异义定理时保留必要的学科信息。"""
    keys = set()
    for label in (note.get("name"), note.get("name_en")):
        if not isinstance(label, str):
            continue
        title = unicodedata.normalize("NFKC", label).strip()
        base = re.split(r"[(【:：]|——|\s[–—]\s", title, maxsplit=1)[0]
        key = compact(base)
        if not key:
            continue
        if key in {"刘维尔定理", "liouvillestheorem", "liouvilletheorem"}:
            context = " ".join(str(note.get(k, "")) for k in ("name", "name_en", "field")).casefold()
            if re.search("复分析|复变|complex analysis|整函数", context):
                keys.add("刘维尔定理（复分析）")
            else:
                keys.add("刘维尔定理（力学）")
            continue
        keys.add(ALIASES.get(key, key))
    return keys


def topic_label(note: dict) -> str:
    keys = topic_keys(note)
    return next((group[0] for group in ALIAS_GROUPS if group[0] in keys), note["name"])


def topic_aliases(note: dict) -> str:
    """供归档本地搜索，读者可以用其他译名或缩写检索。"""
    keys = topic_keys(note)
    return " ".join(alias for group in ALIAS_GROUPS if group[0] in keys for alias in group)


def history(folder: Path, before: str) -> list[dict]:
    """取目标日期前的所有已出版期，跳过早期没有数学栏的期刊。"""
    rows = []
    for path in sorted(folder.glob("????-??-??.json"), reverse=True):
        if path.stem >= before:
            continue
        issue = json.loads(path.read_text(encoding="utf-8"))
        if issue.get("math_note"):
            rows.append(issue)
    return rows


def topic_groups(issues: list[dict]) -> list[list[dict]]:
    """每组保留完整期刊链接，最新讲解排在最前。"""
    groups = []
    by_name = {}
    for issue in sorted(issues, key=lambda row: row["date"], reverse=True):
        if not issue.get("math_note"):
            continue
        keys = topic_keys(issue["math_note"])
        group = next((by_name[k] for k in sorted(keys) if k in by_name), None)
        if group is None:
            group = []
            groups.append(group)
        group.append(issue)
        for key in keys:
            by_name[key] = group
    return groups


def _phrases(text: str) -> set[str]:
    # 连续四字片段能识别局部改字、重排句子。短句和常见公式不单独判重。
    text = compact(text) if isinstance(text, str) else ""
    if len(text) < 60:
        return set()
    return {text[i:i + 4] for i in range(len(text) - 3)}


def _explanation(note: dict) -> str:
    # 不用公式判重，避免惩罚不同定理共用的引理和记号。
    steps = note.get("derivation")
    if not isinstance(steps, list):
        return ""
    notes = [s.get("note") if isinstance(s, dict) else s for s in steps]
    return " ".join(n for n in notes if isinstance(n, str))


def _near_copy(current: set[str], old_text: str) -> bool:
    if not current:
        return False
    prior = _phrases(old_text)
    return bool(prior) and 2 * len(current & prior) >= 0.8 * (len(current) + len(prior))


def check_topic(note: dict, issues: list[dict], crossover: dict | None = None) -> None:
    keys = topic_keys(note)
    if not keys or not isinstance(note.get("name"), str) or not compact(note["name"]):
        raise ValueError("math_note.name 必须提供可识别的定理名称")
    if crossover and keys & topic_keys({"name": crossover.get("theory"), "name_en": crossover.get("theory_en")}):
        raise RepeatedTopic("每日一理与本期思想碰撞使用了同一理论，请更换每日一理。")

    statement = _phrases(note.get("statement") or "")
    explanation = _phrases(_explanation(note))
    for issue in issues:
        old = issue["math_note"]
        if keys & topic_keys(old):
            reason = "主题或别名重复"
        elif _near_copy(statement, old.get("statement") or ""):
            reason = "定理陈述高度相似"
        elif _near_copy(explanation, _explanation(old)):
            reason = "推导讲解高度相似"
        else:
            continue
        raise RepeatedTopic(
            f"每日一理《{note['name']}》与 {issue['date']}《{old['name']}》{reason}。"
            "请改选历史未讲过的数学结论，并重写对应推导、应用和演示。"
        )


def editorial_brief(issues: list[dict]) -> dict:
    """从历史生成紧凑选题资料，不另维护一份易过期的已讲清单。"""
    return {
        "已讲主题": [
            {"中文名": topic_label(group[0]["math_note"]), "英文名": group[0]["math_note"].get("name_en"),
             "核心直觉": group[0]["math_note"].get("one_liner"), "讲解日期": [i["date"] for i in group]}
            for group in topic_groups(issues)
        ],
        "近期讲法": [
            {"日期": i["date"], "领域": i["math_note"].get("field"),
             "切入点": i["math_note"].get("one_liner"),
             "演示": (i["math_note"].get("viz") or {}).get("caption")}
            for i in issues[:7]
        ],
        "近期思想碰撞": [
            i["crossover"]["theory"] for i in issues[:14] if (i.get("crossover") or {}).get("theory")
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    parser.add_argument("--name", help="试查候选定理中文名")
    parser.add_argument("--en", help="候选英文名")
    args = parser.parse_args()
    issues = history(DAILY, args.date.isoformat())
    if not args.name:
        print(json.dumps(editorial_brief(issues), ensure_ascii=False, indent=2))
        return
    try:
        check_topic({"name": args.name, "name_en": args.en}, issues)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"已核对 {len(issues)} 篇历史讲解，没有发现同名或已知别名。")


if __name__ == "__main__":
    main()
