"""Build a paper: PDFs, web edition, notebooks, home page and bundle; then its mini-site.

    paper-helper build [ROOT] [--out DIR] [--cache DIR] [--repo OWNER/NAME] [--notebooks-from BUNDLE]
    paper-helper site [FOLDER] [--out DIR]

`build` reads the paper.toml at ROOT (default: the current directory) and
writes OUT/<slug>/ (default OUT: ROOT/_build), the tree that a documentation
site mounts as papers/<slug>/:

- the PDFs of `[[pdf]]`: compiled with the Typst version of `[typst]` (any
  other fails), the fonts of `font-paths` and no system font, the date of the
  commit as creation date, so that a commit always gives the same bytes; or
  copied from a stored file, checked by its sha256 (a paper written in LaTeX
  has only such PDFs, no `[typst]` and no `[web]`: its build needs no Typst);
- `report.md`, the web edition as a MyST page (paper-helper web-to-sphinx),
  after `paper-helper check` unless `[web].check = false`; with
  `[web].format = "bundle"`, the folder `report/` instead, one page per
  `page(...)` of the entry, `report/index.md` being the root of the report;
- the notebooks of `[[notebooks]]`, stored or executed, stamped with the
  version of the package of `[stamp]` that `uv.lock` pins; with
  --notebooks-from, they are taken as they are from a bundle of the paper (a
  site that rebuilds a paper at a tag takes them from the release of that tag,
  where they were executed once, in the environment of the paper);
- `index.md`, the home page: `site/index.md`, or one made from paper.toml. A
  hidden toctree is added if it has none: the web edition, then the notebook
  ("Companion notebook"). Several notebooks go under one page instead,
  `notebooks.md` ("Companion notebooks"): `site/notebooks.md`, or a list made
  from paper.toml, with a hidden toctree of the notebooks if it has none. The
  other files of `site/` are copied as they are;
- `paper.toml`, with a `[build]` table: commit, versions of the tools (Typst,
  paper-helper, the web layer, the LIPIcs kit when a PDF uses it), pages.

and OUT/<slug>-bundle.zip, the same tree in a zip whose bytes depend only on
its content and the commit. The build takes the working tree, and warns when
it has changes: a published build comes from a clean checkout.

`site` turns a built paper (default: the only folder of ROOT/_build that holds
a paper.toml) into its mini-site, OUT (default: ROOT/_build/site), with a
throwaway Sphinx project: the paper repository has no conf.py. It needs the
`site` extra of paper-helper, and pandoc when there are notebooks.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import zipfile
from dataclasses import dataclass
from pathlib import Path

from paper_helper import __version__, check, hub, manifest, notebooks, typst, web_to_sphinx

GITHUB = re.compile(r"github\.com[:/]([A-Za-z0-9-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$")
LAYER_VERSION = re.compile(r"// Version (\d+\.\d+\.\d+)")
KIT_TEMPLATE = "lipics_template.typ"  # the LIPIcs kit (paper-helper sync --lipics), wherever the paper keeps it
KIT_VERSION = re.compile(r"//! Version (\d+\.\d+\.\d+)")
PDF_LINK = re.compile(r'href="((?:\.\./)*[^":/?#]+\.pdf)"')  # a PDF of the paper: a relative link, no scheme
STAMP_INPUT = "paper-helper-stamp"  # sys.inputs entry: a template may print the pinned version in its PDF


class BuildError(Exception):
    """The paper cannot be built: the message says why."""


@dataclass
class Facts:
    repo: str
    sha: str
    timestamp: int
    dirty: bool


@dataclass
class Built:
    folder: Path
    bundle: Path
    sha256: str


# --------------------------------------------------------------------------
# Facts
# --------------------------------------------------------------------------


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise BuildError(f"git {' '.join(args)} in {root}: {done.stderr.strip()}")
    return done.stdout.strip()


def facts_of(root: Path, repo: str | None) -> Facts:
    try:
        sha = git(root, "rev-parse", "HEAD")
    except BuildError as e:
        raise BuildError(f"{root} is not a git checkout with a commit: the build records the commit it comes from") from e
    timestamp = int(git(root, "log", "-1", "--format=%ct", "HEAD"))
    dirty = bool(git(root, "status", "--porcelain", "--", "."))
    if repo is None:
        origin = subprocess.run(["git", "remote", "get-url", "origin"], cwd=root, capture_output=True, text=True)
        m = GITHUB.search(origin.stdout.strip()) if origin.returncode == 0 else None
        repo = m[1] if m else os.environ.get("GITHUB_REPOSITORY") or "local/" + re.sub(r"[^A-Za-z0-9._-]", "-", root.name)
    if not manifest.REPO.fullmatch(repo):
        raise BuildError(f"repository {repo!r} is not OWNER/NAME")
    return Facts(repo=repo, sha=sha, timestamp=timestamp, dirty=dirty)


def layer_version(root: Path, paper: manifest.Paper) -> str | None:
    web = root / paper.typst.layer / "web.typ" if paper.typst else None
    if web is None or not web.is_file():
        return None
    m = LAYER_VERSION.search(web.read_text(encoding="utf-8")[:2000])
    return m[1] if m else None


def pinned_stamp(root: Path, paper: manifest.Paper) -> manifest.Locked | None:
    if paper.stamp is None:
        return None
    lock = root / "uv.lock"
    if not lock.is_file():
        raise BuildError(f"[stamp] names {paper.stamp!r}, but there is no uv.lock in {root}")
    try:
        return manifest.locked(lock, paper.stamp)
    except manifest.ManifestError as e:
        raise BuildError(str(e)) from e


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def kit_version(read: set[Path]) -> str | None:
    """The version of the LIPIcs kit among the files a compilation read: the one in the header
    of lipics_template.typ (None without the kit, or for a copy older than the kit)."""
    versions = set()
    for path in read:
        if path.name == KIT_TEMPLATE and path.is_file():
            m = KIT_VERSION.search(path.read_text(encoding="utf-8")[:2000])
            if m:
                versions.add(m[1])
    return ", ".join(sorted(versions)) or None


def build_pdfs(paper: manifest.Paper, root: Path, dest: Path, options: typst.Options | None, work: Path) -> set[Path]:
    """Write the PDFs; return the files that the compiled ones read."""
    read: set[Path] = set()
    for pdf in paper.pdfs:
        target = dest / pdf.name
        if pdf.stored:
            source = root / pdf.file
            if not source.is_file():
                raise BuildError(f"stored PDF {pdf.file} not found")
            found = sha256(source)
            if found != pdf.sha256:
                raise BuildError(f"{pdf.file} has sha256 {found}, paper.toml says {pdf.sha256}")
            shutil.copyfile(source, target)
            print(f"  {pdf.name}: stored {pdf.file}, sha256 checked")
            continue
        deps = work / f"{pdf.name}.deps.json"
        done = typst.compile(root / pdf.entry, target, "pdf", options, deps=deps)
        if not done.ok:
            raise BuildError(f"compiling {pdf.entry} failed:\n{done.report}")
        read.update(typst.read_deps(deps))
        print(f"  {pdf.name}: compiled from {pdf.entry}, {target.stat().st_size // 1024} KiB")
        if done.report:
            print("    " + done.report.replace("\n", "\n    "))
    return read


def build_web(paper: manifest.Paper, root: Path, dest: Path, options: typst.Options, work: Path,
              banner: str) -> list[str]:
    """Write the web edition; return its documents, the root first (`report`, or `report/index`, `report/...`)."""
    web = paper.web
    multi = web.format == "bundle"
    css = root / paper.typst.layer / web_to_sphinx.CONTENT_CSS
    if not css.is_file():
        raise BuildError(f"{css.relative_to(root).as_posix()} not found: [typst].layer names the folder of the vendored layer")
    out = work / ("site" if multi else "web.html")
    if web.check is False:
        done = typst.compile(root / web.entry, out, web.format, options)
        if not done.ok:
            raise BuildError(f"compiling {web.entry} failed:\n{done.report}")
    else:
        args = argparse.Namespace(entry=str(root / web.entry), format=web.format, options=options)
        report = check.build_report(args, out)
        for w in report["warnings"]:
            print(f"    warning: {w}")
        for e in report["errors"]:
            print(f"    ERROR: {e}")
        if report["errors"] or (web.check == "strict" and report["warnings"]):
            raise BuildError(f"paper-helper check failed on {web.entry}" + (" (strict)" if not report["errors"] else ""))
    try:
        if multi:
            order = web_to_sphinx.page_order(root / web.entry, options)
            found = web_to_sphinx.convert_bundle(out, order, web.title, css.read_text(encoding="utf-8"), banner)
            root_doc = f"report/{web_to_sphinx.ROOT_PAGE}"
            pages = {root_doc: found[web_to_sphinx.ROOT_PAGE]}
            pages.update((f"report/{name}", text) for name, text in found.items() if name != web_to_sphinx.ROOT_PAGE)
        else:
            pages = {"report": web_to_sphinx.convert(out.read_text(encoding="utf-8"), web.title,
                                                     css.read_text(encoding="utf-8"), banner)}
    except web_to_sphinx.ConversionError as e:
        raise BuildError(f"{web.entry}: {e}") from e
    # The PDFs of the build sit next to the home page: a relative link to another PDF is dangling.
    built = {pdf.name for pdf in paper.pdfs}
    dangling = sorted({href for doc, text in pages.items() for href in PDF_LINK.findall(text)
                       if posixpath.normpath(posixpath.join(posixpath.dirname(doc), href)) not in built})
    if dangling:
        there = "one folder above the pages (../NAME.pdf)" if multi else "next to the page"
        raise BuildError(f"{web.entry} links {', '.join(dangling)}, which the build does not write: the PDFs of "
                         f"paper.toml ({', '.join(sorted(built)) or 'none'}) are {there}")
    for doc, text in pages.items():
        target = dest / f"{doc}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    size = sum(len(text) for text in pages.values()) // 1024
    if multi:
        print(f"  report/: web edition of {web.entry}, {len(pages)} pages, {size} KiB")
    else:
        print(f"  report.md: web edition of {web.entry}, {size} KiB")
    return list(pages)


ID_LINKS = {
    "hal": "https://hal.science/{}",
    "arxiv": "https://arxiv.org/abs/{}",
    "doi": "https://doi.org/{}",
    "swh": "https://archive.softwareheritage.org/{}",
}
ID_NAMES = {"hal": "HAL", "arxiv": "arXiv", "doi": "DOI", "swh": "Software Heritage"}


NOTEBOOK = "Companion notebook"  # the notebook of a paper, in the toctree of its home page
NOTEBOOKS = "Companion notebooks"  # the page that lists them, when there are several


def toctree(pages: list[str]) -> str:
    return "```{toctree}\n:hidden:\n\n" + "".join(f"{p}\n" for p in pages) + "```\n"


def with_toctree(text: str, pages: list[str]) -> str:
    """A page written by the authors, with a hidden toctree of the pages if it has none of its own."""
    if "{toctree}" in text or not pages:
        return text
    return text.rstrip("\n") + "\n\n" + toctree(pages)


def generated_home(paper: manifest.Paper, documents: list[tuple[str, str]]) -> str:
    authors = ", ".join(a.name for a in paper.authors)
    lines = [f"# {paper.title}\n", f"{authors}, {paper.year}.\n"]
    items = [f'- <a href="{pdf.name}">{pdf.label}</a>' for pdf in paper.pdfs]
    items += [f"- {{doc}}`{label} <{doc}>`" for doc, label in documents]
    items += [f"- {ID_NAMES[k]}: [{v}]({ID_LINKS[k].format(v)})" for k, v in paper.ids.items()]
    lines.append("\n".join(items) + "\n")
    if documents:  # a paper may be its PDF alone
        lines.append(toctree([f"{label} <{doc}>" for doc, label in documents]))
    return "\n".join(lines)


def generated_notebooks(notebooks: list[str]) -> str:
    return f"# {NOTEBOOKS}\n\n" + "".join(f"- {{doc}}`{doc}`\n" for doc in notebooks) + "\n" + toctree(notebooks)


def build_home(paper: manifest.Paper, root: Path, dest: Path, edition: list[tuple[str, str]],
               notebooks: list[str]) -> list[str]:
    """Write the home page, the page of the notebooks if the paper gets one, and the other files of `site/`.

    The toctree of the home page is the top of the navigation of a site: the web edition and the notebook.
    Several notebooks listed there would read as parts of the paper, next to its web edition: one page
    lists them, each under its own title, and stands for them on the home page. Return the name of that
    page, when it is written.
    """
    site, name = root / "site", manifest.NOTEBOOKS_PAGE
    own = {f.relative_to(site).as_posix(): f for f in sorted(site.rglob("*")) if f.is_file()} if site.is_dir() else {}
    index, several = own.pop("index.md", None), len(notebooks) > 1
    home = index.read_text(encoding="utf-8") if index else None
    page = own.pop(f"{name}.md", None) if several else None
    # Authors who write the toctree of the home page decide what it lists: no page is made for them.
    grouped = several and (page is not None or home is None or "{toctree}" not in home)
    if grouped:
        text = with_toctree(page.read_text(encoding="utf-8"), notebooks) if page else generated_notebooks(notebooks)
        (dest / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")
        print(f"  {name}.md: " + (f"site/{name}.md" if page else "made from paper.toml"))
    for rel, f in own.items():
        target = dest / rel
        if target.exists():
            raise BuildError(f"site/{rel} would overwrite a built file")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)
    # What the home page lists when the build writes its toctree.
    top = edition + ([(name, NOTEBOOKS)] if several else [(doc, NOTEBOOK) for doc in notebooks])
    if home is None:
        text, origin = generated_home(paper, top), "made from paper.toml"
    else:
        text, origin = with_toctree(home, [f"{label} <{doc}>" for doc, label in top]), "site/index.md"
    (dest / "index.md").write_text(text, encoding="utf-8", newline="\n")
    print(f"  index.md: {origin}")
    return [name] if grouped else []


def bundled_notebooks(source: str, paper: manifest.Paper, facts: Facts) -> dict[str, bytes]:
    """The notebooks of the paper as a bundle of it holds them (a `<slug>-bundle.zip`: a path, or its address).

    A documentation site that rebuilds a paper takes them from the release of the paper: executed and
    stamped once, by the build of that release, in the environment of the paper.
    """
    try:
        data = hub.download(source) if re.match(r"[a-z][a-z0-9+.-]+://", source) else Path(source).read_bytes()
        archive = zipfile.ZipFile(io.BytesIO(data))
        built = manifest.parse_paper(tomllib.loads(archive.read(f"{paper.slug}/paper.toml").decode("utf-8")),
                                     f"{source}: {paper.slug}/paper.toml", bundle=True)
    except hub.HubError as e:
        raise BuildError(str(e)) from e
    except OSError as e:
        raise BuildError(f"cannot read the bundle {source}: {e.strerror}") from e
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError, tomllib.TOMLDecodeError, manifest.ManifestError) as e:
        raise BuildError(f"{source} is not a bundle of the paper {paper.slug!r}: {e}") from e
    if built.build.sha != facts.sha:
        print(f"  warning: the bundle {source} was built from the commit {built.build.sha[:7]}, not {facts.sha[:7]}: "
              "its notebooks may not be those of these sources")
    held = set(archive.namelist())
    missing = [nb.name for nb in paper.notebooks if f"{paper.slug}/{nb.name}.ipynb" not in held]
    if missing:
        raise BuildError(f"the bundle {source} does not hold {', '.join(f'{name}.ipynb' for name in missing)}")
    return {nb.name: archive.read(f"{paper.slug}/{nb.name}.ipynb") for nb in paper.notebooks}


def toml_value(value) -> str:
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    if isinstance(value, int):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


def write_manifest(root: Path, dest: Path, build: dict) -> None:
    text = (root / "paper.toml").read_text(encoding="utf-8").rstrip("\n")
    table = "\n".join(f"{k} = {toml_value(v)}" for k, v in build.items() if v is not None)
    (dest / "paper.toml").write_text(f"{text}\n\n# Added by paper-helper build.\n[build]\n{table}\n",
                                     encoding="utf-8", newline="\n")
    manifest.load_paper(dest / "paper.toml", bundle=True)  # what a site will read


def write_zip(folder: Path, target: Path, timestamp: int) -> str:
    """A zip of folder, under its own name, whose bytes depend only on the files and the timestamp.

    The entries are stored, not deflated: the output of deflate depends on the zlib of the Python that runs
    the build (zlib-ng on Windows, zlib on most Linux builds), and would change the bytes from one machine
    or one year to the next.
    """
    date = time.gmtime(max(timestamp, 315532800))[:6]  # zip dates start in 1980
    files = sorted((p.relative_to(folder).as_posix(), p) for p in folder.rglob("*") if p.is_file())
    with zipfile.ZipFile(target, "w") as z:
        for rel, path in files:
            info = zipfile.ZipInfo(f"{folder.name}/{rel}", date_time=date)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            info.create_system = 3  # Unix, whatever the machine
            z.writestr(info, path.read_bytes())
    return sha256(target)


# --------------------------------------------------------------------------
# build
# --------------------------------------------------------------------------


def build(root: Path, out: Path, cache: Path, repo: str | None = None, notebooks_from: str | None = None) -> Built:
    root = root.resolve()
    try:
        paper = manifest.load_paper(root / "paper.toml")
    except manifest.ManifestError as e:
        raise BuildError(str(e)) from e
    facts = facts_of(root, repo)
    typst_version = None
    if paper.typst is not None:
        try:
            typst_version = typst.require_version(paper.typst.version)
        except typst.TypstError as e:
            raise BuildError(str(e)) from e
    pinned = pinned_stamp(root, paper)
    stamp = f"{paper.stamp} {pinned.pinned}" if pinned else None
    print(f"{paper.slug}: {facts.repo}@{facts.sha[:7]}" + (f", typst {typst_version}" if typst_version else "")
          + (f", {stamp}" if stamp else ""))
    if facts.dirty:
        print("  warning: the working tree has changes: they are built, but the bundle names the commit")

    dest = out / paper.slug
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    options = None
    if paper.typst is not None:
        options = typst.Options(root=root, font_paths=[root / fp for fp in paper.typst.font_paths],
                                inputs={STAMP_INPUT: stamp} if stamp else {}, ignore_system_fonts=True,
                                creation_timestamp=facts.timestamp)
    with tempfile.TemporaryDirectory(prefix="paper-helper-") as work:
        lipics = kit_version(build_pdfs(paper, root, dest, options, Path(work)))
    if lipics:
        print(f"  LIPIcs kit {lipics}")

    edition: list[tuple[str, str]] = []  # the web edition, with its name on the home page
    web_pages: list[str] = []
    if paper.web is not None:
        where = f"{facts.repo}@{facts.sha[:7]}"
        if not facts.repo.startswith("local/"):
            where = f"[{where}](https://github.com/{facts.repo}/tree/{facts.sha})"
        banner = f"Web edition built from {where} with Typst {typst_version} and paper-helper {__version__}."
        with tempfile.TemporaryDirectory(prefix="paper-helper-") as work:
            web_pages = build_web(paper, root, dest, options, Path(work), banner)
        edition.append((web_pages[0], paper.web.title or "Web edition"))

    taken = bundled_notebooks(notebooks_from, paper, facts) if notebooks_from and paper.notebooks else {}
    for nb in paper.notebooks:
        if nb.name in taken:
            (dest / f"{nb.name}.ipynb").write_bytes(taken[nb.name])
            print(f"  {nb.name}.ipynb: from the bundle {notebooks_from}")
        else:
            try:
                origin = notebooks.build_notebook(nb, root, dest, cache, pinned, paper.stamp)
            except notebooks.NotebookError as e:
                raise BuildError(str(e)) from e
            print(f"  {nb.name}.ipynb: {nb.execute}" + (f" ({origin})" if nb.execute == "ci" else ""))

    group = build_home(paper, root, dest, edition, [nb.name for nb in paper.notebooks])
    write_manifest(root, dest, {
        "bundle-format": manifest.BUNDLE_FORMAT,
        "repo": facts.repo,
        "sha": facts.sha,
        "tool": __version__,
        "typst": typst_version,
        "layer": layer_version(root, paper),
        "lipics": lipics,
        "stamp": pinned.pinned if pinned else None,
        # The documents of the tree: the home page, the pages of the web edition, the page of the
        # notebooks, the notebooks.
        "pages": ["index"] + web_pages + group + [nb.name for nb in paper.notebooks],
    })
    bundle = out / f"{paper.slug}-bundle.zip"
    digest = write_zip(dest, bundle, facts.timestamp)
    print(f"  {bundle.name}: sha256 {digest}")
    return Built(folder=dest, bundle=bundle, sha256=digest)


# --------------------------------------------------------------------------
# site
# --------------------------------------------------------------------------

REDIRECT = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<meta http-equiv="refresh" content="0; url={target}">{canonical}
</head><body><p><a href="{target}">{title}</a></p></body></html>
"""


def find_built(out: Path) -> Path:
    found = sorted(p.parent for p in out.glob("*/paper.toml"))
    if len(found) != 1:
        raise BuildError(f"{len(found)} built papers in {out}: name the folder of one")
    return found[0]


def site(folder: Path, out: Path) -> Path:
    """The mini-site of a built paper, written to out."""
    try:
        import sphinx  # noqa: F401
        import paper_helper.sphinx  # noqa: F401
    except ImportError as e:
        raise BuildError(f"the site needs the `site` extra of paper-helper ({e.name} is missing)") from e
    folder = folder.resolve()
    try:
        paper = manifest.load_paper(folder / "paper.toml", bundle=None)
    except manifest.ManifestError as e:
        raise BuildError(str(e)) from e
    if paper.notebooks and shutil.which("pandoc") is None:
        raise BuildError("pandoc is not on PATH: nbsphinx needs it for the notebooks")
    with tempfile.TemporaryDirectory(prefix="paper-helper-site-") as tmp:
        src = Path(tmp) / "src"
        mounted = src / "papers" / paper.slug
        shutil.copytree(folder, mounted)
        target = f"papers/{paper.slug}/index.html"
        canonical = f'\n<link rel="canonical" href="{paper.canonical}index.html">' if paper.canonical else ""
        (src / "_root").mkdir()
        (src / "_root" / "index.html").write_text(
            REDIRECT.format(title=paper.title, target=target, canonical=canonical), encoding="utf-8", newline="\n")
        (src / "conf.py").write_text(
            "from paper_helper.sphinx import standalone_conf\n\n"
            f"standalone_conf(globals(), {mounted.as_posix()!r})\n"
            'html_extra_path = ["_root"]\n', encoding="utf-8", newline="\n")
        shutil.rmtree(out, ignore_errors=True)
        command = [sys.executable, "-m", "sphinx", "-b", "html", "-q", "-d", str(Path(tmp) / "doctrees"), str(src), str(out)]
        done = subprocess.run(command)
        if done.returncode != 0:
            raise BuildError(f"sphinx-build failed (exit code {done.returncode})")
    print(f"site of {paper.slug}: {out}")
    return out


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog, description="build a paper: PDFs, web edition, notebooks, home page, bundle")
    p.add_argument("root", nargs="?", type=Path, default=Path("."), help="the paper (folder of paper.toml)")
    p.add_argument("--out", type=Path, help="output folder (default: ROOT/_build)")
    p.add_argument("--cache", type=Path, help="cache of the executed notebooks (default: OUT/cache)")
    p.add_argument("--repo", help="OWNER/NAME of the repository (default: from the origin remote)")
    p.add_argument("--notebooks-from", metavar="BUNDLE",
                   help="take the notebooks from this bundle of the paper (a <slug>-bundle.zip, or its address) "
                        "instead of building them")
    p.add_argument("--assets", type=Path,
                   help="also write the files of a release to this new folder: the PDFs, the bundle, SHA256SUMS")
    args = p.parse_args(argv)
    out = args.out or args.root / "_build"
    try:
        if args.assets is not None and args.assets.exists() and (not args.assets.is_dir() or any(args.assets.iterdir())):
            raise BuildError(f"--assets {args.assets}: the folder must be new or empty")
        built = build(args.root, out, args.cache or out / "cache", args.repo, args.notebooks_from)
        if args.assets is not None:
            names = write_assets(built, args.assets)
            print(f"  release files in {args.assets}: {', '.join(names)}")
    except BuildError as e:
        print(f"build: {e}", file=sys.stderr)
        return 1
    return 0


def write_assets(built: Built, dest: Path) -> list[str]:
    """The files a release publishes: the PDFs, the bundle, and their SHA256SUMS (in the format of sha256sum)."""
    paper = manifest.load_paper(built.folder / "paper.toml", bundle=True)
    sources = [built.folder / pdf.name for pdf in paper.pdfs] + [built.bundle]
    dest.mkdir(parents=True, exist_ok=True)
    for source in sources:
        shutil.copyfile(source, dest / source.name)
    sums = "".join(f"{sha256(dest / s.name)}  {s.name}\n" for s in sources)
    (dest / "SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")
    return [s.name for s in sources] + ["SHA256SUMS"]


def site_main(argv: list[str] | None = None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog, description="the mini-site of a built paper (needs the site extra)")
    p.add_argument("folder", nargs="?", type=Path, help="a built paper (default: the one in ./_build)")
    p.add_argument("--out", type=Path, help="output folder (default: _build/site)")
    args = p.parse_args(argv)
    try:
        folder = args.folder or find_built(Path("_build"))
        site(folder, args.out or folder.parent / "site")
    except BuildError as e:
        print(f"site: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
