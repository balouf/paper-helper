# A paper written in LaTeX

A paper repository of [paper-helper](https://github.com/balouf/paper-helper) whose
paper is not written in Typst. It reports no research.

- `paper.tex` is the source, and `paper.pdf` the PDF that its authors built from it.
  paper-helper does not run LaTeX: `paper.toml` names the PDF as a stored file, with
  its sha256, and a build refuses a file that does not have that sum.
- `paper.toml` has no `[typst]` and no `[web]` table: there is no web edition, and
  neither `paper-helper build` nor the workflow needs Typst.
- `notebooks/sums.ipynb` is a notebook whose outputs the authors stored.

`paper-helper build` writes the home page, the PDF, the notebook and the bundle;
`paper-helper site` turns them into the mini-site. A documentation site mounts the
paper like any other.

After a new compilation of `paper.tex`, write the sum of the new PDF in `paper.toml`
(`sha256sum paper.pdf`; a build prints it when the two differ).

License: MIT, like paper-helper.
