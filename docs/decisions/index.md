# Architecture Decision Records

This directory holds oh-my-tau's [Architecture Decision Records (ADRs)](https://adr.github.io/madr/),
recorded using the [MADR 4.0.0](https://github.com/adr/madr/tree/4.0.0) format.

Architecturally significant decisions — whether they concern the architecture, the code, or tooling —
are captured here so that the *why* behind a decision is preserved alongside the code it governs.
Records travel through the same review/PR flow as code and use the `NNNN-title-with-dashes.md`
filename convention so they stay discoverable and sortable.

To add a new record, copy [`adr-template.md`](adr-template.md) to `NNNN-your-title-with-dashes.md`
and fill in the sections. See [ADR-0000](0000-use-markdown-architectural-decision-records.md) for a
worked example.

- [0000](0000-use-markdown-architectural-decision-records.md) — Use Markdown Architectural Decision Records
- [0001](0001-ship-as-a-distribution-not-a-fork.md) — Ship as a Distribution over Tau, Not a Fork
- [0002](0002-automate-releases-with-release-please.md) — Automate Releases with Release Please
- [0003](0003-use-the-pi-coding-agent-from-github-actions.md) — Use the Pi Coding Agent from GitHub Actions
- [0004](0004-use-structurizr-dsl-for-architecture-diagrams.md) — Keep Architecture Diagrams as Mermaid C4 Fences
- [0005](0005-use-the-tau-coding-agent-action-from-github-actions.md) — Use the Tau Coding Agent Action from GitHub Actions
- [0006](0006-publish-the-talk-deck-from-this-repository.md) — Publish the Talk Deck with the Python Toolchain

```{toctree}
:maxdepth: 1
:hidden:

0000-use-markdown-architectural-decision-records
0001-ship-as-a-distribution-not-a-fork
0002-automate-releases-with-release-please
0003-use-the-pi-coding-agent-from-github-actions
0004-use-structurizr-dsl-for-architecture-diagrams
0005-use-the-tau-coding-agent-action-from-github-actions
0006-publish-the-talk-deck-from-this-repository
```
