"""回归校验使用库存期刊，独立构建到临时目录，不覆盖本地预览。"""

import json
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote, urlsplit

from scripts import build, edition


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = []
        self.links = []
        self.frames = []
        self.liked_ids = []
        self.html = path.read_text(encoding="utf-8")
        self.feed(self.html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "button" and "data-id" in attrs:
            self.liked_ids.append(attrs["data-id"])
        if tag == "iframe":
            self.frames.append(attrs)
        for attr in ("href", "src", "data-index"):
            if attrs.get(attr):
                link = urlsplit(attrs[attr])
                if not link.netloc and not link.scheme:
                    self.links.append(link)


class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.site = Path(cls.temp.name) / "site"
        cls.folder = build.ROOT / "data" / "daily"
        cls.count = build.build(cls.folder, cls.site)
        cls.pages = {p.resolve(): Page(p) for p in cls.site.rglob("*.html")}

    def test_routes_and_anchors(self):
        self.assertEqual(len(self.pages), self.count + 7)
        for path, page in self.pages.items():
            with self.subTest(path=path.name):
                self.assertEqual(len(page.ids), len(set(page.ids)))
                self.assertTrue(set(page.liked_ids).issubset(page.ids))
                for link in page.links:
                    target = (path.parent / link.path).resolve() if link.path else path
                    self.assertTrue(target.is_relative_to(self.site.resolve()))
                    self.assertTrue(target.is_file(), f"{path.name} -> {link.path}")
                    if link.fragment:
                        self.assertIn(unquote(link.fragment), self.pages[target].ids)

    def test_archive_index_and_existing_likes(self):
        index, = self.site.glob("titles-*.js")
        data = json.loads(index.read_text().removeprefix("window.FN_TITLES=").removesuffix(";"))
        self.assertEqual(len(data), self.count)
        for date, titles in data.items():
            page = self.pages[(self.site / "issues" / f"{date}.html").resolve()]
            self.assertEqual(len(titles), len(page.liked_ids) + int("theorem" in page.ids)
                             + int("crossover" in page.ids))
            for anchor, _ in titles:
                self.assertIn(anchor, page.ids)
        saved = json.loads((build.ROOT / "data" / "likes.json").read_text())["items"]
        for item in saved:
            self.assertIn(item["id"], {anchor for anchor, _ in data[item["date"]]})

    def test_shared_css_and_old_issue(self):
        css = (self.site / "site.css").read_bytes()
        self.assertTrue(css.startswith((build.ROOT / "tokens.css").read_bytes()))
        old = self.pages[(self.site / "issues" / "2026-07-02.html").resolve()]
        self.assertNotIn("theorem", old.ids)
        self.assertNotIn("crossover", old.ids)
        self.assertNotIn("katex.min.js", old.html)
        self.assertIn('href="../site.css?v=', old.html)
        self.assertNotIn("<style>", old.html)
        self.assertIn('href="../issues/2026-07-03.html"', old.html)

    def test_math_index_links_to_each_explanation_exactly_once(self):
        index = self.pages[(self.site / "math.html").resolve()]
        self.assertIn("压缩映射原理", index.html)
        linked = [link.path for link in index.links if link.fragment == "theorem"]
        expected = []
        for path, page in self.pages.items():
            if path.parent.name == "issues" and "theorem" in page.ids:
                expected.append(f"issues/{path.name}")
                self.assertIn('href="../math.html"', page.html)
        self.assertCountEqual(linked, expected)

    def test_diagram_is_sandboxed_and_lazy(self):
        page = self.pages[(self.site / "issues" / "2026-11-08.html").resolve()]
        frame, = page.frames
        self.assertEqual(frame["sandbox"], "allow-scripts")
        self.assertNotIn("srcdoc", frame)
        self.assertIn("mathviz-custom", frame["data-document"])
        self.assertNotIn("jsxgraphcore.js", frame["data-document"])
        self.assertNotIn("<canvas", page.html)

    def test_failed_render_preserves_previous_site(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = Path(tmp) / "site"
            previous.mkdir()
            (previous / "index.html").write_text("last good build")
            with patch.object(build, "render", side_effect=RuntimeError("template error")):
                with self.assertRaisesRegex(RuntimeError, "template error"):
                    build.build(self.folder, previous)
            self.assertEqual((previous / "index.html").read_text(), "last good build")


class EditionTests(unittest.TestCase):
    def test_duplicate_sources_keep_first_id_and_both_anchors(self):
        entry = {"url": "https://example.org/article", "title_zh": "标题", "domain": "unknown"}
        issue = {"date": "2026-10-10", "news": [entry.copy(), entry.copy()]}
        edition.prepare_issue(issue, 7)
        first, second = issue["news"]
        self.assertEqual(first["id"], edition.item_id(entry, "news", issue["date"]))
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(issue["sections"], [("news", "资讯", 2)])
        self.assertEqual(issue["domains"], ["ai"])
        self.assertEqual(issue["date_cn_kanji"], "二〇二六年十月十日")

    def test_only_external_web_links(self):
        for value in [None, "javascript:void(0)", "//invalid/", "https://[", "data:text/html,test"]:
            self.assertEqual(edition.web_link(value), "")
        url = "https://example.org/article?x=1&y=2"
        self.assertEqual(edition.web_link(url), url)

    def test_invalid_issue_does_not_renumber_the_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2026-11-01.json"
            path.write_text("{")
            with self.assertRaises(json.JSONDecodeError):
                edition.load_issues(path.parent)
            path.write_text('{"date":"2026-11-02"}')
            with self.assertRaisesRegex(ValueError, "日期"):
                edition.load_issues(path.parent)


if __name__ == "__main__":
    unittest.main()
