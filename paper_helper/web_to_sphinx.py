"""Turn the web edition of a paper (Typst HTML export) into MyST pages of a Sphinx site.

    paper-helper web-to-sphinx web.typ report.md [--root DIR] [--font-path DIR] [--title TITLE]
    paper-helper web-to-sphinx web.typ report/ --format bundle
    paper-helper web-to-sphinx --html web.html report.md --css web/web-content.css

The web edition of a paper, built on the web layer, is one self-contained HTML
page. A documentation site takes it as a MyST page, so that it gets the
navigation of the site, its "On this page" panel and its theme:

- the title of the paper is the title of the page;
- every heading of the paper becomes a heading of the page, with the id Typst
  gave it (`{#sec-model}`, MyST extension `attrs_block`), so the links of the
  paper to its sections keep working; `loc-N` ids, which move when the
  document changes, are left to Sphinx. Sphinx rewrites the id of a section
  that is not made of lower-case letters, digits and single hyphens
  (`sec-Related_work` becomes `sec-related-work`): such an id is also kept
  as it is, on an anchor right above the heading;
- the content between two headings is a raw HTML block, unchanged, inside a
  `<div class="typst">` (`typst article-header` for the title block);
- the first block carries the styles: the MathML stylesheet of Typst and the
  content stylesheet of the layer that the paper vendors (`web-content.css`,
  the copy the compilation reads), so that a page renders as the paper's own
  layer wants it. The site only maps the variables of that stylesheet to the
  colors of its theme (paper_helper.sphinx does it for pydata-sphinx-theme);
- the table of contents and the page stylesheet of the standalone page are
  dropped; footnotes close the last section;
- `--title` gives the page a short title (`title` directive): the HTML title
  and the last item of the breadcrumbs, the heading staying the title of the
  paper.

A long paper is a web edition in several pages: an entry made of
`page("NAME.html", chrome: false)[...]` blocks, compiled as a bundle
(`--format bundle`). Each page of the bundle becomes a MyST page of the same
name, in the folder given as output, so that the links Typst wrote between the
pages (`model.html#thm-main`) hold in the site as they are:

- `index.html` is the root of the report: it calls `article-header(...)`, whose
  title is the title of the page, and it ends with the table of the other
  pages (a toctree, in the order of the entry);
- the title of another page is its first heading, when it opens the page as a
  heading of level 1 (`web-rules.with(heading-offset: 0)`), with its id; else
  the `title` given to `page(...)`;
- every page carries the styles, since each is read alone;
- the pages sit in one folder (no `/` in their names), and the bundle holds
  nothing else: a paper needs no `site-assets()`.

With --html, the HTML file is converted as it is, and --css names the content
stylesheet (none without it). The conversion fails if a heading is nested
where it cannot be split.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from dataclasses import dataclass, field
from html import escape as html_escape
from pathlib import Path

from bs4 import BeautifulSoup, Tag

from paper_helper import typst

HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
NOTICE = (
    "% Generated from the Typst sources of the paper (web edition) by\n"
    "% paper-helper web-to-sphinx: do not edit, regenerate.\n"
)
CONTENT_CSS = "web-content.css"
ROOT_PAGE = "index"  # the page of a bundle that is the root of the report
PAGE_PATH = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)\.html")  # a page of a bundle: one folder, no space
PAGES_EXPR = "query(<web-page>).map(m => m.value.path)"  # the pages of an entry, in order (`page` marks them)
CONTENTS = {"fr": "Sommaire"}  # caption of the table of pages, by language of the document
SECTION_ID = re.compile(r"[a-z](?:-?[a-z0-9])*")  # an id that docutils gives to a section as it is (nodes.make_id)


class ConversionError(Exception):
    """The HTML cannot be turned into a page: the message says why."""


# --------------------------------------------------------------------------
# The page
# --------------------------------------------------------------------------


@dataclass
class Heading:
    level: int
    text: str  # Markdown, escaped
    id: str | None = None  # id of the section
    anchor: str | None = None  # id of the paper that a section cannot take: an anchor above the heading carries it


@dataclass
class Raw:
    html: str
    classes: str = "typst"


@dataclass
class Page:
    """A MyST page: a title, then headings and raw HTML blocks."""

    title: str  # Markdown, escaped
    blocks: list[Heading | Raw] = field(default_factory=list)
    short_title: str | None = None
    css: str = ""  # <style> elements, put at the top of the first raw block
    banner: str = ""  # Markdown, a line under the title (paper-helper build: where the page comes from)
    title_id: str | None = None  # id of the title, when the title is a heading of the paper
    title_anchor: str | None = None  # and the id it had there, when the section cannot take it
    toctree: list[str] = field(default_factory=list)  # the pages under this one (the root of a bundle)
    contents: str = "Contents"  # caption of that table

    def render(self) -> str:
        out = [NOTICE]
        if self.short_title:
            out.append(f"```{{title}} {self.short_title}\n```\n")
        out.append(heading_md(Heading(1, self.title, self.title_id, self.title_anchor)))
        if self.banner:
            out.append(f"```{{container}} paper-helper-banner\n{self.banner}\n```\n")
        css = self.css
        for block in self.blocks:
            if isinstance(block, Heading):
                out.append(heading_md(block))
            else:
                out.append(raw_block(css + block.html, block.classes))
                css = ""
        if self.toctree:
            entries = "".join(f"{name}\n" for name in self.toctree)
            out.append(f"```{{toctree}}\n:maxdepth: 1\n:caption: {self.contents}\n\n{entries}```\n")
        return "\n".join(out)


def escaped(text: str) -> str:
    """A line of Markdown that reads as this text."""
    return re.sub(r"([\\`*_\[\]<>$#|])", r"\\\1", re.sub(r"\s+", " ", text).strip())


def heading_text(h: Tag) -> str:
    """Markdown text of a heading: links and markup flattened, MathML as its
    characters (Typst writes math italics as Unicode math letters)."""
    return escaped(h.get_text())


def ids_of(soup: Tag) -> set[str]:
    """The ids of a document: those that a section must leave to their elements."""
    return {tag["id"] for tag in soup.find_all(id=True)}


def heading_of(h: Tag, taken: set[str]) -> Heading:
    """The heading of an element `<hN>`. The layer derives the ids of unlabelled
    headings from their text; `loc-N` (a heading without Latin text) shifts when
    the document changes and is left to Sphinx.

    docutils rewrites the id of a section in its own alphabet (`sec-Related_work`
    becomes `sec-related-work`), and the links of the paper would miss it. Such
    an id stays, as it is, on an anchor above the heading; the section takes the
    rewritten one, unless the document already has it (`taken`, the ids in use)."""
    level, text, hid = int(h.name[1]), heading_text(h), h.get("id")
    if not hid or hid.startswith("loc-"):
        return Heading(level, text)
    if SECTION_ID.fullmatch(hid):
        return Heading(level, text, hid)
    rewritten = re.sub(r"^[-0-9]+|-+$", "", re.sub(r"[^a-z0-9]+", "-", hid.lower()))
    if not rewritten or rewritten in taken:
        return Heading(level, text, None, hid)
    taken.add(rewritten)
    return Heading(level, text, rewritten, hid)


def heading_md(h: Heading) -> str:
    anchor = f'```{{raw}} html\n<span id="{html_escape(h.anchor)}"></span>\n```\n\n' if h.anchor else ""
    return f"{anchor}{f'{{#{h.id}}}' + chr(10) if h.id else ''}{'#' * h.level} {h.text}\n"


def fence_for(html: str) -> str:
    """A backtick fence longer than any backtick run of the content."""
    runs = [len(m) for m in re.findall(r"`+", html)]
    return "`" * max(3, max(runs, default=0) + 1)


def raw_block(html: str, classes: str = "typst") -> str:
    fence = fence_for(html)
    return f'{fence}{{raw}} html\n<div class="{classes}">{html}</div>\n{fence}\n'


# --------------------------------------------------------------------------
# Conversion
# --------------------------------------------------------------------------


def split_body(container: Tag, endnotes: list[Tag], taken: set[str]) -> list[Heading | Raw]:
    """Split the content at the headings, children of the container or first
    child of one; the endnotes close the last section."""
    blocks: list[Heading | Raw] = []
    chunk: list[str] = []
    for child in list(container.children):
        h = None
        if isinstance(child, Tag):
            if child.name in HEADINGS:
                h = child
            else:
                first = child.find(True, recursive=False)
                if first is not None and first.name in HEADINGS:
                    h = first
        if h is None:
            if isinstance(child, Tag) and child.find(HEADINGS):
                raise ConversionError(f"heading nested in <{child.name}>: cannot split it")
            chunk.append(str(child))
            continue
        if "".join(chunk).strip():
            blocks.append(Raw("".join(chunk)))
        chunk = []
        blocks.append(heading_of(h, taken))
        if h is not child:
            h.decompose()
            chunk.append(str(child))
    chunk += [str(notes) for notes in endnotes]
    if "".join(chunk).strip():
        blocks.append(Raw("".join(chunk)))
    return blocks


def head_styles(soup: BeautifulSoup) -> str:
    """The styles Typst puts in the head of a document (the MathML stylesheet)."""
    return "".join(str(s) for s in soup.head.find_all("style")) if soup.head else ""


def header_blocks(header: Tag, taken: set[str]) -> tuple[str | None, list[Heading | Raw]]:
    """The title of an article header (None without one) and its blocks: the authors, then
    an Abstract section with the abstract, the keywords and the other metadata; the
    stylesheet styles them under .article-header."""
    title = None
    h1 = header.find("h1")
    if h1 is not None:
        for br in h1.find_all("br"):
            br.replace_with(" ")
        title = heading_text(h1)
        h1.decompose()
    in_header = "typst article-header"
    abstract = header.find("section", class_="abstract")
    abstract_head = abstract.find("h2") if abstract is not None else None
    if abstract_head is None:
        return title, [Raw("".join(str(c) for c in header.children), in_header)]
    before, after = [], []
    for child in list(header.children):
        (after if child is abstract or after else before).append(child)
    blocks: list[Heading | Raw] = [Raw("".join(str(c) for c in before), in_header), heading_of(abstract_head, taken)]
    abstract_head.decompose()
    abstract.name = "div"
    blocks.append(Raw("".join(str(c) for c in after), in_header))
    return title, blocks


def article_page(soup: BeautifulSoup, title: str | None = None, css: str = "") -> Page:
    """The page of an article of the layer (`article(...)`): header, abstract, body."""
    header = soup.find("header", class_="article-header")
    main = soup.find("main")
    if header is None or main is None:
        raise ConversionError("no article header or main element: not an article of the web layer?")
    taken = ids_of(soup)
    found, blocks = header_blocks(header, taken)
    if found is None:
        raise ConversionError("the article header has no title (<h1>)")
    page = Page(title=found, short_title=title, css=head_styles(soup) + css, blocks=blocks)
    # Footnotes: Typst puts them after <main>.
    page.blocks += split_body(main, soup.find_all("section", attrs={"role": "doc-endnotes"}), taken)
    return page


def bundle_page(soup: BeautifulSoup, name: str, css: str = "") -> Page:
    """A page of a bundle (`page(..., chrome: false)[...]`): an article header if it has one, then its body."""
    main = soup.find("main")
    if main is None:
        raise ConversionError(f"{name}.html has no main element: not a page of the web layer?")
    if soup.find("header", class_="topbar") is not None:
        raise ConversionError(f"{name}.html carries the navigation of a standalone site: give its page `chrome: false`")
    for toc in main.find_all("nav", class_="toc"):
        toc.decompose()  # the site has its own tables of contents
    page = Page(title="", css=head_styles(soup) + css)
    taken = ids_of(soup)
    header = main.find("header", class_="article-header")
    if header is not None:
        if header.parent is not main:
            raise ConversionError(f"{name}.html: the article header is nested in <{header.parent.name}>")
        header.extract()
        found, page.blocks = header_blocks(header, taken)
        page.title = found or ""
    blocks = split_body(main, soup.find_all("section", attrs={"role": "doc-endnotes"}), taken)
    if not page.title:
        first = blocks[0] if blocks else None
        if header is None and isinstance(first, Heading) and first.level == 1:
            page.title, page.title_id, page.title_anchor = first.text, first.id, first.anchor
            blocks = blocks[1:]
        elif soup.title is not None and soup.title.get_text().strip():
            page.title = escaped(soup.title.get_text())
        else:
            raise ConversionError(f"{name}.html has no title: open the page with a heading of level 1 "
                                  "(web-rules.with(heading-offset: 0)), or give `page` a title")
    page.blocks += blocks
    return page


def style_of(css: str) -> str:
    return f"<style>\n{css.strip()}\n</style>" if css.strip() else ""


def convert(html: str, title: str | None = None, css: str = "", banner: str = "") -> str:
    """The MyST page of an HTML article; css is the text of the content stylesheet to inline."""
    page = article_page(BeautifulSoup(html, "html.parser"), title, style_of(css))
    page.banner = banner
    return page.render()


def page_names(order: list[str]) -> list[str]:
    """The names of the pages of a bundle, from their paths (`page("model.html")` gives `model`)."""
    names = []
    for path in order:
        m = PAGE_PATH.fullmatch(path) if isinstance(path, str) else None
        if m is None:
            raise ConversionError(f"page {path!r}: the pages of a paper are NAME.html, in one folder "
                                  "(letters, digits, `.`, `_` and `-`)")
        if m[1] in names:
            raise ConversionError(f"page {path!r} is declared twice")
        names.append(m[1])
    if ROOT_PAGE not in names:
        raise ConversionError(f"no page {ROOT_PAGE}.html: it is the root of the report, with the title block"
                              + (f" (pages: {', '.join(order)})" if order else " (the entry declares no `page`)"))
    return names


def convert_bundle(folder: Path, order: list[str], title: str | None = None, css: str = "",
                   banner: str = "") -> dict[str, str]:
    """The MyST pages of a compiled bundle, by name (`index`, `model`, ...), in the order of the entry.

    `order` lists the paths of its pages (PAGES_EXPR, evaluated on the entry); css is the text of the
    content stylesheet, inlined in every page; title and banner go to the root page.
    """
    names = page_names(order)
    extra = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*")
                   if p.is_file() and p.relative_to(folder).as_posix() not in order)
    if extra:
        raise ConversionError(f"the bundle holds {', '.join(extra)}, which no page is: a paper mounted in a site "
                              "is made of its pages only (no site-assets(), no asset)")
    pages = {}
    for name, path in zip(names, order):
        source = folder / path
        if not source.is_file():
            raise ConversionError(f"the entry declares the page {path}, which the bundle does not hold")
        soup = BeautifulSoup(source.read_text(encoding="utf-8"), "html.parser")
        page = bundle_page(soup, name, style_of(css))
        if name == ROOT_PAGE:
            page.short_title, page.banner = title, banner
            page.toctree = [n for n in names if n != ROOT_PAGE]
            lang = (soup.html.get("lang") or "") if soup.html is not None else ""
            page.contents = CONTENTS.get(lang.split("-")[0].lower(), page.contents)
        pages[name] = page.render()
    return pages


def content_stylesheet(entry: Path, deps: Path, of_layer: bool = False) -> Path | None:
    """The content stylesheet a compilation read (its `--deps` file), None if it read none.

    The pages of a bundle read none (`chrome: false`): with of_layer, it is then the one
    that sits next to the web.typ they import.
    """
    read = typst.read_deps(deps)
    stylesheets = sorted({p for p in read if p.name == CONTENT_CSS})
    if not stylesheets and of_layer:
        stylesheets = sorted({p.with_name(CONTENT_CSS) for p in read
                              if p.name == "web.typ" and p.with_name(CONTENT_CSS).is_file()})
    if len(stylesheets) > 1:
        raise ConversionError(f"{entry} reads several content stylesheets: {', '.join(map(str, stylesheets))}")
    return stylesheets[0] if stylesheets else None


def compile_html(entry: Path, options: typst.Options) -> tuple[str, Path | None]:
    """Compile a web entry; return the HTML and the content stylesheet it reads (None if none)."""
    with tempfile.TemporaryDirectory() as tmp:
        out, deps = Path(tmp) / "web.html", Path(tmp) / "deps.json"
        done = typst.compile(entry, out, "html", options, deps=deps)
        if not done.ok:
            raise ConversionError(f"compiling {entry} failed:\n{done.report}")
        return out.read_text(encoding="utf-8"), content_stylesheet(entry, deps)


def page_order(entry: Path, options: typst.Options) -> list[str]:
    """The paths of the pages of a multi-page entry, in the order of the entry."""
    try:
        return typst.evaluate(PAGES_EXPR, entry, "bundle", options)
    except (typst.TypstError, json.JSONDecodeError) as e:
        raise ConversionError(f"cannot list the pages of {entry}: {e}") from e


def compile_bundle(entry: Path, out: Path, options: typst.Options) -> tuple[list[str], Path | None]:
    """Compile a multi-page web entry into the folder out; return the paths of its pages, in
    order, and the content stylesheet it reads (None if none)."""
    with tempfile.TemporaryDirectory() as tmp:
        deps = Path(tmp) / "deps.json"
        done = typst.compile(entry, out, "bundle", options, deps=deps)
        if not done.ok:
            raise ConversionError(f"compiling {entry} failed:\n{done.report}")
        return page_order(entry, options), content_stylesheet(entry, deps, of_layer=True)


def write_page(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    p.add_argument("entry", nargs="?", type=Path, help="Typst web entry file (not with --html)")
    p.add_argument("out", type=Path, help="MyST page to write (--format bundle: the folder of the pages)")
    p.add_argument("--format", choices=["html", "bundle"], default="html",
                   help="html: one page (default); bundle: one page per `page(...)` of the entry")
    p.add_argument("--root", default=".", help="project root, passed to typst (default: the current directory)")
    p.add_argument("--font-path", action="append", default=[], help="font directory, passed to typst")
    p.add_argument("--input", action="append", default=[], metavar="KEY=VALUE", help="sys.inputs entry, passed to typst")
    p.add_argument("--html", type=Path, help="convert this compiled HTML file instead of compiling an entry")
    p.add_argument("--css", type=Path, help="content stylesheet to inline (default: the one the entry reads)")
    p.add_argument("--no-css", action="store_true", help="inline no content stylesheet")
    p.add_argument("--title", help="short title: HTML title and breadcrumbs")
    args = p.parse_args(argv)
    if (args.entry is None) == (args.html is None):
        p.error("give a web entry file, or --html")
    if args.html and args.format == "bundle":
        p.error("--html converts one page: a bundle is compiled from its entry (the entry gives the order of the pages)")
    try:
        order: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            if args.html:
                html, css_path = args.html.read_text(encoding="utf-8"), None
            else:
                inputs = dict(pair.split("=", 1) for pair in args.input if "=" in pair)
                options = typst.Options(root=args.root, font_paths=args.font_path, inputs=inputs)
                if args.format == "bundle":
                    order, css_path = compile_bundle(args.entry, Path(tmp) / "site", options)
                else:
                    html, css_path = compile_html(args.entry, options)
            css_path = args.css or css_path
            css = "" if args.no_css or css_path is None else css_path.read_text(encoding="utf-8")
            if args.format == "bundle":
                pages = convert_bundle(Path(tmp) / "site", order, args.title, css)
            else:
                pages = {"": convert(html, args.title, css)}
    except (ConversionError, typst.TypstError) as e:
        print(f"web-to-sphinx: {e}", file=sys.stderr)
        return 1
    styles = f", styles of {css_path}" if css else ", no content stylesheet"
    if args.format == "bundle":
        if args.out.is_file():
            print(f"web-to-sphinx: {args.out} is a file: --format bundle writes a folder", file=sys.stderr)
            return 1
        for name, page in pages.items():
            write_page(args.out / f"{name}.md", page)
        size = sum(len(page) for page in pages.values()) // 1024
        print(f"{args.out}: {len(pages)} pages, {size} KiB" + styles)
    else:
        write_page(args.out, pages[""])
        print(f"{args.out}: {len(pages['']) // 1024} KiB" + styles)
    return 0


if __name__ == "__main__":
    sys.exit(main())
