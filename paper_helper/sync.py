"""Copy what a project vendors from paper-helper: the web layer, or the LIPIcs kit.

    paper-helper sync DEST [DEST...]      # the web layer, into these folders
    paper-helper sync --check DEST        # exit 1 if a copy differs from the layer
    paper-helper sync                     # in a checkout of paper-helper: the copies in examples/
    paper-helper sync --lipics DEST       # the LIPIcs kit, into the folder of a paper
    paper-helper sync --lipics --check DEST

The web layer (web.typ, its stylesheets, web.js, epub.py) is the one of the
installed package, whose version is in the header of web.typ. web.js is only
needed by multi-page sites and epub.py by an EPUB edition: each is copied when
the destination already has one, or with --js / --epub.

The LIPIcs kit is a PDF layout for a report: lipics_template.typ (para-lipics
with the changes its header lists, and its version), the fonts it sets
headings in (fonts/, to pass to typst as --font-path), the icons of its author
line (assets/) and two bibliography styles. It goes to the folder of the
entry files of a paper. A first copy brings everything but the bibliography
styles, which --csl adds by name; a later one refreshes what is there, so that
an icon or a style the paper removed stays removed.

A copy whose main file (web.typ, lipics_template.typ) lists local patches in
its header is left alone, unless --force is given.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

LAYER = files("paper_helper") / "layer"
LIPICS = files("paper_helper") / "lipics"
FILES = ["web.typ", "web-content.css", "web.css", "web.js", "epub.py"]
OPTIONAL = {"web.js": "js", "epub.py": "epub"}  # file -> option that asks for it
CHECKOUT = Path(__file__).resolve().parent.parent  # meaningful only in a checkout of paper-helper


@dataclass(frozen=True)
class Kit:
    """A set of files vendored together; `main` holds the version and the local patches."""

    name: str
    root: Traversable
    main: str

    def files(self) -> list[str]:
        """Every file of the kit, as a path relative to its root."""
        found: list[str] = []

        def walk(folder: Traversable, prefix: str) -> None:
            for item in sorted(folder.iterdir(), key=lambda t: t.name):
                if item.name.startswith(("_", ".")):
                    continue  # __pycache__ and the like
                if item.is_dir():
                    walk(item, f"{prefix}{item.name}/")
                else:
                    found.append(prefix + item.name)

        walk(self.root, "")
        return found

    def read(self, name: str) -> bytes:
        return self.root.joinpath(*name.split("/")).read_bytes()

    def patched(self, dest: Path) -> bool:
        """Whether the header of a vendored copy lists local patches."""
        target = dest / self.main
        if not target.exists():
            return False
        head = target.read_text(encoding="utf-8").splitlines()[:12]
        return not any("Local patches: none" in line for line in head)


WEB = Kit("web layer", LAYER, "web.typ")
KIT = Kit("LIPIcs kit", LIPICS, "lipics_template.typ")


def styles() -> list[str]:
    """The bibliography styles of the LIPIcs kit, by name (`plainurl`, `unsrturl`)."""
    return sorted(name.removesuffix(".csl") for name in KIT.files() if name.endswith(".csl"))


def copies_in_checkout() -> list[Path]:
    """Folders under examples/ that hold a vendored web.typ, when run from a checkout.

    Not the copies in a hidden or build folder (`.publish/`, the clone and the work trees of
    `paper-helper publish`; `.venv/`, `_build/`): they are not sources of the checkout.
    """
    examples = CHECKOUT / "examples"
    if not (CHECKOUT / "pyproject.toml").is_file() or not examples.is_dir():
        return []
    return sorted(p.parent for p in examples.rglob("web.typ") if p.parent.name == "web"
                  and not any(part.startswith((".", "_")) for part in p.relative_to(examples).parts))


def wanted(dest: Path, args: argparse.Namespace) -> list[str]:
    """The files of the web layer that a destination gets."""
    return [f for f in FILES if f not in OPTIONAL or getattr(args, OPTIONAL[f]) or (dest / f).exists()]


def wanted_of_kit(dest: Path, asked: list[str]) -> list[str]:
    """The files of the LIPIcs kit that a destination gets: all but the styles on a first copy,
    then the icons and styles it still has; and the styles asked for."""
    first = not (dest / KIT.main).exists()
    out = []
    for name in KIT.files():
        if name.endswith(".csl"):
            keep = name.removesuffix(".csl") in asked or (dest / name).exists()
        elif name.endswith(".svg"):
            keep = first or (dest / name).exists()
        else:
            keep = True
        if keep:
            out.append(name)
    return out


def patched(dest: Path) -> bool:
    """Whether the header of a vendored web.typ lists local patches."""
    return WEB.patched(dest)


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    p.add_argument("dest", nargs="*", type=Path, help="destination folders (in a checkout: default, the copies in examples/)")
    p.add_argument("--js", action="store_true", help="copy web.js too")
    p.add_argument("--epub", action="store_true", help="copy epub.py too")
    p.add_argument("--lipics", action="store_true",
                   help="copy the LIPIcs kit instead of the web layer (DEST: the folder of the entry files of a paper)")
    p.add_argument("--csl", action="append", default=[], choices=styles(), metavar="NAME",
                   help=f"with --lipics: copy this bibliography style too ({', '.join(styles())})")
    p.add_argument("--check", action="store_true", help="compare instead of copying")
    p.add_argument("--force", action="store_true", help="overwrite a copy that lists local patches")
    args = p.parse_args(argv)
    if args.lipics and (args.js or args.epub):
        p.error("--js and --epub belong to the web layer, not to --lipics")
    if args.csl and not args.lipics:
        p.error("--csl names a bibliography style of the LIPIcs kit: add --lipics")
    kit = KIT if args.lipics else WEB
    dests = args.dest or ([] if args.lipics else copies_in_checkout())
    if not dests:
        p.error("give a destination folder")
    stale = 0
    for dest in dests:
        if not args.check and not args.force and kit.patched(dest):
            stale += 1
            print(f"skipped: {dest} lists local patches in {kit.main} (--force overwrites them)")
            continue
        for name in wanted_of_kit(dest, args.csl) if args.lipics else wanted(dest, args):
            source = kit.read(name)
            target = dest / name
            same = target.exists() and target.read_bytes() == source
            if args.check:
                if not same:
                    stale += 1
                    print(f"out of date: {target}")
            elif not same:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(source)
                print(f"updated: {target}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
