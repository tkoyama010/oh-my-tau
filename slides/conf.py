"""Sphinx configuration for the talk deck.

The deck is a Sphinx project so that it builds with the toolchain the
documentation already uses, and so that its strings go through the same gettext
catalogs that reach Transifex. `sphinx-revealjs` turns the document structure
into reveal.js sections: the title is the cover, and each second-level heading
is a slide.
"""

from __future__ import annotations

project = "oh-my-tau talk"
author = "Tetsuo Koyama"

extensions = [
    "myst_parser",
    "sphinx_revealjs",
]

myst_enable_extensions = ["colon_fence"]

# reveal.js theme, and speaker notes written as comments in the source.
revealjs_style_theme = "black"
revealjs_notes_from_comments = True

# Translation: the same layout as the documentation, so the catalogs can go to
# Transifex through the same filters.
language = "en"
locale_dirs = ["locale/"]
gettext_compact = False

exclude_patterns = ["_build", "pot"]
