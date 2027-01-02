---
status: accepted
date: 2026-12-30
decision-makers: [tkoyama010]
consulted: []
informed: []
---

# Publish the Talk Deck with the Python Toolchain

## Context and Problem Statement

The talks about this project need slides, and the first one is the PyCon mini Shizuoka 2027 talk whose subject is this repository: build a batteries-included agent on Tau by using it as a library. The deck has to live somewhere, be reviewable, be reachable from the repository, and be translated later — the same way the documentation is.

Where should the deck live, what should build it, and how should a reviewer see it before it is published?

## Decision Drivers

* **One toolchain.** This is a personal project: the deck builds with Python, the way the documentation does. A second ecosystem is a second set of dependencies to keep current, and that cost is not worth paying for slides.
* **Translated the same way as the documentation.** The documentation reaches Japanese through gettext catalogs and Transifex. The deck should reach it through the same flow, not through a deck-specific locale file that only this deck reads.
* **Reviewable in a pull request**: the deck source is text, so a change to it can be read like a change to the documentation.
* **Reachable from the repository**: a reader who finds the project should be able to find the talk without a separate deployment to maintain.
* **Preview before publishing**: a deck change that breaks the layout should be visible in the pull request, not after a release.

## Considered Options

* `sphinx-revealjs`, so the deck builds with the Sphinx the documentation already uses
* Slidev, which the maintainer's other repositories use
* Marp or a plain Markdown-to-PDF pipeline
* Slides kept outside the repository
* Google Slides or another hosted editor

## Decision Outcome

Chosen option: "`sphinx-revealjs`", because it is the only option that satisfies the first two drivers: it is a Sphinx builder, so the deck builds with the toolchain the documentation already installs, and its strings land in gettext catalogs that the existing Transifex filters can carry.

The deck is a second Sphinx project under `slides/`: its own `conf.py`, `index.md`, `Makefile`, and its own `pot/` and `locale/` directories, mirroring the documentation. `sphinx-revealjs` turns the document structure into reveal.js sections — the title is the cover, each second-level heading is a slide, and `revealjs-notes` blocks become speaker notes. Building is `sphinx-build -b revealjs`, which is the same command shape the documentation build already uses.

The catalogs are generated with `make gettext` in `slides/`, and `transifex.yml` carries a second filter that maps `slides/pot` to `slides/locale/<lang>/LC_MESSAGES`, next to the documentation's filter. Translation is therefore a locale directory, not a deck-specific format.

### Consequences

* Good, because the repository needs one toolchain: `uv run --group slides sphinx-build -b revealjs slides slides/_build`. No Node, no lock file in a second ecosystem, no Dependabot configuration for it.
* Good, because the deck's strings reach Transifex through the same catalogs and filters as the documentation, so translating the deck is the workflow that already exists.
* Good, because a deck change is a pull request against text, reviewable next to the code it talks about.
* Good, because the preview URL for a pull request shows the deck as it will be presented, before it is published.
* Neutral, because GitHub Pages serves the deck from `gh-pages` under `/slides/`, so the site needs Pages enabled once.
* Neutral, because the deck is a second Sphinx project: one more build command, one more set of catalogs, one more thing to keep in step with the documentation's.
* Bad, because the authoring loop is a Sphinx build rather than a dev server with hot reload, and a deck is edited by rearranging. `sphinx-autobuild` softens it, but it is still a rebuild.
* Bad, because theming is Sphinx theming: reveal.js themes and CSS, not the layouts a deck tool would ship, so a two-column slide or an image on the right is written by hand.

### Confirmation

Compliance is confirmed by:

1. `slides/` is a Sphinx project with `sphinx_revealjs` and `myst_parser` in its `conf.py`, and no `package.json`.
2. The deck's catalogs live in `slides/pot/` and `slides/locale/`, and `transifex.yml` carries a filter for them.
3. `.github/workflows/deploy-slides.yml` and `.github/workflows/preview-slides.yml` build with `uv run --group slides`, not with a Node toolchain.
4. A pull request that changes the deck shows a preview link before it is merged.

## Pros and Cons of the Options

### `sphinx-revealjs`

* Good, because it is Python: the deck builds with the Sphinx the documentation already installs, so the project keeps one toolchain.
* Good, because the deck's strings use the gettext catalogs and the Transifex filters the documentation already has, so translating the deck reuses the existing flow rather than inventing one.
* Good, because reveal.js brings speaker notes and fragments, and its PDF export goes through Playwright — Python, not a second JavaScript tool.
* Good, because the deck and the documentation are written in the same markup, so a paragraph can move between them.
* Neutral, because it is a Sphinx builder: the deck is a second Sphinx project in the repository, with its own build command, catalogs and configuration.
* Neutral, because Read the Docs builds one configuration per project, so the deck is published from GitHub Pages rather than from the documentation site.
* Bad, because the authoring loop is a Sphinx build rather than a dev server with hot reload.
* Bad, because theming is Sphinx theming, so deck layouts are written by hand.

### Slidev

* Good, because it ships a presenter mode, layouts, transitions and a dev server with hot reload, which is a better loop for writing a deck.
* Good, because the maintainer's other repositories already publish Slidev decks, so the workflows are known.
* Bad, because it needs Node: a second ecosystem, its own lock file, and its own dependency updates, which is the cost this decision refuses to pay.
* Bad, because its strings live in a deck-specific locale file that only Slidev reads, so the deck would not be translated through the flow the documentation already uses.

### Marp or a plain Markdown-to-PDF pipeline

* Good, because it produces a PDF directly.
* Neutral, because it is another deck convention rather than the one the documentation's toolchain provides.
* Bad, because Marp is Node too, so it fails the first driver for the same reason as Slidev.
* Bad, because there is no built-in preview deployment, so the preview machinery would have to be written here.
* Bad, because a PDF is not a deck a reader can open on the web, and the documentation's translation flow cannot reach it.

### Slides kept outside the repository

* Good, because the repository stays focused on the package.
* Neutral, because the deck could still be linked from the README.
* Bad, because the deck drifts from the project it describes, and nothing in review notices.
* Bad, because the material that explains the design decisions lives somewhere the decisions do not.

### Google Slides or another hosted editor

* Good, because non-technical collaborators can edit it.
* Neutral, because the maintainer is the only author.
* Bad, because the source is not in version control, so there is no review and no history.
* Bad, because the translation flow used for the documentation cannot reach it.

## More Information

* [sphinx-revealjs](https://sphinx-revealjs.readthedocs.io/), [reveal.js](https://revealjs.com/), [the deck](https://tkoyama010.github.io/oh-my-tau/slides/).
* [ADR-0001](0001-ship-as-a-distribution-not-a-fork.md) — the talk's subject, and the record that says this project is a distribution rather than a fork.
* [ADR-0002](0002-automate-releases-with-release-please.md) — the release machinery the deck's build follows.
