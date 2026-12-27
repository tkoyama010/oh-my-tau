# Architecture

Two views, in C4 terms: who uses the system, and what the pieces inside it are.
Both are Mermaid fences, so GitHub and the documentation build render them with
no build step. Why that is the choice, and what it costs, is recorded in
[ADR-0004](../decisions/0004-use-structurizr-dsl-for-architecture-diagrams.md).

## Context

```{mermaid}
C4Context
    title oh-my-tau in context
    Person(developer, "Developer", "Runs the agent from a terminal")
    System(omt, "oh-my-tau", "Console script that runs Tau with bundled extensions")
    System_Ext(tau, "Tau", "The coding agent, installed as a dependency")
    System_Ext(provider, "Model provider", "Anthropic, OpenAI, opencode, a local model, ...")

    Rel(developer, omt, "runs")
    Rel(omt, tau, "execs, passing --extension")
    Rel(tau, provider, "requests completions")
```

## Containers

```{mermaid}
C4Container
    title oh-my-tau containers
    Person(developer, "Developer")
    Container(cli, "oh_my_tau.cli", "Python", "Puts its own environment first on PATH, then replaces itself with Tau")
    Container(extensions, "Bundled extensions", "Python", "Register tools, commands and hooks through Tau's extension API")
    Container_Ext(tau, "Tau", "Python", "Agent loop, TUI, providers")
    ContainerDb_Ext(home, "~/.tau", "Filesystem", "Sessions, credentials, state")

    Rel(developer, cli, "oh-my-tau ...")
    Rel(cli, tau, "execvp")
    Rel(cli, extensions, "passes --extension")
    Rel(extensions, tau, "registers through the extension API")
    Rel(tau, home, "reads and writes")
```

The entry point holds no state and does no work of its own: it decides which Tau
to run, passes the bundled extension directory, and replaces its process with
Tau. Everything this distribution adds arrives through the extension API, which
is what makes upgrading a dependency bump rather than a rebase.

## Related

- [Distribution, Not a Fork](distribution-not-a-fork.md) — the reasoning behind this shape.
- [Release Process](release-process.md) — the tooling around the code, which these views leave out.
- [ADR-0004](../decisions/0004-use-structurizr-dsl-for-architecture-diagrams.md) — why the diagrams are Mermaid fences.
