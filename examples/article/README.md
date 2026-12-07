# Demonstration paper of paper-helper

A short paper that shows what [paper-helper](https://github.com/balouf/paper-helper)
does with a paper repository. It reports no research.

- **The repository**: [paper-helper-demo](https://github.com/balouf/paper-helper-demo),
  laid out as `paper-helper init` creates one: `report.typ` builds the PDF and `web.typ`
  the web edition, from the same sections; `paper.toml` describes the paper;
  `notebooks/` holds a notebook whose outputs the authors stored; `uv.lock` pins its
  environment.
- **The mini-site**: [balouf.github.io/paper-helper-demo](https://balouf.github.io/paper-helper-demo/),
  built by `.github/workflows/paper.yml` at each push: the web edition, the PDF, and the
  notebook, whose links reach the statements of the paper.
- **The releases**: [one per tag `vN`](https://github.com/balouf/paper-helper-demo/releases),
  with the PDF, the bundle (`article-bundle.zip`) and their SHA-256 sums.

The sources are written in
[`examples/article`](https://github.com/balouf/paper-helper/tree/main/examples/article)
of paper-helper and published to paper-helper-demo by `paper-helper publish`: each commit
of paper-helper-demo is a snapshot of that folder, and its trailers name the commit it
comes from. Edit them in paper-helper.

License: MIT, like paper-helper.
