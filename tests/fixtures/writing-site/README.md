# Browser checks for a synthetic article

The static renderer and its HTML checks use only the Python standard library. The separate browser suite uses pinned Playwright and its matching Chromium headless shell. Start at the repository root with Python 3.12 and create a disposable environment.

```bash
python3.12 -m venv .artifacts/browser-venv
.artifacts/browser-venv/bin/python -m pip install -r tests/fixtures/writing-site/requirements-browser.txt
PLAYWRIGHT_BROWSERS_PATH=.artifacts/browsers .artifacts/browser-venv/bin/python -m playwright install --only-shell chromium
cd tests/fixtures/writing-site
../../../.artifacts/browser-venv/bin/python -m unittest discover -s tests -v
PLAYWRIGHT_BROWSERS_PATH=../../../.artifacts/browsers ../../../.artifacts/browser-venv/bin/python browser_check.py -v
```

In an ephemeral Linux CI runner, add `--with-deps` to the browser installation command when OS packages are missing. Run the browser suite explicitly. The standard test discovery command covers only the HTML checks.

Playwright intercepts every page request and serves the renderer's output and the fixture stylesheet in memory. An omitted draft returns 404 in this simulated static host. These checks cover keyboard order, visible focus indication on the skip link, focus transfer to the main landmark, semantic headings and navigation, unchanged paragraphs, literal markup and draft exclusion. The narrow-layout case uses a 320 CSS pixel viewport and an unbroken synthetic word. It doubles the root text size, checks the computed paragraph size and checks for overflow and clipping.

The local run passed three browser checks and three structural checks on macOS 26.6.2 arm64, Python 3.12.7, Playwright 1.66.0 and Chromium 160.0.8195.19. Each browser run also prints its actual environment. On the original markup the skip link changed the fragment but left focus on the document body. Giving the main landmark `tabindex="-1"` lets it receive focus without adding a tab stop.

Manual checks remain for screen-reader announcements and reading order, browser-native zoom controls, focus contrast and visibility with user styles, and other browser engines. Automated checks here do not establish accessibility conformance or deployed hosting behavior.
