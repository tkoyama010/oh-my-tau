---
status: proposed
date: 2026-12-27
decision-makers: [tkoyama010]
consulted: []
informed: []
---

# Keep Architecture Diagrams as Mermaid C4 Fences, Not Structurizr DSL

## Context and Problem Statement

oh-my-tau has no architecture diagram. The only description of how the pieces fit together is prose: the README's "Not a fork" section and [docs/explanation/distribution-not-a-fork.md](../explanation/distribution-not-a-fork.md) explain that a console script execs Tau with a bundled extension directory, that one extension registers a slash command, and that Tau itself is a dependency rather than vendored code. The release and documentation tooling around that is described in separate pages. A reader who wants to know which component talks to which still has to reconstruct it from the source.

[Structurizr DSL](https://docs.structurizr.com/dsl) is the C4 model's reference implementation: one text model from which several C4 views are generated, so a renamed container changes in one place. Should oh-my-tau adopt Structurizr DSL as the source of truth for its architecture diagrams, or describe its architecture with a lighter diagrams-as-code tool?

## Decision Drivers

* **Toolchain already in place**: contributors install `uv` only (see [AGENTS.md](../../AGENTS.md)). This repository has no JavaScript build and no second runtime. A diagram tool must not be the reason a third one appears on every machine and in CI.
* **Reviewable in a PR diff**: diagram source must be plain text that a reviewer reads in the GitHub diff, like the code it describes.
* **Rendered where it lives**: GitHub renders Mermaid fences in Markdown, and the documentation build is Sphinx with MyST for Read the Docs. A diagram that needs a pre-render step is a diagram that goes stale.
* **Generated-artifact policy**: `dist/` is built, not committed, and AGENTS.md forbids committing generated artifacts. Exported SVG, PNG or HTML diagrams would violate the same rule.
* **Model size**: the system is one console entry point, one bundled extension, and one dependency. That is a context view and a container view, not a component catalogue.
* **Consistency across views**: a modelling tool earns its cost only when several views must agree with each other; hand-maintained views drift.
* **Maintenance cost**: a single maintainer carries every pinned dependency and CI step added here.
* **Cross-repository consistency**: the same question is open for the maintainer's other packages, so this record should be readable as a decision that can be reused there rather than one that quietly commits them.

## Considered Options

* Do nothing; keep the architecture description in prose.
* Write Mermaid C4 fences in Markdown, rendered by GitHub and by the docs build.
* Use Structurizr DSL as the model, exporting Mermaid or PlantUML for embedding.
* Adopt Structurizr DSL here as a pilot for the maintainer's other repositories.
* Write C4-PlantUML text and render it in the docs build.

## Decision Outcome

Chosen option: "Write Mermaid C4 fences in Markdown, rendered by GitHub and by the docs build" (proposed, not yet accepted), because it renders where the documentation already lives with no build step and no third runtime, while Structurizr DSL would add a Java or Docker toolchain to contributor machines and CI to produce views for a model that has two levels.

Structurizr's distinguishing feature is one model generating many consistent views, and that feature does not pay for its toolchain at this model size. The trade is recorded honestly below: Mermaid C4 is not the C4 reference implementation, and nothing checks the views against each other. If the architecture grows to the point where several views must stay consistent, the third option becomes the cheaper one and this record should be superseded.

This is deliberately the same conclusion the maintainer's other packages reached for the same question. It is recorded here as well because the reasoning is easiest to check against the smallest system, and because a reusable decision needs a home that is not tied to the package that raised it.

### Consequences

* Good, because a diagram is a fenced block in a Markdown or MyST file: it is reviewed in the diff, and GitHub renders it with no build step.
* Good, because no contributor installs Java or Docker, and no CI step, pinned action, or generated image is added to a repository whose contributor toolchain is `uv` alone.
* Good, because the same fence renders in the Sphinx docs, so the diagram and the surrounding prose cannot diverge across two copies.
* Good, because the decision transfers to the maintainer's other packages without a trial period, since it adds nothing that would have to be trialled.
* Bad, because Mermaid's C4 syntax mirrors PlantUML's and covers a subset of the notation, so the diagrams are C4-shaped rather than strict C4.
* Bad, because Mermaid offers little control over layout, so a large diagram has to be split rather than rearranged.
* Bad, because nothing enforces agreement between the context and container views; a rename must be applied by hand in each fence.
* Bad, because there is no machine-readable architecture model for other tooling to consume later.
* Neutral, because the documentation build needs a Mermaid directive (`sphinxcontrib-mermaid`) for the fences to render on Read the Docs; that is one documentation-only dependency, added when the first diagram lands rather than now.

### Confirmation

Compliance is confirmed at review time: a diagram added under `docs/` is a `mermaid` fence in a Markdown or MyST file, and a pull request that adds a diagram toolchain (Java, Docker, or a Node diagram CLI), a committed generated diagram image, or a new CI step for diagrams is rejected unless it supersedes this record. The ADR status moves from `proposed` to `accepted` or `rejected` after discussion in the pull request that carries this record.

## Pros and Cons of the Options

### Do nothing; keep the architecture description in prose

Leave [docs/explanation/distribution-not-a-fork.md](../explanation/distribution-not-a-fork.md) and the README as the description of the architecture.

* Good, because it adds nothing to maintain and nothing to the contributor's toolchain.
* Good, because prose can explain intent and history, which a diagram cannot.
* Bad, because a reader still reconstructs the component boundaries and the data flow from source.
* Bad, because the description can drift from the code with nothing to compare it against.

### Write Mermaid C4 fences in Markdown (proposed)

Add `C4Context` and `C4Container` fences to the explanation pages; GitHub renders them, and the Sphinx build renders them for Read the Docs.

* Good, because GitHub renders Mermaid in Markdown natively, with no build step and no CI job.
* Good, because the source is text and lives next to the prose it illustrates, so both change in one diff.
* Good, because Mermaid is already the diagram convention readers recognise in Markdown repositories, and it needs no runtime beyond the browser that renders it.
* Neutral, because the docs build needs a Mermaid directive (`sphinxcontrib-mermaid`) if the diagrams are to appear on Read the Docs; that is one documentation-only dependency.
* Bad, because Mermaid C4 is a PlantUML-compatible subset, not the C4 reference implementation.
* Bad, because layout is largely automatic, so an over-full view cannot be hand-arranged.
* Bad, because each view is a separate fence, so consistency between views is a review responsibility rather than a tool guarantee.

### Use Structurizr DSL as the model

Keep `workspace.dsl` in the repository, view it with the `playground` or `local` command, and `export` it to Mermaid, PlantUML, or a static HTML site for the docs.

* Good, because it is the C4 model's reference implementation, maintained by the author of C4, and Apache-2.0 licensed.
* Good, because one model generates every view, so a renamed container is corrected once.
* Good, because `playground`, `local`, and `export` are free and open source, so no licence is needed for this use; only the `server` command is licensed.
* Neutral, because the export step is a build step: the exported Mermaid or PlantUML is a generated artifact, which this repository's policy says not to commit.
* Bad, because the binaries ship as a Docker image or a Java `.war`, so contributors and CI need Docker or a Java runtime alongside `uv`.
* Bad, because the export formats do not support all the shapes and features of the Structurizr renderer, so what reviewers see locally is not exactly what the docs show.
* Bad, because the value of a single model is only realised with several views; at two views it is toolchain cost without the payoff.

### Adopt Structurizr DSL here as a pilot for the maintainer's other repositories

Keep `workspace.dsl` here, accept the Docker or Java dependency in this repository's documentation build, and let the result decide whether the other packages adopt it.

* Good, because this is the smallest model of the maintainer's repositories, so a toolchain cost is paid on the least complex system.
* Good, because the playground runs in a browser with no install, so a pilot can start before any CI change is made.
* Good, because a decision validated here is cheaper to apply elsewhere than a decision made on a larger system and then carried here.
* Neutral, because a pilot only answers the question if the export step is exercised where it would be used, which is the part that costs.
* Bad, because the documentation build would need Docker or Java, which is exactly the toolchain driver this repository currently does not have to trade away.
* Bad, because a pilot that is abandoned leaves a `workspace.dsl` and a CI step behind in a repository whose value is being small.
* Bad, because the pilot answers a question this repository does not need answered: its architecture has two levels, and the tool's advantage appears at three or more.

### Write C4-PlantUML text and render it in the docs build

Keep `.puml` files with the C4-PlantUML standard library and render them during the Sphinx build.

* Good, because C4-PlantUML implements the C4 notation closely, including the shapes Mermaid omits.
* Good, because Graphviz layout quality is better than Mermaid's on dense diagrams.
* Bad, because the docs build then needs a PlantUML renderer (Java or a remote service), which is the same toolchain objection raised against Structurizr DSL.
* Bad, because PlantUML source is not rendered by GitHub, so the diagram is invisible in the pull request diff.

## More Information

* [Structurizr DSL](https://docs.structurizr.com/dsl), [`export` command](https://docs.structurizr.com/export), [`local` command](https://docs.structurizr.com/local), [commands and licensing](https://docs.structurizr.com/commands), and [binaries](https://docs.structurizr.com/binaries).
* [Mermaid C4 diagrams](https://mermaid.js.org/syntax/c4.html).
* [The C4 model](https://c4model.com/) and [C4-PlantUML](https://github.com/plantuml-stdlib/C4-PlantUML).
* [docs/explanation/distribution-not-a-fork.md](../explanation/distribution-not-a-fork.md), the prose this record would accompany.
* [ADR-0000](0000-use-markdown-architectural-decision-records.md) for the record format used here.
