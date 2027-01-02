# Minimal makefile for the deck's Sphinx project.

SPHINXOPTS    ?=
SPHINXBUILD   ?= sphinx-build
SPHINXINTL    ?= sphinx-intl
SOURCEDIR     = .
BUILDDIR      = _build
LOCALEDIR     = locale
POTDIR        = pot

help:
	@$(SPHINXBUILD) -M help "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS) $(O)

.PHONY: help Makefile

# Build the deck
revealjs:
	@$(SPHINXBUILD) -M revealjs "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS) $(O)

# Generate message catalogs (.pot files) for translation
gettext:
	@$(SPHINXBUILD) -b gettext "$(SOURCEDIR)" "$(POTDIR)" -d "$(BUILDDIR)/.doctrees-gettext" $(SPHINXOPTS) $(O)
	@echo
	@echo "Build finished. The message catalogs are in $(POTDIR)."

# Update .po files from .pot files for specified language
# Usage: make update-po LANG=ja
update-po:
	@$(SPHINXINTL) update -p "$(POTDIR)" -l $(LANG)
	@echo
	@echo "Updated .po files for language: $(LANG)"

%: Makefile
	@$(SPHINXBUILD) -M $@ "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS) $(O)
