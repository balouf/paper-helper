"""Turn the web edition of a paper (Typst HTML export) into a MyST page of a Sphinx site.

    paper-helper web-to-sphinx web.typ report.md [--root DIR] [--font-path DIR] [--title TITLE]
    paper-helper web-to-sphinx --html web.html report.md --css web/web-content.css

The web edition of a paper, built on the web layer, is one self-contained HTML
page. A documentation site takes it as a MyST page, so that it gets the
navigation of the site, its "On this page" panel and its theme:

- the title of the paper is the title of the page;
- every heading of the paper becomes a heading of the page, with the id Typst
  gave it (`{#sec-model}`, MyST extension `attrs_block`), so the links of the
  paper to its sections keep working; `loc-N` ids, which move when the
  document changes, are left to Sphinx;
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

With --html, the HTML file is converted as it is, and --css names the content
stylesheet (none without it). The conversion fails if a heading is nested
where it cannot be split.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from bs4 import BeautifulSoup, Tag

from paper_helper import typst

HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
NOTICE = (
    "% Generated from the Typst sources of the paper (web edition) by\n"
    "% paper-helper web-to-sphinx: do not edit, regenerate.\n"
)
CONTENT_CSS = "web-content.css"


class ConversionError(Exception):
    """The HTML cannot be turned into a page: the message says why."""


# --------------------------------------------------------------------------
# The page
# --------------------------------------------------------------------------


@dataclass
class Heading:
    level: int
    text: str  # Markdown, escaped
    id: str | None = None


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

    def render(self) -> str:
        out = [NOTICE]
        if self.short_title:
            out.append(f"```{{title}} {self.short_title}\n```\n")
        out.append(f"# {self.title}\n")
        if self.banner:
            out.append(f"```{{container}} paper-helper-banner\n{self.banner}\n```\n")
        css = self.css
        for block in self.blocks:
            if isinstance(block, Heading):
                out.append(heading_md(block))
            else:
                out.append(raw_block(css + block.html, block.classes))
                css = ""
        return "\n".join(out)


def heading_text(h: Tag) -> str:
    """Markdown text of a heading: links and markup flattened, MathML as its
    characters (Typst writes math italics as Unicode math letters)."""
    text = re.sub(r"\s+", " ", h.get_text()).strip()
    return re.sub(r"([\\`*_\[\]<>$#|])", r"\\\1", text)


def heading_of(h: Tag) -> Heading:
    """The heading of an element `<hN>`. The layer derives the ids of unlabelled
    headings from their text; `loc-N` (a heading without Latin text) shifts when
    the document changes and is left to Sphinx."""
    hid = h.get("id")
    return Heading(int(h.name[1]), heading_text(h), hid if hid and not hid.startswith("loc-") else None)


def heading_md(h: Heading) -> str:
    return f"{f'{{#{h.id}}}' + chr(10) if h.id else ''}{'#' * h.level} {h.text}\n"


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


def split_body(container: Tag, endnotes: list[Tag]) -> list[Heading | Raw]:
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
        blocks.append(heading_of(h))
        if h is not child:
            h.decompose()
            chunk.append(str(child))
    chunk += [str(notes) for notes in endnotes]
    if "".join(chunk).strip():
        blocks.append(Raw("".join(chunk)))
    return blocks


def article_page(soup: BeautifulSoup, title: str | None = None, css: str = "") -> Page:
    """The page of an article of the layer (`article(...)`): header, abstract, body."""
    header = soup.find("header", class_="article-header")
    main = soup.find("main")
    if header is None or main is None:
        raise ConversionError("no article header or main element: not an article of the web layer?")
    head_css = "".join(str(s) for s in soup.head.find_all("style")) if soup.head else ""

    h1 = header.find("h1")
    if h1 is None:
        raise ConversionError("the article header has no title (<h1>)")
    for br in h1.find_all("br"):
        br.replace_with(" ")
    page = Page(title=heading_text(h1), short_title=title, css=head_css + css)
    h1.decompose()

    # Header: authors, then an Abstract section with the abstract, the keywords
    # and the other metadata; the stylesheet styles them under .article-header.
    in_header = "typst article-header"
    abstract = header.find("section", class_="abstract")
    abstract_head = abstract.find("h2") if abstract is not None else None
    if abstract_head is None:
        page.blocks.append(Raw("".join(str(c) for c in header.children), in_header))
    else:
        before, after = [], []
        for child in list(header.children):
            (after if child is abstract or after else before).append(child)
        page.blocks.append(Raw("".join(str(c) for c in before), in_header))
        page.blocks.append(heading_of(abstract_head))
        abstract_head.decompose()
        abstract.name = "div"
        page.blocks.append(Raw("".join(str(c) for c in after), in_header))

    # Footnotes: Typst puts them after <main>.
    page.blocks += split_body(main, soup.find_all("section", attrs={"role": "doc-endnotes"}))
    return page


def style_of(css: str) -> str:
    return f"<style>\n{css.strip()}\n</style>" if css.strip() else ""


def convert(html: str, title: str | None = None, css: str = "", banner: str = "") -> str:
    """The MyST page of an HTML article; css is the text of the content stylesheet to inline."""
    page = article_page(BeautifulSoup(html, "html.parser"), title, style_of(css))
    page.banner = banner
    return page.render()


def compile_html(entry: Path, options: typst.Options) -> tuple[str, Path | None]:
    """Compile a web entry; return the HTML and the content stylesheet it reads (None if none)."""
    with tempfile.TemporaryDirectory() as tmp:
        out, deps = Path(tmp) / "web.html", Path(tmp) / "deps.json"
        done = typst.compile(entry, out, "html", options, deps=deps)
        if not done.ok:
            raise ConversionError(f"compiling {entry} failed:\n{done.report}")
        stylesheets = sorted({p for p in typst.read_deps(deps) if p.name == CONTENT_CSS})
        if len(stylesheets) > 1:
            raise ConversionError(f"{entry} reads several content stylesheets: {', '.join(map(str, stylesheets))}")
        return out.read_text(encoding="utf-8"), (stylesheets[0] if stylesheets else None)


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    p.add_argument("entry", nargs="?", type=Path, help="Typst web entry file (not with --html)")
    p.add_argument("out", type=Path, help="MyST page to write")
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
    try:
        if args.html:
            html, css_path = args.html.read_text(encoding="utf-8"), None
        else:
            inputs = dict(pair.split("=", 1) for pair in args.input if "=" in pair)
            options = typst.Options(root=args.root, font_paths=args.font_path, inputs=inputs)
            html, css_path = compile_html(args.entry, options)
        css_path = args.css or css_path
        css = "" if args.no_css or css_path is None else css_path.read_text(encoding="utf-8")
        page = convert(html, args.title, css)
    except (ConversionError, typst.TypstError) as e:
        print(f"web-to-sphinx: {e}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page, encoding="utf-8", newline="\n")
    print(f"{args.out}: {len(page) // 1024} KiB" + (f", styles of {css_path}" if css else ", no content stylesheet"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
