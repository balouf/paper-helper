"""Run Typst: the one place where paper-helper calls the compiler.

Every compilation goes through `compile`, every evaluation through `evaluate`,
so that the options that matter for reproducible outputs (root, font paths,
inputs, creation timestamp, system fonts) are spelled once. The format decides
the experimental features: `html` for HTML, `html,bundle` for a bundle.

Typst prints a warning on every web compilation, because the HTML and bundle
exports are experimental: `Result.report` leaves these lines out.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

FEATURES = {"pdf": None, "png": None, "svg": None, "html": "html", "bundle": "html,bundle"}
# Target of `typst eval` for each format.
TARGETS = {"pdf": "paged", "png": "paged", "svg": "paged", "html": "html", "bundle": "bundle"}
NOISE = ("under active development", "export is experimental")
VERSION = re.compile(r"\d+\.\d+\.\d+")

DIAGNOSTIC = re.compile(r"^(?P<where>.*?):(?P<line>\d+):(?P<col>\d+): (?P<level>warning|error): (?P<message>.*)$")
UNPLACED = re.compile(r"^(?P<level>warning|error): (?P<message>.*)$")


class TypstError(Exception):
    """Typst is missing, has the wrong version, or failed: the message says which."""


@dataclass
class Options:
    """What a compilation depends on besides its entry file."""

    root: Path | str | None = None
    font_paths: list[Path | str] = field(default_factory=list)
    inputs: dict[str, str] = field(default_factory=dict)
    ignore_system_fonts: bool = False
    # UNIX time written in a PDF; with None, Typst reads SOURCE_DATE_EPOCH, or else the clock.
    creation_timestamp: int | None = None

    def arguments(self) -> list[str]:
        out: list[str] = []
        if self.root is not None:
            out += ["--root", str(self.root)]
        for path in self.font_paths:
            out += ["--font-path", str(path)]
        if self.ignore_system_fonts:
            out.append("--ignore-system-fonts")
        if self.creation_timestamp is not None:
            out += ["--creation-timestamp", str(self.creation_timestamp)]
        for key, value in self.inputs.items():
            out += ["--input", f"{key}={value}"]
        return out


@dataclass
class Diagnostic:
    level: str  # "error" or "warning"
    message: str
    where: str = ""  # file, empty for a diagnostic without a position
    line: int = 0
    col: int = 0


@dataclass
class Result:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    diagnostics: list[Diagnostic]

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def report(self) -> str:
        """Standard error without the warnings Typst prints on every web compilation."""
        kept, skip = [], False
        for line in self.stderr.splitlines():
            if line.startswith(("warning:", "error:")):
                skip = any(n in line for n in NOISE)
            if not skip:
                kept.append(line)
        return "\n".join(kept).strip()


def executable() -> str:
    found = shutil.which("typst")
    if found is None:
        raise TypstError("typst is not on PATH")
    return found


def version() -> str:
    """The version of the Typst on PATH, such as "0.15.1"."""
    done = subprocess.run([executable(), "--version"], capture_output=True, text=True, encoding="utf-8")
    m = VERSION.search(done.stdout)
    if done.returncode or m is None:
        raise TypstError(f"cannot read the version of typst: {done.stdout.strip()} {done.stderr.strip()}")
    return m[0]


def require_version(expected: str) -> str:
    """Fail unless the Typst on PATH has this version; return it."""
    found = version()
    if found != expected:
        raise TypstError(f"typst {expected} is required, typst {found} is on PATH")
    return found


def normalize_path(p: str) -> Path:
    """A path printed by Typst, without the `\\\\?\\` prefix Windows may add."""
    return Path(p.removeprefix("\\\\?\\")).resolve()


def parse_diagnostics(stderr: str) -> list[Diagnostic]:
    """Diagnostics of `--diagnostic-format short`, the experimental-export warnings left out."""
    found = []
    for line in stderr.splitlines():
        line = line.strip()
        if m := DIAGNOSTIC.match(line):
            where = m["where"].removeprefix("\\\\?\\")
            found.append(Diagnostic(m["level"], m["message"], where, int(m["line"]), int(m["col"])))
        elif (m := UNPLACED.match(line)) and not any(n in m["message"] for n in NOISE):
            found.append(Diagnostic(m["level"], m["message"]))
    return found


def run(args: list[str]) -> Result:
    command = [executable(), *args]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return Result(command, done.returncode, done.stdout, done.stderr, parse_diagnostics(done.stderr))


def compile(entry: Path | str, out: Path | str, fmt: str = "pdf", options: Options | None = None,
            deps: Path | str | None = None) -> Result:
    """`typst compile` of entry into out (a file, or a folder for a bundle). Failure is in the result."""
    if fmt not in FEATURES:
        raise TypstError(f"unknown format {fmt!r} (known: {sorted(FEATURES)})")
    args = ["compile", "--format", fmt, "--diagnostic-format", "short"]
    if FEATURES[fmt]:
        args += ["--features", FEATURES[fmt]]
    args += (options or Options()).arguments()
    if deps is not None:
        args += ["--deps", str(deps), "--deps-format", "json"]
    return run([*args, str(entry), str(out)])


def evaluate(expression: str, entry: Path | str, fmt: str = "html", options: Options | None = None):
    """`typst eval` of a Typst expression in the context of entry; returns its value (JSON)."""
    if fmt not in TARGETS:
        raise TypstError(f"unknown format {fmt!r} (known: {sorted(TARGETS)})")
    args = ["eval", "--target", TARGETS[fmt], "--in", str(entry), "--diagnostic-format", "short"]
    if FEATURES[fmt]:
        args += ["--features", FEATURES[fmt]]
    args += (options or Options()).arguments()
    done = run([*args, expression])
    if not done.ok:
        raise TypstError(f"typst eval in {entry} failed:\n{done.report}")
    return json.loads(done.stdout)


def read_deps(path: Path | str) -> list[Path]:
    """The files a compilation read, from its `--deps` JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [normalize_path(p) for p in data["inputs"]]
