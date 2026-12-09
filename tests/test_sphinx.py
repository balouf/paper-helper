"""Tests of the Sphinx extension paper_helper.sphinx, with sphinx.testing.

    uv run pytest -q tests/test_sphinx.py

The notebooks need pandoc (nbsphinx converts their Markdown cells with it).
"""

from __future__ import annotations

import json
import re
import shutil
from io import StringIO
from pathlib import Path

import pytest
from sphinx.testing.util import SphinxTestApp

from paper_helper import manifest
from paper_helper.sphinx import report_root, standalone_conf

needs_pandoc = pytest.mark.skipif(shutil.which("pandoc") is None, reason="nbsphinx needs pandoc")

PAPER_TOML = """schema = 1
[paper]
slug = "{slug}"
title = "The {slug} paper"
short-title = "{slug}"
authors = [{{ name = "Ada Lovelace" }}]
year = 2026
[hub]
canonical = "https://example.github.io/pkg/papers/{slug}/"
[[pdf]]
file = "report.pdf"
sha256 = "{sha}"
[build]
bundle-format = 1
repo = "example/paper-{slug}"
sha = "{commit}"
tool = "0.6.0"
"""


def notebook(*cells: str) -> str:
    cells = ("# A notebook", *cells)
    return json.dumps({
        "cells": [{"cell_type": "markdown", "id": f"c{k}", "metadata": {}, "source": [c]} for k, c in enumerate(cells)],
        "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}},
        "nbformat": 4, "nbformat_minor": 5,
    })


def raw(html: str) -> str:
    return f"```{{raw}} html\n<div class=\"typst\">{html}</div>\n```\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def mount(src: Path, slug: str) -> Path:
    folder = src / "papers" / slug
    write(folder / "paper.toml", PAPER_TOML.format(slug=slug, sha="0" * 64, commit="a" * 40))
    (folder / "report.pdf").write_bytes(b"%PDF-1.7 dummy")
    return folder


@pytest.fixture
def site(tmp_path: Path) -> Path:
    """A documentation site that mounts two papers, and lists a third one that is missing."""
    src = tmp_path / "docs"
    write(src / "conf.py", 'extensions = ["myst_parser", "nbsphinx", "paper_helper.sphinx"]\n'
                           'nbsphinx_execute = "never"\nexclude_patterns = ["_build"]\n')
    write(src / "index.md", "# Docs\n\n```{toctree}\npapers/demo/index\npapers/multi/index\npapers/gone/index\n```\n")
    write(src / "papers.toml", 'schema = 1\n[[papers]]\nslug = "demo"\nrepo = "example/paper-demo"\ntag = "v1"\n'
                               '[[papers]]\nslug = "multi"\nrepo = "example/paper-multi"\ntag = "v2"\n'
                               '[[papers]]\nslug = "gone"\nrepo = "example/paper-gone"\ntag = "v1"\nmode = "bundle"\n')
    demo = mount(src, "demo")
    write(demo / "index.md", "# Demo\n\n```{toctree}\nreport\nnb\n```\n")
    write(demo / "report.md", "# The demo paper\n\n{#sec-model}\n## Model\n\n"
          + raw('<p>Text.</p><div class="env" id="thm-mean">Theorem.</div><span id="eq-1">(1)</span>'
                '<svg><g id="g1A2F"></g></svg><span id="loc-3">x</span>'))
    write(demo / "nb.ipynb", notebook("See [Theorem 1](report.md#thm-mean), [Eq. (1)](report.md#eq-1), "
                                      "[the model](report.md#sec-model)."))
    multi = mount(src, "multi")
    write(multi / "index.md", "# Multi\n\n```{toctree}\nreport/index\nnb2\n```\n")
    write(multi / "report" / "index.md", "# The multi paper\n\n```{toctree}\nmodel\n```\n")
    write(multi / "report" / "model.md", "# Model\n\n" + raw('<div class="env" id="lem-x">Lemma.</div>'))
    write(multi / "nb2.ipynb", notebook("By [Lemma 2](report/index.md#lem-x), wherever it sits."))
    return src


def build(src: Path, tmp_path: Path) -> tuple[Path, str]:
    warning = StringIO()
    app = SphinxTestApp("html", srcdir=src, builddir=tmp_path / "_build", status=StringIO(), warning=warning)
    try:
        app.build()
    finally:
        app.cleanup()
    return tmp_path / "_build" / "html", warning.getvalue()


@needs_pandoc
def test_mounted_papers(site: Path, tmp_path: Path):
    out, warnings = build(site, tmp_path)
    lines = [w for w in warnings.splitlines() if w.strip()]
    assert len(lines) == 1 and "paper 'gone' (example/paper-gone@v1) is missing: placeholder page" in lines[0], warnings

    # Anchors of the raw HTML blocks, linked from a notebook; the alias on the root of a multi-page report.
    nb = (out / "papers" / "demo" / "nb.html").read_text(encoding="utf-8")
    assert 'href="report.html#thm-mean"' in nb and 'href="report.html#eq-1"' in nb
    assert 'href="report.html#sec-model"' in nb  # a heading id, by attrs_block, which the extension enables
    assert 'id="sec-model"' in (out / "papers" / "demo" / "report.html").read_text(encoding="utf-8")
    assert 'href="report/model.html#lem-x"' in (out / "papers" / "multi" / "nb2.html").read_text(encoding="utf-8")

    # PDFs next to the pages, the stylesheet, the placeholder.
    assert (out / "papers" / "demo" / "report.pdf").read_bytes() == b"%PDF-1.7 dummy"
    assert (out / "papers" / "multi" / "report.pdf").is_file()
    assert (out / "_static" / "paper-helper.css").is_file()
    assert "paper-helper.css" in (out / "index.html").read_text(encoding="utf-8")
    gone = (out / "papers" / "gone" / "index.html").read_text(encoding="utf-8")
    assert "was not available" in gone and "paper-helper-missing" in gone


@needs_pandoc
def test_a_link_to_a_missing_id_warns(site: Path, tmp_path: Path):
    write(site / "papers" / "demo" / "nb.ipynb", notebook("See [nothing](report.md#thm-none)."))
    _, warnings = build(site, tmp_path)
    assert "/papers/demo/report.md#thm-none" in warnings


@needs_pandoc
def test_the_placeholder_gives_way_to_the_paper(site: Path, tmp_path: Path):
    build(site, tmp_path)
    gone = mount(site, "gone")
    write(gone / "index.md", "# Gone no more\n")
    out, warnings = build(site, tmp_path)
    assert "missing" not in warnings
    assert "Gone no more" in (out / "papers" / "gone" / "index.html").read_text(encoding="utf-8")


def test_a_site_without_papers(tmp_path: Path):
    """Nothing is required: no papers.toml, no mounted paper."""
    src = tmp_path / "docs"
    write(src / "conf.py", 'extensions = ["paper_helper.sphinx"]\n')
    write(src / "index.md", "# Docs\n\n" + raw('<div id="thm-a">A</div>'))
    out, warnings = build(src, tmp_path)
    assert warnings.strip() == ""
    assert 'id="thm-a"' in (out / "index.html").read_text(encoding="utf-8")


def crumbs(page: str) -> list[str]:
    """The breadcrumbs a reader sees (pydata-sphinx-theme), the home icon left out."""
    items = re.findall(r'<li class="breadcrumb-item[^"]*"[^>]*>(.*?)</li>', page, re.S)
    return [re.sub(r"<[^>]+>", "", re.sub(r"<span hidden>.*?</span>", "", item)).strip() for item in items][1:]


def neighbours(page: str) -> list[str]:
    return re.findall(r'<p class="prev-next-title">(.*?)</p>', page)


def tab(page: str) -> str:
    return re.search(r"<title>(.*?)</title>", page, re.S)[1].replace("&#8212;", "—")


@needs_pandoc
def test_navigation_titles(site: Path, tmp_path: Path):
    """Home page, web edition and notebook of a paper may share one title: navigation tells them apart."""
    with (site / "conf.py").open("a", encoding="utf-8") as f:
        f.write('html_theme = "pydata_sphinx_theme"\nhtml_title = "pkg documentation"\n')
    demo, multi = site / "papers" / "demo", site / "papers" / "multi"
    # demo: the three pages have the title of the paper; the home page labels its notebook.
    write(demo / "index.md", "# The demo paper\n\n```{toctree}\nreport\nNumerical results <nb>\n```\n")
    write(demo / "nb.ipynb", notebook("Text.").replace("# A notebook", "# The Demo Paper"))
    # multi: paper.toml names the web edition; one notebook is named after the paper, the other is not.
    toml = (multi / "paper.toml").read_text(encoding="utf-8")
    write(multi / "paper.toml", toml.replace("[build]", '[typst]\nversion = "0.15.1"\n[web]\nentry = "web.typ"\n'
                                             'format = "bundle"\ntitle = "Full text"\n[[notebooks]]\npath = "nb2.ipynb"\n'
                                             'execute = "stored"\n[[notebooks]]\npath = "nb3.ipynb"\nexecute = "stored"\n[build]'))
    write(demo / "paper.toml", (demo / "paper.toml").read_text(encoding="utf-8").replace(
        "[build]", '[[notebooks]]\npath = "nb.ipynb"\nexecute = "stored"\n[build]'))
    write(multi / "index.md", "# The multi paper\n\n```{toctree}\nreport/index\nnb2\nnb3\n```\n")
    write(multi / "nb2.ipynb", notebook("Text.").replace("# A notebook", "# The multi paper"))
    write(multi / "nb3.ipynb", notebook("By [the model](report/index.md#sec-m), a heading of another page."))
    write(multi / "report" / "model.md", "{#sec-m}\n# 1 Model\n\n" + raw('<div class="env" id="lem-x">Lemma.</div>'))
    out, warnings = build(site, tmp_path)
    assert [w for w in warnings.splitlines() if w.strip() and "'gone'" not in w] == []

    def page(path: str) -> str:
        return (out / "papers" / path).read_text(encoding="utf-8")

    # One page: "Web edition" by default, the notebook by its label in the toctree of the home page.
    assert crumbs(page("demo/report.html")) == ["The demo paper", "Web edition"]
    assert crumbs(page("demo/nb.html")) == ["The demo paper", "Numerical results"]
    assert neighbours(page("demo/index.html")) == ["Docs", "Web edition"]
    assert neighbours(page("demo/report.html")) == ["The demo paper", "Numerical results"]
    assert neighbours(page("demo/nb.html")) == ["Web edition", "The multi paper"]
    assert "<h1>The demo paper" in page("demo/report.html") and "<h1>The Demo Paper" in page("demo/nb.html")
    # Several pages: [web].title; the root of the report is a parent of its pages.
    assert crumbs(page("multi/report/index.html")) == ["The multi paper", "Full text"]
    assert crumbs(page("multi/report/model.html")) == ["The multi paper", "Full text", "1 Model"]
    assert neighbours(page("multi/report/model.html")) == ["Full text", "Companion notebook"]
    assert crumbs(page("multi/nb2.html")) == ["The multi paper", "Companion notebook"]  # no label: the default
    assert crumbs(page("multi/nb3.html")) == ["The multi paper", "A notebook"]  # its own title: left alone
    # The tab names the paper on each of its pages, once.
    assert tab(page("demo/index.html")) == "The demo paper — pkg documentation"
    assert tab(page("demo/report.html")) == "Web edition — The demo paper — pkg documentation"
    assert tab(page("multi/report/model.html")) == "1 Model — The multi paper — pkg documentation"
    assert tab(page("multi/nb3.html")) == "A notebook — The multi paper — pkg documentation"
    # A heading of a page of the report, linked through its root.
    assert 'href="report/model.html#sec-m"' in page("multi/nb3.html")


@needs_pandoc
def test_navigation_title_from_the_page_of_the_notebooks(site: Path, tmp_path: Path):
    """The notebooks of a paper that has several are listed by a page of their own: its toctree names them too."""
    with (site / "conf.py").open("a", encoding="utf-8") as f:
        f.write('html_theme = "pydata_sphinx_theme"\nhtml_title = "pkg documentation"\n')
    multi = site / "papers" / "multi"
    toml = (multi / "paper.toml").read_text(encoding="utf-8")
    write(multi / "paper.toml", toml.replace("[build]", '[[notebooks]]\npath = "nb2.ipynb"\nexecute = "stored"\n'
                                             '[[notebooks]]\npath = "nb3.ipynb"\nexecute = "stored"\n[build]'))
    write(multi / "index.md", "# The multi paper\n\n```{toctree}\nreport/index\nnotebooks\n```\n")
    write(multi / "notebooks.md", "# Companion notebooks\n\n```{toctree}\nNumerical results <nb2>\nnb3\n```\n")
    write(multi / "nb2.ipynb", notebook("Text.").replace("# A notebook", "# The multi paper"))
    write(multi / "nb3.ipynb", notebook("Text."))
    out, warnings = build(site, tmp_path)
    assert [w for w in warnings.splitlines() if w.strip() and "'gone'" not in w] == []

    def page(path: str) -> str:
        return (out / "papers" / path).read_text(encoding="utf-8")

    assert crumbs(page("multi/notebooks.html")) == ["The multi paper", "Companion notebooks"]
    assert crumbs(page("multi/nb2.html")) == ["The multi paper", "Companion notebooks", "Numerical results"]
    assert neighbours(page("multi/notebooks.html")) == ["Model", "Numerical results"]
    assert neighbours(page("multi/nb3.html"))[0] == "Numerical results"
    assert tab(page("multi/nb2.html")) == "Numerical results — The multi paper — pkg documentation"
    assert tab(page("multi/notebooks.html")) == "Companion notebooks — The multi paper — pkg documentation"
    assert "<h1>The multi paper" in page("multi/nb2.html")  # the heading does not change


def test_report_root():
    assert report_root("papers/p/report/model", "papers") == "papers/p/report/index"
    assert report_root("papers/p/report/index", "papers") is None
    assert report_root("papers/p/report", "papers") is None
    assert report_root("other/p/report/model", "papers") is None


def test_standalone_conf(tmp_path: Path):
    folder = mount(tmp_path / "site", "demo")
    ns = standalone_conf({}, folder)
    assert ns["root_doc"] == "papers/demo/index" and ns["html_baseurl"] == "https://example.github.io/pkg/"
    assert ns["project"] == "demo" and ns["html_title"] == "The demo paper"
    assert ns["html_theme_options"]["logo"] == {"text": "demo"}
    assert "paper_helper.sphinx" in ns["extensions"] and ns["nbsphinx_execute"] == "never"
    assert ns["html_theme_options"]["icon_links"][0]["url"] == "https://github.com/example/paper-demo"
    toml = folder / "paper.toml"
    toml.write_text(toml.read_text(encoding="utf-8").replace("/papers/demo/", "/demo/"), encoding="utf-8")
    with pytest.raises(manifest.ManifestError, match="must end with 'papers/demo/'"):
        standalone_conf({}, folder)


def test_standalone_site_declares_the_canonical_page(tmp_path: Path):
    src = tmp_path / "site"
    folder = mount(src, "demo")
    write(folder / "index.md", "# Demo\n\n```{toctree}\nreport\n```\n")
    write(folder / "report.md", "# Report\n\nText.\n")
    write(src / "conf.py", "from paper_helper.sphinx import standalone_conf\n"
                           "standalone_conf(globals(), 'papers/demo')\n")
    out, warnings = build(src, tmp_path)
    page = (out / "papers" / "demo" / "report.html").read_text(encoding="utf-8")
    assert '<link rel="canonical" href="https://example.github.io/pkg/papers/demo/report.html"' in page
    assert (out / "papers" / "demo" / "report.pdf").is_file()
    # The header shows the short title, the <title> of the page the full one; the stylesheet of the
    # mini-site keeps a long title out of the navigation.
    assert '<p class="title logo__title">demo</p>' in page
    assert tab(page) == "Web edition — The demo paper"  # the title of the site is the title of the paper
    assert "paper-helper-site.css" in page and (out / "_static" / "paper-helper-site.css").is_file()
