# GitHub Deployment

This chapter covers two deployments to GitHub Pages: a thesis site, built by a script of
its own on every push; and a paper repository, built and released by the workflows of
paper-helper ([A paper repository](#a-paper-repository), at the end of this chapter).

## Repository Structure

```
your-thesis/
├── .github/workflows/deploy.yml
├── .gitignore
├── README.md
├── main.typ              # PDF entry point
├── main-html.typ         # web entry point: one page(...) per chapter
├── templates/            # your templates
│   └── web/              # the web layer, vendored: web.typ, its stylesheets, web.js, epub.py
├── chapters/             # chapter source files (.typ)
├── figures/
├── web/
│   ├── build.py          # runs the build commands
│   └── assets/           # your own files: favicon.svg, extra CSS
└── references.bib
```

[`examples/thesis`](https://github.com/balouf/paper-helper/tree/main/examples/thesis)
has exactly this layout and builds as it is: copy it and follow the `TODO: adapt`
comments.

## .gitignore

```gitignore
# Build output
web/dist/

# PDFs (except figure PDFs)
*.pdf
!figures/**/*.pdf

# Python
__pycache__/
.venv/

# OS
.DS_Store
Thumbs.db
```

## build.py

```bash
uv run web/build.py                       # everything
uv run web/build.py --lang fr --skip-pdf  # quick loop on one language
```

The script runs, for each language:

1. `typst compile --features html,bundle --format bundle --input lang=<lang> main-html.typ web/dist/<lang>`:
   Typst writes the site, one HTML page per chapter;
2. `typst compile --input lang=<lang> main.typ web/dist/pdf/thesis-<lang>.pdf`;
3. `templates/web/epub.py`, which packages `web/dist/<lang>` as
   `web/dist/epub/thesis-<lang>.epub`, with the first page of the PDF as its cover
   (see [An EPUB edition](03-html-export.md#an-epub-edition));
4. [Pagefind](https://pagefind.app/), which indexes `web/dist/<lang>` for the search box.

It also writes `web/dist/index.html`, which sends visitors to their language, and it
empties each language folder first: Typst never removes files from a bundle directory,
so a renamed chapter would otherwise leave its old page online.

That is all it does. It does not parse, split or rewrite HTML, and it holds no list of
chapters: the pages are declared once, in `main-html.typ`. The settings at the top are
the list of languages and the names of the PDF and of the EPUB (which
`chapters/cover.typ` links to). `--skip-pdf`, `--skip-epub` and `--skip-search` leave
a step out.

The result:

```
web/dist/
├── index.html            # language redirect
├── fr/                   # a complete site: pages, assets/web.js, assets/pagefind/
├── en/
├── pdf/
└── epub/
```

Every link inside a language folder is relative, so the site works at any URL, in a
sub-folder of GitHub Pages as well as from a local server. The search needs HTTP: to
try it locally, run `python -m http.server -d web/dist` and open
`http://localhost:8000`.

## deploy.yml

The workflow (in `examples/thesis/deploy.yml`, to be moved to
`.github/workflows/deploy.yml`) checks out the repository, installs Typst and uv, runs
`build.py` and publishes `web/dist`.

- **Triggers**: push to `main` and manual dispatch.
- **Permissions**: `pages: write` and `id-token: write`.
- **Typst version**: pinned (`typst-version: '0.15.1'`). HTML export is experimental;
  upgrade deliberately, and run `check.py` when you do.
- **`enable-cache: false`** on `setup-uv`: `build.py` declares its dependencies inline
  (the `# /// script` header) and there is no lock file for the cache to key on.
- **Action versions**: major tags (`actions/checkout@v7`), except `setup-uv`, which has
  published no moving major tag since v8 and is pinned to a full version.

## Enabling GitHub Pages

Before the first deployment:

1. Go to your repository on GitHub.
2. Navigate to **Settings** > **Pages**.
3. Under **Source**, select **GitHub Actions**.

The workflow handles the rest on the next push to `main`.

## Favicon

Put an SVG in `web/assets/` and declare it in `main-html.typ`:

```typ
#let site = (title: "...", favicon: "assets/favicon.svg")
#site-assets(extra: ("assets/favicon.svg": read("web/assets/favicon.svg")))
```

A minimal one, with initials on a colored square:

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <rect width="32" height="32" rx="4" fill="#2196F3"/>
  <text x="16" y="22" text-anchor="middle"
        font-family="sans-serif" font-size="16" font-weight="bold"
        fill="white">FM</text>
</svg>
```

## Checking in CI

To fail the build when content is dropped, add a step before the build. It runs
`paper-helper check` (see [HTML Export](03-html-export.md)) without installing it;
pin a tag or a commit after `@`:

```yaml
- name: Check the web edition
  run: |
    uvx --from git+https://github.com/balouf/paper-helper@<tag> paper-helper check main-html.typ --format bundle --input lang=fr
    uvx --from git+https://github.com/balouf/paper-helper@<tag> paper-helper check main-html.typ --format bundle --input lang=en
```

## Deployment Checklist

1. Copy `examples/thesis` into your repository; move `deploy.yml` to
   `.github/workflows/`.
2. Edit `main-html.typ`: site title, repository URL, one `chapter(...)` per page.
3. Edit `web/build.py` if your languages or the names of the PDF and EPUB differ.
4. Add your `favicon.svg`.
5. Enable GitHub Pages (source: GitHub Actions).
6. Push to `main`, check the Actions tab, then visit
   `https://username.github.io/your-repo-name/`.

The reference projects [phd-pagerank](https://github.com/balouf/phd-pagerank) and
[hdr-p2p](https://github.com/balouf/hdr-p2p) follow this structure.

## A paper repository

A paper gets a repository of its own, which `paper-helper init` creates:

```bash
paper-helper init my-paper --title "The Title of the Paper"
```

```
my-paper/
├── .github/workflows/paper.yml   # one call to the workflow of paper-helper, at a tag
├── paper.toml                    # the manifest: slug, title, authors, editions, notebooks
├── my-paper.typ                  # PDF entry point (my-paper.pdf)
├── my-paper-web.typ              # web entry point: one page
├── meta.typ, body.typ            # metadata and sections, shared by both entries
├── template.typ                  # content rules (both editions) and PDF layout
├── refs.bib
├── pyproject.toml                # the environment of the notebooks (then `uv lock`)
└── web/                          # the web layer, vendored
```

It builds as it is; the `TODO: adapt` comments say what to change. The entries are
named after the slug, so that the files of several papers open side by side are told
apart; `--name` chooses another name, and `paper.toml` may name any entry and any PDF.
[`examples/paper.toml`](https://github.com/balouf/paper-helper/blob/main/examples/paper.toml)
documents every key of the manifest: identifiers (HAL, arXiv, DOI), notebooks, the
package whose pinned version the notebooks announce.

`paper-helper build` writes everything to `_build/`: the PDFs (byte-reproducible: the
creation date is the date of the commit, system fonts are ignored), the web edition as
a page of a Sphinx site (or as one page per section, see
[A long paper](03-html-export.md#a-long-paper-one-page-per-section)), the notebooks with a banner that says where their outputs come
from, a home page (`site/index.md` if you write one), and `<slug>-bundle.zip`, whose
bytes depend only on the commit. `paper-helper site` turns that into the mini-site of
the paper (it needs the `site` extra, and pandoc for notebooks).

A notebook is `stored` (the build keeps the outputs the authors saved) or `ci` (the build
executes it with `uv run --frozen`, in the environment `uv.lock` pins; an executed
notebook is cached until its code, `uv.lock` or its declared inputs change).

The workflow does the same on GitHub, with Typst at the version `paper.toml` pins and
paper-helper at the version the `uses:` line pins:

- **each push and pull request**: build, then the mini-site;
- **the default branch**: the mini-site goes to GitHub Pages (Settings > Pages > Source:
  GitHub Actions);
- **a tag `v1`, `v2`, …**: a release with the PDFs, the bundle and their `SHA256SUMS`.
  A PDF deposited on an archive (HAL, arXiv) is best the one of the release: its sum is
  in the notes.

To move to a new version of paper-helper, change the tag of the `uses:` line.

[paper-helper-demo](https://github.com/balouf/paper-helper-demo) is such a repository,
with its [mini-site](https://balouf.github.io/paper-helper-demo/) and its
[releases](https://github.com/balouf/paper-helper-demo/releases). Its sources are
[`examples/article`](https://github.com/balouf/paper-helper/tree/main/examples/article).

### The home page and the notebooks

The home page of the mini-site is made from `paper.toml`: title, authors, links to the
PDFs, to the web edition and to the notebook, identifiers. To write it yourself (an
abstract, how to cite the paper), add `site/index.md`; the other files of `site/` are
copied next to it.

The header of the site shows the entries of the toctree of the home page, which the
build adds when the page has none: the web edition, then the notebook, as "Companion
notebook". A paper with several notebooks gets one entry for all of them, "Companion
notebooks" (since paper-helper 0.7.2): listed one by one next to the web edition, they
would read as parts of the paper. That entry is a page, `notebooks.md`, which lists
the notebooks under their own titles; they are its section, as the pages of a long
paper are the section of the web edition. Write `site/notebooks.md` to say what each
notebook covers: the build adds a hidden toctree of the notebooks if the page has
none, and a toctree of your own may give them other names
(`Simulations <long_simulations>`). The address of a notebook does not depend on that
page: `<name>.html`, next to the home page.

A home page that has its own toctree is kept as it is: it lists what its authors
chose. A documentation site that mounts the paper shows the same tree under the home
page of the paper.

### A LIPIcs layout for the PDF

`init` gives the PDF a plain layout. For a report in the look of
[LIPIcs](https://www.dagstuhl.de/en/publishing/series/details/lipics) (not for Dagstuhl
proceedings, which have their LaTeX class), paper-helper ships a kit that a paper
vendors as it vendors the web layer:

```bash
paper-helper sync --lipics . --csl plainurl
```

It writes, next to the entry files:

- `lipics_template.typ`: the Typst package
  [para-lipics](https://typst.app/universe/package/para-lipics/) 0.1.3 with the changes
  its header lists (page numbers and headings where the LaTeX class puts them, an
  abstract in several paragraphs, `two-sided: false` for the same margins on every
  page, ...);
- `fonts/`: New Computer Modern Sans, which the Typst command line does not embed.
  List the folder under `font-paths` in `paper.toml`;
- `assets/`: the icons of the author line (e-mail, web page, ORCID);
- a bibliography style, by name: `plainurl` (references in alphabetical order, as
  BibTeX's `plainurl`) or `unsrturl` (in order of first citation, each group of
  citations sorted and compressed).

```typ
#import "lipics_template.typ": para-lipics

#show: para-lipics.with(title: title, authors: authors, abstract: abstract, hide-lipics: true)
#set bibliography(style: "plainurl.csl")
```

`hide-lipics: true` leaves out the footer of the proceedings, whose logos the kit does
not ship. The kit has its own version, in the header of the template, and a build
records it in the `[build]` table of the bundle. `paper-helper sync --lipics --check .`
tells whether a copy is current; `paper-helper sync --lipics .` refreshes it, without
bringing back an icon or a style the paper removed. A copy that lists local patches in
its header is left alone (`--force` replaces it): so is a copy older than the kit.

### A paper written in LaTeX

A paper that is not written in Typst gets the same repository, without the web edition.
Its `paper.toml` has no `[typst]` and no `[web]` table, and gives the PDF that its
authors built as a stored file:

```toml
[[pdf]]
file = "paper.pdf"
sha256 = "e92a77f5b01ae3b8fce9bbf83b70aa6cfa57532b2c4468832b39a72a0b1873b6"
```

paper-helper does not run LaTeX. A build copies the PDF after checking its sum
(`sha256sum paper.pdf`), so that the file of a release is, byte for byte, the one the
authors compiled, and deposited on an archive if they did. After a new compilation the
build fails, and prints the sum to write. The notebooks, the home page, the bundle, the
mini-site and the release are those of any paper; neither `paper-helper build` nor the
workflow installs or calls Typst, and a documentation site mounts the paper like the
others. [`examples/latex`](https://github.com/balouf/paper-helper/tree/main/examples/latex)
is such a repository. `paper-helper init` writes a Typst paper: start from a copy of
that example instead.

### From a private repository

A paper often lives in a private repository first: margin notes, reviews, other
venues. Keep its folder there, with the files above and a `publish.toml`, and publish
it with `paper-helper publish --push`: the public repository receives one snapshot
commit of the folder, whose Typst sources lose their comments and margin notes and are
checked to build the same PDF and HTML.
[`examples/publish.toml`](https://github.com/balouf/paper-helper/blob/main/examples/publish.toml)
documents every key; `examples/article` publishes paper-helper-demo this way. List the
vendored layer under `keep`, and `lipics_template.typ` if the paper uses the LIPIcs kit:
their headers hold their license notice and their version.

### Without a repository

`typst compile --features html web.typ paper.html` gives one file with everything
inside, which you host wherever you like: next to the PDF on your own page, or as a
static file of a documentation site. If the sources are private, build the page on
your side and publish only that file.

## A documentation site that mounts papers

The papers that rely on a package can be read in its documentation. Each paper keeps
its repository, its releases and its mini-site; the documentation mounts one version of
each under `papers/<slug>/`, and the mini-site of a paper declares that copy as the
canonical one (`[hub].canonical` in its `paper.toml`).
[`examples/hub`](https://github.com/balouf/paper-helper/tree/main/examples/hub) is such a
site, reduced to what mounting takes:

- `docs/papers.toml` lists the papers: repository, tag and mode
  ([`examples/papers.toml`](https://github.com/balouf/paper-helper/blob/main/examples/papers.toml)
  documents every key). A new version of a paper is one line to change: its tag;
- `docs/conf.py` loads the extension `paper_helper.sphinx`, after `myst_parser` and
  `nbsphinx`. The environment that builds the documentation installs
  `paper-helper[site]`, pinned to a tag;
- a page links the home page of each paper (`papers/<slug>/index`), and
  `docs/papers/*/` is in `.gitignore`: a build writes these folders.

`paper-helper hub fetch` downloads the bundle of each release into `docs/papers/`. It
is all a local build needs, and it needs no Typst.

A paper in mode `bundle` is always mounted that way: its pages are those that its own
release built. A paper in mode `build` is rebuilt by the site, from the sources of its
tag and with the paper-helper of the site, so that a fix of the converter reaches every
paper without a release of each. Typst is the version the paper pins, hence the PDF is,
byte for byte, the one of the release; the notebooks are not executed again, they come
from the release, where they ran once in the environment of the paper.

On GitHub, the rebuild is a matrix over the papers, one call of `build-paper.yml` each:

```yaml
jobs:
  matrix:
    runs-on: ubuntu-latest
    outputs:
      papers: ${{ steps.matrix.outputs.papers }}
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v10.3.3
      - id: matrix
        run: uv run paper-helper hub matrix --papers docs/papers.toml --github-output

  papers:
    needs: matrix
    if: needs.matrix.outputs.papers != '[]'
    strategy:
      fail-fast: false
      matrix:
        paper: ${{ fromJson(needs.matrix.outputs.papers) }}
    uses: balouf/paper-helper/.github/workflows/build-paper.yml@vX.Y.Z
    with:
      repo: ${{ matrix.paper.repo }}
      ref: ${{ matrix.paper.sha }}
      slug: ${{ matrix.paper.slug }}
      notebooks-from-release: ${{ matrix.paper.tag }}
      cache: true

  docs:
    needs: papers
    if: ${{ !cancelled() }}
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/download-artifact@v8
        with:
          pattern: paper-*
          path: docs/papers
          merge-multiple: true
      - uses: astral-sh/setup-uv@v10.3.3
      - run: uv run paper-helper hub fetch --papers docs/papers.toml --missing
      - run: uv run sphinx-build -b html docs _build/html
```

- `hub matrix` lists the papers in mode `build`, each with the commit of its tag: the
  paper is checked out at that commit, and `slug` is checked against its `paper.toml`.
- `cache: true` keeps each built paper in the cache of the repository, under the commit
  of the paper, the commit of paper-helper and the inputs. A run that changes none of
  them takes the paper from the cache (the summary of the run says "from the cache");
  a new tag in `papers.toml`, or a new version of paper-helper, rebuilds it.
- `hub fetch --missing` fetches what no job mounted: the papers in mode `bundle`, and
  those whose rebuild failed. With `if: ${{ !cancelled() }}`, a paper that no longer
  builds does not stop the documentation: the bundle of its release takes its place.

[`selftest-hub.yml`](https://github.com/balouf/paper-helper/blob/main/.github/workflows/selftest-hub.yml)
is this workflow, run at each push of paper-helper on `examples/hub`.

## Reusable workflows: what GitHub Actions does

The workflows that build papers (since paper-helper 0.6.0) are reusable: a paper
repository calls them with `uses: balouf/paper-helper/.github/workflows/paper.yml@<tag>`.
A paper in several pages, the LIPIcs kit and a site that rebuilds its papers need 0.7.0.
Their design rests on the behaviors below, checked on 2026-12-05 and 2026-12-06 with
probe workflows in this repository and in
[paper-helper-demo](https://github.com/balouf/paper-helper-demo), called from there at a
tag.

- **True: a workflow of another public repository can be called at a tag**, including a
  tag whose commit is on no branch.
- **True: a called workflow knows which file and commit it runs.** The `job` context
  gives `workflow_repository`, `workflow_ref`, `workflow_sha` and `workflow_file_path` of
  the called file, at every level of nesting; `github.workflow_ref` and
  `github.workflow_sha` are those of the caller, and `github.job_workflow_sha` is empty.
  The tool can therefore install itself at the commit of its own workflow:
  `uvx --from "git+https://github.com/${{ job.workflow_repository }}@${{ job.workflow_sha }}" paper-helper`.
  One catch: when the caller pins an **annotated** tag, `job.workflow_sha` is the sha of
  the tag object, which uv cannot install; `build-paper.yml` peels it to the commit with
  `git ls-remote` (the tag v0.6.0, which did not, was withdrawn: use v0.6.1).
- **True: inside a called workflow, `uses: ./.github/workflows/…` names the repository of
  the called workflow, at the same commit** (the commit of the tag), not the calling
  repository, even when the latter has a file at the same path.
- **True: a matrix built by `fromJson` works on a job that calls a reusable workflow**,
  also when that workflow belongs to another repository.
- **True: a called workflow can deploy Pages and create a release in the calling
  repository**, when the calling job grants `pages: write`, `id-token: write` and
  `contents: write`. The release is authored by `github-actions[bot]`.
- **True: the `github-pages` environment refuses tags.** Enabling Pages with the GitHub
  Actions source creates it with one deployment rule, the branch `main`; a deploy job run
  on a tag fails (“Tag … is not allowed to deploy to github-pages due to environment
  protection rules”). Deploy from the default branch only.
- **True: caches belong to the calling repository**, even when the workflow that saves
  them comes from another one. A cache saved by a called job is restored by the caller in
  the same run, by the next runs on the default branch, and by a run on a tag (which
  reads the caches of the default branch). Eviction (a cache unused for 7 days, a size
  limit per repository) is GitHub's documented rule, not observed here.
- **True: artifacts belong to the run.** A called workflow that downloads with `pattern:`
  also gets the artifacts of the caller's other jobs: download by exact name, and keep
  out of a pattern's namespace the names it must not catch.
- **True: `merge-multiple: true` lays artifacts side by side.** Artifacts uploaded from
  `out/`, each holding `out/<slug>/…`, land at `<path>/<slug>/…`.
- **False: `uses:` follows a renamed repository.** A workflow that still names
  `balouf/typst-thesis-web` fails at start, although the API redirects the old name. Pin
  the current name.
