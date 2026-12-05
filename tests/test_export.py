"""Tests of tools/export.py: the comment lexer, and an export from a scratch repository.

    uv run --with pytest pytest -q tests/test_export.py

Needs `typst` and `git` on PATH.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("export", REPO / "tools" / "export.py")
export = importlib.util.module_from_spec(spec)
sys.modules["export"] = export
spec.loader.exec_module(export)

clean = export.clean_typst

# (source, cleaned): what is a comment and what is not.
CASES = {
    "line comment": ("a // gone\nb\n", "a\nb\n"),
    "comment line, no paragraph break": ("one\n// gone\ntwo\n", "one\ntwo\n"),
    "paragraph break kept": ("one\n\n// gone\n\ntwo\n", "one\n\ntwo\n"),
    "nested block comment": ("a /* x /* y */ z */ b\n", "a  b\n"),
    "block comment over lines": ("a /* x\ny */ b\n// c\nd\n", "a\n b\nd\n"),
    "bare URL": ("See https://example.org//path // gone\n", "See https://example.org//path\n"),
    "URL in brackets": ("(https://a.org/x_(y)//z) // gone\n", "(https://a.org/x_(y)//z)\n"),
    "quote of markup is no string": ('He said "hi // gone\n', 'He said "hi\n'),
    "string of code": ('#let x = "a // b" // gone\n', '#let x = "a // b"\n'),
    "string in a call": ('#link("https://x.org/a//b")[site] // gone\n', '#link("https://x.org/a//b")[site]\n'),
    "escaped slashes": ("a \\/\\/ b\n", "a \\/\\/ b\n"),
    "inline raw": ("`a // b` // gone\n", "`a // b`\n"),
    "raw block": ("```py\nx = 1  # // kept\n\n\n```\n", "```py\nx = 1  # // kept\n\n\n```\n"),
    "math": ('$ a // gone\n b $ and $ "x // kept" $\n', '$ a\n b $ and $ "x // kept" $\n'),
    "content block in code": ('#let f(x) = [t // gone\n  #"s // kept"]\n', '#let f(x) = [t\n  #"s // kept"]\n'),
    "code block": ("#show heading: it => { it.body /* gone */ }\nnext\n", "#show heading: it => { it.body  }\nnext\n"),
    "if and else": ('#if x [a] else { "b // kept" } "q // gone\n', '#if x [a] else { "b // kept" } "q\n'),
    "if over lines": ('#if x {\n  "s // kept" // gone\n} else if y [\n  t // gone\n]\nafter\n',
                      '#if x {\n  "s // kept"\n} else if y [\n  t\n]\nafter\n'),
    "for": ('#for (k, v) in d.pairs() [#k: "#v" // gone\n]\n', '#for (k, v) in d.pairs() [#k: "#v"\n]\n'),
    "let inside a content block": ('#figure([#let y = 1] + "q // kept")\n', '#figure([#let y = 1] + "q // kept")\n'),
    "public comments": ("//! how to compile\n/*! kept */ x // gone\n", "//! how to compile\n/*! kept */ x\n"),
    "blank lines reduced": ("a\n\n\n\nb\n", "a\n\nb\n"),
    "trailing spaces": ("a   \nb\t\n", "a\nb\n"),
    "CRLF": ("one\r\n// gone\r\ntwo // gone\r\n", "one\r\ntwo\r\n"),
}


@pytest.mark.parametrize("name", CASES)
def test_clean(name: str):
    source, expected = CASES[name]
    assert clean(source)[0] == expected


def test_strip_calls():
    source = "Text #anote[note] more.\n#anote[alone]\nend #anote(side: left)[x]#anote[y].\n"
    text, stats = clean(source, {"anote"})
    assert text == "Text  more.\nend .\n"
    assert stats["calls"] == 4


def test_idempotent_on_layer():
    """The web layer is a long piece of code: cleaning it twice changes nothing more."""
    once = clean((REPO / "lib" / "web.typ").read_text(encoding="utf-8"))[0]
    assert clean(once) == (once, {"comments": 0, "calls": 0, "public-comments": 0})


def compile_bytes(entry: Path, root: Path, fmt: str, out: Path) -> bytes:
    cmd = ["typst", "compile", "--root", str(root), "--format", fmt]
    if fmt == "html":
        cmd += ["--features", "html"]
    done = subprocess.run([*cmd, str(entry), str(out)], capture_output=True, text=True, encoding="utf-8",
                          env={**__import__("os").environ, "SOURCE_DATE_EPOCH": "0"})
    assert done.returncode == 0, done.stderr
    return out.read_bytes()


@pytest.mark.parametrize("example, entries", [
    ("article", [("main.typ", "pdf"), ("web.typ", "html")]),
    ("torture", [("main.typ", "pdf"), ("web.typ", "html")]),
])
def test_cleaned_examples_build_the_same(example: str, entries, tmp_path: Path):
    """Removing the comments of a whole project changes no byte of its editions."""
    a, b = tmp_path / "a", tmp_path / "b"
    for folder in ("examples", "lib"):  # the torture test reads lib/ directly
        shutil.copytree(REPO / folder, a / folder)
    shutil.copytree(a, b)
    removed = 0
    for f in b.rglob("*.typ"):
        text, stats = clean(f.read_text(encoding="utf-8"))
        f.write_bytes(text.encode("utf-8"))
        removed += stats["comments"]
    assert removed > 0
    for file, fmt in entries:
        out_a = compile_bytes(a / "examples" / example / file, a, fmt, tmp_path / f"a.{fmt}")
        out_b = compile_bytes(b / "examples" / example / file, b, fmt, tmp_path / f"b.{fmt}")
        assert out_a == out_b, f"{example}/{file} ({fmt})"


# -- an export from a scratch repository --------------------------------------

def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=cwd, check=True,
                   capture_output=True)


@pytest.fixture
def private(tmp_path: Path) -> Path:
    """A private repository holding the article example, a note file and an export.toml."""
    repo = tmp_path / "private"
    paper = repo / "paper"
    shutil.copytree(REPO / "examples" / "article", paper)
    (paper / "notes.md").write_text("Reviewer 2 is wrong.\n", encoding="utf-8")
    body = paper / "body.typ"
    # A margin note must render nothing for the invariance to hold.
    body.write_text("#let anote(..args) = none\n" + body.read_text(encoding="utf-8")
                    + "\n// a private remark\n#anote[to check]\n", encoding="utf-8")
    (paper / "export.toml").write_text(
        'slug = "article"\nsource-name = "article-private"\ntarget = "../../public/src"\n'
        'strip-calls = ["anote"]\nforbid = ["reviewer", "private remark"]\n'
        '[[entry]]\nfile = "main.typ"\nformat = "pdf"\n'
        '[[entry]]\nfile = "web.typ"\nformat = "html"\n',
        encoding="utf-8",
    )
    (tmp_path / "public").mkdir()
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "paper")
    return paper


def test_export_end_to_end(private: Path, capsys):
    cfg = private / "export.toml"
    target = private.parent.parent / "public" / "src"
    assert export.main([str(cfg)]) == 0
    files = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    assert "notes.md" not in files and "export.toml" not in files  # not read by Typst
    assert {"main.typ", "web.typ", "body.typ", "refs.bib", "PROVENANCE.toml", "web/web.typ", "web/web.css"} <= set(files)
    assert "web/epub.py" not in files  # Typst does not read it
    for f in target.rglob("*.typ"):
        text = f.read_text(encoding="utf-8")
        assert "private remark" not in text and "#anote[" not in text
        assert export.Lexer(text).run().comments == []
    prov = (target / "PROVENANCE.toml").read_text(encoding="utf-8")
    assert 'source = "article-private"' in prov and "revision = " in prov
    # A second export changes nothing.
    capsys.readouterr()
    assert export.main([str(cfg)]) == 0
    assert "no change" in capsys.readouterr().out


def test_export_refuses_public_edits(private: Path, capsys):
    cfg = private / "export.toml"
    target = private.parent.parent / "public" / "src"
    assert export.main([str(cfg)]) == 0
    (target / "body.typ").write_text("edited on the public side\n", encoding="utf-8")
    assert export.main([str(cfg)]) == 1
    assert "modified: body.typ" in capsys.readouterr().err
    assert export.main([str(cfg), "--force"]) == 0
    assert (target / "body.typ").read_text(encoding="utf-8") != "edited on the public side\n"


def test_export_refuses_forbidden_strings(private: Path, capsys):
    body = private / "body.typ"
    body.write_text(body.read_text(encoding="utf-8") + "\nAs Reviewer 2 asked.\n", encoding="utf-8")
    git(private.parent, "commit", "-q", "-am", "leak")
    assert export.main([str(private / "export.toml")]) == 1
    assert "'reviewer'" in capsys.readouterr().err


def test_export_refuses_uncommitted_changes(private: Path, capsys):
    (private / "body.typ").write_text("draft\n", encoding="utf-8")
    assert export.main([str(private / "export.toml")]) == 1
    assert "uncommitted" in capsys.readouterr().err
    assert export.main([str(private / "export.toml"), "--rev", "HEAD", "--dry-run"]) == 0


def test_export_refuses_a_call_that_renders(private: Path, capsys):
    """A stripped call that shows something breaks the invariance."""
    f = private / "body.typ"
    f.write_text(f.read_text(encoding="utf-8").replace("#let anote(..args) = none", "#let anote(body) = body"),
                 encoding="utf-8")
    git(private.parent, "commit", "-q", "-am", "visible notes")
    assert export.main([str(private / "export.toml")]) == 1
    assert "different output" in capsys.readouterr().err
