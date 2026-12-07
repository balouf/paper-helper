"""Tests of paper-helper init: the skeleton of a paper repository.

    uv run pytest -q tests/test_init.py

The build of a new paper needs `git` and `typst` on PATH.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from paper_helper import build, init, manifest, sync, typst

REPO = Path(__file__).resolve().parent.parent
ARTICLE = REPO / "examples" / "article"


def created(path: Path) -> list[str]:
    return sorted(p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file())


def test_init(tmp_path: Path, capsys):
    dest = tmp_path / "Paper Of Mine"
    assert init.main([str(dest), "--title", 'Pairs, "quotes" & #signs']) == 0
    assert "created" in capsys.readouterr().out
    assert created(dest) == [
        ".github/workflows/paper.yml", ".gitignore", "README.md", "body.typ", "meta.typ", "paper-of-mine-web.typ",
        "paper-of-mine.typ", "paper.toml", "pyproject.toml", "refs.bib", "template.typ",
        "web/web-content.css", "web/web.css", "web/web.typ",
    ]
    for name in created(dest):
        assert not re.search(r"__[A-Z_]+__", (dest / name).read_text(encoding="utf-8")), name
    paper = manifest.load_paper(dest / "paper.toml")
    assert (paper.slug, paper.title) == ("paper-of-mine", 'Pairs, "quotes" & #signs')
    assert paper.typst.version == init.typst_version()
    assert (paper.pdfs[0].entry, paper.pdfs[0].name, paper.web.entry) == (
        "paper-of-mine.typ", "paper-of-mine.pdf", "paper-of-mine-web.typ")
    assert '("PDF", "paper-of-mine.pdf")' in (dest / "paper-of-mine-web.typ").read_text(encoding="utf-8")
    assert (dest / "web" / "web.typ").read_bytes() == (sync.LAYER / "web.typ").read_bytes()
    assert '#let title = "Pairs, \\"quotes\\" & #signs"' in (dest / "meta.typ").read_text(encoding="utf-8")
    ref, _ = init.workflow_ref()
    assert (dest / ".github/workflows/paper.yml").read_text(encoding="utf-8").endswith(
        f"uses: balouf/paper-helper/.github/workflows/paper.yml@{ref}\n")


def test_refused(tmp_path: Path, capsys):
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").write_text("x", encoding="utf-8")
    assert init.main([str(tmp_path / "full")]) == 1
    assert "is not an empty folder" in capsys.readouterr().err
    assert init.main([str(tmp_path / "new"), "--slug", "Not A Slug"]) == 1
    assert "is not a slug" in capsys.readouterr().err
    assert init.main([str(tmp_path / "new"), "--name", "meta"]) == 1
    assert "meta.typ is a file of the skeleton" in capsys.readouterr().err
    assert init.main([str(tmp_path / "new"), "--name", "a.typ"]) == 1
    assert "cannot name the entries" in capsys.readouterr().err
    assert not (tmp_path / "new").exists()


def test_name(tmp_path: Path):
    assert init.main([str(tmp_path / "vampires"), "--name", "report"]) == 0
    paper = manifest.load_paper(tmp_path / "vampires" / "paper.toml")
    assert (paper.slug, paper.pdfs[0].entry, paper.pdfs[0].name, paper.web.entry) == (
        "vampires", "report.typ", "report.pdf", "report-web.typ")


def test_workflow_ref(monkeypatch):
    monkeypatch.setattr(init, "__version__", "1.2.3")
    assert init.workflow_ref() == ("v1.2.3", None)
    monkeypatch.setattr(init, "__version__", "1.3.0.dev0")
    ref, warning = init.workflow_ref()
    assert "not a release" in warning and (ref == "main" or re.fullmatch(r"[0-9a-f]{40}", ref))


@pytest.mark.parametrize("name", ["report.typ", "web.typ", "template.typ", "gitignore"])
def test_skeleton_follows_the_example(name: str):
    """The files the skeleton shares with examples/article differ only by their TODO comments
    (examples/article names its entries report.typ and web.typ)."""
    def lines(text: str) -> list[str]:
        return [x for x in text.splitlines() if "TODO: adapt" not in x]
    skeleton = (init.SKELETON / name).read_text(encoding="utf-8").replace("__PDF__", "report").replace("__WEB__", "web")
    example = ARTICLE / init.RENAMED.get(name, name)
    assert lines(skeleton) == lines(example.read_text(encoding="utf-8"))


def test_a_new_paper_builds(tmp_path: Path):
    dest = tmp_path / "fresh"
    assert init.main([str(dest)]) == 0
    toml = dest / "paper.toml"
    toml.write_text(toml.read_text(encoding="utf-8").replace(f'version = "{init.typst_version()}"',
                                                             f'version = "{typst.version()}"'), encoding="utf-8")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "paper"]):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=dest, check=True,
                       capture_output=True)
    built = build.build(dest, dest / "_build", dest / "_build" / "cache", "example/paper-fresh")
    assert sorted(p.name for p in built.folder.iterdir()) == ["fresh.pdf", "index.md", "paper.toml", "report.md"]


def test_the_example_pins_a_release():
    """examples/article, published to the demonstration repository, calls a release of the workflow."""
    workflow = (ARTICLE / ".github" / "workflows" / "paper.yml").read_text(encoding="utf-8")
    skeleton = (init.SKELETON / "workflow.yml").read_text(encoding="utf-8")
    m = re.search(r"paper\.yml@(v\d+\.\d+\.\d+)\n", workflow)
    assert m and workflow == skeleton.replace("__REF__", m[1])
