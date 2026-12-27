"""用历史期刊回放主题选择，模拟编辑器的换题流程，不调用外部服务。"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import math_topics as topics, summarize
from scripts.validate import validate_issue


def issue(day):
    return json.loads((topics.DAILY / f"{day}.json").read_text(encoding="utf-8"))


class TopicChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.past = topics.history(topics.DAILY, "2026-12-28")

    def test_aliases_qualifiers_and_translations(self):
        for name, english in [
            ("压缩映射原理", None),
            ("中心极限定理（独立同分布情形）", None),
            ("大样本极限", "ＣＬＴ"),
            ("凝聚不同方向的信息", "singular VALUE decomposition (SVD)"),
            ("从通量看体积", "Gauss’s divergence theorem"),
            ("常微分方程初值问题", "Picard-Lindelof theorem"),
            ("牛顿法：求解非线性方程", None),
            ("拉格朗日乘数法", None),
            ("Perron–Frobenius 定理", "Perron—Frobenius theorem"),
            ("霍夫丁不等式", "Hoeffding inequality"),
            ("可选停止定理", None),
            ("狄利克雷收敛定理", None),
        ]:
            with self.subTest(name=name), self.assertRaises(topics.RepeatedTopic):
                topics.check_topic({"name": name, "name_en": english}, self.past)

    def test_distinct_results_and_similar_names_can_pass(self):
        for name in ["大数定律", "傅里叶变换的卷积定理", "刘维尔定理（复分析）", "牛顿插值公式"]:
            with self.subTest(name=name):
                topics.check_topic({"name": name}, self.past)
        topics.check_topic({"name": "布劳威尔不动点定理"}, [issue("2026-07-21")])
        topics.check_topic({"name": "高斯–马尔可夫定理"}, [issue("2026-09-29")])

    def test_reworded_statement_cannot_hide_behind_new_names(self):
        old = issue("2026-07-24")
        statement = old["math_note"]["statement"].replace("随机变量", "随机量")
        with self.assertRaisesRegex(topics.RepeatedTopic, "2026-07-24.*定理陈述"):
            topics.check_topic({"name": "新标题", "statement": "举个例子。" + statement}, [old])

    def test_reusing_explanations_but_not_formulas_counts_as_repetition(self):
        old = issue("2026-12-27")
        steps = old["math_note"]["derivation"]
        with self.assertRaisesRegex(topics.RepeatedTopic, "2026-12-27.*推导讲解"):
            topics.check_topic({"name": "新标题", "derivation": [{"note": s["note"]} for s in steps]}, [old])
        with self.assertRaisesRegex(topics.RepeatedTopic, "推导讲解"):
            topics.check_topic({"name": "新标题", "derivation": [s["note"] for s in steps]}, [old])
        topics.check_topic({"name": "新标题", "derivation": [{"math": s["math"]} for s in steps]}, [old])

    def test_same_day_crossover_uses_another_name(self):
        with self.assertRaisesRegex(topics.RepeatedTopic, "思想碰撞"):
            topics.check_topic({"name": "奇异值分解"}, [], {"theory": "SVD"})

    def test_chronological_replay_keeps_all_old_versions(self):
        groups = topics.topic_groups(self.past)
        self.assertEqual(len(self.past), 70)
        self.assertEqual(len(groups), 33)
        self.assertEqual(sum(map(len, groups)), len(self.past))
        first_dates = {group[-1]["date"] for group in groups}
        for i, row in enumerate(self.past):
            with self.subTest(date=row["date"]):
                if row["date"] in first_dates:
                    topics.check_topic(row["math_note"], self.past[i + 1:])
                else:
                    with self.assertRaises(topics.RepeatedTopic):
                        topics.check_topic(row["math_note"], self.past[i + 1:])

    def test_date_boundary_and_early_issues(self):
        self.assertEqual(topics.history(topics.DAILY, "2026-07-15"), [])
        rows = topics.history(topics.DAILY, "2026-07-21")
        self.assertEqual([row["date"] for row in rows], ["2026-07-15"])
        topics.check_topic({"name": "巴拿赫不动点定理"}, rows)


class EditorRetryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.day = "2026-12-27"
        self.output = root / "data" / "daily" / f"{self.day}.json"
        self.output.parent.mkdir(parents=True)
        self.old = issue("2026-07-24")
        (self.output.parent / "2026-07-24.json").write_text(json.dumps(self.old))
        raw = root / "data" / "raw" / self.output.name
        raw.parent.mkdir()
        raw.write_text(json.dumps({"date": self.day}))
        self.brief = raw.with_suffix(".math-history.json")
        self.fresh = issue(self.day)
        self.duplicate = {**self.fresh, "math_note": self.old["math_note"]}
        self.enterContext(patch.object(summarize, "ROOT", root))
        self.enterContext(patch.object(sys, "argv", ["summarize.py", "--date", self.day]))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def run_drafts(self, *drafts):
        remaining = iter(drafts)

        def editor(prompt):
            self.assertIn(self.brief.name, prompt)
            self.assertIn("scripts/math_topics.py", prompt)
            brief = json.loads(self.brief.read_text())
            self.assertEqual(brief["已讲主题"][0]["中文名"], "中心极限定理")
            self.output.write_text(json.dumps(next(remaining)))

        with patch.object(summarize, "run_editor", side_effect=editor) as self.editor:
            summarize.main()

    def test_duplicate_causes_one_math_only_retry(self):
        self.run_drafts(self.duplicate, self.fresh)
        self.assertEqual(self.editor.call_count, 2)
        self.assertIn("2026-07-24", self.editor.call_args.args[0])
        self.assertEqual(validate_issue(self.output, self.day), self.fresh)

    def test_second_duplicate_stops_publication(self):
        with self.assertRaises(topics.RepeatedTopic):
            self.run_drafts(self.duplicate, self.duplicate)
        self.assertEqual(self.editor.call_count, 2)

    def test_retry_cannot_replace_other_sections(self):
        with self.assertRaisesRegex(ValueError, "之外"):
            self.run_drafts(self.duplicate, {**self.fresh, "editor_note": "不应替换"})

    def test_unrelated_errors_do_not_consume_a_retry(self):
        with self.assertRaisesRegex(ValueError, "editor_note"):
            self.run_drafts({**self.duplicate, "editor_note": ""})
        self.assertEqual(self.editor.call_count, 1)

    def test_cannot_omit_english_name_or_statement_in_new_issues(self):
        for key in ("name_en", "statement"):
            draft = {**self.fresh, "math_note": {**self.fresh["math_note"], key: " "}}
            self.output.write_text(json.dumps(draft))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, f"math_note.{key}"):
                validate_issue(self.output, self.day)


if __name__ == "__main__":
    unittest.main()
