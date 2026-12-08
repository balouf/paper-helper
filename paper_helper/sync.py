"""Copy the web layer (web.typ, its stylesheets, web.js, epub.py) to where it is vendored.

    paper-helper sync DEST [DEST...]   # vendor into these folders
    paper-helper sync --check DEST     # exit 1 if a copy differs from the layer
    paper-helper sync                  # in a checkout of paper-helper: the copies in examples/

The layer is the one of the installed package, whose version is in the header
of web.typ. web.js is only needed by multi-page sites and epub.py by an EPUB
edition: each is copied when the destination already has one, or with --js /
--epub. A copy whose web.typ header lists local patches is left alone, unless
--force is given.
"""

from __future__ import annotations

import argparse
import sys
from importlib.resources import files
from pathlib import Path

LAYER = files("paper_helper") / "layer"
FILES = ["web.typ", "web-content.css", "web.css", "web.js", "epub.py"]
OPTIONAL = {"web.js": "js", "epub.py": "epub"}  # file -> option that asks for it
CHECKOUT = Path(__file__).resolve().parent.parent  # meaningful only in a checkout of paper-helper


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
    return [f for f in FILES if f not in OPTIONAL or getattr(args, OPTIONAL[f]) or (dest / f).exists()]


def patched(dest: Path) -> bool:
    """Whether the header of a vendored web.typ lists local patches."""
    target = dest / "web.typ"
    if not target.exists():
        return False
    head = target.read_text(encoding="utf-8").splitlines()[:12]
    return not any("Local patches: none" in line for line in head)


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    p.add_argument("dest", nargs="*", type=Path, help="destination folders (in a checkout: default, the copies in examples/)")
    p.add_argument("--js", action="store_true", help="copy web.js too")
    p.add_argument("--epub", action="store_true", help="copy epub.py too")
    p.add_argument("--check", action="store_true", help="compare instead of copying")
    p.add_argument("--force", action="store_true", help="overwrite a copy that lists local patches")
    args = p.parse_args(argv)
    dests = args.dest or copies_in_checkout()
    if not dests:
        p.error("give a destination folder")
    stale = 0
    for dest in dests:
        if not args.check and not args.force and patched(dest):
            stale += 1
            print(f"skipped: {dest} lists local patches in web.typ (--force overwrites them)")
            continue
        for name in wanted(dest, args):
            source = (LAYER / name).read_bytes()
            target = dest / name
            same = target.exists() and target.read_bytes() == source
            if args.check:
                if not same:
                    stale += 1
                    print(f"out of date: {target}")
            elif not same:
                dest.mkdir(parents=True, exist_ok=True)
                target.write_bytes(source)
                print(f"updated: {target}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
