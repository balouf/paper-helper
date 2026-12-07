"""Publish the public part of a private repository as a snapshot in a public one.

    paper-helper publish                    # dry run: export, checks, tests, diff
    paper-helper publish --commit           # same, then commit in the local clone
    paper-helper publish --push             # same, then commit and push
    paper-helper publish --rev v0.2.0       # export a tag or any commit (default HEAD)
    paper-helper publish TARGET             # a target of publish.toml other than the default
    paper-helper publish --no-tests         # skip the target's test command
    paper-helper publish --remote PATH      # override the target's remote (trial runs)
    paper-helper publish --force            # export over public commits (ported here first)
    paper-helper publish --adopt            # first export over a history no export made

The private repository is the source of truth. A folder of it, the one that
holds `publish.toml`, becomes the root of the public repository: the whole
repository for a package, the folder of a paper in a repository that holds
several. The folder is found from the current directory upwards, or given by
--folder. `publish.toml` is read at the exported revision, so that two
branches can publish the same folder to two places; --config reads another
file instead (kept outside the repository, it publishes the current
directory).

Each target of `publish.toml` lists the paths that are public; everything else
is private by default, so a new file stays private until it is listed. An
export takes the tree of a commit (never the working tree), keeps the listed
paths, checks the result and commits it as one snapshot on top of the
target's own history, with `Private-Revision:`, `Typst:` and `Tool:`
trailers. The public history holds one commit per export, and no private
commit message or author. Version tags (`v*`, or `<tag-prefix>v*`, published
without the prefix) that point at the exported commit are carried over.

Steps, in order:

1. selection: the `include` rules (`dir/` is a directory, anything else an
   fnmatch pattern on the whole path, where `*` crosses `/`), minus `exclude`;
2. Typst, when the target has a `typst` table: each entry is compiled with
   `--deps`. Every file Typst reads must be included, every included `.typ`
   must be read by an entry (or match `typst.extra`), the font folders must be
   included. The comments of the `.typ` files are removed, except `//!` and
   `/*! */`, and so are the calls of `typst.strip-calls`; each entry must
   then build byte-identical outputs from the cleaned files;
3. `generate`: files built from the exported tree by a command (`{out}` is the
   file to write), which join the export;
4. checks: the public branch holds at least one export and nothing after the
   last one (a change made on the public side would be undone; port it here,
   then --force), the exported files are the selection, no forbidden string
   (ignoring case) appears in a path, a file (a notebook is also searched as
   decoded JSON) or the commit message, and no `uv.lock` pins a package from
   this machine (a path or an editable source);
5. the `test` command runs in the exported tree.

The export lives in a clone of the target, `.publish/<target>/` in the folder
(to ignore in git), where it can be inspected after a dry run.
"""

from __future__ import annotations

import argparse
import fnmatch
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from paper_helper import __version__, export, manifest, typst

TARGET_KEYS = {"remote", "branch", "include", "exclude", "forbid", "test", "generate", "typst", "tag-prefix"}
TYPST_KEYS = {"font-paths", "strip-calls", "extra", "entries", "keep"}
GENERATE_KEYS = {"path", "command"}


class PublishError(Exception):
    """A check failed: the message says which and what to do."""


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------


@dataclass
class TypstStep:
    entries: list[export.Entry]
    font_paths: list[str] = field(default_factory=list)
    strip_calls: set[str] = field(default_factory=set)
    extra: list[str] = field(default_factory=list)  # included .typ files that no entry reads
    keep: list[str] = field(default_factory=list)  # .typ files published with their comments (vendored code)


@dataclass
class Target:
    name: str
    remote: str
    include: list[str]
    branch: str = "main"
    exclude: list[str] = field(default_factory=list)
    forbid: list[str] = field(default_factory=list)
    test: list[str] = field(default_factory=list)
    generate: list[tuple[str, list[str]]] = field(default_factory=list)
    typst: TypstStep | None = None
    tag_prefix: str = ""


def parse_config(text: str, source: str) -> dict[str, Target]:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise PublishError(f"{source} is not valid TOML: {e}") from e
    problems: list[str] = []
    if set(raw) - {"targets"}:
        problems.append(f"unknown keys {sorted(set(raw) - {'targets'})} (known: targets)")
    targets = {}
    for name, t in raw.get("targets", {}).items():
        where = f"[targets.{name}]"
        unknown = set(t) - TARGET_KEYS
        if unknown:
            problems.append(f"{where}: unknown keys {sorted(unknown)} (known: {sorted(TARGET_KEYS)})")
        for key in ("remote", "include"):
            if key not in t:
                problems.append(f"{where}: `{key}` is required")
        generate = []
        for k, g in enumerate(t.get("generate", [])):
            if set(g) != GENERATE_KEYS:
                problems.append(f"{where}.generate[{k}]: needs exactly the keys {sorted(GENERATE_KEYS)}")
            else:
                generate.append((g["path"], list(g["command"])))
        step = None
        if "typst" in t:
            step, step_problems = parse_typst(t["typst"], f"{where}.typst")
            problems += step_problems
        if not problems:
            targets[name] = Target(
                name=name, remote=t["remote"], include=list(t["include"]), branch=t.get("branch", "main"),
                exclude=list(t.get("exclude", [])), forbid=list(t.get("forbid", [])), test=list(t.get("test", [])),
                generate=generate, typst=step, tag_prefix=t.get("tag-prefix", ""),
            )
    if not problems and not targets:
        problems.append("no [targets.<name>] table")
    if problems:
        raise PublishError(f"{source} is invalid:\n  " + "\n  ".join(problems))
    return targets


def parse_typst(t: dict, where: str) -> tuple[TypstStep | None, list[str]]:
    problems = []
    unknown = set(t) - TYPST_KEYS
    if unknown:
        problems.append(f"{where}: unknown keys {sorted(unknown)} (known: {sorted(TYPST_KEYS)})")
    entries = []
    for k, e in enumerate(t.get("entries", [])):
        unknown = set(e) - export.ENTRY_KEYS
        fmt = e.get("format", "pdf")
        if unknown:
            problems.append(f"{where}.entries[{k}]: unknown keys {sorted(unknown)} (known: {sorted(export.ENTRY_KEYS)})")
        elif "file" not in e:
            problems.append(f"{where}.entries[{k}]: `file` is required")
        elif fmt not in export.FORMATS:
            problems.append(f"{where}.entries[{k}]: format {fmt!r} is not one of {sorted(export.FORMATS)}")
        else:
            entries.append(export.Entry(file=e["file"], format=fmt, inputs={str(a): str(b) for a, b in e.get("inputs", {}).items()}))
    if not entries and not problems:
        problems.append(f"{where}: `entries` must list at least one entry")
    step = TypstStep(entries=entries, font_paths=list(t.get("font-paths", [])),
                     strip_calls=set(t.get("strip-calls", [])), extra=list(t.get("extra", [])),
                     keep=list(t.get("keep", [])))
    return (None if problems else step), problems


def choose_target(targets: dict[str, Target], name: str | None, source: str) -> Target:
    if name is None:
        if len(targets) == 1:
            return next(iter(targets.values()))
        if "github" in targets:
            return targets["github"]
        raise PublishError(f"{source} has several targets ({', '.join(targets)}): name one")
    if name not in targets:
        raise PublishError(f"{source} has no target {name!r} (targets: {', '.join(targets)})")
    return targets[name]


# --------------------------------------------------------------------------
# Git
# --------------------------------------------------------------------------


def git(*args: str, cwd: Path, env: dict | None = None, input: str | None = None, check: bool = True):
    """Run git; return its output (stripped), or the completed process with check=False."""
    r = subprocess.run(["git", *args], cwd=cwd, env=env, input=input, capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode != 0:
        raise PublishError(f"git {' '.join(args)} failed:\n{r.stderr.strip()}")
    return r.stdout.strip() if check else r


def git_bytes(*args: str, cwd: Path) -> bytes:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True)
    if r.returncode != 0:
        raise PublishError(f"git {' '.join(args)} failed:\n{r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def toplevel(path: Path) -> Path:
    r = git("rev-parse", "--show-toplevel", cwd=path, check=False)
    if r.returncode != 0:
        raise PublishError(f"{path} is not in a git repository")
    return Path(r.stdout.strip()).resolve()


def locate(folder: Path | None, config: Path | None) -> tuple[Path, Path]:
    """The exported folder (in the working tree) and the top of its repository."""
    if folder is not None:
        folder = folder.resolve()
        return folder, toplevel(folder)
    top = toplevel(Path.cwd())
    if config is not None:
        # A configuration kept in the folder names it; one kept elsewhere is for the current directory.
        inside = config.resolve().parent.is_relative_to(top)
        return (config.resolve().parent if inside else Path.cwd().resolve()), top
    d = Path.cwd().resolve()
    while True:
        if (d / "publish.toml").is_file():
            return d, top
        if d == top or d.parent == d:
            raise PublishError("no publish.toml in this folder or above it, up to the top of the repository: "
                               "run from the folder to publish, or give --folder")
        d = d.parent


def tree_entries(tree: str, top: Path) -> list[tuple[str, str, str]]:
    """(mode, sha, path) of every blob of a tree."""
    entries = []
    for record in filter(None, git_bytes("ls-tree", "-r", "-z", tree, cwd=top).decode("utf-8").split("\0")):
        meta, path = record.split("\t", 1)
        mode, kind, sha = meta.split()
        if kind != "blob":
            raise PublishError(f"unsupported entry {kind} at {path}")
        entries.append((mode, sha, path))
    return entries


def untar(data: bytes, dest: Path) -> None:
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        try:
            tar.extractall(dest, filter="data")
        except TypeError:  # Python without extraction filters
            tar.extractall(dest)


def extract(tree: str, top: Path, dest: Path) -> None:
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    untar(git_bytes("archive", "--format=tar", tree, cwd=top), dest)


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------


def matches(path: str, rule: str) -> bool:
    """A rule ending in "/" is a directory prefix; otherwise an fnmatch pattern
    on the whole path ("*" also crosses "/")."""
    if rule.endswith("/"):
        return path.startswith(rule)
    return fnmatch.fnmatchcase(path, rule)


def select(entries: list[tuple[str, str, str]], target: Target) -> list[tuple[str, str, str]]:
    paths = [p for _, _, p in entries]
    for rule in target.include + target.exclude:
        if not any(matches(p, rule) for p in paths):
            print(f"warning: rule {rule!r} matches no file")
    return [e for e in entries
            if any(matches(e[2], r) for r in target.include) and not any(matches(e[2], r) for r in target.exclude)]


def typst_step(target: Target, src: Path, selected: list, work: Path, top: Path) -> tuple[list, str]:
    """Check what Typst reads, clean the .typ files, check the outputs; return the selection with cleaned blobs."""
    step = target.typst
    version = typst.version()
    cfg = export.Config(path=src / "publish.toml", slug=target.name, source_name=None, root=src, target=src,
                        font_paths=step.font_paths, extra=[], strip_calls=step.strip_calls, forbid=[],
                        entries=step.entries, keep=step.keep)
    shutil.rmtree(work, ignore_errors=True)
    (work / "out").mkdir(parents=True)
    try:
        read, outputs = export.select_files(cfg, src, work / "out")
    except export.ExportError as e:
        raise PublishError(str(e)) from e
    paths = {p for _, _, p in selected}
    problems = [f"Typst reads {p}, which is not included" for p in read if p not in paths]
    for fp in step.font_paths:
        prefix = fp.rstrip("/") + "/"
        if not any(p.startswith(prefix) for p in paths):
            problems.append(f"no file of the font folder {fp} is included: add {prefix!r} to include")
    for key, patterns in (("extra", step.extra), ("keep", step.keep)):
        for pattern in patterns:
            if not any(fnmatch.fnmatchcase(p, pattern) for p in paths):
                problems.append(f"typst.{key} pattern {pattern!r} matches no included file")
    unread = sorted(p for p in paths if p.endswith(".typ") and p not in read
                    and not any(fnmatch.fnmatchcase(p, pattern) for pattern in step.extra))
    problems += [f"{p} is included but no entry reads it: exclude it, or list it in typst.extra" for p in unread]
    if problems:
        raise PublishError("the Typst sources do not match the selection:\n  " + "\n  ".join(problems))

    clean = work / "clean"
    try:
        totals = export.build_clean_tree(cfg, src, sorted(paths), clean)
        export.check_invariance(cfg, src, clean, outputs, work / "out")
    except export.ExportError as e:
        raise PublishError(str(e)) from e
    cleaned = []
    for mode, sha, path in selected:
        if path.endswith(".typ") and not export.kept(cfg, path):
            sha = git("hash-object", "-w", "--path", path, str(clean / path), cwd=top)
        cleaned.append((mode, sha, path))
    print(f"typst {version}: {len(step.entries)} entries read {len(read)} files; removed {totals['comments']} "
          f"comments and {totals['calls']} calls, kept {totals['public-comments']} public comments; outputs identical")
    if kept := [path for _, _, path in selected if path.endswith(".typ") and export.kept(cfg, path)]:
        print(f"  published as they are (typst.keep): {', '.join(kept)}")
    for rel, lines in totals["review"].items():
        print(f"  review {rel}: `//` or `/*` left in strings, raw text or URLs at lines {lines}")
    return cleaned, version


def clean_env() -> dict:
    """The environment of the commands of a target: not the virtual environment paper-helper runs in."""
    return {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}


def generate(target: Target, src: Path, out_dir: Path, top: Path) -> list[tuple[str, str, str]]:
    """Build the generated files from the exported tree; return their entries (blobs written to the store)."""
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    entries = []
    for path, command in target.generate:
        out = out_dir / path
        out.parent.mkdir(parents=True, exist_ok=True)
        print(f"generate {path}: {' '.join(command)}")
        r = subprocess.run([a.replace("{out}", str(out)) for a in command], cwd=src, env=clean_env())
        if r.returncode != 0 or not out.is_file():
            raise PublishError(f"generation of {path} failed (exit code {r.returncode})")
        entries.append(("100644", git("hash-object", "-w", "--path", path, str(out), cwd=top), path))
    return entries


def export_tree(selected: list, index: Path, top: Path) -> str:
    """Write the selected blobs as a git tree (through a temporary index)."""
    index.unlink(missing_ok=True)
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    records = "".join(f"{mode} {sha}\t{path}\0" for mode, sha, path in selected)
    git("update-index", "-z", "--index-info", cwd=top, env=env, input=records)
    tree = git("write-tree", cwd=top, env=env)
    index.unlink()
    return tree


def prepare_clone(clone: Path, remote: str, branch: str, adopt: bool = False) -> list[str]:
    """Clone of the target, aligned on the remote branch when it exists (a new
    remote may be empty). Returns the commits made on the remote branch since the
    last export (one line each)."""
    if not (clone / ".git").exists():
        clone.mkdir(parents=True, exist_ok=True)
        git("init", "-q", "-b", branch, cwd=clone)
        git("remote", "add", "origin", remote, cwd=clone)
    else:
        git("remote", "set-url", "origin", remote, cwd=clone)
    fetched = git("fetch", "-q", "--tags", "origin", branch, cwd=clone, check=False)
    if fetched.returncode != 0:
        # Nothing to build on: start a new history, so that local commits or
        # tags made for another remote (or never pushed) cannot leak into it.
        print(f"note: no branch {branch!r} on {remote}, the export starts a new history ({fetched.stderr.strip()})")
        git("symbolic-ref", "HEAD", f"refs/heads/{branch}", cwd=clone)
        git("update-ref", "-d", f"refs/heads/{branch}", cwd=clone, check=False)
        local_tags = git("tag", "-l", cwd=clone).split()
        if local_tags:
            git("tag", "-d", *local_tags, cwd=clone)
        return []
    # Build only on a history made by an export: an existing repository with its
    # own history would otherwise be published along with the export.
    last_export = git("log", "-1", "--format=%H", "--grep=^Private-Revision: ", "FETCH_HEAD", cwd=clone)
    if not last_export and not adopt:
        raise PublishError(f"{remote} ({branch}) has no commit made by an export (no Private-Revision trailer in its "
                           "history): wrong remote? The public repository must start empty, or --adopt its history.")
    if last_export and adopt:
        raise PublishError(f"{remote} ({branch}) already has an export: --adopt is for the first one")
    if adopt:
        # A repository created with a README, say: the export goes on top of its history and replaces its files.
        history = git("log", "--format=%h %an, %ad: %s", "--date=short", "FETCH_HEAD", cwd=clone).splitlines()
        print("note: the first export goes on top of a history that no export made (--adopt):\n"
              + "\n".join(f"  {c}" for c in history))
        git("checkout", "-q", "-f", "-B", branch, "FETCH_HEAD", cwd=clone)
        return []
    public_commits = git("log", "--format=%h %an, %ad: %s", "--date=short", f"{last_export}..FETCH_HEAD",
                         cwd=clone).splitlines()
    # -f: a previous dry run may have left a staged export behind.
    git("checkout", "-q", "-f", "-B", branch, "FETCH_HEAD", cwd=clone)
    return public_commits


def fill_clone(clone: Path, tree: str, top: Path, generated: list[str]) -> None:
    """Replace the clone's content by the export (ignored files, such as a
    virtual environment from a previous run, are kept). File modes are not
    carried (git add on Windows records 100644). Generated files are added even
    if the exported .gitignore ignores them."""
    git("rm", "-rq", "--cached", "--ignore-unmatch", ".", cwd=clone)
    git("clean", "-fdq", cwd=clone)
    untar(git_bytes("archive", "--format=tar", tree, cwd=top), clone)
    git("add", "-A", cwd=clone)
    if generated:
        git("add", "-f", "--", *generated, cwd=clone)


def check_files(clone: Path, selected: list) -> None:
    staged = set(filter(None, git("ls-files", "-z", cwd=clone).split("\0")))
    wanted = {p for _, _, p in selected}
    if staged != wanted:
        raise PublishError(
            "exported files differ from the selection"
            f"\n  missing (ignored by the exported .gitignore?): {sorted(wanted - staged)}"
            f"\n  extra: {sorted(staged - wanted)}"
        )


def notebook_text(data: bytes) -> str:
    """Every string of a notebook, decoded: JSON may write a character as an escape."""
    try:
        node = json.loads(data)
    except ValueError:
        return ""
    found: list[str] = []
    stack = [node]
    while stack:
        node = stack.pop()
        if isinstance(node, str):
            found.append(node)
        elif isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, dict):
            stack.extend(node.keys())
            stack.extend(node.values())
    return "\n".join(found).lower()


def check_forbidden(clone: Path, selected: list, forbid: list[str], message: str) -> None:
    """Forbidden strings, ignoring case, in the exported paths, files (notebooks
    also decoded) and in the sync commit message."""
    hits = []
    needles = [(s, s.lower()) for s in forbid]
    for _, _, path in selected:
        data = (clone / path).read_bytes().lower()
        decoded = notebook_text(data) if path.endswith(".ipynb") else ""
        for text, needle in needles:
            raw = needle.encode("utf-8")
            if needle in path.lower():
                hits.append(f"  {path} (path): {text!r}")
            if raw in data:
                line = data[:data.index(raw)].count(b"\n") + 1
                hits.append(f"  {path}:{line}: {text!r}")
            elif needle in decoded:
                hits.append(f"  {path} (decoded notebook): {text!r}")
    hits += [f"  sync commit message: {text!r}" for text, needle in needles if needle in message.lower()]
    if hits:
        raise PublishError("forbidden strings in the export:\n" + "\n".join(hits))


def check_lock(clone: Path, selected: list) -> None:
    """A uv.lock must rebuild anywhere: no package from a path of this machine."""
    for _, _, path in selected:
        if path.rsplit("/", 1)[-1] != "uv.lock":
            continue
        try:
            entries = manifest.lock_entries(clone / path)
        except manifest.ManifestError as e:
            raise PublishError(str(e)) from e
        local = [p for p in entries if p.local and p.location != "."]
        if local:
            listing = "\n".join(f"  {p.name} ({p.source} = {p.location})" for p in local)
            raise PublishError(f"{path} pins packages from this machine, which a public build cannot get:\n{listing}\n"
                               "use a published version or a git URL, then lock again")


def run_tests(clone: Path, command: list[str]) -> None:
    print(f"tests: {' '.join(command)}")
    r = subprocess.run(command, cwd=clone, env=clean_env())
    if r.returncode != 0:
        raise PublishError(f"tests failed in {clone} (exit code {r.returncode})")
    leftovers = git("status", "--porcelain", "--untracked-files=all", cwd=clone)
    unstaged = [line for line in leftovers.splitlines() if line[1] != " "]
    if unstaged:
        print("warning: the tests left files in the export (not committed):")
        print("\n".join(unstaged))


def version_tags(sha: str, prefix: str, top: Path) -> list[tuple[str, str]]:
    """(private, public) names of the version tags on the exported commit."""
    tags = git("tag", "--points-at", sha, cwd=top).split()
    return [(t, t[len(prefix):]) for t in tags if t.startswith(prefix + "v")]


# --------------------------------------------------------------------------
# Command
# --------------------------------------------------------------------------


def publish(args: argparse.Namespace) -> int:
    folder, top = locate(args.folder, args.config)
    rel = folder.relative_to(top).as_posix() if folder != top else "."
    sha = git("rev-parse", "--verify", f"{args.rev}^{{commit}}", cwd=top)
    short = git("rev-parse", "--short", sha, cwd=top)
    tree_ish = f"{sha}^{{tree}}" if rel == "." else f"{sha}:{rel}"
    tree = git("rev-parse", "--verify", "-q", tree_ish, cwd=top, check=False)
    if tree.returncode != 0:
        raise PublishError(f"{rel} does not exist at {short}")
    tree = tree.stdout.strip()

    if args.config is not None:
        source, text = str(args.config), args.config.read_text(encoding="utf-8")
    else:
        source = f"{short}:{'' if rel == '.' else rel + '/'}publish.toml"
        found = git("show", f"{sha}:{'' if rel == '.' else rel + '/'}publish.toml", cwd=top, check=False)
        if found.returncode != 0:
            raise PublishError(f"no publish.toml in {rel} at {short} (it is read at the exported revision; "
                               "commit it, or give --config)")
        text = found.stdout
    target = choose_target(parse_config(text, source), args.target, source)
    remote = args.remote or target.remote

    dirty = git("status", "--porcelain", "--untracked-files=no", "--", rel, cwd=top)
    if dirty:
        if args.push:
            raise PublishError(f"uncommitted changes in {rel}: commit them first (the export takes a commit)")
        print("warning: uncommitted changes are not exported (the export takes a commit)")

    work = folder / ".publish"
    work.mkdir(exist_ok=True)
    if git("check-ignore", "-q", ".publish/", cwd=folder, check=False).returncode != 0:
        print(f"note: add .publish/ to the .gitignore of {rel}: it holds the clone of the target")

    selected = select(tree_entries(tree, top), target)
    typst_version = None
    generated: list = []
    if target.typst or target.generate:
        src = work / f"{target.name}-src"
        extract(tree, top, src)
        if target.typst:
            selected, typst_version = typst_step(target, src, selected, work / f"{target.name}-typst", top)
        generated = generate(target, src, work / f"{target.name}-generated", top)
    committed = {p for _, _, p in selected} & {p for _, _, p in generated}
    if committed:
        raise PublishError(f"generated files are also committed (untrack them): {sorted(committed)}")
    selected += generated
    export_sha = export_tree(selected, work / f"{target.name}.index", top)
    print(f"export of {short}:{rel} to {target.name} ({remote}): {len(selected)} files, tree {export_sha}")

    clone = work / target.name
    public_commits = prepare_clone(clone, remote, target.branch, args.adopt)
    if public_commits:
        listing = "\n".join(f"  {c}" for c in public_commits)
        if not args.force:
            raise PublishError(
                f"{remote} ({target.branch}) has commits made after the last export, which this export would "
                f"undo:\n{listing}\nApply them here first (git am, the paths are the same), commit, then rerun "
                "with --force."
            )
        print(f"note: the export supersedes these public commits (--force):\n{listing}")
    message = f"Sync from private {short}\n\n"
    if args.message:
        message += args.message.strip() + "\n\n"
    if public_commits:
        message += "Supersedes the public commits:\n" + "".join(f"  {c}\n" for c in public_commits) + "\n"
    message += f"Private-Revision: {sha}\n"
    if typst_version:
        message += f"Typst: {typst_version}\n"
    message += f"Tool: paper-helper {__version__}\n"

    fill_clone(clone, export_sha, top, [p for _, _, p in generated])
    check_files(clone, selected)
    check_forbidden(clone, selected, target.forbid, message)
    check_lock(clone, selected)
    if not args.no_tests and target.test:
        run_tests(clone, target.test)

    tags = [public for _, public in version_tags(sha, target.tag_prefix, top)]
    has_head = git("rev-parse", "--verify", "-q", "HEAD", cwd=clone, check=False).returncode == 0
    unchanged = has_head and not git("diff", "--cached", "--name-only", cwd=clone)
    # Superseded public commits get a sync commit even when the files match
    # (they were ported exactly): it marks them as handled for the next export.
    sync = not unchanged or bool(public_commits)
    if not sync:
        # The public head already holds this export; only new tags may be missing.
        tags = [t for t in tags
                if git("rev-parse", "-q", "--verify", f"refs/tags/{t}", cwd=clone, check=False).returncode != 0]
        print("nothing to publish: the target already holds this export"
              + (f"; tags to add on its head: {', '.join(tags)}" if tags else ""))
        if not tags:
            return 0
    elif unchanged:
        print("no file change: the public head already matches the export")
    else:
        print(git("diff", "--cached", "--stat", cwd=clone) if has_head else "first export")

    if not (args.commit or args.push):
        print(f"dry run: the export is staged in {clone}; --commit or --push to go further")
        return 0
    if sync:
        git("commit", "-q", "--allow-empty", "-F", "-", cwd=clone, input=message)
    for tag in tags:
        git("tag", tag, cwd=clone)
    print(f"{'committed' if sync else 'kept'} {git('rev-parse', '--short', 'HEAD', cwd=clone)} in {clone}"
          + (f", tags {', '.join(tags)}" if tags else ""))
    if args.push:
        git("push", "-q", "origin", f"HEAD:refs/heads/{target.branch}", *[f"refs/tags/{t}" for t in tags], cwd=clone)
        print(f"pushed to {remote} ({target.branch})")
    return 0


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    ap = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    ap.add_argument("target", nargs="?", help="target of publish.toml (default: the only one, or github)")
    ap.add_argument("--rev", default="HEAD", help="commit to export (default: HEAD)")
    ap.add_argument("--folder", type=Path, help="folder that becomes the public root (default: the nearest one "
                    "holding a publish.toml, from the current directory up; with a --config kept outside the "
                    "repository, the current directory)")
    ap.add_argument("--config", type=Path, help="read this file instead of publish.toml at the exported revision")
    ap.add_argument("--remote", help="override the remote of the target")
    ap.add_argument("--message", "-m", help="summary added to the sync commit")
    ap.add_argument("--no-tests", action="store_true", help="skip the test command of the target")
    ap.add_argument("--commit", action="store_true", help="commit in the local clone")
    ap.add_argument("--push", action="store_true", help="commit and push")
    ap.add_argument("--adopt", action="store_true",
                    help="first export over a public history that no export made (a repository created with a README)")
    ap.add_argument("--force", action="store_true",
                    help="export over the commits made on the public side since the last export (port them first)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)  # keep our lines in order with the output of git and uv
    try:
        return publish(args)
    except (PublishError, typst.TypstError) as e:
        print(f"publish: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
