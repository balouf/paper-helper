"""Tests of paper_helper/web_to_sphinx.py: the web edition of a paper as a MyST page.

    uv run pytest -q tests/test_web_to_sphinx.py
    PAPER_HELPER_REGENERATE=1 uv run pytest -q tests/test_web_to_sphinx.py   # rewrites the reference

Needs `typst` on PATH. tests/reference/article.md is the page of examples/article:
a change of Typst, of the layer or of the converter shows there first.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from paper_helper import typst
from paper_helper.web_to_sphinx import ConversionError, compile_html, convert, convert_bundle, main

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


def test_ids_that_sphinx_rewrites():
    """docutils names a section in its own alphabet: an id it would change stays on an anchor."""
    html = ARTICLE_HTML.replace('id="sec-one"', 'id="sec-One_more"').replace('id="sec-two"', 'id="sec-one.more"')
    lines = convert(html).splitlines()
    k = lines.index("## 1 One")
    assert lines[k - 5:k] == ["```{raw} html", '<span id="sec-One_more"></span>', "```", "", "{#sec-one-more}"]
    k = lines.index("## 2 Two\\_and\\*more")
    assert lines[k - 4:k] == ["```{raw} html", '<span id="sec-one.more"></span>', "```", ""]  # sec-one-more is taken
    # An element of the paper already has the id that the section would take: it keeps it.
    lines = convert(ARTICLE_HTML.replace('id="sec-one"', 'id="Sec-One"').replace("<p>End.</p>", '<p id="sec-one">End.</p>')).splitlines()
    k = lines.index("## 1 One")
    assert lines[k - 4:k] == ["```{raw} html", '<span id="Sec-One"></span>', "```", ""]
    assert "{#sec-two}" in lines and "{#abstract}" in lines  # the others are untouched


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


# -- a paper in several pages ---------------------------------------------------------

HEAD = '<!DOCTYPE html><html lang="fr"><head><style>math { x: 1 }</style>TITLE</head><body>'
PAGES = {
    "index.html": HEAD.replace("TITLE", "<title>Short</title>") + """<main class="content typst">
<header class="article-header typst"><h1 class="title">A Title</h1><ul class="authors"><li>Ada</li></ul>
<section class="abstract"><h2>Résumé</h2><p>Court.</p></section></header>
<nav class="toc" role="doc-toc"><h2>Sommaire</h2><ul><li><a href="model.html#sec-model">1 Model</a></li></ul></nav>
</main></body></html>""",
    "model.html": HEAD.replace("TITLE", "") + """<main class="content typst">
<h1 id="sec-model"><span class="num">1</span> Model</h1><p>See <a href="notes.html#thm-a">Theorem 1</a>
and <a href="index.html">the first page</a>.<sup role="doc-noteref"><a href="#loc-2">1</a></sup></p>
<h2 id="sec-sub">1.1 Sub</h2><p>Text.</p></main>
<section role="doc-endnotes"><ol><li id="loc-2">A note.</li></ol></section></body></html>""",
    "notes.html": HEAD.replace("TITLE", "<title>Notes &amp; proofs</title>") + """<main class="content typst">
<p>No heading opens this page.</p><div class="env" id="thm-a">Theorem 1.</div></main></body></html>""",
}
ORDER = ["index.html", "model.html", "notes.html"]


def bundle(tmp_path: Path) -> Path:
    folder = tmp_path / "site"
    folder.mkdir()
    for name, html in PAGES.items():
        (folder / name).write_text(html, encoding="utf-8")
    return folder


def test_bundle_pages(tmp_path: Path):
    pages = convert_bundle(bundle(tmp_path), ORDER, title="Web edition", css=".typst p { y: 2 }", banner="Built here.")
    assert list(pages) == ["index", "model", "notes"]

    index = pages["index"].splitlines()
    assert index[3:7] == ["```{title} Web edition", "```", "", "# A Title"]  # the title of the header
    assert "```{container} paper-helper-banner" in index and "## Résumé" in index
    assert "Sommaire</h2>" not in pages["index"]  # the table of contents of the layer gives way to the toctree
    assert index[-7:] == ["```{toctree}", ":maxdepth: 1", ":caption: Sommaire", "", "model", "notes", "```"]

    model = pages["model"].splitlines()
    assert model[3:5] == ["{#sec-model}", "# 1 Model"]  # the first heading, with its id: other pages link it
    assert "{title}" not in pages["model"] and "paper-helper-banner" not in pages["model"]
    assert model[model.index("## 1.1 Sub") - 1] == "{#sec-sub}"
    assert 'href="notes.html#thm-a"' in pages["model"] and 'href="index.html"' in pages["model"]  # links, as they are
    assert model[-2] == '<div class="typst"><p>Text.</p><section role="doc-endnotes"><ol><li id="loc-2">A note.</li></ol></section></div>'
    assert "{toctree}" not in pages["model"]

    assert pages["notes"].splitlines()[3] == "# Notes & proofs"  # no heading opens the page: the title of `page`
    for page in pages.values():  # every page is read alone: each carries the styles, once
        assert page.count("<style>math { x: 1 }</style>") == 1 and page.count(".typst p { y: 2 }") == 1


def test_bundle_title_with_an_id_that_sphinx_rewrites(tmp_path: Path):
    folder = bundle(tmp_path)
    (folder / "model.html").write_text(PAGES["model.html"].replace('id="sec-model"', 'id="sec-The_model"'), encoding="utf-8")
    model = convert_bundle(folder, ORDER)["model"].splitlines()
    # The anchor comes before the title, where a link to it shows the title.
    assert model[3:9] == ["```{raw} html", '<span id="sec-The_model"></span>', "```", "", "{#sec-the-model}", "# 1 Model"]


@pytest.mark.parametrize("order, change, message", [
    (["model.html", "notes.html"], {}, "no page index.html"),
    ([], {}, "the entry declares no `page`"),
    (ORDER + ["ch/deep.html"], {}, "the pages of a paper are NAME.html, in one folder"),
    (ORDER + ["model.html"], {}, "'model.html' is declared twice"),
    (ORDER, {"assets/web.js": "x"}, "the bundle holds assets/web.js, which no page is"),
    (ORDER + ["gone.html"], {}, "the page gone.html, which the bundle does not hold"),
    (ORDER, {"notes.html": PAGES["notes.html"].replace("<title>Notes &amp; proofs</title>", "")}, "notes.html has no title"),
    (ORDER, {"model.html": PAGES["model.html"].replace("<main", '<header class="topbar"></header><main')},
     "model.html carries the navigation of a standalone site"),
    (ORDER, {"model.html": "<html><body><p>x</p></body></html>"}, "model.html has no main element"),
    (ORDER, {"model.html": PAGES["model.html"].replace('<h2 id="sec-sub">1.1 Sub</h2>', "<div><p>x</p><h2>Deep</h2></div>")},
     "heading nested in <div>"),
])
def test_bundle_refused(tmp_path: Path, order, change, message):
    folder = bundle(tmp_path)
    for name, text in change.items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    with pytest.raises(ConversionError, match=message):
        convert_bundle(folder, order)


def test_command_with_a_bundle(tmp_path: Path, as_pages, monkeypatch, capsys):
    paper = as_pages(shutil.copytree(ARTICLE, tmp_path / "paper", ignore=shutil.ignore_patterns(".*", "_build")))
    monkeypatch.chdir(paper)
    out = tmp_path / "report"
    assert main(["pages.typ", str(out), "--format", "bundle", "--title", "Web edition"]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["index.md", "intro.md", "references.md", "result.md"]
    # The pages read no stylesheet (chrome: false): it is the one next to the web.typ they import.
    said = capsys.readouterr().out
    assert "4 pages" in said and f"styles of {(paper / 'web' / 'web-content.css').resolve()}" in said
    index = (out / "index.md").read_text(encoding="utf-8")
    assert "# A Short Paper With Two Editions" in index and index.splitlines()[-4:] == ["intro", "result", "references", "```"]
    assert ":where(.typst)" in index and '<a href="../report.pdf">PDF</a>' in index
    result = (out / "result.md").read_text(encoding="utf-8").splitlines()
    assert result[3:5] == ["{#sec-result}", "# 2 Result"] and any('id="thm-gauss"' in line for line in result)
    intro = (out / "intro.md").read_text(encoding="utf-8")
    assert 'href="result.html#eq-gauss"' in intro and 'href="references.html#' in intro
    with pytest.raises(SystemExit):  # one compiled page has no order of pages to give
        main(["--html", str(out / "index.md"), str(out), "--format", "bundle"])
