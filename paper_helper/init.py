"""Create the repository of a paper, ready to build.

    paper-helper init DIR [--slug SLUG] [--title TITLE] [--name NAME]

DIR (new, or empty) receives a paper that builds as it is: NAME.typ (the PDF,
NAME.pdf) and NAME-web.typ (the web edition) over the same sections, NAME being
the slug unless given; the web layer vendored in web/, paper.toml,
pyproject.toml (the environment of the notebooks), .gitignore, a README, and
.github/workflows/paper.yml, which calls the workflow of this version of
paper-helper on GitHub. The `TODO: adapt` comments say what to change.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from importlib import metadata
from importlib.resources import files
from pathlib import Path

from paper_helper import __version__, manifest, sync

SKELETON = files("paper_helper") / "skeleton"
# Files of the skeleton stored under another name than the one they get.
RENAMED = {"gitignore": ".gitignore", "workflow.yml": ".github/workflows/paper.yml"}
# The entries, named after the paper: (name in the skeleton, name of the file as a function of NAME).
ENTRIES = {"report.typ": "{}.typ", "web.typ": "{}-web.typ"}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
RELEASE = re.compile(r"\d+\.\d+\.\d+")
CHECKED_WITH = re.compile(r"checked with Typst (\d+\.\d+\.\d+)")


class InitError(Exception):
    """The repository cannot be created: the message says why."""


def workflow_ref() -> tuple[str, str | None]:
    """The ref the workflow of the paper pins, and a warning when it is not a release tag."""
    if RELEASE.fullmatch(__version__):
        return f"v{__version__}", None
    commit = None
    try:
        direct = metadata.distribution("paper-helper").read_text("direct_url.json")
        commit = json.loads(direct).get("vcs_info", {}).get("commit_id") if direct else None
    except (metadata.PackageNotFoundError, ValueError):
        pass
    if commit:
        return commit, (f"paper-helper {__version__} is not a release: the workflow is pinned to the commit it was "
                        "installed from; pin a release tag (vX.Y.Z) once there is one")
    return "main", (f"paper-helper {__version__} is not a release and was not installed from a commit: the workflow "
                    "follows main; pin a release tag (vX.Y.Z)")


def typst_version() -> str:
    """The Typst version the layer was checked with, from its header."""
    m = CHECKED_WITH.search((sync.LAYER / "web.typ").read_text(encoding="utf-8")[:2000])
    if m is None:
        raise InitError("the header of the web layer names no Typst version")
    return m[1]


def default_slug(dest: Path) -> str:
    return re.sub(r"[^a-z0-9]+", "-", dest.resolve().name.lower()).strip("-")


def init(dest: Path, slug: str, title: str, name: str | None = None) -> list[str]:
    """Write the skeleton into dest, its entries named after name (default, the slug); return the warnings."""
    if not manifest.SLUG.fullmatch(slug):
        raise InitError(f"{slug!r} is not a slug (lowercase letters and digits, separated by - or _): give --slug")
    name = name or slug
    if not NAME.fullmatch(name):
        raise InitError(f"{name!r} cannot name the entries (letters, digits, - and _): give --name")
    entries = {item: pattern.format(name) for item, pattern in ENTRIES.items()}
    others = {RENAMED.get(item.name, item.name) for item in SKELETON.iterdir() if item.name not in ENTRIES}
    if clash := sorted(set(entries.values()) & others):
        raise InitError(f"--name {name}: {', '.join(clash)} is a file of the skeleton, choose another name")
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise InitError(f"{dest} exists and is not an empty folder")
    ref, warning = workflow_ref()
    literal = json.dumps(title, ensure_ascii=False)  # a string literal of TOML and of Typst alike
    values = {
        "__SLUG__": slug, "__TITLE__": literal, "__TITLE_TEXT__": title, "__REF__": ref,
        "__YEAR__": str(datetime.date.today().year), "__TYPST__": typst_version(),
        "__PDF__": Path(entries["report.typ"]).stem, "__WEB__": Path(entries["web.typ"]).stem,
    }
    for item in sorted(SKELETON.iterdir(), key=lambda t: t.name):
        text = item.read_text(encoding="utf-8")
        for token, value in values.items():
            text = text.replace(token, value)
        target = dest / (entries.get(item.name) or RENAMED.get(item.name, item.name))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    web = dest / "web"
    web.mkdir()
    for name in sync.FILES:
        if name not in sync.OPTIONAL:
            (web / name).write_bytes((sync.LAYER / name).read_bytes())
    manifest.load_paper(dest / "paper.toml")  # the skeleton must make a valid manifest
    return [warning] if warning else []


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    p.add_argument("dest", type=Path, help="the folder of the new repository (new, or empty)")
    p.add_argument("--slug", help="the slug of the paper, its folder in a site (default: from the name of DEST)")
    p.add_argument("--title", default="Title of the Paper", help="the title of the paper")
    p.add_argument("--name", help="the entries are NAME.typ (PDF) and NAME-web.typ (web edition); default: the slug")
    args = p.parse_args(argv)
    try:
        warnings = init(args.dest, args.slug or default_slug(args.dest), args.title, args.name)
    except (InitError, manifest.ManifestError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    for w in warnings:
        print(f"warning: {w}")
    print(f"created {args.dest}: a paper that builds as it is; the `TODO: adapt` comments say what to change.\n"
          "Next steps:\n"
          f"  cd {args.dest}\n"
          "  git init && git add -A && git commit -m \"paper\"   # the build stamps the commit\n"
          "  paper-helper build                                  # PDF, web edition, bundle in _build/\n"
          "On GitHub: create the repository, set Settings > Pages > Source to GitHub Actions, push;\n"
          "a tag v1 then makes a release with the PDF and the bundle.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
