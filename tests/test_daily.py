import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import summarize
from validate import validate_issue


class IssueValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / '2026-10-07.json'
        self.issue = json.loads((summarize.ROOT / 'data/daily/2026-10-07.json').read_text())

    def validate(self, issue):
        self.path.write_text(json.dumps(issue))
        with contextlib.redirect_stdout(io.StringIO()):
            return validate_issue(self.path, '2026-10-07')

    def test_complete_issue(self):
        self.assertEqual(self.validate(self.issue)['date'], '2026-10-07')

    def test_wrong_date(self):
        self.issue['date'] = '2026-10-06'
        with self.assertRaisesRegex(ValueError, 'date'):
            self.validate(self.issue)

    def test_missing_or_invalid_sections(self):
        for key, value in [('editor_note', ''), ('math_note', []), ('crossover', None),
                           ('papers', {}), ('news', ['bad']), ('research_ideas', None)]:
            with self.subTest(key=key):
                issue = copy.deepcopy(self.issue)
                issue[key] = value
                with self.assertRaises(ValueError):
                    self.validate(issue)

    def test_all_sources_empty(self):
        for key in ('papers', 'repos', 'news'):
            self.issue[key] = []
        with self.assertRaisesRegex(ValueError, '全部为空'):
            self.validate(self.issue)

    def test_invalid_json(self):
        self.path.write_text('{')
        with self.assertRaises(json.JSONDecodeError):
            validate_issue(self.path, '2026-10-07')

    def test_optional_visualization_remains_soft(self):
        self.issue['math_note']['viz'] = {'type': 'unknown'}
        self.validate(self.issue)


class CodexInvocationTests(unittest.TestCase):
    def test_editor_receives_prior_story_topics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / 'data/raw/2026-12-28.json'
            raw.parent.mkdir(parents=True)
            raw.write_text('{"date":"2026-12-28"}')
            old = root / 'data/daily/2026-12-27.json'
            old.parent.mkdir()
            old.write_bytes((summarize.ROOT / 'data/daily' / old.name).read_bytes())
            story = json.loads(old.read_text())["story"]
            with patch.object(summarize, 'ROOT', root), \
                 patch.object(sys, 'argv', ['summarize.py', '--date', '2026-12-28']), \
                 patch.object(summarize, 'run_editor') as run, patch.object(summarize, 'validate_issue'):
                summarize.main()
            self.assertIn('故事里的原理', run.call_args.args[0])
            topics = json.loads(raw.with_suffix('.math-history.json').read_text())
            self.assertEqual(topics['往期故事'], [[story['field'], story['principle'], story['title']]])

    def test_model_search_effort_and_output_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / 'data/raw/2026-11-04.json'
            raw.parent.mkdir(parents=True)
            raw.write_text('{"date":"2026-11-04"}')
            with patch.object(summarize, 'ROOT', root), \
                 patch.object(sys, 'argv', ['summarize.py', '--date', '2026-11-04']), \
                 patch.object(summarize.subprocess, 'run') as run, \
                 patch.object(summarize, 'validate_issue') as validate:
                summarize.main()
            command = run.call_args.args[0]
            self.assertIn('--search', command)
            self.assertEqual(command[command.index('--model') + 1], 'gpt-6.1-sol')
            self.assertIn('model_reasoning_effort="max"', command)
            self.assertEqual(run.call_args.kwargs['stdin'], summarize.subprocess.DEVNULL)
            validate.assert_called_once_with(root / 'data/daily/2026-11-04.json', '2026-11-04')

    def test_existing_issue_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ('raw', 'daily'):
                path = root / f'data/{folder}/2026-11-04.json'
                path.parent.mkdir(parents=True)
                path.write_text('{"date":"2026-11-04"}')
            with patch.object(summarize, 'ROOT', root), \
                 patch.object(sys, 'argv', ['summarize.py', '--date', '2026-11-04']), \
                 patch.object(summarize.subprocess, 'run') as run:
                with self.assertRaisesRegex(SystemExit, '不会覆盖'):
                    summarize.main()
            run.assert_not_called()


class StoryValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.day = "2026-12-27"
        self.path = Path(self.temp.name) / f"{self.day}.json"
        self.issue = json.loads((summarize.ROOT / 'data/daily' / self.path.name).read_text())

    def validate(self):
        self.path.write_text(json.dumps(self.issue))
        with contextlib.redirect_stdout(io.StringIO()):
            return validate_issue(self.path, self.day)

    def test_new_issues_require_a_story(self):
        self.validate()
        del self.issue["story"]
        with self.assertRaisesRegex(ValueError, "story"):
            self.validate()

    def test_story_format_and_spoilers(self):
        story = self.issue["story"]
        for key, value in [
            ("title", " "), ("field", None), ("principle", []), ("explanation", "两段\n解读"),
            ("paragraphs", "一二三"), ("paragraphs", ["一", "二"]), ("paragraphs", ["一", "二", "三", "四"]),
            ("paragraphs", ["一", "", "三"]), ("paragraphs", ["一\n二", "三", "四"]),
            ("paragraphs", ["一", "一", "三"]), ("principle", self.issue["math_note"]["name"]),
            ("paragraphs", ["一", story["principle"], "三"]), ("title", story["principle"] + "的由来"),
            ("source", {"title": "文献", "url": "javascript:alert(0)"}),
        ]:
            with self.subTest(key=key, value=value):
                self.issue["story"] = {**story, key: value}
                with self.assertRaisesRegex(ValueError, "story"):
                    self.validate()

    def test_duplicate_story_principle(self):
        prior = json.loads((summarize.ROOT / 'data/daily/2026-10-07.json').read_text())
        prior["story"] = {**self.issue["story"], "title": "换一个名字"}
        (self.path.parent / "2026-10-07.json").write_text(json.dumps(prior))
        with self.assertRaisesRegex(ValueError, "原理重复"):
            self.validate()


if __name__ == '__main__':
    unittest.main()
