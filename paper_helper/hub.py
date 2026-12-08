"""The papers of a documentation site (`papers.toml`): fetch their bundles, or list those to rebuild.

    paper-helper hub fetch [--papers docs/papers.toml] [--dest DIR] [--missing]
    paper-helper hub matrix [--papers docs/papers.toml] [--github-output]

Each paper of `papers.toml` is a repository and a tag; the release of that tag
holds `<slug>-bundle.zip`, the built paper (`paper-helper build`). `fetch`
downloads the bundles and unpacks each into DEST/<slug>/ (default DEST: the
folder `papers/` next to papers.toml), replacing what was there. With
--missing, a paper whose folder already holds a paper.toml is left alone: the
site rebuilt it, and only the others are fetched. --url changes where the
bundles come from (a template with {repo}, {tag} and {slug}; file:// works).

A bundle must hold one folder, named after the slug, with the paper.toml of a
build: anything else is refused before the folder is replaced.

`matrix` prints, as JSON, the papers that the site rebuilds itself (mode
`build`), each with the commit of its tag (`git ls-remote`; an annotated tag
gives the commit it points to): the matrix of the job that calls
build-paper.yml once per paper. --github-output also writes it to
$GITHUB_OUTPUT, as `papers`. --remote changes where the repositories are (a
template with {repo}).
"""

from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from paper_helper import manifest

URL = "https://github.com/{repo}/releases/download/{tag}/{slug}-bundle.zip"
REMOTE = "https://github.com/{repo}"


class HubError(Exception):
    """A bundle cannot be fetched or is not what it should be: the message says why."""


def download(url: str) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=120) as response:
            return response.read()
    except (urllib.error.URLError, OSError) as e:
        raise HubError(f"cannot download {url}: {getattr(e, 'reason', e)}") from e


def unpack(data: bytes, slug: str, dest: Path) -> manifest.Paper:
    """Check a bundle and unpack it as dest/<slug>/, replacing it."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise HubError(f"the bundle of {slug} is not a zip file") from e
    names = archive.namelist()
    for name in names:
        p = PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name or not p.parts or p.parts[0] != slug:
            raise HubError(f"the bundle of {slug} holds {name!r}: everything must be under {slug}/")
    with tempfile.TemporaryDirectory(prefix="paper-helper-hub-", dir=dest.parent if dest.parent.exists() else None) as tmp:
        archive.extractall(tmp)
        unpacked = Path(tmp) / slug
        try:
            paper = manifest.load_paper(unpacked / "paper.toml", bundle=True)
        except manifest.ManifestError as e:
            raise HubError(f"the bundle of {slug}: {e}") from e
        if paper.slug != slug:
            raise HubError(f"the bundle fetched for {slug} is the paper {paper.slug!r}")
        target = dest / slug
        shutil.rmtree(target, ignore_errors=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(unpacked), str(target))
    return paper


def fetch(hub: manifest.Hub, dest: Path, missing_only: bool = False, url: str = URL) -> list[str]:
    """Fetch the bundles of the papers; return the slugs fetched."""
    fetched = []
    for entry in hub.papers:
        if missing_only and (dest / entry.slug / "paper.toml").is_file():
            print(f"{entry.slug}: already there, kept")
            continue
        address = url.format(repo=entry.repo, tag=entry.tag, slug=entry.slug)
        paper = unpack(download(address), entry.slug, dest)
        build = paper.build
        print(f"{entry.slug}: {entry.repo}@{entry.tag} ({build.sha[:7]}, paper-helper {build.tool})")
        fetched.append(entry.slug)
    return fetched


def resolve(repo: str, tag: str, remote: str = REMOTE) -> str:
    """The commit of a tag of a repository; for an annotated tag, the commit it points to."""
    url = remote.format(repo=repo)
    done = subprocess.run(["git", "ls-remote", "--tags", url], capture_output=True, text=True, encoding="utf-8",
                          env=os.environ | {"GIT_TERMINAL_PROMPT": "0"})
    if done.returncode != 0:
        raise HubError(f"cannot list the tags of {url}: {done.stderr.strip()}")
    refs = dict(line.split("\t")[::-1] for line in done.stdout.splitlines() if "\t" in line)
    sha = refs.get(f"refs/tags/{tag}^{{}}") or refs.get(f"refs/tags/{tag}")
    if sha is None:
        raise HubError(f"{url} has no tag {tag!r}")
    return sha


def matrix(hub: manifest.Hub, remote: str = REMOTE) -> list[dict[str, str]]:
    """The papers the site rebuilds (mode `build`), each with the commit of its tag."""
    return [{"slug": p.slug, "repo": p.repo, "tag": p.tag, "sha": resolve(p.repo, p.tag, remote)}
            for p in hub.papers if p.mode == "build"]


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch", help="download the bundles of the papers")
    f.add_argument("--papers", type=Path, default=Path("docs/papers.toml"), help="list of the papers")
    f.add_argument("--dest", type=Path, help="where the papers go (default: papers/ next to the list)")
    f.add_argument("--missing", action="store_true", help="only the papers whose folder has no paper.toml")
    f.add_argument("--url", default=URL, help="template of the address of a bundle ({repo}, {tag}, {slug})")
    m = sub.add_parser("matrix", help="the papers the site rebuilds, as JSON, each tag resolved to its commit")
    m.add_argument("--papers", type=Path, default=Path("docs/papers.toml"), help="list of the papers")
    m.add_argument("--remote", default=REMOTE, help="template of the address of a repository ({repo})")
    m.add_argument("--github-output", action="store_true",
                   help="also write the matrix to $GITHUB_OUTPUT, as `papers`")
    args = p.parse_args(argv)
    try:
        hub = manifest.load_hub(args.papers)
        if args.command == "matrix":
            found = json.dumps(matrix(hub, args.remote), separators=(",", ":"))
            if args.github_output and (path := os.environ.get("GITHUB_OUTPUT")):
                with open(path, "a", encoding="utf-8", newline="\n") as out:
                    out.write(f"papers={found}\n")
            print(found)
        else:
            fetch(hub, args.dest or args.papers.parent / "papers", args.missing, args.url)
    except (HubError, manifest.ManifestError) as e:
        print(f"hub: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
