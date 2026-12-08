# A documentation site that mounts papers

The Sphinx documentation of a package, reduced to what mounting papers takes:

- `docs/papers.toml` lists the papers: repository, tag, and whether the site rebuilds
  the paper (`mode = "build"`) or downloads the bundle of its release
  (`mode = "bundle"`);
- `docs/conf.py` loads the extension `paper_helper.sphinx`;
- `docs/papers/index.md` links the home page of each paper;
- `docs/papers/<slug>/` is not in the repository (`.gitignore`): a build writes it.

Locally, the bundles of the releases are enough, and Typst is not needed:

```bash
uv run paper-helper hub fetch --papers docs/papers.toml
uv run python -m sphinx -b html docs _build/html
```

On GitHub, the workflow
[`selftest-hub.yml`](../../.github/workflows/selftest-hub.yml) of paper-helper builds this
site at each push: it is the workflow to copy, with the two changes its header names.
The guide tells the rest:
[A documentation site that mounts papers](https://balouf.github.io/paper-helper/04-github-deploy.html#a-documentation-site-that-mounts-papers).
