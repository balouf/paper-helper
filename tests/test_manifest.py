"""Tests of paper_helper/manifest.py: paper.toml, papers.toml, uv.lock.

    uv run pytest -q tests/test_manifest.py
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from paper_helper import manifest
from paper_helper.manifest import ManifestError, load_hub, load_paper, parse_hub, parse_paper

REPO = Path(__file__).resolve().parent.parent
EXAMPLES = REPO / "examples"

MINIMAL = {
    "schema": 1,
    "paper": {"slug": "p", "title": "T", "authors": [{"name": "A"}], "year": 2026},
    "pdf": [{"file": "paper.pdf", "sha256": "0" * 64}],
}


def with_(**tables) -> dict:
    """MINIMAL with some tables replaced or added."""
    return {**MINIMAL, **{k.replace("_", "-"): v for k, v in tables.items()}}


def problems(raw: dict, **kw) -> str:
    with pytest.raises(ManifestError) as e:
        parse_paper(raw, **kw)
    return str(e.value)


# -- the examples of the contract ------------------------------------------------


def test_example_paper():
    p = load_paper(EXAMPLES / "paper.toml")
    assert (p.slug, p.year, p.langs) == ("my-paper", 2026, ("en",))
    assert [a.orcid for a in p.authors] == ["0000-0002-1825-0097", None]
    assert set(p.ids) == {"hal", "arxiv", "doi", "swh"}
    assert p.canonical.endswith("/papers/my-paper/")
    assert p.typst == manifest.Typst(version="0.15.1", font_paths=("fonts",), layer="web")
    assert p.pdfs == (manifest.Pdf(name="report.pdf", label="PDF", entry="report.typ"),)
    assert p.web == manifest.Web(entry="web.typ", format="html", title="Web edition", check=True)
    assert [(n.name, n.execute, n.timeout, n.inputs) for n in p.notebooks] == [
        ("figures", "ci", 600, ("data/measures.csv",)),
        ("long_simulations", "stored", 600, ()),
    ]
    assert p.stamp == "my-package" and p.build is None and p.root == EXAMPLES


def test_example_hub():
    hub = load_hub(EXAMPLES / "papers.toml")
    assert [(p.slug, p.repo, p.tag, p.mode) for p in hub.papers] == [
        ("my-paper", "example/paper-my-paper", "v2", "build"),
        ("older-paper", "example/paper-older-paper", "v1", "bundle"),
    ]


def test_contract_hub_example():
    """The papers.toml of the plan, as written there."""
    raw = tomllib.loads('schema = 1\n[[papers]]\nslug = "vampires"\nrepo = "balouf/paper-vampires"\n'
                        'tag  = "v1"\nmode = "build"            # "build" | "bundle"\n')
    assert parse_hub(raw).papers == (manifest.HubPaper("vampires", "balouf/paper-vampires", "v1", "build"),)


def test_latex_paper():
    """No Typst: a stored PDF, notebooks, nothing to compile."""
    p = parse_paper(with_(notebooks=[{"path": "numerics/candy.ipynb", "execute": "stored"}]))
    assert p.typst is None and p.web is None and p.pdfs[0].stored and p.pdfs[0].name == "paper.pdf"


def test_a_single_notebook_may_be_named_notebooks():
    """The name is the one of the page that lists several notebooks: a paper with one has no such page."""
    p = parse_paper(with_(notebooks=[{"path": "notebooks.ipynb", "execute": "stored"}]))
    assert [n.name for n in p.notebooks] == ["notebooks"]


def test_multi_page_and_defaults():
    raw = with_(typst={"version": "0.15.1"}, pdf=[{"entry": "report.typ"}, {"entry": "slides.typ", "label": "Slides"}],
                web={"entry": "web.typ", "format": "bundle", "check": "strict"})
    p = parse_paper(raw)
    assert p.typst.layer == "web" and p.typst.font_paths == ()
    assert [(x.name, x.label) for x in p.pdfs] == [("report.pdf", "PDF"), ("slides.pdf", "Slides")]
    assert p.web.format == "bundle" and p.web.check == "strict"


def test_bundle_build_table():
    build = {"bundle-format": 1, "repo": "balouf/paper-vampires", "sha": "a" * 40, "tool": "0.6.0",
             "typst": "0.15.1", "layer": "0.5.0", "stamp": "0.4.0", "pages": ["index", "report", "realist_vampires"]}
    p = parse_paper(with_(build=build), bundle=True)
    assert p.build.pages == ("index", "report", "realist_vampires") and p.build.stamp == "0.4.0"
    assert "unknown key `build`" in problems(with_(build=build))  # only in a bundle
    assert "`build` is required" in problems(MINIMAL, bundle=True)
    assert "bundle-format: 2 is not supported" in problems(with_(build={**build, "bundle-format": 2}), bundle=True)
    # The build writes this table: a fact that a later version records does not stop this one.
    later = parse_paper(with_(build={**build, "lipics": "1.0.0", "fact-of-a-later-version": 3}), bundle=True)
    assert later.build.lipics == "1.0.0" and p.build.lipics is None
    assert "[build].repo: must be a string" in problems(with_(build={**build, "repo": 3}), bundle=True)


# -- what is refused ---------------------------------------------------------------


def test_every_problem_is_reported_at_once():
    raw = with_(paper={"slug": "Bad Slug", "title": 3, "authors": [], "year": True, "colour": "red"})
    text = problems(raw)
    for expected in ["unknown key `colour`", "[paper].slug: 'Bad Slug' is not valid", "[paper].title: must be a string",
                     "[paper].year: must be an integer, not a boolean", "must list at least one author"]:
        assert expected in text, text


@pytest.mark.parametrize("raw, expected", [
    ({k: v for k, v in MINIMAL.items() if k != "schema"}, "`schema = 1` is required"),
    (with_(schema=2), "schema: 2 is not supported"),
    (with_(extra=1), "unknown key `extra`"),
    (with_(paper={**MINIMAL["paper"], "langs": ["en", "fr"]}), "several languages are not supported yet"),
    (with_(paper={**MINIMAL["paper"], "authors": [{"name": "A", "orcid": "1234"}]}), "orcid: '1234' is not valid"),
    (with_(ids={"hal": "05702926"}), "[ids].hal"),
    (with_(ids={"isbn": "x"}), "unknown key `isbn`"),
    (with_(hub={"canonical": "http://x.org/papers/p"}), "must be an https:// URL ending with /"),
    (with_(pdf=[]), "at least one PDF is required"),
    (with_(pdf=[{"entry": "report.typ"}]), "a Typst entry needs a [typst] table"),
    (with_(pdf=[{"file": "paper.pdf"}]), "a stored `file` needs its `sha256`"),
    (with_(pdf=[{"file": "paper.pdf", "sha256": "xyz"}]), "sha256: 'xyz' is not valid"),
    (with_(typst={"version": "0.15.1"}, pdf=[{"entry": "r.typ", "sha256": "0" * 64}]), "only for a stored `file`"),
    (with_(pdf=[{"file": "a.pdf", "sha256": "0" * 64}, {"file": "b/a.pdf", "sha256": "1" * 64}]), "already the name"),
    (with_(pdf=[{"file": "a.pdf", "sha256": "0" * 64, "name": "a.html"}]), "must be a file name ending with .pdf"),
    (with_(pdf=[{"file": "../a.pdf", "sha256": "0" * 64}]), "must be a relative path inside the repository"),
    (with_(pdf=[{"file": "C:/a.pdf", "sha256": "0" * 64}]), "must be a relative path inside the repository"),
    (with_(pdf=[{"file": "a\\b.pdf", "sha256": "0" * 64}]), "must be a relative path inside the repository"),
    (with_(web={"entry": "web.typ"}), "a web edition needs a [typst] table"),
    (with_(typst={"version": "0.15"}, web={"entry": "web.typ"}), "[typst].version: '0.15' is not valid"),
    (with_(typst={"version": "0.15.1"}), "no Typst entry to compile"),
    (with_(typst={"version": "0.15.1"}, web={"entry": "web.typ", "format": "pdf"}), "'pdf' is not one of html, bundle"),
    (with_(typst={"version": "0.15.1"}, web={"entry": "web.html"}), "must end with .typ"),
    (with_(notebooks=[{"path": "a.ipynb"}]), "`execute` is required"),
    (with_(notebooks=[{"path": "a.py", "execute": "ci"}]), "must end with .ipynb"),
    (with_(notebooks=[{"path": "a.ipynb", "execute": "ci", "timeout": 0}]), "must be a positive number of seconds"),
    (with_(notebooks=[{"path": "report.ipynb", "execute": "ci"}]), "may not be named 'report'"),
    (with_(notebooks=[{"path": "a/x.ipynb", "execute": "ci"}, {"path": "b/x.ipynb", "execute": "ci"}]),
     "already named 'x'"),
    (with_(notebooks=[{"path": "notebooks.ipynb", "execute": "ci"}, {"path": "x.ipynb", "execute": "ci"}]),
     "may not be named 'notebooks' when there are several"),
    (with_(notebooks={"path": "a.ipynb"}), "must be an array of tables"),
    (with_(stamp={}), "`package` is required"),
])
def test_refused(raw: dict, expected: str):
    assert expected in problems(raw)


@pytest.mark.parametrize("papers, expected", [
    ([{"slug": "a", "repo": "o/r", "tag": "v1", "mode": "zip"}], "'zip' is not one of build, bundle"),
    ([{"slug": "a", "repo": "https://github.com/o/r", "tag": "v1"}], "repo: 'https://github.com/o/r' is not valid"),
    ([{"slug": "a", "repo": "o/r"}], "`tag` is required"),
    ([{"slug": "a", "repo": "o/r", "tag": " "}], "must not be empty"),
    ([{"slug": "a", "repo": "o/r", "tag": "v1"}, {"slug": "a", "repo": "o/s", "tag": "v1"}], "'a' is listed twice"),
    ([{"slug": "a", "repo": "o/r", "tag": "v1", "ref": "main"}], "unknown key `ref`"),
])
def test_hub_refused(papers: list, expected: str):
    with pytest.raises(ManifestError) as e:
        parse_hub({"schema": 1, "papers": papers})
    assert expected in str(e.value)


def test_unreadable_files(tmp_path: Path):
    with pytest.raises(ManifestError, match="cannot read"):
        load_paper(tmp_path / "paper.toml")
    (tmp_path / "paper.toml").write_text("schema = \n", encoding="utf-8")
    with pytest.raises(ManifestError, match="not valid TOML"):
        load_paper(tmp_path / "paper.toml")


# -- uv.lock ----------------------------------------------------------------------

LOCK = """version = 1
revision = 5
requires-python = ">=3.12"

[[package]]
name = "paper-vampires"
version = "0"
source = { virtual = "." }

[[package]]
name = "stochastic-matching"
version = "0.4.0"
source = { git = "https://github.com/balouf/stochastic_matching?rev=v0.4.0#3824b221941f442a66771c1827844d1503008978" }

[[package]]
name = "Tomli"
version = "2.2.1"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "mylib"
version = "1.0"
source = { editable = "../mylib" }
"""


def test_lock(tmp_path: Path):
    lock = tmp_path / "uv.lock"
    lock.write_text(LOCK, encoding="utf-8")
    sm = manifest.locked(lock, "stochastic_matching")  # names compare normalized
    assert (sm.version, sm.source, sm.commit) == ("0.4.0", "git", "3824b221941f442a66771c1827844d1503008978")
    assert sm.location == "https://github.com/balouf/stochastic_matching?rev=v0.4.0"
    assert sm.pinned == "0.4.0 (3824b22)" and not sm.local
    assert manifest.locked(lock, "tomli").pinned == "2.2.1"
    assert sorted(p.name for p in manifest.lock_entries(lock) if p.local) == ["mylib", "paper-vampires"]
    with pytest.raises(ManifestError, match="'numpy' is not locked"):
        manifest.locked(lock, "numpy")
    lock.write_text(LOCK.replace("version = 1\n", "version = 2\n", 1), encoding="utf-8")
    with pytest.raises(ManifestError, match="lock file version 2"):
        manifest.read_lock(lock)


def test_lock_with_a_forked_resolution(tmp_path: Path):
    """One version per Python version: the banner cannot name one."""
    lock = tmp_path / "uv.lock"
    lock.write_text(LOCK + '\n[[package]]\nname = "tomli"\nversion = "2.0.0"\nsource = { registry = "x" }\n',
                    encoding="utf-8")
    assert [p.version for p in manifest.read_lock(lock)["tomli"]] == ["2.2.1", "2.0.0"]
    with pytest.raises(ManifestError, match=r"several versions of tomli \(2.0.0, 2.2.1\)"):
        manifest.locked(lock, "tomli")


def test_lock_of_this_repository():
    """A real uv.lock: the project itself is editable, its dependencies come from PyPI."""
    packages = manifest.read_lock(REPO / "uv.lock")
    assert packages["paper-helper"][0].source == "editable"
    assert all(p.source == "registry" for p in manifest.lock_entries(REPO / "uv.lock") if p.name != "paper-helper")


# -- command line -----------------------------------------------------------------


def test_command(capsys):
    assert manifest.main([str(EXAMPLES / "paper.toml")]) == 0
    assert "report.pdf: compiled from report.typ" in capsys.readouterr().out
    assert manifest.main([str(EXAMPLES / "papers.toml"), "--json"]) == 0
    assert '"slug": "older-paper"' in capsys.readouterr().out
    assert manifest.main([str(EXAMPLES / "export.toml")]) == 1
    assert "unknown key `slug`" in capsys.readouterr().err


def test_github_output(tmp_path: Path, monkeypatch, capsys):
    out = tmp_path / "github_output"
    out.write_text("earlier=1\n", encoding="utf-8")
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert manifest.main([str(EXAMPLES / "article" / "paper.toml"), "--github-output"]) == 0
    expected = "slug=article\ntypst=0.15.1\nnotebooks=true\nci-notebooks=false\n"
    assert out.read_text(encoding="utf-8") == "earlier=1\n" + expected  # appended
    assert capsys.readouterr().out == expected
    assert manifest.main([str(EXAMPLES / "papers.toml"), "--github-output"]) == 1
    assert "--github-output reads a paper.toml" in capsys.readouterr().err
