"""Export the public Typst sources of a paper from a private repository.

    paper-helper export [CONFIG] [--rev REV] [--dry-run] [--force]
    paper-helper clean FILE.typ [--strip-call NAME]   # print FILE, cleaned

A paper is written in a private repository: comments, margin notes, drafts,
other venues. Its public sources are the files the compiler reads to build its
editions, without the comments. This script derives them from a commit and
writes them into a folder of another repository (the public one), where they
are reviewed and committed by hand. CONFIG (default `export.toml`) says what to
build and where to write; see `examples/export.toml` in the repository of
paper-helper.

1. the files come from a commit (`git archive`), never from the working tree;
   with no --rev, the folder must have no uncommitted change;
2. the files are those Typst reads (`typst compile --deps`) to build each entry,
   plus the `extra` patterns: notes, drafts and variants stay out by
   construction, and so do the fonts of `font-paths`;
3. comments are removed from the .typ files, except the public ones, written
   `//!` or `/*! */`; so are the calls of the functions listed in `strip-calls`
   (margin notes, which must render nothing in the exported editions). The
   files of `keep` (vendored code, such as the web layer) are left as they are;
4. invariance: each entry is compiled from the original and from the cleaned
   files, and the outputs must be byte-identical. A cleaning bug stops the
   export here;
5. no string of `forbid` (ignoring case) may appear in an exported path or file;
6. the target folder must hold exactly what the previous export wrote (its
   PROVENANCE.toml lists the hashes): a fix made on the public side is ported
   back to the private sources first, or overwritten with --force;
7. the target folder is replaced and PROVENANCE.toml written. Nothing is
   committed.

Only the standard library is used; `git` and `typst` must be on PATH.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from paper_helper import typst

TOOL = "paper-helper export 1"
PROVENANCE = "PROVENANCE.toml"
FORMATS = {"pdf", "html", "bundle"}  # a bundle is a folder: one page per `page(...)` of the entry
CONFIG_KEYS = {"slug", "source-name", "root", "target", "font-paths", "extra", "strip-calls", "forbid", "inputs", "entry",
               "keep"}
ENTRY_KEYS = {"file", "format", "inputs"}


class ExportError(Exception):
    """A check failed: the message says which and what to do."""


# --------------------------------------------------------------------------
# Cleaning: a lexer that knows where Typst comments are.
# --------------------------------------------------------------------------

IDENT = re.compile(r"[^\W\d][\w-]*")
URL_START = re.compile(r"https?://")
URL_CHARS = set("!#$%&*+,-./:;=?@_~'")
STATEMENTS = {"let", "set", "show", "import", "include", "return"}
LITERALS = {"none", "auto", "true", "false", "break", "continue"}


@dataclass
class Scan:
    """What the lexer found in a source: spans to remove, spans to protect."""

    comments: list[tuple[int, int]] = field(default_factory=list)
    calls: list[tuple[int, int]] = field(default_factory=list)
    protected: list[tuple[int, int]] = field(default_factory=list)  # strings and raw text
    kept: list[int] = field(default_factory=list)  # offsets of public comments (//! and /*!)


class Lexer:
    """Find the comments of a Typst source.

    Comments exist in markup, code and math, so the difficulty is to know what
    is *not* a comment: `//` inside a string, raw text, a bare URL of markup, or
    after a backslash. Strings exist in code and math only (in markup `"` is a
    quote), so the lexer follows the modes: markup, embedded code after `#`
    (one expression, or a statement up to the end of the line), code blocks,
    content blocks and equations. It follows Typst's own lexer where it matters
    for comments; the invariance check of the export catches the rest.
    """

    def __init__(self, text: str, strip_calls: set[str] | frozenset[str] = frozenset()):
        self.s = text
        self.n = len(text)
        self.strip_calls = set(strip_calls)
        self.scan = Scan()

    def run(self) -> Scan:
        self.markup(0, nested=False)
        return self.scan

    # -- tokens shared by all modes ------------------------------------------

    def comment(self, i: int) -> int | None:
        """If a comment starts at i, record it and return its end."""
        s = self.s
        if s.startswith("//", i):
            j = i + 2
            while j < self.n and s[j] != "\n":
                j += 1
            if s.startswith("//!", i):
                self.scan.kept.append(i)
            else:
                self.scan.comments.append((i, j))
            return j
        if s.startswith("/*", i):
            depth, j = 1, i + 2
            while j < self.n and depth:
                if s.startswith("/*", j):
                    depth, j = depth + 1, j + 2
                elif s.startswith("*/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            if s.startswith("/*!", i):
                self.scan.kept.append(i)
            else:
                self.scan.comments.append((i, j))
            return j
        return None

    def raw(self, i: int) -> int:
        """Raw text between backticks: one, or three and more (a block)."""
        s, k = self.s, 0
        while i + k < self.n and s[i + k] == "`":
            k += 1
        if k == 2:  # empty raw text
            end = i + 2
        else:
            j = s.find("`" * k, i + k)
            end = self.n if j < 0 else j + k
        self.scan.protected.append((i, end))
        return end

    def string(self, i: int) -> int:
        s, j = self.s, i + 1
        while j < self.n:
            if s[j] == "\\":
                j += 2
            elif s[j] == '"':
                j += 1
                break
            else:
                j += 1
        end = min(j, self.n)
        self.scan.protected.append((i, end))
        return end

    # -- markup ---------------------------------------------------------------

    def markup(self, i: int, nested: bool) -> int:
        """Markup up to the end, or up to the `]` that closes a content block."""
        s, depth = self.s, 0
        while i < self.n:
            c = s[i]
            if c == "\\":
                i += 2
            elif c == "/" and (end := self.comment(i)) is not None:
                i = end
            elif c == "`":
                i = self.raw(i)
            elif c == "$":
                i = self.math(i + 1)
            elif c == "#":
                i = self.embedded(i + 1, start=i)
            elif c == "[":
                depth += 1
                i += 1
            elif c == "]":
                if depth == 0 and nested:
                    return i
                depth = max(depth - 1, 0)
                i += 1
            elif c == "h" and (i == 0 or not s[i - 1].isalnum()) and URL_START.match(s, i):
                i = self.url(i)
            else:
                i += 1
        return i

    def url(self, i: int) -> int:
        """A bare link of markup, where `//` is not a comment."""
        s, j = self.s, URL_START.match(self.s, i).end()
        stack: list[str] = []
        while j < self.n:
            c = s[j]
            if c in "([":
                stack.append(")" if c == "(" else "]")
            elif c in ")]":
                if not stack or stack[-1] != c:
                    break
                stack.pop()
            elif not (c.isalnum() or c in URL_CHARS):
                break
            j += 1
        return j

    # -- math -----------------------------------------------------------------

    def math(self, i: int) -> int:
        """An equation, from after its opening `$` to after its closing one."""
        s = self.s
        while i < self.n:
            c = s[i]
            if c == "\\":
                i += 2
            elif c == "/" and (end := self.comment(i)) is not None:
                i = end
            elif c == '"':
                i = self.string(i)
            elif c == "#":
                i = self.embedded(i + 1, start=i)
            elif c == "$":
                return i + 1
            else:
                i += 1
        return i

    # -- code -----------------------------------------------------------------

    def code(self, i: int, closer: str | None) -> int:
        """Code up to `closer` (consumed), or a statement up to the end of its line."""
        s = self.s
        while i < self.n:
            c = s[i]
            if c == "/" and (end := self.comment(i)) is not None:
                i = end
            elif c == '"':
                i = self.string(i)
            elif c == "`":
                i = self.raw(i)
            elif c == "$":
                i = self.math(i + 1)
            elif c == "[":
                i = self.content(i)
            elif c == "(":
                i = self.code(i + 1, ")")
            elif c == "{":
                i = self.code(i + 1, "}")
            elif c in ")}":
                return i + 1 if c == closer else i
            elif c == "]":  # the end of an enclosing content block
                return i
            elif closer is None and c in "\n;":
                return i + (c == ";")
            else:
                i += 1
        return i

    def content(self, i: int) -> int:
        """A content block `[...]`, from its `[` to after its `]`."""
        j = self.markup(i + 1, nested=True)
        return j + 1 if j < self.n else j

    def blank(self, i: int, newlines: bool = False) -> int:
        while i < self.n and (self.s[i] in " \t" or (newlines and self.s[i] in "\r\n")):
            i += 1
        return i

    def embedded(self, i: int, start: int) -> int:
        """The expression after a `#` of markup or math; `start` is the `#`."""
        s = self.s
        m = IDENT.match(s, i)
        if m is None:
            if i < self.n and s[i] in '([{"':
                return self.postfix(self.atom(i))
            return i
        word, i = m.group(), m.end()
        if word in STATEMENTS:
            return self.code(i, None)
        if word in LITERALS:
            return i
        if word == "context":
            return self.embedded(self.blank(i), start=start)
        if word in ("if", "while", "for"):
            return self.conditional(i, word)
        end = self.postfix(i)
        if word in self.strip_calls:
            self.scan.calls.append((start, end))
        return end

    def atom(self, i: int) -> int:
        c = self.s[i]
        if c == "(":
            return self.code(i + 1, ")")
        if c == "{":
            return self.code(i + 1, "}")
        if c == "[":
            return self.content(i)
        return self.string(i)

    def postfix(self, i: int) -> int:
        """Field accesses, arguments and trailing content blocks, with no space before."""
        s = self.s
        while i < self.n:
            if s[i] == "." and (m := IDENT.match(s, i + 1)):
                i = m.end()
            elif s[i] == "(":
                i = self.code(i + 1, ")")
            elif s[i] == "[":
                i = self.content(i)
            else:
                break
        return i

    def conditional(self, i: int, word: str) -> int:
        """`if`/`while`/`for`: a head in code, a block, and for `if` its `else` branches."""
        s = self.s
        while True:
            while i < self.n and s[i] not in "{[\n":
                if s[i] == "/" and (end := self.comment(i)) is not None:
                    i = end
                elif s[i] == '"':
                    i = self.string(i)
                elif s[i] == "(":
                    i = self.code(i + 1, ")")
                else:
                    i += 1
            if i >= self.n or s[i] == "\n":
                return i
            i = self.atom(i)
            if word != "if":
                return i
            j = self.blank(i, newlines=True)
            if not (s.startswith("else", j) and not (j + 4 < self.n and (s[j + 4].isalnum() or s[j + 4] in "_-"))):
                return i
            i = self.blank(j + 4)
            if s.startswith("if", i) and not (i + 2 < self.n and (s[i + 2].isalnum() or s[i + 2] in "_-")):
                i += 2
                continue
            if i < self.n and s[i] in "{[":
                return self.atom(i)
            return i


def clean_typst(text: str, strip_calls: set[str] | frozenset[str] = frozenset()) -> tuple[str, dict]:
    """Remove the comments of a Typst source (and the calls of `strip_calls`).

    A line left with nothing but whitespace is removed with its newline, so
    that no paragraph break appears where a comment line used to be; runs of
    blank lines are reduced to one, and trailing whitespace is dropped, outside
    raw text and strings. Returns the cleaned text and counts.
    """
    crlf = "\r\n" in text
    if crlf:
        text = text.replace("\r\n", "\n")
    scan = Lexer(text, strip_calls).run()
    n = len(text)
    removed = bytearray(n)
    for a, b in scan.comments + scan.calls:
        removed[a:b] = b"\x01" * (b - a)
    protected = bytearray(n)
    for a, b in scan.protected:
        protected[a:b] = b"\x01" * (b - a)

    out: list[str] = []
    previous_blank = False
    start = 0
    while start < n or (start == n and not out and n == 0):
        end = text.find("\n", start)
        end = n if end < 0 else end
        line = text[start:end]
        newline = "\n" if end < n else ""
        touched = any(removed[start:end])
        kept = "".join(ch for k, ch in enumerate(line) if not removed[start + k])
        inside = start > 0 and bool(protected[start - 1])  # the line starts within raw text or a string
        ends_inside = end < n and bool(protected[end])
        if touched and line.strip() and not kept.strip():
            start = end + 1  # a line of comments only: gone, with its newline
            if end >= n:
                break
            continue
        if not ends_inside:
            kept = kept.rstrip(" \t")
        blank = not kept.strip()
        if blank and previous_blank and not inside:
            start = end + 1
            if end >= n:
                break
            continue
        out.append(kept + newline)
        previous_blank = blank and not inside
        start = end + 1
        if end >= n:
            break
    result = "".join(out)
    if crlf:
        result = result.replace("\n", "\r\n")
    stats = {"comments": len(scan.comments), "calls": len(scan.calls), "public-comments": len(scan.kept)}
    return result, stats


def suspicious(text: str) -> list[int]:
    """Lines of a cleaned source that still hold `//` or `/*` outside a URL: to review."""
    hits = []
    for k, line in enumerate(text.splitlines(), 1):
        stripped = re.sub(r"https?://", "", line)
        if "//" in stripped.replace("//!", "") or "/*" in stripped.replace("/*!", ""):
            hits.append(k)
    return hits


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------


@dataclass
class Entry:
    file: str
    format: str
    inputs: dict[str, str]


@dataclass
class Config:
    path: Path
    slug: str
    source_name: str | None
    root: Path  # absolute, in the working tree
    target: Path  # absolute
    font_paths: list[str]
    extra: list[str]
    strip_calls: set[str]
    forbid: list[str]
    entries: list[Entry]
    # .typ files copied as they are: vendored code, whose comments are public (license notice, version).
    keep: list[str] = field(default_factory=list)


def load_config(path: Path) -> Config:
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ExportError(f"cannot read {path}: {e}") from e
    unknown = set(raw) - CONFIG_KEYS
    if unknown:
        raise ExportError(f"{path}: unknown keys {sorted(unknown)} (known: {sorted(CONFIG_KEYS)})")
    for key in ("slug", "target", "entry"):
        if key not in raw:
            raise ExportError(f"{path}: `{key}` is required")
    base = path.parent.resolve()
    shared_inputs = {str(k): str(v) for k, v in raw.get("inputs", {}).items()}
    entries = []
    for e in raw["entry"]:
        unknown = set(e) - ENTRY_KEYS
        if unknown:
            raise ExportError(f"{path}: unknown keys {sorted(unknown)} in an [[entry]] (known: {sorted(ENTRY_KEYS)})")
        fmt = e.get("format", "pdf")
        if fmt not in FORMATS:
            raise ExportError(f"{path}: format `{fmt}` of {e.get('file')} is not one of {sorted(FORMATS)}")
        inputs = shared_inputs | {str(k): str(v) for k, v in e.get("inputs", {}).items()}
        entries.append(Entry(file=e["file"], format=fmt, inputs=inputs))
    return Config(
        path=path.resolve(),
        slug=raw["slug"],
        source_name=raw.get("source-name"),
        root=(base / raw.get("root", ".")).resolve(),
        target=(base / raw["target"]).resolve(),
        font_paths=list(raw.get("font-paths", [])),
        extra=list(raw.get("extra", [])),
        strip_calls=set(raw.get("strip-calls", [])),
        forbid=list(raw.get("forbid", [])),
        entries=entries,
        keep=list(raw.get("keep", [])),
    )


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------


def run(cmd: list[str | Path], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True)


def git(args: list[str], cwd: Path) -> str:
    done = run(["git", *args], cwd=cwd)
    if done.returncode:
        raise ExportError(f"git {' '.join(args)}: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout.decode().strip()


def is_within(path: Path, folder: Path) -> bool:
    try:
        path.relative_to(folder)
        return True
    except ValueError:
        return False


def checkout(cfg: Config, rev: str | None, dest: Path) -> tuple[Path, dict]:
    """Extract the root folder at `rev` into dest; return its path there and the source facts."""
    top = Path(git(["rev-parse", "--show-toplevel"], cfg.root)).resolve()
    rel = cfg.root.relative_to(top).as_posix() if cfg.root != top else "."
    if rev is None:
        status = git(["status", "--porcelain", "--", rel], top)
        if status:
            raise ExportError(f"uncommitted changes under {cfg.root}:\n{status}\ncommit them, or pass --rev to export a commit")
        rev = "HEAD"
    sha = git(["rev-parse", "--verify", f"{rev}^{{commit}}"], top)
    done = run(["git", "archive", "--format=tar", sha, "--", rel], cwd=top)
    if done.returncode:
        raise ExportError(f"git archive: {done.stderr.decode(errors='replace').strip()}")
    with tarfile.open(fileobj=io.BytesIO(done.stdout)) as tar:
        try:
            tar.extractall(dest, filter="data")
        except TypeError:  # Python without extraction filters
            tar.extractall(dest)
    facts = {
        "source": cfg.source_name or top.name,
        "revision": sha,
        "date": git(["show", "-s", "--format=%cI", sha], top),
        "root": rel,
    }
    return (dest / rel).resolve(), facts


def typst_version() -> str:
    try:
        return typst.version()
    except typst.TypstError as e:
        raise ExportError(str(e)) from e


def compile_entry(entry: Entry, root: Path, font_root: Path, cfg: Config, out: Path, deps: Path | None = None) -> None:
    options = typst.Options(root=root, font_paths=[font_root / fp for fp in cfg.font_paths], inputs=entry.inputs,
                            creation_timestamp=0)
    done = typst.compile(root / entry.file, out, entry.format, options, deps=deps)
    if not done.ok:
        raise ExportError(f"compiling {entry.file} ({entry.format}) in {root} failed:\n{done.stderr}")


def select_files(cfg: Config, root: Path, work: Path) -> tuple[list[str], dict[str, Path]]:
    """Compile each entry with --deps; return the files read under root (+ extra) and the outputs."""
    fonts = [(root / fp).resolve() for fp in cfg.font_paths]
    files: set[str] = set()
    outputs = {}
    for k, entry in enumerate(cfg.entries):
        out = work / f"orig-{k}.{entry.format}"
        deps = work / f"deps-{k}.json"
        compile_entry(entry, root, root, cfg, out, deps)
        for path in typst.read_deps(deps):
            if is_within(path, root) and not any(is_within(path, f) for f in fonts):
                files.add(path.relative_to(root).as_posix())
        outputs[entry.file + ":" + entry.format] = out
    for pattern in cfg.extra:
        matched = [p for p in root.rglob("*") if p.is_file() and fnmatch.fnmatchcase(p.relative_to(root).as_posix(), pattern)]
        if not matched:
            raise ExportError(f"`extra` pattern {pattern!r} matches no file of the commit")
        files.update(p.relative_to(root).as_posix() for p in matched)
    return sorted(files), outputs


def kept(cfg: Config, rel: str) -> bool:
    """A file of `keep`: copied with its comments."""
    return any(fnmatch.fnmatchcase(rel, pattern) for pattern in cfg.keep)


def build_clean_tree(cfg: Config, root: Path, files: list[str], dest: Path) -> dict:
    totals = {"comments": 0, "calls": 0, "public-comments": 0}
    review: dict[str, list[int]] = {}
    for rel in files:
        src, dst = root / rel, dest / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith(".typ") and not kept(cfg, rel):
            text, stats = clean_typst(src.read_text(encoding="utf-8"), cfg.strip_calls)
            for key in totals:
                totals[key] += stats[key]
            again = Lexer(text.replace("\r\n", "\n"), cfg.strip_calls).run()
            if again.comments or again.calls:
                raise ExportError(f"cleaning {rel} is not idempotent: a bug of the lexer, please report")
            if hits := suspicious(text):
                review[rel] = hits
            dst.write_bytes(text.encode("utf-8"))
        else:
            shutil.copyfile(src, dst)
    totals["review"] = review
    return totals


def output_bytes(out: Path) -> bytes:
    """The bytes of an output; for a bundle (a folder), each file's path and bytes, in order."""
    if out.is_file():
        return out.read_bytes()
    parts = []
    for f in sorted(p for p in out.rglob("*") if p.is_file()):
        data = f.read_bytes()
        parts.append(f"{f.relative_to(out).as_posix()}\0{len(data)}\0".encode() + data)
    return b"".join(parts)


def check_invariance(cfg: Config, original_root: Path, clean_root: Path, outputs: dict[str, Path], work: Path) -> None:
    for k, entry in enumerate(cfg.entries):
        out = work / f"clean-{k}.{entry.format}"
        compile_entry(entry, clean_root, original_root, cfg, out)
        a, b = output_bytes(outputs[entry.file + ":" + entry.format]), output_bytes(out)
        if a != b:
            at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            raise ExportError(
                f"{entry.file} ({entry.format}): the cleaned sources build a different output "
                f"({len(a)} vs {len(b)} bytes, first difference at byte {at}).\n"
                f"Context: {a[max(at - 80, 0):at + 80]!r}\n"
                "A removed comment or call carried something: check `strip-calls`, or report a lexer bug."
            )


def check_forbidden(cfg: Config, dest: Path, files: list[str]) -> None:
    hits = []
    words = [w.lower() for w in cfg.forbid]
    for rel in files:
        for w in words:
            if w in rel.lower():
                hits.append(f"{rel}: path contains {w!r}")
        data = (dest / rel).read_bytes().decode("utf-8", errors="ignore").lower()
        for k, line in enumerate(data.splitlines(), 1):
            for w in words:
                if w in line:
                    hits.append(f"{rel}:{k}: contains {w!r}")
    if hits:
        raise ExportError("forbidden strings in the export:\n  " + "\n  ".join(hits))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_hashes(folder: Path) -> dict[str, str]:
    return {
        p.relative_to(folder).as_posix(): sha256(p)
        for p in sorted(folder.rglob("*"))
        if p.is_file() and p != folder / PROVENANCE
    }


def guard_target(cfg: Config, force: bool) -> dict[str, str]:
    """Check that the target holds what the last export wrote; return its current files."""
    target = cfg.target
    top = Path(git(["rev-parse", "--show-toplevel"], cfg.root)).resolve()
    if is_within(target, top) or is_within(top, target):
        raise ExportError(f"the target {target} overlaps the private repository {top}")
    if not target.parent.is_dir():
        raise ExportError(f"the parent of the target does not exist: {target.parent}")
    if not target.exists():
        return {}
    current = tree_hashes(target)
    prov = target / PROVENANCE
    if not prov.is_file():
        if current:
            raise ExportError(f"{target} is not empty and has no {PROVENANCE}: it was not written by this tool; empty it by hand")
        return current
    recorded = tomllib.loads(prov.read_text(encoding="utf-8")).get("files", {})
    changed = sorted(
        [f"modified: {p}" for p in current if p in recorded and current[p] != recorded[p]]
        + [f"added: {p}" for p in current if p not in recorded]
        + [f"removed: {p}" for p in recorded if p not in current]
    )
    if changed and not force:
        raise ExportError(
            f"{target} was edited since the last export:\n  " + "\n  ".join(changed)
            + "\nport these changes to the private sources, then export again (or --force to overwrite them)"
        )
    return current


def toml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def write_target(cfg: Config, clean_root: Path, files: list[str], facts: dict) -> None:
    target = cfg.target
    if target.exists():
        shutil.rmtree(target)
    target.mkdir()
    hashes = {}
    for rel in files:
        dst = target / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(clean_root / rel, dst)
        hashes[rel] = sha256(dst)
    lines = [
        "# Written by paper-helper export. Do not edit this folder by hand:",
        "# change the private sources and export again.",
        f"slug = {toml_str(cfg.slug)}",
        f"source = {toml_str(facts['source'])}",
        f"revision = {toml_str(facts['revision'])}",
        f"date = {toml_str(facts['date'])}",
        f"typst = {toml_str(facts['typst'])}",
        f"tool = {toml_str(TOOL)}",
        "entries = [" + ", ".join(toml_str(f"{e.file} ({e.format})") for e in cfg.entries) + "]",
        "font-paths = [" + ", ".join(toml_str(f) for f in cfg.font_paths) + "]",
        "",
        "[files]",
        *(f"{toml_str(rel)} = {toml_str(h)}" for rel, h in hashes.items()),
        "",
    ]
    (target / PROVENANCE).write_text("\n".join(lines), encoding="utf-8", newline="\n")


def diff_summary(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(
        [f"+ {p}" for p in after if p not in before]
        + [f"- {p}" for p in before if p not in after]
        + [f"M {p}" for p in after if p in before and before[p] != after[p]]
    )


def export(cfg: Config, rev: str | None, dry_run: bool, force: bool) -> int:
    before = guard_target(cfg, force)
    with tempfile.TemporaryDirectory(prefix="typst-export-") as tmp:
        tmp = Path(tmp)
        original_root, facts = checkout(cfg, rev, tmp / "a")
        facts["typst"] = typst_version()
        work = tmp / "out"
        work.mkdir()
        files, outputs = select_files(cfg, original_root, work)
        clean_root = tmp / "b"
        totals = build_clean_tree(cfg, original_root, files, clean_root)
        check_invariance(cfg, original_root, clean_root, outputs, work)
        check_forbidden(cfg, clean_root, files)
        after = {rel: sha256(clean_root / rel) for rel in files}
        changes = diff_summary(before, after)

        print(f"{cfg.slug}: {facts['source']}@{facts['revision'][:10]} ({facts['date']}), typst {facts['typst']}")
        print(f"  {len(files)} files; removed {totals['comments']} comments and {totals['calls']} calls; "
              f"kept {totals['public-comments']} public comments; outputs identical")
        for rel, lines in totals["review"].items():
            print(f"  review {rel}: `//` or `/*` left in strings, raw text or URLs at lines {lines}")
        print(f"  target {cfg.target}: " + ("no change" if not changes else f"{len(changes)} changes"))
        for line in changes:
            print(f"    {line}")
        if dry_run:
            print("  dry run: nothing written")
            return 0
        write_target(cfg, clean_root, files, facts)
    print(f"  written. Review and commit, e.g.: git add . && git commit -m "
          f"\"Import {cfg.slug} sources ({facts['source']}@{facts['revision'][:7]})\"")
    return 0


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog, description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("config", nargs="?", default="export.toml", help="export configuration (default: export.toml)")
    p.add_argument("--rev", help="commit to export (default: HEAD, which must have no uncommitted change)")
    p.add_argument("--dry-run", action="store_true", help="run every check, write nothing")
    p.add_argument("--force", action="store_true", help="overwrite edits made in the target since the last export")
    args = p.parse_args(argv)
    try:
        return export(load_config(Path(args.config)), args.rev, args.dry_run, args.force)
    except ExportError as e:
        print(f"export: {e}", file=sys.stderr)
        return 1


def clean_main(argv: list[str] | None = None, prog: str | None = None) -> int:
    """Print a Typst file without its comments; the counts go to stderr."""
    p = argparse.ArgumentParser(prog=prog, description=clean_main.__doc__)
    p.add_argument("file", type=Path, help="Typst source")
    p.add_argument("--strip-call", action="append", default=[], help="also remove the calls of this function")
    args = p.parse_args(argv)
    text, stats = clean_typst(args.file.read_text(encoding="utf-8"), set(args.strip_call))
    sys.stdout.buffer.write(text.encode("utf-8"))
    print(json.dumps(stats), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
