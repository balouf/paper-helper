# Paper Helper

Tools for academic documents written in [Typst](https://typst.app/). First, a
web edition: a paper becomes one self-contained HTML page, a thesis becomes a
searchable site, **without touching the sections**. Mathematics is native MathML. The
same output packages as an EPUB book. Then what a published paper needs around it:
public sources derived from a private repository, checked to build the same editions.

**[Read the guide](https://balouf.github.io/paper-helper/)**

The repository holds:

- `paper_helper/layer/` — the web layer you copy into your project: `web.typ` (show
  rules and page functions), `web-content.css` and `web.css`, `web.js` for multi-page
  sites, and `epub.py`, which turns a built page or site into an EPUB;
- `paper_helper/lipics/` — the LIPIcs kit, a PDF layout for a report that you copy
  into your project too: `lipics_template.typ` (the Typst package para-lipics, with
  the changes its header lists), the fonts and icons it reads, two bibliography
  styles;
- `paper_helper/` — the `paper-helper` command:
  - `paper-helper check` compiles a web edition and reports what did not reach the HTML;
  - `paper-helper sync` copies the layer into a project, or refreshes a copy
    (`--lipics`: the LIPIcs kit);
  - `paper-helper head` moves styles and metadata from `<body>` to `<head>`;
  - `paper-helper export` derives the public sources of a paper from a private
    repository: the files Typst reads, without comments or margin notes, checked to
    build the same PDF and HTML, written into a folder of a public repository (see
    [`examples/export.toml`](examples/export.toml));
  - `paper-helper publish` publishes a folder of a private repository (a package, or
    the folder of a paper) as one snapshot commit in a public repository, as listed
    in its `publish.toml` (see [`examples/publish.toml`](examples/publish.toml)):
    Typst sources cleaned and checked to build the same editions, no forbidden
    string, no `uv.lock` pinned to local paths;
  - `paper-helper web-to-sphinx` turns the web edition of a paper into a MyST page
    of a Sphinx site, one heading of the page per heading of the paper, with its
    styles; a long paper becomes several pages, one per `page(...)` of its entry;
  - `paper-helper build` builds a paper from its `paper.toml`: deterministic PDFs,
    the web edition as a page or as one page per section, the notebooks (stored, or executed in the environment
    of `uv.lock`, with a cache) stamped with the version they run, a home page (several
    notebooks go under one page, "Companion notebooks"), and a
    bundle whose bytes depend only on the commit; `paper-helper site` makes the
    mini-site of a built paper; `paper-helper hub fetch` downloads the bundles of the
    papers a documentation site mounts, and `paper-helper hub matrix` lists those it
    rebuilds itself ([`examples/article`](examples/article) is a complete paper
    repository, [`examples/hub`](examples/hub) a site that mounts it,
    [`examples/latex`](examples/latex) a paper written in LaTeX, whose PDF is stored
    and which needs no Typst);
  - `paper-helper manifest` checks the manifest of a paper (`paper.toml`) or of the
    papers a documentation site mounts (`papers.toml`): see
    [`examples/paper.toml`](examples/paper.toml) and
    [`examples/papers.toml`](examples/papers.toml);
  - `paper-helper init` creates the repository of a new paper, ready to build;
- `.github/workflows/paper.yml` — the workflow a paper repository calls with one line,
  pinned to a tag: each push builds the paper and its mini-site, the default branch
  publishes the mini-site to GitHub Pages, a tag `v*` makes a release with the PDFs,
  the bundle and their sums (`build-paper.yml` builds one paper, also for a
  documentation site that mounts several: a matrix over its papers, each built paper
  kept in the cache, as `selftest-hub.yml` does);
- `paper_helper/sphinx/` — a Sphinx extension for the sites that mount papers
  (install with the `site` extra): links from notebooks to the statements of a
  paper, styles, PDFs, breadcrumbs that tell the web edition and the notebook of a
  paper from its home page, a page for a missing paper; and the configuration of
  the mini-site of a paper;
- `examples/` — a paper repository (the sources of the demonstration paper), one for
  a paper written in LaTeX and a bilingual thesis, ready to copy;
- `src/` — the guide, which also covers LaTeX conversion, bilingual PDF output and
  GitHub Pages deployment.

It targets **Typst 0.15.1**. HTML export is still experimental in Typst: pin the version.

## Live examples

- [PhD thesis (2004)](https://balouf.github.io/phd-pagerank/) — Web Graphs, PageRank-like Importance Measures ([source](https://github.com/balouf/phd-pagerank))
- [HDR thesis (2009)](https://balouf.github.io/hdr-p2p/) — On Peer-to-peer, Content Distribution, Acyclic Preference Networks ([source](https://github.com/balouf/hdr-p2p))
- [Demonstration paper](https://balouf.github.io/paper-helper-demo/) — a paper repository built and released by the workflows of paper-helper ([source](https://github.com/balouf/paper-helper-demo), written in [`examples/article`](examples/article))

## Quick start

Install the command with [uv](https://docs.astral.sh/uv/) (add `@<tag>` to pin a
version):

```bash
uv tool install git+https://github.com/balouf/paper-helper
```

### A paper repository

```bash
paper-helper init my-paper --title "The Title of the Paper"
```

writes a paper that builds as it is (`paper-helper build`, then `paper-helper site`):
`my-paper.typ` for the PDF, `my-paper-web.typ` for the web edition (`--name` names them
otherwise), and its GitHub workflow. Push it to a repository whose Pages source is
GitHub Actions, and tag `v1` for a release. The `TODO: adapt` comments say what to
change.

### A paper, as one page

1. Copy the layer into a `web/` folder of your project: `paper-helper sync web/`.
2. Write a `web.typ` entry next to your PDF entry file, on the model of
   [`examples/article/web.typ`](examples/article/web.typ): your content rules, then
   `#show: web-rules`, then `#show: article.with(...)`, then the same `#include`s.
3. Compile and check:

   ```bash
   typst compile --features html web.typ paper.html
   paper-helper check web.typ
   ```

### A thesis, as a site

1. Copy [`examples/thesis`](examples/thesis) as your new project.
2. Edit `templates/meta-data.typ`, replace the chapters, and list your pages in
   `main-html.typ` (one `chapter(...)` per page).
3. Run `typst compile main.typ` for the PDF, `uv run web/build.py` for the site, its
   PDFs and its EPUBs.

The [guide](https://balouf.github.io/paper-helper/) explains each step, and the one
rule that matters: the order of the show rules in a web entry file.

## Development

```bash
uv run pytest -q                 # compiles the examples and checks their output
EPUBCHECK=path/to/epubcheck.jar uv run pytest -q   # also validates the EPUBs
uv run paper-helper sync         # refreshes the copies of the layer kept in examples/
```

## License

Guide, layer, tools and examples are licensed under the [MIT License](LICENSE).

The LIPIcs kit (`paper_helper/lipics/`) holds files of other authors, under their own
terms: the template derives from the Typst package para-lipics (MIT, notice in its
header), the fonts are New Computer Modern Sans (GUST Font License, see
`fonts/README.md`), the icons come from Font Awesome (CC BY 4.0) and ORCID (see
`assets/README.md`).
