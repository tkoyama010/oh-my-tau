---
status: accepted
date: 2026-12-27
decision-makers: [tkoyama010]
consulted: []
informed: []
---

# Use Markdown Architectural Decision Records

## Context and Problem Statement

oh-my-tau is a thin distribution over Tau, and most of its significant choices are about boundaries rather than code: what belongs in the distribution instead of upstream, how releases are cut, and which parts of the Tau API the project is willing to depend on. Those choices are currently explained in the README, in pull request descriptions, and in review comments, which makes the reasoning hard to find once the pull request is closed and easy to contradict later. We want to record decisions made in this project — whether they concern the architecture, the code, or the tooling — in a consistent, version-controllable way. Which format and structure should these records follow?

## Decision Drivers

* The *why* behind a decision must survive longer than the discussion that produced it.
* Records must live in version control and travel through the same review flow as code.
* The format must fit short decisions as comfortably as long ones, since this project makes many small boundary decisions.
* Low overhead matters: a template that takes an hour to fill in will not be used.
* Consistency with the maintainer's other repositories, which already use MADR.

## Considered Options

* MADR 4.0.0 — The Markdown Architectural Decision Records
* Michael Nygard's template
* Sustainable Architectural Decisions — The Y-Statements
* Other templates listed at joelparkerhenderson/architecture_decision_record
* Formless — No conventions for file format and structure

## Decision Outcome

Chosen option: "MADR 4.0.0", because it best fits the decision drivers. It is a lean Markdown template with optional sections, captures any decision (not only pure architecture), and is actively maintained with tooling support. It is also already the convention in the maintainer's other repositories, so contributors meet one format rather than two.

### Consequences

* Good, because the rationale for a decision lives next to the code it governs and is reviewed like code.
* Good, because the `NNNN-title-with-dashes.md` convention keeps records discoverable and sortable.
* Good, because the optional sections (Decision Drivers, Pros and Cons of the Options, Confirmation, More Information) keep short records short.
* Good, because YAML front matter (`status`, `date`, `decision-makers`, `consulted`, `informed`) tracks the lifecycle of a decision.
* Bad, because contributors must learn the template and remember to open a record for significant decisions.
* Neutral, because we adopt MADR as-is rather than forking the template, trading flexibility for staying on a maintained upstream.

### Confirmation

Compliance with this decision will be confirmed by:

1. `docs/decisions/` contains the MADR template (`adr-template.md`) copied from the [MADR 4.0.0 release](https://github.com/adr/madr/tree/4.0.0/template).
2. `docs/decisions/0000-use-markdown-architectural-decision-records.md` records the adoption of the format itself.
3. Subsequent architecturally significant decisions are accompanied by a record, starting with [ADR-0001](0001-ship-as-a-distribution-not-a-fork.md).
4. The `adr-lint` workflow and the `markdownlint-cli2` pre-commit hook lint records on any change touching `docs/decisions/`.

## Pros and Cons of the Options

### MADR 4.0.0 — The Markdown Architectural Decision Records

See [https://adr.github.io/madr/](https://adr.github.io/madr/)

* Good, because it is plain Markdown, satisfying the version-control-friendliness and low-overhead drivers.
* Good, because the structure (Context and Problem Statement → Decision Drivers → Considered Options → Decision Outcome → Pros and Cons of the Options → More Information) scales from one paragraph to several pages.
* Good, because it captures *any* decision, satisfying the generality driver.
* Good, because it ships a markdownlint configuration and an init script, so linting is available without writing rules.
* Neutral, because its optional YAML front matter is adopted here but is not strictly required.
* Bad, because it introduces a documentation convention contributors must learn.

### Michael Nygard's template

See [http://thinkrelevance.com/blog/2011/11/15/documenting-architecture-decisions](http://thinkrelevance.com/blog/2011/11/15/documenting-architecture-decisions)

* Good, because it is the original ADR template and is widely cited.
* Good, because it is minimal: Title, Context, Decision, Status, Consequences.
* Neutral, because its brevity is appealing but leaves no room for comparing options.
* Bad, because it has no "Considered Options" section, so alternatives and their trade-offs go unrecorded.
* Bad, because there is no maintained tooling or canonical Markdown source; many variants exist.

### Sustainable Architectural Decisions — The Y-Statements

See [https://www.infoq.com/articles/sustainable-architectural-design-decisions](https://www.infoq.com/articles/sustainable-architectural-design-decisions)

* Good, because the Y-Statement (In the context of `Z`, facing `Q`, we decided `S` to achieve `B`, accepting `D`) is concise and forces explicit trade-offs.
* Neutral, because it is more a single-sentence pattern than a document template.
* Bad, because it does not scale to multi-option comparisons.
* Bad, because it has less tooling and less adoption than MADR.

### Other templates listed at joelparkerhenderson/architecture\_decision\_record

See [https://github.com/joelparkerhenderson/architecture\_decision\_record](https://github.com/joelparkerhenderson/architecture_decision_record)

* Good, because the list offers many variants, so a niche fit is available.
* Neutral, because choosing a lesser-known template means self-maintaining it.
* Bad, because the variety itself is a cost: less community documentation behind whichever one is picked.

### Formless — No conventions for file format and structure

* Good, because there is no upfront cost and no template to learn.
* Bad, because records drift in style, omit rationale, and become hard to find.
* Bad, because decisions stay scattered across issues and pull requests, which is the situation this record exists to escape.

## More Information

* MADR homepage: [https://adr.github.io/madr/](https://adr.github.io/madr/)
* MADR 4.0.0 release: [https://github.com/adr/madr/releases/tag/4.0.0](https://github.com/adr/madr/releases/tag/4.0.0)
* MADR template: [https://github.com/adr/madr/blob/develop/template/adr-template.md](https://github.com/adr/madr/blob/develop/template/adr-template.md)
