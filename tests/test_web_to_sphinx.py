"""Tests of paper_helper/web_to_sphinx.py: the web edition of a paper as a MyST page.

    uv run pytest -q tests/test_web_to_sphinx.py
    PAPER_HELPER_REGENERATE=1 uv run pytest -q tests/test_web_to_sphinx.py   # rewrites the reference

Needs `typst` on PATH. tests/reference/article.md is the page of examples/article:
a change of Typst, of the layer or of the converter shows there first.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from paper_helper import typst
from paper_helper.web_to_sphinx import ConversionError, compile_html, convert, main

REPO = Path(__file__).resolve().parent.parent
ARTICLE = REPO / "examples" / "article"
REFERENCE = REPO / "tests" / "reference" / "article.md"

ARTICLE_HTML = """<!DOCTYPE html><html><head><style>math { x: 1 }</style></head><body>
<style>.page { y: 2 }</style>
<header class="article-header"><h1>A Title<br>on Two Lines</h1><ul class="authors"><li>Ada</li></ul>
<section class="abstract"><h2 id="abstract">Abstract</h2><p>Short.</p></section></header>
<main><p>Before any heading.</p><h2 id="sec-one">1 One</h2><p>Text `with` ```ticks```.</p>
<section><h3 id="loc-12">∑</h3><p>Inside a section.</p></section>
<h2 id="sec-two">2 Two_and*more</h2><p>End.</p></main>
<section role="doc-endnotes"><ol><li>A note.</li></ol></section></body></html>"""


def test_reference_page(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(ARTICLE)
    out = tmp_path / "article.md"
    assert main(["web.typ", str(out), "--title", "Web edition"]) == 0
    if os.environ.get("PAPER_HELPER_REGENERATE"):
        REFERENCE.write_bytes(out.read_bytes())
    assert out.read_text(encoding="utf-8") == REFERENCE.read_text(encoding="utf-8")


def test_the_paper_stylesheet_is_inlined_once():
    html, css_path = compile_html(ARTICLE / "web.typ", typst.Options(root=ARTICLE))
    assert css_path == (ARTICLE / "web" / "web-content.css").resolve()
    css = css_path.read_text(encoding="utf-8")
    page = convert(html, css=css)
    assert page.count(css.strip()) == 1
    assert page.index(css.strip()) < page.index('<ul class="authors">')  # in the first block
    assert css.strip() not in convert(html)


def test_structure():
    page = convert(ARTICLE_HTML, title="Short")
    lines = page.splitlines()
    assert lines[3:5] == ["```{title} Short", "```"]
    assert "# A Title on Two Lines" in lines  # line break of the title
    assert "{#abstract}" in lines and "## Abstract" in lines
    assert lines[lines.index("## 1 One") - 1] == "{#sec-one}"
    assert "### ∑" in lines and "{#loc-12}" not in page  # unstable ids are left to Sphinx
    assert "## 2 Two\\_and\\*more" in lines  # Markdown escaped
    assert '<div class="typst article-header"><style>math { x: 1 }</style>' in page  # MathML styles first
    assert ".page { y: 2 }" not in page  # the stylesheet of the standalone page is dropped
    assert page.rstrip().endswith('<section role="doc-endnotes"><ol><li>A note.</li></ol></section></div>\n```')
    assert "````{raw} html" in page  # the fence is longer than the backticks of the content


def test_header_without_abstract():
    page = convert(ARTICLE_HTML.replace('<section class="abstract"><h2 id="abstract">Abstract</h2><p>Short.</p></section>', ""))
    assert "## Abstract" not in page and '<ul class="authors">' in page


@pytest.mark.parametrize("html, message", [
    ("<html><body><main><p>x</p></main></body></html>", "no article header"),
    (ARTICLE_HTML.replace("<p>Before any heading.</p>", "<div><p>x</p><h2>Deep</h2></div>"), "heading nested in <div>"),
])
def test_refused(html: str, message: str):
    with pytest.raises(ConversionError, match=message):
        convert(html)


def test_command_with_html(tmp_path: Path, capsys):
    source, css = tmp_path / "page.html", tmp_path / "content.css"
    source.write_text(ARTICLE_HTML, encoding="utf-8")
    css.write_text(".typst p { color: red }\n", encoding="utf-8")
    out = tmp_path / "sub" / "page.md"
    assert main(["--html", str(source), str(out), "--css", str(css)]) == 0
    assert "<style>\n.typst p { color: red }\n</style>" in out.read_text(encoding="utf-8")
    assert main(["--html", str(source), str(out)]) == 0
    assert "no content stylesheet" in capsys.readouterr().out
    assert main([str(tmp_path / "missing.typ"), str(out)]) == 1
    assert "web-to-sphinx: compiling" in capsys.readouterr().err
