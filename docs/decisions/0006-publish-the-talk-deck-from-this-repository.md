---
status: accepted
date: 2026-12-30
decision-makers: [tkoyama010]
consulted: []
informed: []
---

# Publish the Talk Deck from This Repository

## Context and Problem Statement

The talks about this project need slides, and the first one is the PyCon mini Shizuoka 2027 talk whose proposal is [ADR-shaped itself](0001-ship-as-a-distribution-not-a-fork.md): build a batteries-included agent on Tau by using it as a library. The deck has to live somewhere, be reviewable, be reachable from the repository, and be translated later — the same way the documentation is.

Where should the deck live, what should build it, and how should a reviewer see it before it is published?

## Decision Drivers

* **Reviewable in a pull request**: the deck source is text, so a change to it can be read like a change to the documentation.
* **No second toolchain for contributors**: this repository already requires Python and `uv`; the deck should not add a runtime to the daily loop, only to the deck's own directory.
* **Reachable from the repository**: a reader who finds the project should be able to find the talk without a separate deployment to maintain.
* **Preview before publishing**: a deck change that breaks the layout should be visible in the pull request, not after a release.
* **Translatable later**: the deck is written in English first and translated to Japanese afterwards, so the strings must be separated from the layout from the start.
* **Consistency with the maintainer's other repositories**, which already publish Slidev decks to GitHub Pages.

## Considered Options

* Slidev under `slides/`, deployed to GitHub Pages from `gh-pages`, with a pull request preview
* Marp or a plain Markdown-to-PDF pipeline
* Slides kept outside the repository
* Google Slides or another hosted editor

## Decision Outcome

Chosen option: "Slidev under `slides/`, deployed to GitHub Pages from `gh-pages`, with a pull request preview", because it keeps the deck as text in this repository, gives it a preview URL per pull request, and reuses the machinery the maintainer's other repositories already run.

The deck's strings live in `slides/locales/en.yml` and are referenced as `{{ $t("key") }}`, so the Japanese translation is a second locale file rather than an edit to the slides. The layout is written once.

`slides/` carries its own `package.json` and `package-lock.json`, so the Node toolchain is confined to the deck: `uv sync` and `uv run pytest` do not need it, and CI installs it only for the two workflows that build the deck.

### Consequences

* Good, because a deck change is a pull request against text, reviewable next to the code it talks about.
* Good, because the preview URL for a pull request shows the deck as it will be presented, before it is published.
* Good, because the translation is additive: a locale file, not a fork of the deck.
* Good, because the repository stays the single place where the project's material lives: code, docs, ADRs and the talk.
* Neutral, because GitHub Pages serves the deck from `gh-pages` under `/slides/`, so the site needs Pages enabled once.
* Bad, because the deck adds Node dependencies that have to be updated, which Dependabot does not cover here yet.
* Bad, because a second language means two files to keep in step; the deck has no check that they agree.

### Confirmation

Compliance is confirmed by:

1. `slides/slides.md` contains no presentation text of its own: every sentence is a `$t()` key.
2. `slides/locales/en.yml` holds the English strings, and a later `ja.yml` holds the Japanese ones.
3. `.github/workflows/deploy-slides.yml` builds and publishes the deck from `main`, and `.github/workflows/preview-slides.yml` publishes a preview per pull request.
4. A pull request that changes the deck shows a preview link before it is merged.

## Pros and Cons of the Options

### Slidev under `slides/`

* Good, because the deck is Markdown with Vue components, so it is text and it is reviewable.
* Good, because it ships a presenter mode, export to PDF, and a build that produces a static site.
* Good, because the maintainer's other repositories already use it, so the workflows are known.
* Neutral, because it needs Node, confined to `slides/`.
* Bad, because the toolchain is another set of dependencies to keep current.

### Marp or a plain Markdown-to-PDF pipeline

* Good, because it is smaller and produces a PDF directly.
* Good, because the source is plain Markdown with fewer conventions.
* Neutral, because it would be a second deck toolchain for the maintainer rather than the same one.
* Bad, because there is no built-in preview deployment, so the preview machinery would have to be written here.
* Bad, because interactive elements — code highlighting with themes, layouts — are more limited.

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

* [Slidev](https://sli.dev/), [the deck](https://tkoyama010.github.io/oh-my-tau/slides/).
* [ADR-0001](0001-ship-as-a-distribution-not-a-fork.md) — the talk's subject, and the record that says this project is a distribution rather than a fork.
* [ADR-0002](0002-automate-releases-with-release-please.md) — the release machinery the deck's build follows.
