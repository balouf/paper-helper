# Introduction

This guide walks you through giving an academic document written in
[Typst](https://typst.app/) a web edition, next to its PDF:

- **A paper** becomes one self-contained HTML page.
- **A thesis** becomes a responsive, searchable site, one page per chapter.
- **The sections are not touched.** The web edition is one more entry file; a
  small vendored layer does the rest, and a script checks that nothing was lost.

It also covers what surrounds that for a thesis: converting from LaTeX,
**bilingual PDF output** from a single source, and **GitHub Pages deployment**.

The techniques were developed on two theses:

| Project | Source | Live site |
|---------|--------|-----------|
| PhD thesis (PageRank) | [balouf/phd-pagerank](https://github.com/balouf/phd-pagerank) | [balouf.github.io/phd-pagerank](https://balouf.github.io/phd-pagerank/) |
| HDR thesis (P2P) | [balouf/hdr-p2p](https://github.com/balouf/hdr-p2p) | [balouf.github.io/hdr-p2p](https://balouf.github.io/hdr-p2p/) |

Browse them to see what the end result looks like -- bilingual toggle, chapter
navigation, full-text search, downloadable PDFs. A research paper (a report in a
LIPIcs layout, with home-made theorem environments and cetz plots) was the second
client, and the reason the method no longer assumes a thesis.


## Modular structure

Each section of this guide is self-contained. Pick the ones you need:

| Section | You need this if... |
|---------|---------------------|
| [LaTeX to Typst](01-latex-to-typst.md) | Your thesis is currently in LaTeX |
| [Bilingual PDF](02-bilingual-pdf.md) | You want French + English output |
| [HTML Export](03-html-export.md) | You want a web version of a paper or a thesis |
| [GitHub Deployment](04-github-deploy.md) | You want automated build + hosting of a thesis site, or a paper repository |
| [Working with an LLM](05-llm-workflow.md) | You want to use AI assistants effectively |

Already have a Typst project? Skip section 1.
Monolingual document? Skip section 2.
A paper rather than a thesis? Section 3 is all you need.


## Prerequisites

- **Typst 0.15.1** -- HTML export with native MathML and multi-page output
  arrived in 0.15. It is still experimental, so pin the version. Install from
  [typst.app](https://typst.app/) or via `cargo install typst-cli`.
- **Python >= 3.11 and uv** -- for the `paper-helper` command (checks, copies of
  the layer), and for the build script of a thesis site. Install uv from
  [docs.astral.sh/uv](https://docs.astral.sh/uv/), then the command with
  `uv tool install git+https://github.com/balouf/paper-helper`; the build script
  declares its own dependencies and `uv run` takes care of them. A single-page
  paper needs neither: `typst compile` is enough.
- **Git and GitHub** -- for the deployment chapter only.


## What is in the repository

```
paper_helper/           # the package behind the `paper-helper` command
  layer/                #   the web layer: copied into your project
    web.typ             #     show rules, article page, site pages
    web-content.css     #     styles of what a document contains
    web.css             #     the page around it, light and dark
    web.js              #     sites only: theme toggle, search, small screens
    epub.py             #     optional: the web edition as an EPUB book
  lipics/               #   the LIPIcs kit, a PDF layout for a report: copied into your project
    lipics_template.typ #     para-lipics with the changes its header lists
    fonts/, assets/     #     the fonts of its headings, the icons of its author line
    *.csl               #     two bibliography styles
  check.py              #   paper-helper check: did anything get lost on the way to HTML?
  head.py               #   paper-helper head: styles and metadata moved to <head>
  sync.py               #   paper-helper sync: copy the layer, or the kit, into a project
  export.py, publish.py #   paper-helper export, publish: the public sources of a paper
  init.py, skeleton/    #   paper-helper init: a new paper repository
  build.py              #   paper-helper build, site: a paper, from paper.toml to its mini-site
  hub.py                #   paper-helper hub: the papers a documentation site mounts
  sphinx/               #   a Sphinx extension for the sites that mount papers
.github/workflows/
  paper.yml             # the workflow a paper repository calls
  build-paper.yml       # one paper, built: for paper.yml, and for a site that mounts papers
examples/
  article/              # a paper repository: PDF, one web page, a notebook (the demonstration)
  hub/                  # a documentation site that mounts that paper
  latex/                # a paper repository without Typst: a stored PDF, a notebook
  thesis/               # a bilingual thesis: PDF and a site, with its build script
  torture/              # a deliberately hostile PDF template, the layer's test bench
```

[`examples/article`](https://github.com/balouf/paper-helper/tree/main/examples/article)
and [`examples/thesis`](https://github.com/balouf/paper-helper/tree/main/examples/thesis)
build as they are and hold their own copy of the layer. A new paper starts with
`paper-helper init`, which writes the layout of `examples/article` with `TODO: adapt`
comments; a new thesis starts as a copy of `examples/thesis`, whose `TODO: adapt`
comments say what to change. The guide sections below explain the reasoning behind
each piece.


## Section overview

**[Section 1 -- LaTeX to Typst](01-latex-to-typst.md)**
Strategy and tooling for converting a LaTeX thesis to Typst. When to let an LLM
do the heavy lifting and when to review by hand.

**[Section 2 -- Bilingual PDF](02-bilingual-pdf.md)**
The `i18n.typ` architecture: the `#t()` function, when to use it vs. separate
`.en.typ` files, and the translation workflow.

**[Section 3 -- HTML Export](03-html-export.md)**
What Typst's HTML export does and what it drops, the web entry file and the
order of its rules, a paper as one page, a thesis as a site, how to check the
result, and the same output as an EPUB book.

**[Section 4 -- GitHub Deployment](04-github-deploy.md)**
Building a thesis site (languages, PDFs, EPUBs, search index) and publishing it to
GitHub Pages automatically; a paper repository, built and released by the workflows of
paper-helper.

**[Section 5 -- Working with an LLM](05-llm-workflow.md)**
Practical advice for using large language models as coding partners throughout
this workflow -- what they excel at and where human judgment is essential.
