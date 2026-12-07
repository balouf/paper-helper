# __TITLE_TEXT__

Sources of the paper in [Typst](https://typst.app/): `__PDF__.typ` builds the PDF and
`__WEB__.typ` the web edition, from the same sections. Built by
[paper-helper](https://github.com/balouf/paper-helper).

- `paper-helper build` writes the PDF, the web edition, the notebooks and a bundle to
  `_build/`; `paper-helper site` makes the mini-site of the paper (it needs the `site`
  extra of paper-helper, and pandoc for notebooks).
- On GitHub, `.github/workflows/paper.yml` builds each push. On the default branch it
  publishes the mini-site to GitHub Pages (Settings > Pages > Source: GitHub Actions);
  a tag `v1`, `v2`, … makes a release with the PDF and the bundle.
