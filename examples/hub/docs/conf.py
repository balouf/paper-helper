# Configuration of a documentation site that mounts papers: the extension of
# paper-helper, after MyST and nbsphinx. `paper-helper hub fetch` (or the jobs
# of build-paper.yml) writes each paper of papers.toml to papers/<slug>/.

project = "A package"
author = "Ada Lovelace"
copyright = "2026, Ada Lovelace"

extensions = ["myst_parser", "nbsphinx", "sphinx_copybutton", "paper_helper.sphinx"]
exclude_patterns = ["_build", "**/.ipynb_checkpoints"]
myst_enable_extensions = ["colon_fence", "dollarmath"]
nbsphinx_execute = "never"  # the notebooks of a paper come executed

html_theme = "pydata_sphinx_theme"
html_title = "A package"
html_theme_options = {"show_toc_level": 2}
