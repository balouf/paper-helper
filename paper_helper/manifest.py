"""Read and check the manifests: `paper.toml` (a paper) and `papers.toml` (a hub).

    paper-helper manifest                 # checks ./paper.toml and summarizes it
    paper-helper manifest docs/papers.toml --json

`paper.toml` sits at the root of the public repository of a paper. It says what
the paper is (`[paper]`, `[ids]`), where its canonical home is (`[hub]`), how
to build it (`[typst]`, `[[pdf]]`, `[web]`), which notebooks come with it and
how (`[[notebooks]]`), and which package the version banner names (`[stamp]`).
A paper without Typst (LaTeX) has no `[typst]` and no `[web]`, and its PDF is a
stored file checked by its sha256. The bundle of a built paper carries the same
file with a `[build]` table added. See `examples/paper.toml`.

`papers.toml` lists the papers that a documentation site mounts: repository,
tag and mode (`build`: the site rebuilds the paper; `bundle`: it downloads the
release bundle). See `examples/papers.toml`.

An unknown key is an error, everywhere: a typo never passes silently. All the
problems of a file are reported at once.

The version banner of a notebook names the version of a package pinned by the
`uv.lock` of the paper: `read_lock` and `locked` read it, and a package that the
lock pins at several versions (one per Python version) has no version to name.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath

SCHEMA = 1
BUNDLE_FORMAT = 1

SLUG = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*")
VERSION = re.compile(r"\d+\.\d+\.\d+")
ORCID = re.compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]")
SHA256 = re.compile(r"[0-9a-f]{64}")
SHA1 = re.compile(r"[0-9a-f]{40}")
LANG = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]+)*")
REPO = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")
IDS = {
    "hal": re.compile(r"[a-z]+-\d+"),
    "arxiv": re.compile(r"\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7}"),
    "doi": re.compile(r"10\.\d{4,9}/\S+"),
    "swh": re.compile(r"swh:1:(?:cnt|dir|rev|rel|snp):[0-9a-f]{40}"),
}
EXECUTE = ("ci", "stored")
WEB_FORMATS = ("html", "bundle")
MODES = ("build", "bundle")
RESERVED = {"index", "report"}  # names of the mounted tree that a notebook may not take
NOTEBOOKS_PAGE = "notebooks"  # the page that lists the notebooks of a paper that has several
TYPE_NAMES = {str: "a string", int: "an integer", bool: "a boolean", list: "an array", dict: "a table", float: "a number"}


class ManifestError(Exception):
    """A manifest is missing, unreadable or invalid: the message lists every problem."""


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Author:
    name: str
    orcid: str | None = None


@dataclass(frozen=True)
class Typst:
    version: str
    font_paths: tuple[str, ...] = ()
    layer: str = "web"  # folder of the vendored web layer


@dataclass(frozen=True)
class Pdf:
    name: str  # file name in the mounted tree, such as "report.pdf"
    label: str  # text of the link to it
    entry: str | None = None  # a Typst entry compiled by the build...
    file: str | None = None  # ...or a stored PDF,
    sha256: str | None = None  # checked by its hash

    @property
    def stored(self) -> bool:
        return self.file is not None


@dataclass(frozen=True)
class Web:
    entry: str
    format: str = "html"  # "html": one page; "bundle": one page per `page(...)` of the entry
    title: str | None = None  # name of the web edition in the navigation of a site (default: "Web edition")
    check: bool | str = True  # run `paper-helper check`: True fails on errors, "strict" on warnings too


@dataclass(frozen=True)
class Notebook:
    path: str
    execute: str  # "ci": run by the build; "stored": outputs kept as the authors saved them
    timeout: int = 600  # seconds, for "ci"
    inputs: tuple[str, ...] = ()  # files the notebook reads: they key its cache

    @property
    def name(self) -> str:
        return PurePosixPath(self.path).stem


@dataclass(frozen=True)
class Build:
    """Added to the paper.toml of a bundle by the build that made it."""

    bundle_format: int
    repo: str
    sha: str
    tool: str  # version of paper-helper
    typst: str | None = None
    layer: str | None = None  # version of the web layer, from the header of its web.typ
    lipics: str | None = None  # version of the LIPIcs kit, when a PDF reads its lipics_template.typ
    stamp: str | None = None  # version of the stamp package pinned by uv.lock
    pages: tuple[str, ...] = ()  # documents of the mounted tree, relative to <slug>/, without suffix


@dataclass(frozen=True)
class Paper:
    path: Path | None  # the paper.toml file
    slug: str
    title: str
    authors: tuple[Author, ...]
    year: int
    pdfs: tuple[Pdf, ...]
    short_title: str | None = None
    langs: tuple[str, ...] = ("en",)
    ids: dict[str, str] = field(default_factory=dict)
    canonical: str | None = None
    typst: Typst | None = None
    web: Web | None = None
    notebooks: tuple[Notebook, ...] = ()
    stamp: str | None = None  # package whose locked version the banner names
    build: Build | None = None

    @property
    def root(self) -> Path | None:
        return self.path.parent if self.path else None


@dataclass(frozen=True)
class HubPaper:
    slug: str
    repo: str  # "owner/name" on GitHub
    tag: str
    mode: str = "build"


@dataclass(frozen=True)
class Hub:
    path: Path | None
    papers: tuple[HubPaper, ...]


# --------------------------------------------------------------------------
# Checking
# --------------------------------------------------------------------------


class Checker:
    """Collects the problems of one file; `get` reads a key and checks its type."""

    def __init__(self, source: str):
        self.source = source
        self.problems: list[str] = []

    def problem(self, where: str, message: str) -> None:
        self.problems.append(f"{where}: {message}" if where else message)

    def table(self, raw: object, where: str, known: set[str], required: set[str] = frozenset()) -> dict:
        if not isinstance(raw, dict):
            self.problem(where, "must be a table")
            return {}
        for key in sorted(set(raw) - known):
            self.problem(where, f"unknown key `{key}` (known: {', '.join(sorted(known))})")
        for key in sorted(required - set(raw)):
            self.problem(where, f"`{key}` is required")
        return raw

    def get(self, raw: dict, key: str, where: str, kind: type | tuple, default=None, pattern: re.Pattern | None = None):
        if key not in raw:
            return default
        value = raw[key]
        kinds = kind if isinstance(kind, tuple) else (kind,)
        # TOML booleans are not integers here.
        if not isinstance(value, kinds) or (isinstance(value, bool) and bool not in kinds):
            names = " or ".join(TYPE_NAMES.get(k, k.__name__) for k in kinds)
            found = TYPE_NAMES.get(type(value), type(value).__name__)
            self.problem(f"{where}.{key}", f"must be {names}, not {found}")
            return default
        if pattern is not None and isinstance(value, str) and not pattern.fullmatch(value):
            self.problem(f"{where}.{key}", f"{value!r} is not valid (expected {pattern.pattern})")
            return default
        return value

    def strings(self, raw: dict, key: str, where: str, default=(), pattern: re.Pattern | None = None) -> tuple[str, ...]:
        value = self.get(raw, key, where, list, None)
        if value is None:
            return tuple(default)
        out = []
        for k, item in enumerate(value):
            if not isinstance(item, str):
                self.problem(f"{where}.{key}[{k}]", "must be a string")
            elif pattern is not None and not pattern.fullmatch(item):
                self.problem(f"{where}.{key}[{k}]", f"{item!r} is not valid (expected {pattern.pattern})")
            else:
                out.append(item)
        return tuple(out)

    def path(self, value: str | None, where: str, suffix: str | None = None) -> str | None:
        """A relative path inside the repository, written with `/`."""
        if value is None:
            return None
        p = PurePosixPath(value)
        if not value or "\\" in value or p.is_absolute() or ":" in value or ".." in p.parts:
            self.problem(where, f"{value!r} must be a relative path inside the repository, written with /")
            return None
        if suffix and p.suffix != suffix:
            self.problem(where, f"{value!r} must end with {suffix}")
            return None
        return p.as_posix()

    def done(self) -> None:
        if self.problems:
            raise ManifestError(f"{self.source} is invalid:\n  " + "\n  ".join(self.problems))


def read_toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ManifestError(f"cannot read {path}: {e.strerror}") from e
    except tomllib.TOMLDecodeError as e:
        raise ManifestError(f"{path} is not valid TOML: {e}") from e


def check_schema(c: Checker, raw: dict) -> None:
    if "schema" not in raw:
        c.problem("", f"`schema = {SCHEMA}` is required")
    elif raw["schema"] != SCHEMA:
        c.problem("schema", f"{raw['schema']!r} is not supported (this version of paper-helper reads schema {SCHEMA})")


# --------------------------------------------------------------------------
# paper.toml
# --------------------------------------------------------------------------

PAPER_KEYS = {"schema", "paper", "ids", "hub", "typst", "pdf", "web", "notebooks", "stamp"}


def load_paper(path: Path | str, bundle: bool | None = False) -> Paper:
    """Read and check a paper.toml; with bundle=True, the `[build]` table of a bundle is
    expected; with bundle=None, it is accepted but not required."""
    path = Path(path)
    return parse_paper(read_toml(path), str(path), path=path, bundle=bundle)


def parse_paper(raw: dict, source: str = "paper.toml", path: Path | None = None, bundle: bool | None = False) -> Paper:
    c = Checker(source)
    c.table(raw, "", PAPER_KEYS | ({"build"} if bundle is not False else set()),
            {"paper", "pdf"} | ({"build"} if bundle is True else set()))
    check_schema(c, raw)

    meta = c.table(raw.get("paper", {}), "[paper]", {"slug", "title", "short-title", "authors", "year", "langs"},
                   {"slug", "title", "authors", "year"})
    slug = c.get(meta, "slug", "[paper]", str, "", SLUG)
    title = c.get(meta, "title", "[paper]", str, "")
    short_title = c.get(meta, "short-title", "[paper]", str)
    year = c.get(meta, "year", "[paper]", int, 0)
    langs = c.strings(meta, "langs", "[paper]", ("en",), LANG)
    if not langs:
        c.problem("[paper].langs", "must name at least one language")
    elif len(langs) > 1:
        c.problem("[paper].langs", "several languages are not supported yet")
    authors = []
    for k, a in enumerate(c.get(meta, "authors", "[paper]", list, [])):
        where = f"[paper].authors[{k}]"
        a = c.table(a, where, {"name", "orcid"}, {"name"})
        authors.append(Author(c.get(a, "name", where, str, ""), c.get(a, "orcid", where, str, None, ORCID)))
    if "authors" in meta and not authors:
        c.problem("[paper].authors", "must list at least one author")

    ids_raw = c.table(raw.get("ids", {}), "[ids]", set(IDS))
    ids = {k: v for k in IDS if (v := c.get(ids_raw, k, "[ids]", str, None, IDS[k])) is not None}

    hub = c.table(raw.get("hub", {}), "[hub]", {"canonical"})
    canonical = c.get(hub, "canonical", "[hub]", str)
    if canonical is not None and not (canonical.startswith("https://") and canonical.endswith("/")):
        c.problem("[hub].canonical", f"{canonical!r} must be an https:// URL ending with /")
        canonical = None

    typst_cfg = None
    if "typst" in raw:
        t = c.table(raw["typst"], "[typst]", {"version", "font-paths", "layer"}, {"version"})
        font_paths = tuple(p for k, p in enumerate(c.strings(t, "font-paths", "[typst]"))
                           if c.path(p, f"[typst].font-paths[{k}]") is not None)
        typst_cfg = Typst(
            version=c.get(t, "version", "[typst]", str, "", VERSION),
            font_paths=font_paths,
            layer=c.path(c.get(t, "layer", "[typst]", str, "web"), "[typst].layer") or "web",
        )

    pdfs = parse_pdfs(c, raw.get("pdf", []), typst_cfg is not None)
    web = parse_web(c, raw["web"], typst_cfg is not None) if "web" in raw else None
    notebooks = parse_notebooks(c, raw.get("notebooks", []))
    if typst_cfg is not None and web is None and not any(p.entry for p in pdfs):
        c.problem("[typst]", "no Typst entry to compile: no [web], and every [[pdf]] is a stored file")

    stamp_raw = c.table(raw.get("stamp", {}), "[stamp]", {"package"}, {"package"} if "stamp" in raw else set())
    stamp = c.get(stamp_raw, "package", "[stamp]", str)

    build = parse_build(c, raw["build"]) if bundle is not False and "build" in raw else None
    c.done()
    return Paper(
        path=path, slug=slug, title=title, short_title=short_title, authors=tuple(authors), year=year,
        langs=langs, ids=ids, canonical=canonical, typst=typst_cfg, pdfs=pdfs, web=web, notebooks=notebooks,
        stamp=stamp, build=build,
    )


def parse_pdfs(c: Checker, raw: object, has_typst: bool) -> tuple[Pdf, ...]:
    if not isinstance(raw, list):
        c.problem("[[pdf]]", "must be an array of tables ([[pdf]])")
        return ()
    if not raw:
        c.problem("[[pdf]]", "at least one PDF is required")
    out, names = [], set()
    for k, p in enumerate(raw):
        where = f"[[pdf]] #{k + 1}"
        p = c.table(p, where, {"entry", "file", "sha256", "name", "label"})
        entry = c.path(c.get(p, "entry", where, str), f"{where}.entry", ".typ")
        file = c.path(c.get(p, "file", where, str), f"{where}.file", ".pdf")
        sha = c.get(p, "sha256", where, str, None, SHA256)
        if ("entry" in p) == ("file" in p):
            c.problem(where, "give either `entry` (a Typst file) or `file` (a stored PDF), not both")
        if "entry" in p and not has_typst:
            c.problem(f"{where}.entry", "a Typst entry needs a [typst] table")
        if "file" in p and "sha256" not in p:
            c.problem(where, "a stored `file` needs its `sha256`")
        if "entry" in p and "sha256" in p:
            c.problem(f"{where}.sha256", "only for a stored `file`: a compiled PDF is checked otherwise")
        source = entry or file
        default = PurePosixPath(source).stem + ".pdf" if source else "report.pdf"
        name = c.get(p, "name", where, str, default)
        if "/" in name or not name.endswith(".pdf"):
            c.problem(f"{where}.name", f"{name!r} must be a file name ending with .pdf")
        elif name in names:
            c.problem(f"{where}.name", f"{name!r} is already the name of another PDF")
        names.add(name)
        out.append(Pdf(name=name, label=c.get(p, "label", where, str, "PDF"), entry=entry, file=file, sha256=sha))
    return tuple(out)


def parse_web(c: Checker, raw: object, has_typst: bool) -> Web | None:
    w = c.table(raw, "[web]", {"entry", "format", "title", "check"}, {"entry"})
    if not has_typst:
        c.problem("[web]", "a web edition needs a [typst] table")
    fmt = c.get(w, "format", "[web]", str, "html")
    if fmt not in WEB_FORMATS:
        c.problem("[web].format", f"{fmt!r} is not one of {', '.join(WEB_FORMATS)}")
    check = c.get(w, "check", "[web]", (bool, str), True)
    if isinstance(check, str) and check != "strict":
        c.problem("[web].check", f"{check!r} must be true, false or \"strict\"")
    entry = c.path(c.get(w, "entry", "[web]", str), "[web].entry", ".typ")
    return Web(entry=entry or "", format=fmt, title=c.get(w, "title", "[web]", str), check=check)


def parse_notebooks(c: Checker, raw: object) -> tuple[Notebook, ...]:
    if not isinstance(raw, list):
        c.problem("[[notebooks]]", "must be an array of tables ([[notebooks]])")
        return ()
    out, names = [], set()
    for k, n in enumerate(raw):
        where = f"[[notebooks]] #{k + 1}"
        n = c.table(n, where, {"path", "execute", "timeout", "inputs"}, {"path", "execute"})
        path = c.path(c.get(n, "path", where, str), f"{where}.path", ".ipynb")
        execute = c.get(n, "execute", where, str, "stored")
        if execute not in EXECUTE:
            c.problem(f"{where}.execute", f"{execute!r} is not one of {', '.join(EXECUTE)}")
        timeout = c.get(n, "timeout", where, int, 600)
        if timeout <= 0:
            c.problem(f"{where}.timeout", "must be a positive number of seconds")
        inputs = tuple(p for j, p in enumerate(c.strings(n, "inputs", where))
                       if c.path(p, f"{where}.inputs[{j}]") is not None)
        if path:
            nb = Notebook(path=path, execute=execute, timeout=timeout, inputs=inputs)
            if nb.name in RESERVED:
                c.problem(f"{where}.path", f"a notebook may not be named {nb.name!r} (reserved: {', '.join(sorted(RESERVED))})")
            elif nb.name in names:
                c.problem(f"{where}.path", f"another notebook is already named {nb.name!r}: they would share a page")
            names.add(nb.name)
            out.append(nb)
    if len(out) > 1 and NOTEBOOKS_PAGE in names:
        c.problem("[[notebooks]]", f"a notebook may not be named {NOTEBOOKS_PAGE!r} when there are several: "
                                   "the page that lists them has that name")
    return tuple(out)


def parse_build(c: Checker, raw: object) -> Build:
    # The one table a program writes: a later version of paper-helper may record more facts, and a
    # key this version does not know is ignored (a change that breaks readers changes bundle-format).
    known = {"bundle-format", "repo", "sha", "tool", "typst", "layer", "lipics", "stamp", "pages"}
    b = c.table(raw, "[build]", known | (set(raw) if isinstance(raw, dict) else set()),
                {"bundle-format", "repo", "sha", "tool"})
    fmt = c.get(b, "bundle-format", "[build]", int, 0)
    if "bundle-format" in b and fmt != BUNDLE_FORMAT:
        c.problem("[build].bundle-format", f"{fmt!r} is not supported (this version of paper-helper reads {BUNDLE_FORMAT})")
    return Build(
        bundle_format=fmt,
        repo=c.get(b, "repo", "[build]", str, "", REPO),
        sha=c.get(b, "sha", "[build]", str, "", SHA1),
        tool=c.get(b, "tool", "[build]", str, ""),
        typst=c.get(b, "typst", "[build]", str, None, VERSION),
        layer=c.get(b, "layer", "[build]", str),
        lipics=c.get(b, "lipics", "[build]", str),
        stamp=c.get(b, "stamp", "[build]", str),
        pages=c.strings(b, "pages", "[build]"),
    )


# --------------------------------------------------------------------------
# papers.toml
# --------------------------------------------------------------------------


def load_hub(path: Path | str) -> Hub:
    path = Path(path)
    return parse_hub(read_toml(path), str(path), path=path)


def parse_hub(raw: dict, source: str = "papers.toml", path: Path | None = None) -> Hub:
    c = Checker(source)
    c.table(raw, "", {"schema", "papers"})
    check_schema(c, raw)
    entries = raw.get("papers", [])
    if not isinstance(entries, list):
        c.problem("[[papers]]", "must be an array of tables ([[papers]])")
        entries = []
    papers, slugs = [], set()
    for k, p in enumerate(entries):
        where = f"[[papers]] #{k + 1}"
        p = c.table(p, where, {"slug", "repo", "tag", "mode"}, {"slug", "repo", "tag"})
        slug = c.get(p, "slug", where, str, "", SLUG)
        mode = c.get(p, "mode", where, str, "build")
        if mode not in MODES:
            c.problem(f"{where}.mode", f"{mode!r} is not one of {', '.join(MODES)}")
        tag = c.get(p, "tag", where, str, "")
        if "tag" in p and not tag.strip():
            c.problem(f"{where}.tag", "must not be empty")
        if slug and slug in slugs:
            c.problem(f"{where}.slug", f"{slug!r} is listed twice")
        slugs.add(slug)
        papers.append(HubPaper(slug=slug, repo=c.get(p, "repo", where, str, "", REPO), tag=tag, mode=mode))
    c.done()
    return Hub(path=path, papers=tuple(papers))


# --------------------------------------------------------------------------
# uv.lock
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Locked:
    """A package of uv.lock and where it comes from."""

    name: str
    version: str | None
    source: str  # "registry", "git", "url", "path", "directory", "editable" or "virtual"
    location: str  # registry URL, repository URL, path...
    commit: str | None = None  # for "git": the commit, after the `#` of the URL

    @property
    def pinned(self) -> str:
        """What the banner prints: the version, and the commit for a package taken from git."""
        if self.source == "git" and self.commit:
            return f"{self.version} ({self.commit[:7]})" if self.version else self.commit[:7]
        return self.version or "?"

    @property
    def local(self) -> bool:
        """Whether it comes from the machine that locked it: such a lock does not rebuild elsewhere."""
        return self.source in ("path", "directory", "editable", "virtual")


def normalize_name(name: str) -> str:
    """Package names compare after PEP 503 normalization."""
    return re.sub(r"[-_.]+", "-", name).lower()


def lock_entries(path: Path | str) -> list[Locked]:
    """Every package entry of a uv.lock. A package may have several, one per
    Python version when the resolution forks (`resolution-markers`)."""
    path = Path(path)
    raw = read_toml(path)
    if raw.get("version") != 1:
        raise ManifestError(f"{path}: lock file version {raw.get('version')!r} is not supported (expected 1)")
    out = []
    for p in raw.get("package", []):
        source = p.get("source", {})
        kind = next(iter(source), "unknown")
        location = str(source.get(kind, ""))
        commit = None
        if kind == "git" and "#" in location:
            location, commit = location.rsplit("#", 1)
        name = normalize_name(p["name"])
        out.append(Locked(name=name, version=p.get("version"), source=kind, location=location, commit=commit))
    return out


def read_lock(path: Path | str) -> dict[str, list[Locked]]:
    """The entries of a uv.lock, by normalized name."""
    out: dict[str, list[Locked]] = {}
    for entry in lock_entries(path):
        out.setdefault(entry.name, []).append(entry)
    return out


def locked(path: Path | str, package: str) -> Locked:
    """The locked version of one package (the one `[stamp]` names): one version, or an error."""
    found = read_lock(path).get(normalize_name(package))
    if not found:
        raise ManifestError(f"{path}: package {package!r} is not locked")
    if len({e.pinned for e in found}) > 1:
        versions = ", ".join(sorted({e.pinned for e in found}))
        raise ManifestError(f"{path} pins several versions of {package} ({versions}), depending on the Python "
                            "version: narrow requires-python so that one version runs the notebooks")
    return found[0]


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------


def summary(m: Paper | Hub) -> list[str]:
    if isinstance(m, Hub):
        return [f"{m.path}: {len(m.papers)} paper(s)"] + [f"  {p.slug}: {p.repo}@{p.tag} ({p.mode})" for p in m.papers]
    lines = [f"{m.path}: {m.slug}, {m.title} ({m.year})"]
    if m.typst:
        lines.append(f"  typst {m.typst.version}, layer in {m.typst.layer}/")
    for p in m.pdfs:
        lines.append(f"  {p.name}: " + (f"compiled from {p.entry}" if p.entry else f"stored {p.file}"))
    if m.web:
        lines.append(f"  web: {m.web.entry} ({m.web.format})")
    for n in m.notebooks:
        lines.append(f"  notebook {n.name}: {n.path} ({n.execute})")
    if m.canonical:
        lines.append(f"  canonical: {m.canonical}")
    return lines


def load_any(path: Path) -> Paper | Hub:
    """A papers.toml (it has [[papers]]) or a paper.toml, bundle or not."""
    raw = read_toml(path)
    if "papers" in raw:
        return parse_hub(raw, str(path), path=path)
    return parse_paper(raw, str(path), path=path, bundle=None)


def jsonable(m: Paper | Hub) -> dict:
    data = asdict(m)
    data["path"] = str(m.path) if m.path else None
    return data


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    p.add_argument("file", nargs="?", type=Path, default=Path("paper.toml"), help="manifest (default: paper.toml)")
    p.add_argument("--json", action="store_true", help="print the manifest as JSON")
    p.add_argument("--github-output", action="store_true",
                   help="for a paper.toml: write what a workflow needs to $GITHUB_OUTPUT (printed when it is unset)")
    args = p.parse_args(argv)
    try:
        m = load_any(args.file)
        if args.github_output and not isinstance(m, Paper):
            raise ManifestError(f"{args.file}: --github-output reads a paper.toml")
    except ManifestError as e:
        print(e, file=sys.stderr)
        return 1
    if args.github_output:
        lines = [f"{k}={v}\n" for k, v in github_outputs(m).items()]
        if path := os.environ.get("GITHUB_OUTPUT"):
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.writelines(lines)
        print("".join(lines), end="")
        return 0
    print(json.dumps(jsonable(m), indent=2, ensure_ascii=False) if args.json else "\n".join(summary(m)))
    return 0


def github_outputs(paper: Paper) -> dict[str, str]:
    """The facts of a paper.toml that the workflows of paper-helper branch on."""
    return {
        "slug": paper.slug,
        "typst": paper.typst.version if paper.typst else "",
        "notebooks": "true" if paper.notebooks else "false",
        "ci-notebooks": "true" if any(nb.execute == "ci" for nb in paper.notebooks) else "false",
    }


if __name__ == "__main__":
    sys.exit(main())
