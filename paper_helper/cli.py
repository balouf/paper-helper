"""The `paper-helper` command: one subcommand per tool.

    paper-helper check web.typ
    paper-helper --version

Each subcommand is a module of the package with its own options
(`paper-helper COMMAND --help`). Modules are imported on demand.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys

from paper_helper import __version__

# name: (module, function, summary)
COMMANDS = {
    "check": ("paper_helper.check", "main", "compile a web edition and report what did not reach the HTML"),
    "head": ("paper_helper.head", "main", "move the styles and metadata of built pages to <head>"),
    "sync": ("paper_helper.sync", "main", "copy the web layer of this package, or its LIPIcs kit, into a project"),
    "clean": ("paper_helper.export", "clean_main", "print a Typst file without its comments"),
    "export": ("paper_helper.export", "main", "write the public sources of a paper into a public repository"),
    "publish": ("paper_helper.publish", "main", "publish a folder of a private repository as a snapshot in a public one"),
    "web-to-sphinx": ("paper_helper.web_to_sphinx", "main", "turn the web edition of a paper into a MyST page"),
    "manifest": ("paper_helper.manifest", "main", "check a paper.toml or a papers.toml and summarize it"),
    "build": ("paper_helper.build", "main", "build a paper: PDFs, web edition, notebooks, home page, bundle"),
    "site": ("paper_helper.build", "site_main", "the mini-site of a built paper (needs the site extra)"),
    "hub": ("paper_helper.hub", "main", "the papers of a documentation site: fetch their bundles, list those to rebuild"),
    "init": ("paper_helper.init", "main", "create the repository of a paper, ready to build"),
    "epub": (None, None, "package a web edition as an EPUB book (the layer's epub.py)"),
}


def usage() -> str:
    width = max(map(len, COMMANDS))
    lines = [
        f"usage: paper-helper [--version] COMMAND [ARGS...]   (paper-helper {__version__})",
        "",
        "commands:",
        *(f"  {name:<{width}}  {summary}" for name, (_, _, summary) in COMMANDS.items()),
        "",
        "`paper-helper COMMAND --help` lists the options of a command.",
    ]
    return "\n".join(lines)


def run_epub(argv: list[str]) -> int:
    """Run the layer's epub.py, which is vendored into projects and keeps its own command line."""
    from importlib.resources import files

    path = files("paper_helper") / "layer" / "epub.py"
    spec = importlib.util.spec_from_file_location("paper_helper_layer_epub", str(path))
    epub = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(epub)
    saved = sys.argv
    sys.argv = ["paper-helper epub", *argv]
    try:
        return epub.main()
    finally:
        sys.argv = saved


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(usage())
        return 0 if argv else 2
    if argv[0] == "--version":
        print(f"paper-helper {__version__}")
        return 0
    name, rest = argv[0], argv[1:]
    if name not in COMMANDS:
        print(f"paper-helper: unknown command {name!r}\n\n{usage()}", file=sys.stderr)
        return 2
    if name == "epub":
        return run_epub(rest)
    module, function, _ = COMMANDS[name]
    return getattr(importlib.import_module(module), function)(rest, prog=f"paper-helper {name}")


if __name__ == "__main__":
    sys.exit(main())
