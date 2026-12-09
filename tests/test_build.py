"""Tests of paper-helper build, site and hub fetch, on a copy of examples/article.

    uv run pytest -q tests/test_build.py
    PAPER_HELPER_SLOW=1 uv run pytest -q tests/test_build.py   # also executes a notebook (installs jupyter)

Needs `git` and `typst` on PATH; the site needs pandoc.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from paper_helper import build, hub, manifest, notebooks, typst

REPO = Path(__file__).resolve().parent.parent
ARTICLE = REPO / "examples" / "article"
REPO_NAME = "example/paper-article"


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=cwd, check=True,
                   capture_output=True)


def commit(root: Path) -> None:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "paper")


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


@pytest.fixture
def paper(tmp_path: Path) -> Path:
    """examples/article in a repository of its own, for the Typst on PATH."""
    root = tmp_path / "paper"
    shutil.copytree(ARTICLE, root, ignore=shutil.ignore_patterns(".venv", "_build"))
    edit(root / "paper.toml", 'version = "0.15.1"', f'version = "{typst.version()}"')
    git(root, "init", "-q")
    commit(root)
    return root


def run(root: Path, **kw) -> build.Built:
    return build.build(root, root / "_build", root / "_build" / "cache", kw.pop("repo", REPO_NAME))


def test_build_is_reproducible(paper: Path, capsys):
    first = run(paper)
    out = first.folder
    assert sorted(p.name for p in out.iterdir()) == ["figures.ipynb", "index.md", "paper.toml", "report.md", "report.pdf"]
    assert (out / "report.pdf").read_bytes().startswith(b"%PDF")
    assert "warning: the working tree" not in capsys.readouterr().out
    again = run(paper)
    assert again.sha256 == first.sha256  # same commit, same bytes

    with zipfile.ZipFile(first.bundle) as z:
        names = z.namelist()
        assert names == sorted(names) and all(n.startswith("article/") for n in names)
        assert {i.date_time for i in z.infolist()} == {z.infolist()[0].date_time}
        assert {i.compress_type for i in z.infolist()} == {zipfile.ZIP_STORED}  # deflate depends on the zlib


def test_release_files(paper: Path, tmp_path: Path):
    assets = tmp_path / "assets"
    assert build.main([str(paper), "--repo", REPO_NAME, "--assets", str(assets)]) == 0
    assert sorted(p.name for p in assets.iterdir()) == ["SHA256SUMS", "article-bundle.zip", "report.pdf"]
    sums = (assets / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert sums == [f"{build.sha256(assets / n)}  {n}" for n in ("report.pdf", "article-bundle.zip")]
    assert build.main([str(paper), "--repo", REPO_NAME, "--assets", str(assets)]) == 1  # not a new folder


def test_bundle_manifest(paper: Path):
    out = run(paper).folder
    built = manifest.load_paper(out / "paper.toml", bundle=True)
    b = built.build
    assert (b.repo, b.tool, b.typst, b.layer) == (REPO_NAME, build.__version__, typst.version(), "0.6.1")
    assert b.stamp == manifest.locked(paper / "uv.lock", "numpy").version
    assert b.pages == ("index", "report", "figures")
    assert len(b.sha) == 40


def test_pages(paper: Path):
    out = run(paper).folder
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "```{container} paper-helper-banner\nWeb edition built from [example/paper-article@" in report
    assert "web-content.css" in report or ":where(.typst)" in report  # the stylesheet of the vendored layer
    home = (out / "index.md").read_text(encoding="utf-8")
    assert '<a href="report.pdf">PDF</a>' in home and "{doc}`Web edition <report>`" in home
    assert "- {doc}`Companion notebook <figures>`" in home
    assert "```{toctree}\n:hidden:\n\nWeb edition <report>\nCompanion notebook <figures>\n```" in home
    nb = json.loads((out / "figures.ipynb").read_text(encoding="utf-8"))
    banner = nb["cells"][1]
    assert banner["metadata"]["tags"] == [notebooks.BANNER_TAG] and nb["cells"][0]["id"] == "title"
    assert banner["source"][0].startswith("> Outputs stored by the authors; the environment of the paper pins `numpy`")
    assert nb["metadata"]["nbsphinx"] == {"execute": "never"}
    assert notebooks.stamp(nb, "x")["cells"][1]["source"] == ["> x"] and len(notebooks.stamp(nb, "x")["cells"]) == 3


def test_home_from_site(paper: Path):
    (paper / "site").mkdir()
    (paper / "site" / "index.md").write_text("# Home\n\nWritten by hand.\n", encoding="utf-8")
    (paper / "site" / "logo.svg").write_text("<svg/>", encoding="utf-8")
    commit(paper)
    out = run(paper).folder
    home = (out / "index.md").read_text(encoding="utf-8")
    assert home.startswith("# Home\n\nWritten by hand.\n") and "```{toctree}\n:hidden:" in home
    assert (out / "logo.svg").is_file()


def test_repository_from_the_origin(paper: Path, monkeypatch):
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    assert build.facts_of(paper, None).repo == "local/paper"
    git(paper, "remote", "add", "origin", "git@github.com:someone/paper-thing.git")
    assert build.facts_of(paper, None).repo == "someone/paper-thing"
    git(paper, "remote", "set-url", "origin", "https://github.com/someone/paper-other")
    assert build.facts_of(paper, None).repo == "someone/paper-other"


@pytest.mark.parametrize("change, message", [
    (("paper.toml", "[typst]\nversion = \"", "[typst]\nversion = \"0.0.1\" # "), "typst 0.0.1 is required"),
    # An entry made for one page is not a bundle: Typst refuses it, and check reports it.
    (("paper.toml", 'entry = "web.typ"', 'entry = "web.typ"\nformat = "bundle"'), "paper-helper check failed on web.typ"),
    (("paper.toml", 'package = "numpy"', 'package = "scipy"'), "'scipy' is not locked"),
    (("web.typ", '("PDF", "report.pdf")', '("PDF", "main.pdf")'), "web.typ links main.pdf, which the build does not"),
])
def test_refused(paper: Path, change, message):
    path, old, new = change
    edit(paper / path, old, new)
    commit(paper)
    with pytest.raises(build.BuildError, match=message):
        run(paper)


def test_stored_notebook_without_outputs(paper: Path):
    path = paper / "notebooks" / "figures.ipynb"
    nb = json.loads(path.read_text(encoding="utf-8"))
    nb["cells"][1]["outputs"] = []
    path.write_text(json.dumps(nb), encoding="utf-8")
    commit(paper)
    with pytest.raises(build.BuildError, match="is `stored` but has no outputs"):
        run(paper)


def test_stored_pdf(paper: Path):
    pdf = paper / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4 stored")
    digest = build.sha256(pdf)
    edit(paper / "paper.toml", '[[pdf]]\nentry = "report.typ"\nname = "report.pdf"',
         f'[[pdf]]\nfile = "paper.pdf"\nsha256 = "{"0" * 64}"\nname = "report.pdf"')
    commit(paper)
    with pytest.raises(build.BuildError, match="paper.toml says 0000"):
        run(paper)
    edit(paper / "paper.toml", "0" * 64, digest)
    commit(paper)
    assert (run(paper).folder / "report.pdf").read_bytes() == b"%PDF-1.4 stored"


def test_executed_notebook_comes_from_the_cache(paper: Path, capsys):
    """A `ci` notebook already executed for this content, lock and inputs is not run again."""
    edit(paper / "paper.toml", 'execute = "stored"', 'execute = "ci"')
    commit(paper)
    nb = json.loads((paper / "notebooks" / "figures.ipynb").read_text(encoding="utf-8"))
    key = notebooks.cache_key(nb, paper / "uv.lock", [], 600)
    cache = paper / "_build" / "cache"
    cache.mkdir(parents=True)
    executed = json.loads(json.dumps(nb))
    executed["cells"][1]["outputs"][0]["data"]["text/plain"] = ["computed by a previous build"]
    notebooks.write(executed, cache / f"figures-{key}.ipynb")
    notebooks.write(nb, cache / "figures-0123456789abcdef.ipynb")  # an earlier version of the notebook
    out = run(paper).folder
    assert "figures.ipynb: ci (cache)" in capsys.readouterr().out
    assert sorted(p.name for p in cache.iterdir()) == [f"figures-{key}.ipynb"]  # the stale entry is gone
    built = json.loads((out / "figures.ipynb").read_text(encoding="utf-8"))
    assert built["cells"][2]["outputs"][0]["data"]["text/plain"] == ["computed by a previous build"]
    assert built["cells"][1]["source"][0].startswith("> Outputs computed by the build of this page, with `numpy`")
    # The key ignores outputs and banners, not the code.
    assert notebooks.cache_key(built, paper / "uv.lock", [], 600) == key
    nb["cells"][1]["source"].append("\n1 + 1")
    assert notebooks.cache_key(nb, paper / "uv.lock", [], 600) != key


@pytest.mark.skipif(not os.environ.get("PAPER_HELPER_SLOW"), reason="installs jupyter: set PAPER_HELPER_SLOW=1")
def test_executed_notebook(paper: Path, capsys):
    edit(paper / "paper.toml", 'execute = "stored"', 'execute = "ci"')
    nb = json.loads((paper / "notebooks" / "figures.ipynb").read_text(encoding="utf-8"))
    nb["cells"][1]["source"] = ["import numpy as np\n", "np.arange(3) * 7"]
    (paper / "notebooks" / "figures.ipynb").write_text(json.dumps(nb), encoding="utf-8")
    commit(paper)
    out = run(paper).folder
    assert "figures.ipynb: ci (executed)" in capsys.readouterr().out
    built = json.loads((out / "figures.ipynb").read_text(encoding="utf-8"))
    assert built["cells"][2]["outputs"][0]["data"]["text/plain"] == ["array([ 0,  7, 14])"]
    first = (paper / "_build" / "article-bundle.zip").read_bytes()
    run(paper)
    assert "figures.ipynb: ci (cache)" in capsys.readouterr().out
    assert (paper / "_build" / "article-bundle.zip").read_bytes() == first


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="nbsphinx needs pandoc")
def test_site(paper: Path):
    edit(paper / "paper.toml", "[typst]", '[hub]\ncanonical = "https://example.github.io/pkg/papers/article/"\n\n[typst]')
    # A notebook saved by Jupyter names the lexer of IPython for its code cells.
    path = paper / "notebooks" / "figures.ipynb"
    nb = json.loads(path.read_text(encoding="utf-8"))
    nb["metadata"]["language_info"] = {"name": "python", "pygments_lexer": "ipython3"}
    path.write_text(json.dumps(nb), encoding="utf-8")
    commit(paper)
    folder = run(paper).folder
    site = build.site(folder, paper / "_build" / "site")
    assert 'url=papers/article/index.html' in (site / "index.html").read_text(encoding="utf-8")
    report = (site / "papers" / "article" / "report.html").read_text(encoding="utf-8")
    assert '<link rel="canonical" href="https://example.github.io/pkg/papers/article/report.html"' in report
    assert "paper-helper-banner" in report
    notebook = (site / "papers" / "article" / "figures.html").read_text(encoding="utf-8")
    assert 'href="report.html#thm-gauss"' in notebook
    # Code cells are highlighted: the `site` extra brings that lexer.
    assert '<span class="kn">import</span>' in notebook
    assert (site / "papers" / "article" / "report.pdf").read_bytes().startswith(b"%PDF")


# -- a paper in several pages ---------------------------------------------------------


@pytest.fixture
def pages(paper: Path, as_pages) -> Path:
    """The same paper, with a web edition in four pages (tests/conftest.py)."""
    as_pages(paper)
    commit(paper)
    return paper


def test_pages_of_a_bundle(pages: Path, capsys):
    first = run(pages)
    out = first.folder
    assert sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()) == [
        "figures.ipynb", "index.md", "paper.toml", "report.pdf",
        "report/index.md", "report/intro.md", "report/references.md", "report/result.md"]
    assert "report/: web edition of pages.typ, 4 pages" in capsys.readouterr().out
    built = manifest.load_paper(out / "paper.toml", bundle=True)
    assert built.build.pages == ("index", "report/index", "report/intro", "report/result", "report/references", "figures")
    assert run(pages).sha256 == first.sha256
    with zipfile.ZipFile(first.bundle) as z:
        assert "article/report/result.md" in z.namelist()

    home = (out / "index.md").read_text(encoding="utf-8")
    assert "{doc}`Web edition <report/index>`" in home and "\nWeb edition <report/index>\n" in home
    root = (out / "report" / "index.md").read_text(encoding="utf-8")
    assert "```{container} paper-helper-banner\nWeb edition built from [example/paper-article@" in root
    assert root.endswith("```{toctree}\n:maxdepth: 1\n:caption: Contents\n\nintro\nresult\nreferences\n```\n")
    assert ":where(.typst)" in root  # the stylesheet of the vendored layer, in every page
    for name in ("intro", "result", "references"):
        page = (out / "report" / f"{name}.md").read_text(encoding="utf-8")
        assert ":where(.typst)" in page and "paper-helper-banner" not in page and "{toctree}" not in page


def test_pdf_link_of_a_page(pages: Path):
    """The PDFs are one folder above the pages of the report."""
    edit(pages / "pages.typ", '("PDF", "../report.pdf")', '("PDF", "report.pdf")')
    commit(pages)
    with pytest.raises(build.BuildError, match=r"pages.typ links report.pdf, which the build does not write.*\.\./NAME\.pdf"):
        run(pages)


def test_pages_must_be_declared(pages: Path):
    edit(pages / "pages.typ", '#page("index.html", title: title)', '#page("home.html", title: title)')
    commit(pages)
    with pytest.raises(build.BuildError, match="pages.typ: no page index.html"):
        run(pages)


HREF = re.compile(r'<a [^>]*?href="([^"#:?]*)(?:#([^"]*))?"')


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="nbsphinx needs pandoc")
def test_site_of_pages(pages: Path):
    edit(pages / "paper.toml", "[typst]", '[hub]\ncanonical = "https://example.github.io/pkg/papers/article/"\n\n[typst]')
    # A label that Sphinx cannot keep as the id of a section, on the title of a page that another one links.
    edit(pages / "intro.typ", "<sec:intro>", "<sec:Intro_duction>")
    edit(pages / "result.typ", "= Result <sec:result>", "= Result <sec:result>\n\nAs said in @sec:Intro_duction.")
    commit(pages)
    site = build.site(run(pages).folder, pages / "_build" / "site")
    mounted = site / "papers" / "article"
    report = mounted / "report"
    assert sorted(p.name for p in report.iterdir()) == ["index.html", "intro.html", "references.html", "result.html"]
    html = {p: p.read_text(encoding="utf-8") for p in mounted.rglob("*.html")}

    # No dangling link: every relative link of the pages of the paper reaches a file, and its anchor an id.
    checked = 0
    for page, text in html.items():
        for path, anchor in HREF.findall(text):
            target = (page.parent / path).resolve() if path else page
            assert target.is_file(), f"{page.name}: {path}"
            if anchor and target in html:
                assert f'id="{anchor}"' in html[target], f"{page.name}: {path}#{anchor}"
                checked += 1
    assert checked > 20
    intro = html[report / "intro.html"]
    assert 'href="result.html#eq-gauss"' in intro and 'href="result.html#sec-result"' in intro  # as Typst wrote them
    # The id that Sphinx rewrites is still there, above the title of its page, and the link to it is unchanged.
    assert '<span id="sec-Intro_duction"></span>' in intro and intro.index('id="sec-Intro_duction"') < intro.index("<h1>")
    assert 'href="intro.html#sec-Intro_duction"' in html[report / "result.html"]
    assert '<a href="../report.pdf">PDF</a>' in html[report / "index.html"] and (mounted / "report.pdf").is_file()
    # The notebook links the theorem through the root of the report; the heading of a page, likewise.
    assert 'href="report/result.html#thm-gauss"' in html[mounted / "figures.html"]
    assert '<link rel="canonical" href="https://example.github.io/pkg/papers/article/report/result.html"' in html[report / "result.html"]

    # Navigation: the root of the report is "Web edition" in breadcrumbs and previous/next links,
    # its heading stays the title of the paper.
    def crumbs(text: str) -> list[str]:
        items = re.findall(r'<li class="breadcrumb-item[^"]*"[^>]*>(.*?)</li>', text, re.S)
        return [re.sub(r"<[^>]+>", "", re.sub(r"<span hidden>.*?</span>", "", item)).strip() for item in items][1:]

    def neighbours(text: str) -> list[str]:
        return re.findall(r'<p class="prev-next-title">(.*?)</p>', text)

    title = "A Short Paper With Two Editions"
    assert crumbs(html[report / "index.html"]) == ["Web edition"] and f"<h1>{title}" in html[report / "index.html"]
    assert crumbs(html[report / "result.html"]) == ["Web edition", "2 Result"]
    assert neighbours(html[mounted / "index.html"]) == ["Web edition"]
    assert neighbours(html[report / "index.html"]) == [title, "1 Introduction"]
    assert neighbours(html[report / "intro.html"]) == ["Web edition", "2 Result"]
    assert neighbours(html[report / "references.html"]) == ["2 Result", "Figures of the paper"]
    assert f"<title>Web edition &#8212; {title}</title>" in html[report / "index.html"]  # the site is the paper


# -- a paper with several notebooks ---------------------------------------------------

EDITION = [("report", "Web edition")]
TWO = ["figures", "more_figures"]
TOCTREE_OF_TWO = "```{toctree}\n:hidden:\n\nfigures\nmore_figures\n```\n"  # each under its own title


def home_of(root: Path, tmp_path: Path, notebooks: list[str]) -> tuple[dict[str, str], list[str]]:
    """The Markdown pages that build_home writes for the paper at root, and the pages it says it wrote."""
    dest = tmp_path / "out"
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir()
    written = build.build_home(manifest.load_paper(ARTICLE / "paper.toml"), root, dest, EDITION, notebooks)
    return {p.name: p.read_text(encoding="utf-8") for p in dest.glob("*.md")}, written


def test_home_lists_one_notebook_or_their_page(tmp_path: Path):
    """Several notebooks listed on the home page would read as parts of the paper: one page lists them."""
    root = tmp_path / "paper"
    site = root / "site"
    site.mkdir(parents=True)
    # Nothing written by the authors: the home page and the page of the notebooks are made from paper.toml.
    pages, written = home_of(root, tmp_path, TWO)
    assert written == ["notebooks"] and sorted(pages) == ["index.md", "notebooks.md"]
    assert pages["notebooks.md"] == "# Companion notebooks\n\n- {doc}`figures`\n- {doc}`more_figures`\n\n" + TOCTREE_OF_TWO
    assert "- {doc}`Companion notebooks <notebooks>`" in pages["index.md"] and "figures" not in pages["index.md"]
    assert pages["index.md"].endswith("```{toctree}\n:hidden:\n\nWeb edition <report>\nCompanion notebooks <notebooks>\n```\n")
    # One notebook: the home page lists it, and no page is made.
    pages, written = home_of(root, tmp_path, TWO[:1])
    assert written == [] and sorted(pages) == ["index.md"]
    assert pages["index.md"].endswith("```{toctree}\n:hidden:\n\nWeb edition <report>\nCompanion notebook <figures>\n```\n")
    # Pages of the authors without a toctree: each gets the one the build would have written.
    (site / "index.md").write_text("# Home\n", encoding="utf-8")
    (site / "notebooks.md").write_text("# Companion notebooks\n\nWhat each of them covers.\n", encoding="utf-8")
    pages, written = home_of(root, tmp_path, TWO)
    assert written == ["notebooks"]
    assert pages["index.md"] == "# Home\n\n```{toctree}\n:hidden:\n\nWeb edition <report>\nCompanion notebooks <notebooks>\n```\n"
    assert pages["notebooks.md"] == "# Companion notebooks\n\nWhat each of them covers.\n\n" + TOCTREE_OF_TWO
    # With one notebook, notebooks.md is a file of site/ like another one.
    pages, written = home_of(root, tmp_path, TWO[:1])
    assert written == [] and pages["notebooks.md"] == "# Companion notebooks\n\nWhat each of them covers.\n"
    # Their own toctrees are kept.
    home = "# Home\n\n```{toctree}\nreport\nnotebooks\n```\n"
    group = "# Companion notebooks\n\n```{toctree}\nSecond <more_figures>\nfigures\n```\n"
    (site / "index.md").write_text(home, encoding="utf-8")
    (site / "notebooks.md").write_text(group, encoding="utf-8")
    pages, written = home_of(root, tmp_path, TWO)
    assert written == ["notebooks"] and pages == {"index.md": home, "notebooks.md": group}
    # A home page whose toctree lists the notebooks, and no page for them: the authors decided.
    (site / "notebooks.md").unlink()
    (site / "index.md").write_text("# Home\n\n```{toctree}\nreport\nfigures\nmore_figures\n```\n", encoding="utf-8")
    pages, written = home_of(root, tmp_path, TWO)
    assert written == [] and sorted(pages) == ["index.md"] and "notebooks" not in pages["index.md"]


@pytest.fixture
def two(paper: Path) -> Path:
    """The same paper, with a second notebook."""
    shutil.copyfile(paper / "notebooks" / "figures.ipynb", paper / "notebooks" / "more_figures.ipynb")
    edit(paper / "notebooks" / "more_figures.ipynb", "# Figures of the paper", "# More figures")
    edit(paper / "paper.toml", "[stamp]", '[[notebooks]]\npath = "notebooks/more_figures.ipynb"\nexecute = "stored"\n\n[stamp]')
    commit(paper)
    return paper


def test_several_notebooks(two: Path, capsys):
    out = run(two).folder
    assert sorted(p.name for p in out.iterdir()) == [
        "figures.ipynb", "index.md", "more_figures.ipynb", "notebooks.md", "paper.toml", "report.md", "report.pdf"]
    assert "notebooks.md: made from paper.toml" in capsys.readouterr().out
    built = manifest.load_paper(out / "paper.toml", bundle=True)
    assert built.build.pages == ("index", "report", "notebooks", "figures", "more_figures")
    home = (out / "index.md").read_text(encoding="utf-8")
    assert home.endswith("```{toctree}\n:hidden:\n\nWeb edition <report>\nCompanion notebooks <notebooks>\n```\n")
    assert (out / "notebooks.md").read_text(encoding="utf-8").endswith(TOCTREE_OF_TWO)


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="nbsphinx needs pandoc")
def test_site_of_several_notebooks(two: Path):
    """The header of the mini-site has two entries, the web edition and the page of the notebooks."""
    site = build.site(run(two).folder, two / "_build" / "site")
    mounted = site / "papers" / "article"
    page = (mounted / "more_figures.html").read_text(encoding="utf-8")
    assert set(re.findall(r'<a class="nav-link nav-internal" href="([^"]*)">', page)) == {"report.html", "notebooks.html"}
    # The notebooks are the section of that page: the sidebar lists them, under their own titles.
    assert re.findall(r'<li class="toctree-l1[^"]*"><a [^>]*>([^<]*)', page) == ["Figures of the paper", "More figures"]
    crumbs = re.findall(r'<li class="breadcrumb-item[^"]*"[^>]*>(.*?)</li>', page, re.S)
    assert [re.sub(r"<[^>]+>|<span hidden>.*?</span>", "", c).strip() for c in crumbs][1:] == ["Companion notebooks", "More figures"]
    listing = (mounted / "notebooks.html").read_text(encoding="utf-8")
    assert "<h1>Companion notebooks" in listing
    assert re.findall(r'<li><p><a class="reference internal" href="([^"]*)"><span class="doc">([^<]*)', listing) == [
        ("figures.html", "Figures of the paper"), ("more_figures.html", "More figures")]


# -- a paper without Typst ------------------------------------------------------------

LATEX = REPO / "examples" / "latex"


@pytest.fixture
def latex(tmp_path: Path, monkeypatch) -> Path:
    """examples/latex in a repository of its own, on a machine that has no Typst."""
    root = tmp_path / "paper"
    shutil.copytree(LATEX, root, ignore=shutil.ignore_patterns(".venv", "_build"))
    git(root, "init", "-q")
    commit(root)

    def no_typst():
        raise AssertionError("a paper without [typst] looked for Typst")

    monkeypatch.setattr(typst, "executable", no_typst)
    return root


def test_paper_without_typst(latex: Path, capsys):
    """A paper written in LaTeX: a stored PDF and a notebook, nothing to compile."""
    first = run(latex)
    out = first.folder
    assert sorted(p.name for p in out.iterdir()) == ["index.md", "paper.pdf", "paper.toml", "sums.ipynb"]
    assert (out / "paper.pdf").read_bytes() == (latex / "paper.pdf").read_bytes()
    said = capsys.readouterr().out
    assert "paper.pdf: stored paper.pdf, sha256 checked" in said and "typst" not in said
    built = manifest.load_paper(out / "paper.toml", bundle=True)
    assert built.typst is None and built.web is None
    assert (built.build.typst, built.build.layer, built.build.lipics) == (None, None, None)
    assert built.build.pages == ("index", "sums")
    home = (out / "index.md").read_text(encoding="utf-8")
    assert '- <a href="paper.pdf">PDF</a>' in home and "- {doc}`Companion notebook <sums>`" in home
    assert run(latex).sha256 == first.sha256  # same commit, same bytes
    with zipfile.ZipFile(first.bundle) as z:
        assert z.namelist() == ["latex/index.md", "latex/paper.pdf", "latex/paper.toml", "latex/sums.ipynb"]
    # A PDF compiled again without its sum in paper.toml is refused: the build names the new sum.
    (latex / "paper.pdf").write_bytes(b"%PDF-1.5 compiled again")
    with pytest.raises(build.BuildError, match=r"paper\.pdf has sha256 [0-9a-f]{64}, paper\.toml says e92a77f5"):
        run(latex)


def test_paper_that_is_a_pdf_alone(latex: Path):
    text = (latex / "paper.toml").read_text(encoding="utf-8")
    (latex / "paper.toml").write_text(text[: text.index("[[notebooks]]")], encoding="utf-8")
    commit(latex)
    out = run(latex).folder
    assert sorted(p.name for p in out.iterdir()) == ["index.md", "paper.pdf", "paper.toml"]
    home = (out / "index.md").read_text(encoding="utf-8")
    assert '- <a href="paper.pdf">PDF</a>' in home and "{toctree}" not in home  # no page to list
    assert manifest.load_paper(out / "paper.toml", bundle=True).build.pages == ("index",)


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="nbsphinx needs pandoc")
def test_site_of_a_paper_without_typst(latex: Path):
    site = build.site(run(latex).folder, latex / "_build" / "site")
    mounted = site / "papers" / "latex"
    assert sorted(p.name for p in mounted.iterdir()) == ["index.html", "paper.pdf", "sums.html", "sums.ipynb"]
    home = (mounted / "index.html").read_text(encoding="utf-8")
    assert 'href="paper.pdf"' in home and 'href="sums.html"' in home
    assert "Outputs stored by the authors." in (mounted / "sums.html").read_text(encoding="utf-8")
    assert (mounted / "paper.pdf").read_bytes() == (latex / "paper.pdf").read_bytes()


# -- hub fetch ----------------------------------------------------------------------


def hub_list(tmp_path: Path, slug: str = "article") -> manifest.Hub:
    return manifest.parse_hub({"schema": 1, "papers": [{"slug": slug, "repo": REPO_NAME, "tag": "v1"}]})


def test_hub_fetch(paper: Path, tmp_path: Path, capsys):
    built = run(paper)
    template = (built.bundle.parent.as_uri() + "/{slug}-bundle.zip")
    dest = tmp_path / "docs" / "papers"
    assert hub.fetch(hub_list(tmp_path), dest, url=template) == ["article"]
    assert sorted(p.name for p in (dest / "article").iterdir()) == sorted(p.name for p in built.folder.iterdir())
    (dest / "article" / "stale.md").write_text("x", encoding="utf-8")
    assert hub.fetch(hub_list(tmp_path), dest, missing_only=True, url=template) == []
    assert hub.fetch(hub_list(tmp_path), dest, url=template) == ["article"]
    assert not (dest / "article" / "stale.md").exists()  # the folder is replaced


def test_hub_matrix(tmp_path: Path, monkeypatch, capsys):
    """The papers a site rebuilds, each with the commit of its tag, whatever the kind of tag."""
    commits = {}
    for name, annotated in (("light", False), ("annotated", True)):
        repo = tmp_path / "remotes" / "example" / f"paper-{name}"
        repo.mkdir(parents=True)
        (repo / "paper.toml").write_text("x", encoding="utf-8")
        git(repo, "init", "-q")
        commit(repo)
        git(repo, "tag", *(["-a", "-m", "version 1"] if annotated else []), "v1")
        commits[name] = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    papers = tmp_path / "papers.toml"
    papers.write_text('schema = 1\n'
                      '[[papers]]\nslug = "light"\nrepo = "example/paper-light"\ntag = "v1"\n'
                      '[[papers]]\nslug = "frozen"\nrepo = "example/paper-gone"\ntag = "v3"\nmode = "bundle"\n'
                      '[[papers]]\nslug = "annotated"\nrepo = "example/paper-annotated"\ntag = "v1"\nmode = "build"\n',
                      encoding="utf-8")
    remote = (tmp_path / "remotes").as_uri() + "/{repo}"
    output = tmp_path / "github-output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    assert hub.main(["matrix", "--papers", str(papers), "--remote", remote, "--github-output"]) == 0
    expected = [{"slug": "light", "repo": "example/paper-light", "tag": "v1", "sha": commits["light"]},
                {"slug": "annotated", "repo": "example/paper-annotated", "tag": "v1", "sha": commits["annotated"]}]
    assert json.loads(capsys.readouterr().out) == expected  # the paper in mode "bundle" is fetched, not rebuilt
    assert output.read_text(encoding="utf-8") == "papers=" + json.dumps(expected, separators=(",", ":")) + "\n"

    papers.write_text(papers.read_text(encoding="utf-8").replace('tag = "v1"\nmode = "build"', 'tag = "v2"'), encoding="utf-8")
    assert hub.main(["matrix", "--papers", str(papers), "--remote", remote]) == 1
    assert "has no tag 'v2'" in capsys.readouterr().err
    with pytest.raises(hub.HubError, match="cannot list the tags"):
        hub.resolve("example/paper-nowhere", "v1", remote)


def test_notebooks_from_a_bundle(paper: Path, tmp_path: Path, capsys):
    """A site that rebuilds a paper takes its notebooks from the release: nothing is executed."""
    released = run(paper)
    bundle = tmp_path / "article-bundle.zip"
    shutil.copyfile(released.bundle, bundle)
    notebook = (released.folder / "figures.ipynb").read_bytes()

    def rebuild(source: str) -> build.Built:
        return build.build(paper, paper / "_build", paper / "_build" / "cache", REPO_NAME, source)

    # The rebuild would have to execute the notebook (no jupyter here): it takes the released one.
    edit(paper / "paper.toml", 'execute = "stored"', 'execute = "ci"')
    capsys.readouterr()
    again = rebuild(str(bundle))
    said = capsys.readouterr().out
    assert "figures.ipynb: from the bundle" in said and "was built from the commit" not in said
    assert (again.folder / "figures.ipynb").read_bytes() == notebook
    assert (rebuild(bundle.as_uri()).folder / "figures.ipynb").read_bytes() == notebook  # an address, as on GitHub

    # A bundle of another commit is taken, with a warning; a bundle without the notebook, or of another paper, is not.
    commit(paper)
    rebuild(str(bundle))
    assert "was built from the commit" in capsys.readouterr().out
    edit(paper / "paper.toml", 'path = "notebooks/figures.ipynb"', 'path = "notebooks/more.ipynb"')
    shutil.copyfile(paper / "notebooks" / "figures.ipynb", paper / "notebooks" / "more.ipynb")
    with pytest.raises(build.BuildError, match="does not hold more.ipynb"):
        rebuild(str(bundle))
    edit(paper / "paper.toml", 'slug = "article"', 'slug = "other"')
    with pytest.raises(build.BuildError, match="is not a bundle of the paper 'other'"):
        rebuild(str(bundle))
    with pytest.raises(build.BuildError, match="cannot read the bundle"):
        rebuild(str(tmp_path / "missing.zip"))


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="nbsphinx needs pandoc")
def test_example_hub(paper: Path, tmp_path: Path):
    """examples/hub, the site that selftest-hub.yml builds: here with a paper built on the spot."""
    docs = shutil.copytree(REPO / "examples" / "hub" / "docs", tmp_path / "docs",
                           ignore=lambda folder, names: [n for n in names if Path(folder).name == "papers" and n != "index.md"])
    assert [p.slug for p in manifest.load_hub(docs / "papers.toml").papers] == ["article"]
    shutil.copytree(run(paper).folder, docs / "papers" / "article")
    done = subprocess.run([sys.executable, "-m", "sphinx", "-b", "html", "-q", "-W", "--keep-going",
                           str(docs), str(tmp_path / "site")], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    report = (tmp_path / "site" / "papers" / "article" / "report.html").read_text(encoding="utf-8")
    assert "Web edition" in report and (tmp_path / "site" / "papers" / "article" / "report.pdf").is_file()


def test_hub_refuses_a_wrong_bundle(paper: Path, tmp_path: Path):
    built = run(paper)
    template = built.bundle.parent.as_uri() + "/article-bundle.zip"
    with pytest.raises(hub.HubError, match="everything must be under other/"):
        hub.fetch(hub_list(tmp_path, "other"), tmp_path / "papers", url=template)
    evil = io.BytesIO()
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("article/../../escape.txt", "x")
    with pytest.raises(hub.HubError, match="escape.txt"):
        hub.unpack(evil.getvalue(), "article", tmp_path / "papers")
    with pytest.raises(hub.HubError, match="cannot download"):
        hub.fetch(hub_list(tmp_path), tmp_path / "papers", url=(tmp_path / "none-{slug}.zip").as_uri())
