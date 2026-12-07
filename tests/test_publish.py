"""Tests of paper_helper/publish.py, on throwaway repositories.

    uv run pytest -q tests/test_publish.py

Needs `git` and `typst` on PATH. The public remote is a local bare repository.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from paper_helper import publish

REPO = Path(__file__).resolve().parent.parent
TESTS = json.dumps([sys.executable, "-c", "import pathlib; assert pathlib.Path('README.md').is_file()"])


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8")
    return done.stdout.strip()


@pytest.fixture(autouse=True)
def identity(monkeypatch):
    """Commits in throwaway repositories, also where git has no identity (CI)."""
    for key in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{key}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{key}_EMAIL", "test@example.org")


def commit(repo: Path, message: str = "work") -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def setup(tmp_path: Path, monkeypatch):
    """A private repository with a paper folder, a private folder next to it, and an empty public remote."""
    private = tmp_path / "private"
    paper = private / "paper"
    paper.mkdir(parents=True)
    git(private, "init", "-q", "-b", "main")
    (private / ".gitignore").write_text(".publish/\n", encoding="utf-8")
    (private / "other").mkdir()
    (private / "other" / "draft.md").write_text("Another paper, under review at VENUE.\n", encoding="utf-8")
    (paper / "README.md").write_text("# Paper\n", encoding="utf-8")
    (paper / "notes.md").write_text("Private notes.\n", encoding="utf-8")
    (paper / "publish.toml").write_text(
        '[targets.github]\nremote = "unused"\ninclude = ["README.md", "data/"]\n'
        f'forbid = ["venue", "secret"]\ntest = {TESTS}\n',
        encoding="utf-8",
    )
    (paper / "data").mkdir()
    (paper / "data" / "x.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    commit(private, "paper")
    remote = tmp_path / "public.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    monkeypatch.chdir(paper)
    return private, paper, remote


def run(remote: Path, *args: str) -> int:
    return publish.main([*args, "--remote", str(remote)])


def public_files(remote: Path, tmp_path: Path) -> dict[str, str]:
    check = tmp_path / "check"
    shutil.rmtree(check, ignore_errors=True)
    git(tmp_path, "clone", "-q", str(remote), str(check))
    return {p.relative_to(check).as_posix(): p.read_text(encoding="utf-8")
            for p in check.rglob("*") if p.is_file() and ".git" not in p.parts}


def test_publish_a_folder(setup, tmp_path: Path, capsys):
    private, paper, remote = setup
    assert run(remote) == 0  # dry run
    out = capsys.readouterr().out
    assert "first export" in out and "dry run" in out
    assert run(remote, "--push") == 0
    assert set(public_files(remote, tmp_path)) == {"README.md", "data/x.csv"}  # the folder is the root
    message = git(remote, "log", "-1", "--format=%B")
    assert message.startswith("Sync from private ")
    assert f"Private-Revision: {git(private, 'rev-parse', 'HEAD')}" in message
    assert "Tool: paper-helper " in message and "Typst:" not in message
    capsys.readouterr()
    assert run(remote, "--push") == 0
    assert "nothing to publish" in capsys.readouterr().out


def test_dirty_check_is_restricted_to_the_folder(setup, capsys):
    private, paper, remote = setup
    (private / "other" / "draft.md").write_text("changed\n", encoding="utf-8")
    assert run(remote, "--push") == 0  # a change elsewhere does not matter
    (paper / "README.md").write_text("# Paper, edited\n", encoding="utf-8")
    assert run(remote, "--push") == 1
    assert "uncommitted changes in paper" in capsys.readouterr().err


def test_config_is_read_at_the_revision(setup, tmp_path: Path, capsys):
    private, paper, remote = setup
    # Not committed: the export reads publish.toml at HEAD and ignores this.
    (paper / "publish.toml").write_text('[targets.github]\nremote = "x"\ninclude = ["notes.md"]\n', encoding="utf-8")
    assert run(remote, "--commit") == 0
    assert "notes.md" not in git(paper / ".publish" / "github", "ls-files")
    capsys.readouterr()
    other = tmp_path / "other.toml"
    other.write_text('[targets.github]\nremote = "x"\ninclude = ["notes.md"]\n', encoding="utf-8")
    assert run(remote, "--config", str(other), "--folder", str(paper)) == 0
    assert "notes.md" in git(paper / ".publish" / "github", "ls-files")


def test_forbidden_strings(setup, capsys):
    private, paper, remote = setup
    (paper / "data" / "y.csv").write_text("Under review at Venue\n", encoding="utf-8")
    commit(private)
    assert run(remote) == 1
    assert "data/y.csv:1: 'venue'" in capsys.readouterr().err
    assert run(remote, "-m", "about the secret") == 1
    assert "sync commit message: 'secret'" in capsys.readouterr().err


def test_forbidden_strings_in_a_notebook(setup, capsys):
    """JSON may write a character as an escape: the notebook is also searched decoded."""
    private, paper, remote = setup
    notebook = {"cells": [{"cell_type": "markdown", "source": ["The s\\u0065cret plan"]}], "metadata": {}}
    (paper / "data" / "nb.ipynb").write_text(json.dumps(notebook).replace("\\\\u", "\\u"), encoding="utf-8")
    assert "secret" not in (paper / "data" / "nb.ipynb").read_text(encoding="utf-8")
    commit(private)
    assert run(remote) == 1
    assert "data/nb.ipynb (decoded notebook): 'secret'" in capsys.readouterr().err


def test_lock_from_this_machine(setup, capsys):
    private, paper, remote = setup
    lock = ('version = 1\n[[package]]\nname = "paper"\nversion = "0"\nsource = { virtual = "." }\n'
            '[[package]]\nname = "mylib"\nversion = "1.0"\nsource = { editable = "../mylib" }\n')
    (paper / "data" / "uv.lock").write_text(lock, encoding="utf-8")
    commit(private)
    assert run(remote) == 1
    err = capsys.readouterr().err
    assert "data/uv.lock pins packages from this machine" in err and "mylib (editable = ../mylib)" in err
    (paper / "data" / "uv.lock").write_text(lock.replace('editable = "../mylib"', 'registry = "https://pypi.org/simple"'),
                                            encoding="utf-8")
    commit(private)
    assert run(remote) == 0


def test_public_commits_are_not_undone(setup, tmp_path: Path, capsys):
    private, paper, remote = setup
    assert run(remote, "--push") == 0
    edit = tmp_path / "edit"
    git(tmp_path, "clone", "-q", str(remote), str(edit))
    (edit / "README.md").write_text("# Paper, fixed on the public side\n", encoding="utf-8")
    commit(edit, "Typo")
    git(edit, "push", "-q")
    assert run(remote, "--push") == 1
    assert "commits made after the last export" in capsys.readouterr().err
    assert run(remote, "--push", "--force") == 0
    assert "Supersedes the public commits" in git(remote, "log", "-1", "--format=%B")


def test_foreign_history_is_refused(setup, tmp_path: Path, capsys):
    private, paper, remote = setup
    other = tmp_path / "foreign"
    git(tmp_path, "clone", "-q", str(remote), str(other))
    (other / "file").write_text("x\n", encoding="utf-8")
    commit(other, "foreign")
    git(other, "push", "-q", "origin", "HEAD:main")
    assert run(remote) == 1
    assert "no commit made by an export" in capsys.readouterr().err
    assert run(remote, "--adopt", "--push") == 0
    assert "on top of a history that no export made" in capsys.readouterr().out
    assert git(remote, "log", "--format=%s", "main").splitlines()[1:] == ["foreign"]
    assert git(remote, "ls-tree", "--name-only", "main").splitlines() == ["README.md", "data"]  # files replaced
    assert run(remote, "--adopt") == 1
    assert "--adopt is for the first one" in capsys.readouterr().err


def test_tags_with_a_prefix(setup, capsys):
    private, paper, remote = setup
    text = (paper / "publish.toml").read_text(encoding="utf-8")
    (paper / "publish.toml").write_text(text.replace('remote = "unused"', 'remote = "unused"\ntag-prefix = "sagt-"'),
                                        encoding="utf-8")
    commit(private)
    git(private, "tag", "sagt-v1")
    git(private, "tag", "v9")  # another paper's tag: not carried
    assert run(remote, "--push") == 0
    assert git(remote, "tag", "-l") == "v1"


def test_config_errors(setup, capsys):
    private, paper, remote = setup
    (paper / "publish.toml").write_text('[targets.a]\nremote = "x"\ninclude = []\nincluded = []\n'
                                        '[targets.a.typst]\nentries = [{file = "w.typ", format = "docx"}]\n',
                                        encoding="utf-8")
    commit(private)
    assert run(remote) == 1
    err = capsys.readouterr().err
    assert "unknown keys ['included']" in err and "format 'docx'" in err


# -- the Typst step --------------------------------------------------------------


@pytest.fixture
def typst_setup(setup):
    """The paper folder holds the article example, with a margin note and private comments."""
    private, paper, remote = setup
    shutil.copytree(REPO / "examples" / "article", paper, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(".venv", "_build"))
    body = paper / "body.typ"
    body.write_text("#let anote(..args) = none\n" + body.read_text(encoding="utf-8")
                    + "\n// the secret reviewer comment\n#anote[check with the venue]\n//! Public remark.\n",
                    encoding="utf-8")
    (paper / "draft.typ").write_text("= An unread draft\n", encoding="utf-8")
    (paper / "publish.toml").write_text(
        '[targets.github]\nremote = "unused"\n'
        'include = ["README.md", "*.typ", "refs.bib", "web/"]\nexclude = ["draft.typ", "web/epub.py"]\n'
        f'forbid = ["venue", "secret"]\ntest = {TESTS}\n'
        '[targets.github.typst]\nstrip-calls = ["anote"]\n'
        'entries = [{file = "report.typ", format = "pdf"}, {file = "web.typ", format = "html"}]\n',
        encoding="utf-8",
    )
    commit(private, "article")
    return private, paper, remote


def test_typst_sources_are_cleaned(typst_setup, tmp_path: Path, capsys):
    private, paper, remote = typst_setup
    assert run(remote, "--push") == 0
    assert "outputs identical" in capsys.readouterr().out
    files = public_files(remote, tmp_path)
    assert {"report.typ", "web.typ", "body.typ", "meta.typ", "template.typ", "refs.bib", "web/web.typ"} <= set(files)
    assert "draft.typ" not in files and "web/epub.py" not in files
    body = files["body.typ"]
    assert "secret" not in body and "#anote" not in body and "//! Public remark." in body
    assert "Typst: " in git(remote, "log", "-1", "--format=%B")
    assert "Source: https://github.com/balouf/paper-helper (MIT)" not in files["web/web.typ"]  # cleaned too


def test_typst_keep(typst_setup, tmp_path: Path, capsys):
    """A vendored file is published as it is: its license notice and version stay."""
    private, paper, remote = typst_setup
    text = (paper / "publish.toml").read_text(encoding="utf-8")
    (paper / "publish.toml").write_text(text.replace('strip-calls = ["anote"]', 'strip-calls = ["anote"]\nkeep = ["web/*.typ"]'),
                                        encoding="utf-8")
    commit(private)
    assert run(remote, "--push") == 0
    assert "published as they are (typst.keep): web/web.typ" in capsys.readouterr().out
    files = public_files(remote, tmp_path)
    assert files["web/web.typ"] == (paper / "web" / "web.typ").read_text(encoding="utf-8")
    assert "secret" not in files["body.typ"]
    (paper / "publish.toml").write_text(text.replace('strip-calls = ["anote"]', 'strip-calls = ["anote"]\nkeep = ["lib/*.typ"]'),
                                        encoding="utf-8")
    commit(private)
    assert run(remote) == 1
    assert "typst.keep pattern 'lib/*.typ' matches no included file" in capsys.readouterr().err


def test_typst_unread_file_is_refused(typst_setup, capsys):
    private, paper, remote = typst_setup
    text = (paper / "publish.toml").read_text(encoding="utf-8")
    (paper / "publish.toml").write_text(text.replace('exclude = ["draft.typ", ', 'exclude = ['), encoding="utf-8")
    commit(private)
    assert run(remote) == 1
    assert "draft.typ is included but no entry reads it" in capsys.readouterr().err
    (paper / "publish.toml").write_text(text.replace('exclude = ["draft.typ", ', 'exclude = [').replace(
        'strip-calls = ["anote"]', 'strip-calls = ["anote"]\nextra = ["draft.typ"]'), encoding="utf-8")
    commit(private)
    assert run(remote) == 0


def test_typst_reads_a_file_that_is_not_included(typst_setup, capsys):
    private, paper, remote = typst_setup
    text = (paper / "publish.toml").read_text(encoding="utf-8")
    (paper / "publish.toml").write_text(text.replace('"refs.bib", ', ""), encoding="utf-8")
    commit(private)
    assert run(remote) == 1
    assert "Typst reads refs.bib, which is not included" in capsys.readouterr().err


def test_typst_note_that_renders_is_refused(typst_setup, capsys):
    private, paper, remote = typst_setup
    body = paper / "body.typ"
    body.write_text(body.read_text(encoding="utf-8").replace("#let anote(..args) = none", "#let anote(it) = it"),
                    encoding="utf-8")
    commit(private)
    assert run(remote) == 1
    assert "different output" in capsys.readouterr().err


def test_example_config():
    targets = publish.parse_config((REPO / "examples" / "publish.toml").read_text(encoding="utf-8"), "example")
    target = targets["github"]
    assert target.tag_prefix == "my-paper-" and "paper.toml" in target.include
    assert [e.file for e in target.typst.entries] == ["report.typ", "web.typ"]
    assert target.typst.font_paths == ["fonts"] and target.typst.strip_calls == {"anote"}


def test_coloring_config_stays_valid():
    """The publish.toml of coloring, the first client, as it was written for tools/publish.py."""
    text = """
[targets.github]
remote = "https://github.com/balouf/tinto.git"
branch = "main"
include = [".github/", "docs/", "tests/", "tinto/", "pyproject.toml", "uv.lock"]
exclude = []
forbid = ["#anote", "notes/", "publish.toml"]
test = ["uv", "run", "--python", "3.14", "pytest", "-q"]

[[targets.github.generate]]
path = "docs/papers/exact_stabilization_time/report.md"
command = ["uv", "run", "tools/web_to_sphinx.py", "sirocco_2027/web.typ", "{out}",
           "--font-path", "sirocco_2027/fonts", "--title", "Research report"]
"""
    target = publish.parse_config(text, "coloring")["github"]
    assert target.generate[0][0] == "docs/papers/exact_stabilization_time/report.md" and target.typst is None
