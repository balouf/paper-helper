"""The `paper-helper` command: dispatch, and tools that work from any folder.

    uv run pytest -q tests/test_cli.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

import paper_helper

REPO = Path(__file__).resolve().parent.parent
CLI = [sys.executable, "-m", "paper_helper"]


def run(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    env = os.environ | {"PYTHONIOENCODING": "utf-8"}  # before Python 3.15, Windows writes in its code page
    return subprocess.run([*CLI, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=env)


def test_version(tmp_path: Path):
    pyproject = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    assert paper_helper.__version__ == pyproject["project"]["version"]
    done = run("--version", cwd=tmp_path)
    assert done.stdout.strip() == f"paper-helper {paper_helper.__version__}"


def test_usage_and_unknown_command(tmp_path: Path):
    done = run(cwd=tmp_path)
    assert done.returncode == 2 and "commands:" in done.stdout and "check" in done.stdout
    done = run("nonsense", cwd=tmp_path)
    assert done.returncode == 2 and "unknown command 'nonsense'" in done.stderr
    done = run("check", "--help", cwd=tmp_path)
    assert done.returncode == 0 and done.stdout.startswith("usage: paper-helper check")


def test_check_from_another_folder(tmp_path: Path):
    done = run("check", str(REPO / "examples" / "article" / "web.typ"), cwd=tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "=> ok" in done.stdout


def test_sync_vendors_the_installed_layer(tmp_path: Path):
    dest = tmp_path / "web"
    done = run("sync", str(dest), cwd=tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert sorted(p.name for p in dest.iterdir()) == ["web-content.css", "web.css", "web.typ"]
    assert (dest / "web.typ").read_bytes() == (REPO / "paper_helper" / "layer" / "web.typ").read_bytes()
    assert run("sync", "--check", str(dest), cwd=tmp_path).returncode == 0
    (dest / "web.css").write_text("/* edited */\n", encoding="utf-8")
    done = run("sync", "--check", str(dest), cwd=tmp_path)
    assert done.returncode == 1 and "out of date" in done.stdout
    done = run("sync", "--js", str(dest), cwd=tmp_path)
    assert (dest / "web.js").is_file() and run("sync", "--check", str(dest), cwd=tmp_path).returncode == 0


def test_clean(tmp_path: Path):
    source = tmp_path / "a.typ"
    source.write_text("one // gone\n#anote[x]two\n", encoding="utf-8")
    done = run("clean", str(source), "--strip-call", "anote", cwd=tmp_path)
    assert done.returncode == 0
    assert done.stdout == "one\ntwo\n"
    assert '"comments": 1' in done.stderr and '"calls": 1' in done.stderr


def test_epub_is_the_layer_script(tmp_path: Path):
    # Under `python -m`, Python 3.14 names the program after the module whatever sys.argv says.
    done = run("epub", "--help", cwd=tmp_path)
    assert done.returncode == 0 and "-o OUTPUT" in done.stdout and "--cover" in done.stdout
