"""Notebooks of a paper: stored or executed, stamped with the version they run.

A notebook of `paper.toml` is either

- `stored`: its outputs are the ones the authors saved; the build copies it,
  and refuses a notebook without outputs;
- `ci`: the build executes it in the environment of the paper
  (`uv run --project ROOT --frozen jupyter nbconvert --execute`, so `uv.lock`
  decides every version, and jupyter must be a dependency of the paper). The
  result is cached under a key made of the notebook without its outputs,
  `uv.lock` and the files it declares as `inputs`: an unchanged notebook is not
  run again.

Then a banner cell, tagged `paper-helper-banner`, says where the outputs come
from and which version of the package of `[stamp]` the environment pins; it
replaces the banner of a previous build. `metadata.nbsphinx.execute = "never"`
keeps Sphinx from running the notebook again.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from paper_helper import manifest

BANNER_TAG = "paper-helper-banner"


class NotebookError(Exception):
    """A notebook cannot be built: the message says why."""


def read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise NotebookError(f"cannot read the notebook {path}: {e}") from e


def write(nb: dict, path: Path) -> None:
    """In the layout of nbformat (indent 1, sorted keys), so that the bytes depend on the content only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(nb, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def has_outputs(nb: dict) -> bool:
    return any(cell.get("outputs") for cell in nb.get("cells", []) if cell.get("cell_type") == "code")


def without_outputs(nb: dict) -> dict:
    """The notebook as its author wrote it: no outputs, counts, timings or banner."""
    nb = copy.deepcopy(nb)
    nb["cells"] = [c for c in nb.get("cells", []) if BANNER_TAG not in c.get("metadata", {}).get("tags", [])]
    for cell in nb["cells"]:
        if cell.get("cell_type") == "code":
            cell["outputs"], cell["execution_count"] = [], None
        cell.get("metadata", {}).pop("execution", None)
    nb.get("metadata", {}).pop("nbsphinx", None)
    return nb


def cache_key(nb: dict, lock: Path, inputs: list[Path], timeout: int) -> str:
    h = hashlib.sha256()
    h.update(json.dumps(without_outputs(nb), sort_keys=True, ensure_ascii=False).encode("utf-8"))
    h.update(lock.read_bytes() if lock.is_file() else b"no lock")
    for path in inputs:
        h.update(path.as_posix().encode("utf-8") + b"\0")
        h.update(path.read_bytes())
    h.update(str(timeout).encode())
    return h.hexdigest()[:16]


def banner_text(execute: str, pinned: manifest.Locked | None, package: str | None) -> str:
    version = f"`{package}` {pinned.pinned}" if pinned and package else None
    if execute == "stored":
        text = "Outputs stored by the authors"
        return text + (f"; the environment of the paper pins {version}." if version else ".")
    text = "Outputs computed by the build of this page"
    return text + (f", with {version} as pinned by the environment of the paper." if version else ".")


def stamp(nb: dict, text: str) -> dict:
    """The notebook with its banner (replacing a previous one) and nbsphinx told not to execute it."""
    nb = copy.deepcopy(nb)
    cells = [c for c in nb.get("cells", []) if BANNER_TAG not in c.get("metadata", {}).get("tags", [])]
    banner = {"cell_type": "markdown", "metadata": {"tags": [BANNER_TAG]}, "source": [f"> {text}"]}
    if nb.get("nbformat", 4) > 4 or nb.get("nbformat_minor", 0) >= 5:
        banner["id"] = BANNER_TAG
    # After the title, when the notebook opens with one: nbsphinx takes the first heading as the title.
    first = cells[0] if cells else None
    source = "".join(first.get("source", [])) if first else ""
    at = 1 if first and first.get("cell_type") == "markdown" and source.lstrip().startswith("#") else 0
    nb["cells"] = cells[:at] + [banner] + cells[at:]
    nb.setdefault("metadata", {}).setdefault("nbsphinx", {})["execute"] = "never"
    return nb


def execute(source: Path, out: Path, project: Path, timeout: int) -> None:
    """Run a notebook in the environment of the paper; the result goes to out."""
    if shutil.which("uv") is None:
        raise NotebookError("uv is not on PATH: it runs the notebooks in the environment of the paper")
    command = [
        "uv", "run", "--project", str(project), "--frozen",
        "jupyter", "nbconvert", "--to", "notebook", "--execute",
        f"--ExecutePreprocessor.timeout={timeout}", "--ExecutePreprocessor.record_timing=False",
        "--output-dir", str(out.parent), "--output", out.name, str(source),
    ]
    with tempfile.TemporaryDirectory(prefix="paper-helper-jupyter-") as home:
        # Nothing of the machine's Jupyter: no configuration (a global one may load extensions the
        # paper does not have), and the kernels of the environment first (a user kernel named
        # python3 would run another Python).
        env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"} | {
            "JUPYTER_NO_CONFIG": "1", "JUPYTER_CONFIG_DIR": home, "JUPYTER_DATA_DIR": home,
            "JUPYTER_PREFER_ENV_PATH": "1",
        }
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if done.returncode != 0 or not out.is_file():
        tail = "\n".join(done.stderr.strip().splitlines()[-25:])
        raise NotebookError(f"executing {source} failed (exit code {done.returncode}):\n{tail}")


def build_notebook(spec: manifest.Notebook, root: Path, dest: Path, cache: Path, pinned: manifest.Locked | None,
                   package: str | None) -> str:
    """Write the notebook of the paper into dest, stamped; return where its outputs come from."""
    source = root / spec.path
    nb = read(source)
    origin = "stored"
    if spec.execute == "stored":
        if not has_outputs(nb):
            raise NotebookError(f"{spec.path} is `stored` but has no outputs: run it and save it, or make it `ci`")
    else:
        inputs = [root / p for p in spec.inputs]
        missing = [p for p in spec.inputs if not (root / p).is_file()]
        if missing:
            raise NotebookError(f"{spec.path}: declared inputs not found: {', '.join(missing)}")
        cached = cache / f"{spec.name}-{cache_key(nb, root / 'uv.lock', inputs, spec.timeout)}.ipynb"
        if cached.is_file():
            origin = "cache"
        else:
            execute(source, cached, root, spec.timeout)
            origin = "executed"
        # Earlier executions of this notebook will not be used again: the cache keeps the current one only.
        entry = re.compile(re.escape(spec.name) + r"-[0-9a-f]{16}\.ipynb")
        for stale in cache.iterdir():
            if stale != cached and entry.fullmatch(stale.name):
                stale.unlink()
        nb = read(cached)
    write(stamp(nb, banner_text(spec.execute, pinned, package)), dest / f"{spec.name}.ipynb")
    return origin
