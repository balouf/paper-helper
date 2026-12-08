"""Shared by the tests: examples/article as a paper in several pages."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

PAGES_TYP = """// Web edition in several pages: one page per section, compiled as a bundle.
#import "web/web.typ": article-header, page, web-rules
#import "template.typ": content-rules
#import "meta.typ": abstract, authors, keywords, title

#show: content-rules
#show: web-rules.with(heading-offset: 0)
#let page = page.with(chrome: false)

#page("index.html", title: title)[
  #article-header(
    title: title,
    authors: authors,
    abstract: abstract,
    keywords: keywords,
    links: (("PDF", "../report.pdf"),),
  )
]
#page("intro.html")[#include "intro.typ"]
#page("result.html")[#include "result.typ"]
#page("references.html")[#bibliography("refs.bib")]
"""


def make_pages(root: Path) -> Path:
    """Turn a copy of examples/article into a paper whose web edition has four pages.

    body.typ is cut at its second section (intro.typ, result.typ), pages.typ is the web entry
    (`[web].format = "bundle"`), and the notebook links the theorem through the root of the
    report, whatever the page it sits on.
    """
    body = (root / "body.typ").read_text(encoding="utf-8")
    head, sections = body.split("= Introduction", 1)
    intro, result = sections.split("= Result", 1)
    (root / "intro.typ").write_text(f"{head}= Introduction{intro}", encoding="utf-8", newline="\n")
    (root / "result.typ").write_text(f"{head}= Result{result}", encoding="utf-8", newline="\n")
    (root / "pages.typ").write_text(PAGES_TYP, encoding="utf-8", newline="\n")
    toml = root / "paper.toml"
    text = toml.read_text(encoding="utf-8")
    assert 'entry = "web.typ"' in text
    toml.write_text(text.replace('entry = "web.typ"', 'entry = "pages.typ"\nformat = "bundle"'), encoding="utf-8")
    path = root / "notebooks" / "figures.ipynb"
    nb = path.read_text(encoding="utf-8")
    assert "report.md#thm-gauss" in nb
    path.write_text(nb.replace("report.md#thm-gauss", "report/index.md#thm-gauss"), encoding="utf-8")
    json.loads(path.read_text(encoding="utf-8"))  # still a notebook
    return root


@pytest.fixture
def as_pages():
    """The function that turns a copy of examples/article into a paper in several pages."""
    return make_pages
