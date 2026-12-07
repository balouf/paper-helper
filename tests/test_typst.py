"""Tests of paper_helper/typst.py, the one place where Typst is called.

    uv run pytest -q tests/test_typst.py

Needs `typst` on PATH.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from paper_helper import typst

REPO = Path(__file__).resolve().parent.parent
ARTICLE = REPO / "examples" / "article"


def test_version():
    found = typst.version()
    assert typst.VERSION.fullmatch(found)
    assert typst.require_version(found) == found
    with pytest.raises(typst.TypstError, match="typst 0.0.1 is required"):
        typst.require_version("0.0.1")


def test_options_arguments():
    options = typst.Options(root="r", font_paths=["f1", Path("f2")], inputs={"lang": "fr", "x": "a=b"},
                            ignore_system_fonts=True, creation_timestamp=0)
    assert options.arguments() == ["--root", "r", "--font-path", "f1", "--font-path", "f2", "--ignore-system-fonts",
                                   "--creation-timestamp", "0", "--input", "lang=fr", "--input", "x=a=b"]
    assert typst.Options().arguments() == []


def test_parse_diagnostics():
    stderr = (
        "warning: html export is under active development and incomplete\n"
        "warning: bundle export is experimental\n"
        "\\\\?\\C:\\paper\\body.typ:12:3: warning: box was ignored during HTML export\n"
        "body.typ:4:1: error: unknown variable: x\n"
        "error: file not found (searched at C:\\nope.typ)\n"
    )
    found = typst.parse_diagnostics(stderr)
    assert [(d.level, d.where, d.line, d.col) for d in found] == [
        ("warning", "C:\\paper\\body.typ", 12, 3), ("error", "body.typ", 4, 1), ("error", "", 0, 0)]
    assert found[0].message == "box was ignored during HTML export"


def test_compile_html_and_pdf(tmp_path: Path):
    done = typst.compile(ARTICLE / "web.typ", tmp_path / "a.html", "html", typst.Options(root=ARTICLE))
    assert done.ok and done.diagnostics == [] and done.report == ""
    assert "--features" in done.command and "html" in done.command
    assert (tmp_path / "a.html").read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    deps = tmp_path / "deps.json"
    done = typst.compile(ARTICLE / "report.typ", tmp_path / "a.pdf", options=typst.Options(root=ARTICLE), deps=deps)
    assert done.ok and "--features" not in done.command
    read = {p.relative_to(ARTICLE.resolve()).as_posix() for p in typst.read_deps(deps) if p.is_relative_to(ARTICLE.resolve())}
    assert {"report.typ", "body.typ", "refs.bib"} <= read and "web.typ" not in read


def test_compile_failure(tmp_path: Path):
    entry = tmp_path / "bad.typ"
    entry.write_text("#unknown-function()\n", encoding="utf-8")
    done = typst.compile(entry, tmp_path / "bad.pdf")
    assert not done.ok
    assert done.diagnostics[0].level == "error" and done.diagnostics[0].line == 1
    assert "unknown variable" in done.report
    with pytest.raises(typst.TypstError, match="unknown format"):
        typst.compile(entry, tmp_path / "x", "docx")


def test_pdf_is_reproducible_with_a_timestamp(tmp_path: Path):
    def pdf(name: str, timestamp: int) -> bytes:
        out = tmp_path / name
        options = typst.Options(root=ARTICLE, creation_timestamp=timestamp, ignore_system_fonts=True)
        assert typst.compile(ARTICLE / "report.typ", out, options=options).ok
        return out.read_bytes()

    assert pdf("a.pdf", 1700000000) == pdf("b.pdf", 1700000000) != pdf("c.pdf", 1800000000)


def test_evaluate(tmp_path: Path):
    assert typst.evaluate("query(heading).len()", ARTICLE / "web.typ", "html", typst.Options(root=ARTICLE)) == 3
    assert typst.evaluate("sys.inputs.at(\"k\", default: \"none\")", ARTICLE / "report.typ", "pdf",
                          typst.Options(root=ARTICLE, inputs={"k": "v"})) == "v"
    with pytest.raises(typst.TypstError, match="typst eval"):
        typst.evaluate("1 +", ARTICLE / "report.typ", "pdf")
