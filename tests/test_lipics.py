"""Tests of the LIPIcs kit (paper_helper/lipics/): vendoring, a report set with it, its version in a build.

    uv run pytest -q tests/test_lipics.py

Needs `git` and `typst` on PATH; the report imports ctheorems from Typst Universe.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from paper_helper import build, manifest, sync, typst

REPO = Path(__file__).resolve().parent.parent
ARTICLE = REPO / "examples" / "article"
TEMPLATE = sync.KIT.read("lipics_template.typ").decode("utf-8")
VERSION = re.search(r"^//! Version (\d+\.\d+\.\d+) ", TEMPLATE, re.M)[1]

REPORT = """#import "lipics_template.typ": para-lipics, proof, theorem

#show: para-lipics.with(
  title: [A Report in the LIPIcs Layout],
  title-running: [A Report],
  authors: ((
    name: "Ada Lovelace",
    email: "ada@example.org",
    website: "https://example.org",
    orcid: "0000-0000-0000-0000",
    affiliations: [Analytical Engine Works, London],
  ),),
  author-running: [A. Lovelace],
  abstract: [
    A first paragraph.

    A second paragraph.
  ],
  keywords: [typst, lipics],
  hide-lipics: true,
  two-sided: TWO-SIDED,
)
#set bibliography(style: "STYLE.csl")

= Introduction <sec:intro>
Typesetting is discussed in @lamport1994, after @knuth1984. #lorem(500)
+ One.
+ Two.

#theorem[A statement.] <thm:main>
#proof[By @thm:main.]

== A subsection
#lorem(700)

#bibliography("refs.bib")
"""


def run(*args: str) -> int:
    return sync.main([*args])


def report(root: Path, style: str = "plainurl", two_sided: bool = True) -> Path:
    """A report set with the kit, in root, where the kit already is."""
    shutil.copyfile(ARTICLE / "refs.bib", root / "refs.bib")
    text = REPORT.replace("STYLE", style).replace("TWO-SIDED", "true" if two_sided else "false")
    (root / "report.typ").write_text(text, encoding="utf-8", newline="\n")
    return root / "report.typ"


def test_header_of_the_kit():
    head = TEMPLATE.splitlines()[:12]
    assert any("Local patches: none" in line for line in head)  # what `sync` reads to spare a patched copy
    assert build.KIT_VERSION.search(TEMPLATE[:2000])[1] == VERSION  # what `build` records
    assert "MIT License" in TEMPLATE and "para-lipics 0.1.3" in TEMPLATE
    assert sync.styles() == ["plainurl", "unsrturl"]


def test_sync_the_kit(tmp_path: Path, capsys):
    dest = tmp_path / "paper"
    assert run("--lipics", "--check", str(dest)) == 1  # nothing there yet
    assert run("--lipics", str(dest)) == 0
    found = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
    assert found == [
        "assets/README.md", "assets/fa5-envelope-regular.svg", "assets/fa5-home-solid.svg", "assets/orcid.svg",
        "fonts/NewCMSans10-Bold.otf", "fonts/NewCMSans10-BoldOblique.otf", "fonts/NewCMSans10-Oblique.otf",
        "fonts/NewCMSans10-Regular.otf", "fonts/README.md", "lipics_template.typ"]  # no style unless asked
    assert run("--lipics", "--check", str(dest)) == 0

    # A later copy refreshes what is there: an icon the paper removed stays removed.
    (dest / "assets" / "fa5-home-solid.svg").unlink()
    (dest / "assets" / "orcid.svg").write_text("<svg/>", encoding="utf-8")
    capsys.readouterr()
    assert run("--lipics", "--check", str(dest)) == 1
    assert capsys.readouterr().out.splitlines() == [f"out of date: {dest / 'assets' / 'orcid.svg'}"]
    assert run("--lipics", str(dest)) == 0 and run("--lipics", "--check", str(dest)) == 0
    assert not (dest / "assets" / "fa5-home-solid.svg").exists()

    # Bibliography styles come by name, and are refreshed afterwards.
    assert run("--lipics", "--csl", "unsrturl", str(dest)) == 0
    assert (dest / "unsrturl.csl").is_file() and not (dest / "plainurl.csl").exists()
    (dest / "unsrturl.csl").write_text("old", encoding="utf-8")
    assert run("--lipics", "--check", str(dest)) == 1 and run("--lipics", str(dest)) == 0
    assert (dest / "unsrturl.csl").read_bytes() == sync.KIT.read("unsrturl.csl")


def test_a_patched_copy_is_left_alone(tmp_path: Path, capsys):
    dest = tmp_path / "paper"
    run("--lipics", str(dest))
    target = dest / "lipics_template.typ"
    patched = target.read_text(encoding="utf-8").replace("Local patches: none.", "Local patches:\n//!     1. wider margins.")
    target.write_text(patched, encoding="utf-8", newline="\n")
    capsys.readouterr()
    assert run("--lipics", str(dest)) == 1 and "lists local patches in lipics_template.typ" in capsys.readouterr().out
    assert target.read_text(encoding="utf-8") == patched
    assert run("--lipics", "--force", str(dest)) == 0 and run("--lipics", "--check", str(dest)) == 0


def test_options_of_the_kit(tmp_path: Path):
    for wrong in (["--csl", "plainurl", str(tmp_path)], ["--lipics", "--js", str(tmp_path)], ["--lipics"],
                  ["--lipics", "--csl", "apa", str(tmp_path)]):
        with pytest.raises(SystemExit):
            run(*wrong)


@pytest.mark.parametrize("style, two_sided", [("plainurl", True), ("unsrturl", False)])
def test_a_report_compiles_with_the_fonts_of_the_kit(tmp_path: Path, style: str, two_sided: bool):
    run("--lipics", "--csl", style, str(tmp_path))
    entry = report(tmp_path, style, two_sided)
    options = typst.Options(root=tmp_path, font_paths=[tmp_path / "fonts"], ignore_system_fonts=True)
    done = typst.compile(entry, tmp_path / "report.pdf", "pdf", options)
    assert done.ok and done.diagnostics == [], done.stderr  # no missing font, no missing file
    assert (tmp_path / "report.pdf").read_bytes().startswith(b"%PDF")
    # Without the fonts of the kit, Typst says which family is missing.
    bare = typst.compile(entry, tmp_path / "bare.pdf", "pdf", typst.Options(root=tmp_path, ignore_system_fonts=True))
    assert any("new computer modern sans" in d.message for d in bare.diagnostics)


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=cwd, check=True,
                   capture_output=True)


def test_build_records_the_version_of_the_kit(tmp_path: Path, capsys):
    root = tmp_path / "paper"
    shutil.copytree(ARTICLE, root, ignore=shutil.ignore_patterns(".*", "_build"))
    run("--lipics", "--csl", "plainurl", str(root))
    report(root)
    toml = root / "paper.toml"
    text = toml.read_text(encoding="utf-8").replace('version = "0.15.1"', f'version = "{typst.version()}"\nfont-paths = ["fonts"]')
    toml.write_text(text, encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "paper")
    built = build.build(root, root / "_build", root / "_build" / "cache", "example/paper-lipics")
    assert f"LIPIcs kit {VERSION}" in capsys.readouterr().out
    assert manifest.load_paper(built.folder / "paper.toml", bundle=True).build.lipics == VERSION
