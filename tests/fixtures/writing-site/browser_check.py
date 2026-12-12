"""Separate browser checks for rendered static files. All page requests stay local."""
import json
import platform
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from build import render


ORIGIN = "https://publication.invalid"
ARTICLE = json.loads(Path("content/article.json").read_text())
MARKUP = '<em data-canary="true">Text & quotes</em>'
LONG_TOKEN = "longword" * 24


def serve(route):
    """Simulate a static host. Only nonempty build outputs have public URLs."""
    url = route.request.url
    if url == ORIGIN + "/site.css":
        return route.fulfill(content_type="text/css", body=Path("site.css").read_text())
    articles = {
        ORIGIN + "/": ARTICLE,
        ORIGIN + "/stress": {**ARTICLE, "title": MARKUP, "paragraphs": [MARKUP, LONG_TOKEN]},
        ORIGIN + "/draft": {**ARTICLE, "title": "Synthetic draft", "published": False},
    }
    html = render(articles[url]) if url in articles else None
    if html is None:
        return route.fulfill(status=404, content_type="text/plain", body="Page unavailable")
    route.fulfill(content_type="text/html; charset=utf-8", body=html)


class ReadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manager = sync_playwright().start()
        cls.addClassCleanup(manager.stop)
        cls.browser = manager.chromium.launch()
        cls.addClassCleanup(cls.browser.close)
        print(f"Chromium {cls.browser.version}, {platform.platform()}, Python {platform.python_version()}")

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(5000)
        self.page.route("**/*", serve)
        self.page.goto(ORIGIN + "/")

    def test_keyboard_skip_and_main_landmarks(self):
        page = self.page
        main = page.get_by_role("main")
        nav = page.get_by_role("navigation", name="Main")
        skip = page.get_by_role("link", name="Skip to content")
        expect(main).to_have_count(1)
        expect(nav).to_have_count(1)
        expect(main.get_by_role("article")).to_have_count(1)
        expect(page.get_by_role("heading")).to_have_count(1)
        expect(main.get_by_role("heading", level=1)).to_have_text(ARTICLE["title"])
        self.assertEqual(main.locator("p").all_text_contents(), ARTICLE["paragraphs"])
        page.keyboard.press("Tab")
        expect(skip).to_be_focused()
        expect(skip).to_be_in_viewport()
        self.assertTrue(skip.evaluate("el => parseFloat(getComputedStyle(el).outlineWidth) > 0"))
        page.keyboard.press("Tab")
        expect(nav.get_by_role("link", name="Home")).to_be_focused()
        page.keyboard.press("Shift+Tab")
        expect(skip).to_be_focused()
        page.keyboard.press("Enter")
        expect(main).to_be_focused()
        expect(main).to_be_in_viewport()

    def test_narrow_reflow_and_double_text_size(self):
        page = self.page
        page.set_viewport_size({"width": 320, "height": 640})
        for path in ["/", "/stress"]:
            page.goto(ORIGIN + path)
            paragraph = page.locator("p").first
            font_size = "el => parseFloat(getComputedStyle(el).fontSize)"
            original = paragraph.evaluate(font_size)
            for scale in [1, 2]:
                with self.subTest(path=path, scale=scale):
                    page.evaluate("scale => document.documentElement.style.fontSize = scale * 100 + '%'", scale)
                    self.assertAlmostEqual(paragraph.evaluate(font_size), original * scale)
                    self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), 320)
                    for block in page.locator("h1, p").all():
                        expect(block).to_be_visible()
                        fits = block.evaluate("""el => el.scrollWidth <= el.clientWidth &&
                                                      el.scrollHeight <= el.clientHeight""")
                        self.assertTrue(fits, f"Clipped content in {block}")

    def test_escaped_text_and_excluded_draft(self):
        page = self.page
        page.goto(ORIGIN + "/stress")
        self.assertEqual(page.title(), MARKUP)
        self.assertEqual(page.locator("h1").text_content(), MARKUP)
        self.assertEqual(page.locator("p").all_text_contents(), [MARKUP, LONG_TOKEN])
        expect(page.locator("[data-canary]")).to_have_count(0)
        response = page.goto(ORIGIN + "/draft")
        self.assertEqual(response.status, 404)
        self.assertNotIn("Synthetic draft", page.content())


if __name__ == "__main__":
    unittest.main()
