"""Sphinx extension: papers mounted in a documentation site, and the mini-site of a paper.

In the `conf.py` of a site that mounts papers (`docs/papers/<slug>/`, written
by `paper-helper hub fetch` or a build):

    extensions = [..., "myst_parser", "nbsphinx", "paper_helper.sphinx"]

What it does:

- anchors: a notebook links to a statement of a paper as
  `[Theorem 1](report.md#thm-mean)`. nbsphinx turns such a link into a
  reference to the label `/<docname>.md#<id>` (in lower case), which it
  creates for the sections of every page; the statements, equations and
  figures of a paper are elements of its raw HTML blocks, so their ids get the
  same labels here, on every page. A page of a multi-page report
  (`papers/<slug>/report/<page>`) also gives its ids, and those of its
  headings, to the root of the report (`report/index.md#<id>`), so that a link
  does not depend on the page a statement sits on. SVG glyph ids and Typst
  locations (`loc-N`) are skipped;
- navigation titles: the web edition of a paper is a page whose heading is the
  title of the paper, like its home page and often its notebook, so that
  breadcrumbs and previous/next links would repeat that title. In them, the
  root of the report (`report`, or `report/index`) is named by `[web].title`
  of its paper.toml, else by the label that the toctree of the home page gives
  it, else "Web edition"; a notebook whose title is the title of the paper is
  named by the label of the toctree that lists it (the home page, or the page
  of the notebooks of a paper that has several), else "Companion notebook".
  The headings do not change.
  The title of a browser tab names the paper on every page of it: "Web
  edition — <paper> — <site>", "2 Model — <paper> — <site>";
- MyST: `attrs_block` is enabled, for the ids of the headings
  (`{#sec-model}`);
- styles: `paper-helper.css` maps the variables of the content stylesheet of
  the web layer (which each page carries) to the colors of pydata-sphinx-theme;
- PDFs: the PDFs that a mounted paper lists in its `paper.toml` are copied
  next to its pages (`papers/<slug>/report.pdf`);
- missing papers: a paper listed in `papers.toml` whose folder is missing gets
  a page that says so, with a warning, so that a failed rebuild or fetch does
  not break the site.

Configuration: `paper_helper_papers` (default "papers"), the folder of the
mounted papers, and `paper_helper_hub` (default "papers.toml"), their list,
both relative to the source folder.

The mini-site of a paper has no conf.py of its own: `paper-helper site` writes
one that calls `standalone_conf(globals(), folder)`.
"""

from __future__ import annotations

import html
import re
import shutil
from pathlib import Path

from docutils import nodes
from sphinx import addnodes
from sphinx.util import logging

from paper_helper import __version__, manifest

logger = logging.getLogger(__name__)

STATIC = Path(__file__).resolve().parent / "static"
TYPST_ID = re.compile(r'<[a-z][a-z0-9]*\s[^>]*?\bid="([^"]+)"')
NOT_AN_ANCHOR = re.compile(r"g[0-9A-Fa-f]+|loc-\d+")  # SVG glyphs, Typst locations
PLACEHOLDER = "% paper-helper: placeholder for a missing paper\n"
WEB_EDITION = "Web edition"  # navigation title of the root of a report, by default
NOTEBOOK = "Companion notebook"  # of a notebook that has the title of its paper


# --------------------------------------------------------------------------
# Papers of the site
# --------------------------------------------------------------------------


def mounted_papers(srcdir: Path, folder: str) -> dict[str, manifest.Paper]:
    """The papers whose folder holds a paper.toml, by slug."""
    papers = {}
    for path in sorted((srcdir / folder).glob("*/paper.toml")):
        try:
            paper = manifest.load_paper(path, bundle=None)
        except manifest.ManifestError as e:
            logger.warning(f"paper-helper: {e}", type="paper_helper", subtype="manifest")
            continue
        if paper.slug != path.parent.name:
            logger.warning(f"paper-helper: {path} declares the slug {paper.slug!r}, its folder is {path.parent.name!r}",
                           type="paper_helper", subtype="manifest")
            continue
        papers[paper.slug] = paper
    return papers


def placeholder(slug: str, entry: manifest.HubPaper) -> str:
    return (
        f"{PLACEHOLDER}\n# {slug}\n\n"
        "```{container} paper-helper-missing\n"
        f"This paper ([{entry.repo}](https://github.com/{entry.repo}), {entry.tag}) was not available "
        "when this site was built.\n```\n"
    )


def write_placeholders(srcdir: Path, folder: str, hub_file: str) -> list[str]:
    """A page for each paper of the hub list whose folder has no index; return their slugs."""
    path = srcdir / hub_file
    if not path.is_file():
        return []
    try:
        hub = manifest.load_hub(path)
    except manifest.ManifestError as e:
        logger.warning(f"paper-helper: {e}", type="paper_helper", subtype="manifest")
        return []
    missing = []
    for entry in hub.papers:
        index = srcdir / folder / entry.slug / "index.md"
        if index.is_file() and not index.read_text(encoding="utf-8").startswith(PLACEHOLDER):
            continue
        text = placeholder(entry.slug, entry)
        if not index.is_file() or index.read_text(encoding="utf-8") != text:
            index.parent.mkdir(parents=True, exist_ok=True)
            index.write_text(text, encoding="utf-8", newline="\n")
        logger.warning(f"paper-helper: paper {entry.slug!r} ({entry.repo}@{entry.tag}) is missing: placeholder page",
                       type="paper_helper", subtype="missing")
        missing.append(entry.slug)
    return missing


# --------------------------------------------------------------------------
# Events
# --------------------------------------------------------------------------


def on_config_inited(app, config) -> None:
    extensions = list(getattr(config, "myst_enable_extensions", []) or [])
    if "attrs_block" not in extensions:
        config.myst_enable_extensions = [*extensions, "attrs_block"]
    srcdir = Path(app.srcdir)
    write_placeholders(srcdir, config.paper_helper_papers, config.paper_helper_hub)
    app.paper_helper_mounted = mounted_papers(srcdir, config.paper_helper_papers)


def on_builder_inited(app) -> None:
    if app.builder.format == "html":
        app.config.html_static_path.append(str(STATIC))


def report_root(docname: str, folder: str) -> str | None:
    """The root of the multi-page report a page belongs to, if it does."""
    parts = docname.split("/")
    if len(parts) == 4 and parts[0] == folder and parts[2] == "report" and parts[3] != "index":
        return "/".join(parts[:3] + ["index"])
    return None


def on_doctree_read(app, doctree) -> None:
    env = app.env
    ext = str(env.doc2path(env.docname, base=False))[len(env.docname):]
    std = env.get_domain("std")
    names = [env.docname]
    root = report_root(env.docname, app.config.paper_helper_papers)
    if root:
        names.append(root)
    for raw in doctree.findall(nodes.raw):
        if "html" not in raw.get("format", "").split():
            continue
        for anchor in TYPST_ID.findall(raw.astext()):
            if NOT_AN_ANCHOR.fullmatch(anchor):
                continue
            for name in names:
                label = f"/{name}{ext}#{anchor}".lower()
                std.labels[label] = (env.docname, anchor, anchor)
                std.anonlabels[label] = (env.docname, anchor)
    if root:
        # The headings of the page: nbsphinx labels them under the page, here under the root of the report.
        for section in doctree.findall(nodes.section):
            title = section[0].astext() if len(section) and isinstance(section[0], nodes.title) else ""
            for anchor in section["ids"]:
                label = f"/{root}{ext}#{anchor}".lower()
                std.labels.setdefault(label, (env.docname, anchor, title or anchor))
                std.anonlabels.setdefault(label, (env.docname, anchor))


# --------------------------------------------------------------------------
# Navigation titles
# --------------------------------------------------------------------------


def same_title(a: str, b: str) -> bool:
    """Whether two titles read the same: case, spaces and punctuation aside."""
    def letters(s: str) -> str:
        return re.sub(r"[\W_]+", " ", s).strip().casefold()
    return letters(a) == letters(b)


def toctree_labels(env, docname: str) -> dict[str, str]:
    """The titles that the toctrees of a page give to the documents they list (`Title <doc>`)."""
    labels: dict[str, str] = {}
    toc = env.tocs.get(docname)
    for node in toc.findall(addnodes.toctree) if toc is not None else ():
        for title, ref in node["entries"]:
            if title:
                labels.setdefault(ref, title)
    return labels


def toctree_label(env, base: str, doc: str) -> str | None:
    """The title that a page of a paper gives to one of its documents in a toctree.

    The home page comes first, then the other pages that list the document: the notebooks of a paper
    that has several are listed by a page of their own.
    """
    home = f"{base}/index"
    parents = [home] + sorted(page for page, listed in env.toctree_includes.items()
                              if doc in listed and page != home and page.startswith(f"{base}/"))
    return next((label for page in parents if (label := toctree_labels(env, page).get(doc))), None)


def navigation_titles(env, folder: str, papers: dict[str, manifest.Paper]) -> dict[str, str]:
    """The pages that navigation names otherwise than by their heading, with that name."""
    titles: dict[str, str] = {}
    for slug, paper in papers.items():
        base = f"{folder}/{slug}"
        root = next((doc for doc in (f"{base}/report/index", f"{base}/report") if doc in env.titles), None)
        if root is not None:
            titles[root] = (paper.web.title if paper.web else None) or toctree_label(env, base, root) or WEB_EDITION
        for nb in paper.notebooks:
            doc = f"{base}/{nb.name}"
            if doc in env.titles and same_title(env.titles[doc].astext(), paper.title):
                titles[doc] = toctree_label(env, base, doc) or NOTEBOOK
    return titles


def paper_of(pagename: str, folder: str, papers: dict[str, manifest.Paper]) -> manifest.Paper | None:
    """The mounted paper a page belongs to, its home page left out."""
    parts = pagename.split("/")
    prefix = folder.split("/")
    if len(parts) < len(prefix) + 2 or parts[: len(prefix)] != prefix or parts[len(prefix) + 1:] == ["index"]:
        return None
    return papers.get(parts[len(prefix)])


def on_html_page_context(app, pagename, templatename, context, doctree) -> None:
    papers = getattr(app, "paper_helper_mounted", {})
    if not papers:
        return
    folder = app.config.paper_helper_papers
    titles = navigation_titles(app.env, folder, papers)
    # Breadcrumbs, previous and next: the theme reads them in `parents`, `prev`, `next` (and `rellinks`).
    by_link = {app.builder.get_relative_uri(pagename, doc): html.escape(title)
               for doc, title in titles.items() if doc != pagename}
    for key in ("prev", "next"):
        item = context.get(key)
        if item and item.get("link") in by_link:
            context[key] = {**item, "title": by_link[item["link"]]}
    if context.get("parents"):
        context["parents"] = [{**p, "title": by_link[p["link"]]} if p.get("link") in by_link else p
                              for p in context["parents"]]
    if context.get("rellinks"):
        context["rellinks"] = [(doc, html.escape(titles[doc]), *rest) if doc in titles and doc != pagename
                               else (doc, title, *rest) for doc, title, *rest in context["rellinks"]]
    # The page itself. Themes print `title` as the last breadcrumb, and the <title> of the page is its
    # text followed by the title of the site: the name of the paper goes in a hidden element, which the
    # breadcrumb does not show and the <title> keeps.
    paper = paper_of(pagename, folder, papers)
    if paper is None or not context.get("title"):
        return
    title = html.escape(titles[pagename]) if pagename in titles else context["title"]
    site = re.sub(r"<[^>]+>", "", str(context.get("docstitle") or ""))
    if not same_title(site, paper.title):
        title += f"<span hidden> — {html.escape(paper.title)}</span>"
    context["title"] = title


def on_build_finished(app, exception) -> None:
    if exception is not None or app.builder.format != "html":
        return
    srcdir, outdir = Path(app.srcdir), Path(app.outdir)
    folder = app.config.paper_helper_papers
    for slug, paper in getattr(app, "paper_helper_mounted", {}).items():
        for pdf in paper.pdfs:
            source = srcdir / folder / slug / pdf.name
            if not source.is_file():
                logger.warning(f"paper-helper: {source} is missing", type="paper_helper", subtype="pdf")
                continue
            target = outdir / folder / slug / pdf.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


def setup(app):
    app.setup_extension("myst_parser")
    app.add_config_value("paper_helper_papers", "papers", "env", types=[str])
    app.add_config_value("paper_helper_hub", "papers.toml", "env", types=[str])
    app.connect("config-inited", on_config_inited)
    app.connect("builder-inited", on_builder_inited)
    app.connect("doctree-read", on_doctree_read)
    app.connect("html-page-context", on_html_page_context)
    app.connect("build-finished", on_build_finished)
    app.add_css_file("paper-helper.css")
    return {"version": __version__, "parallel_read_safe": True, "parallel_write_safe": True}


# --------------------------------------------------------------------------
# The mini-site of a paper
# --------------------------------------------------------------------------


def standalone_conf(namespace: dict, folder: Path | str, papers: str = "papers") -> dict:
    """Fill the namespace of a conf.py for the mini-site of one paper.

    `folder` is the mounted paper (`<srcdir>/<papers>/<slug>/`, with its
    paper.toml). Its home page is the root of the site, and `html_baseurl`
    makes every page declare its twin in the documentation site, the
    canonical home of the paper (`[hub].canonical`, which ends with
    `<papers>/<slug>/`), as `rel=canonical`.
    """
    folder = Path(folder)
    paper = manifest.load_paper(folder / "paper.toml", bundle=None)
    names = ", ".join(a.name for a in paper.authors)
    namespace.update(
        project=paper.short_title or paper.title,
        author=names,
        copyright=f"{paper.year}, {names}",
        extensions=["myst_parser", "nbsphinx", "sphinx_copybutton", "paper_helper.sphinx"],
        root_doc=f"{papers}/{paper.slug}/index",
        exclude_patterns=["_build", "**/.ipynb_checkpoints"],
        source_suffix={".md": "markdown"},
        myst_enable_extensions=["dollarmath", "colon_fence", "attrs_block", "linkify"],
        myst_heading_anchors=3,
        nbsphinx_execute="never",
        html_theme="pydata_sphinx_theme",
        html_title=paper.title,
        html_css_files=["paper-helper-site.css"],
        paper_helper_papers=papers,
    )
    # The header shows the short title: the theme neither wraps nor shrinks the site title, and a long
    # one ran under the navigation links (paper-helper-site.css cuts what still does not fit). The
    # <title> of the pages keeps the full title.
    options = {"show_toc_level": 2, "navigation_with_keys": False,
               "logo": {"text": paper.short_title or paper.title}}
    if paper.build is not None and paper.build.repo:
        options["icon_links"] = [{"name": "GitHub", "url": f"https://github.com/{paper.build.repo}",
                                  "icon": "fa-brands fa-github"}]
    namespace["html_theme_options"] = options
    suffix = f"{papers}/{paper.slug}/"
    if paper.canonical is not None:
        if not paper.canonical.endswith(suffix):
            raise manifest.ManifestError(f"[hub].canonical {paper.canonical!r} must end with {suffix!r}: the mini-site "
                                         "mounts the paper at the same place as the documentation site")
        namespace["html_baseurl"] = paper.canonical[: -len(suffix)]
    return namespace
