# oh-my-tau

Building a batteries-included agent on Tau, as a library

PyCon mini Shizuoka 2027 · Tetsuo Koyama

```{revealjs-notes}
One message: you can assemble a batteries-included agent on top of Tau without forking it.
```

## Agenda

- **What Tau gives you** — a loop, three layers, an event stream, tools, sessions
- **Using it as a library** — the middle layer is portable, the events are the contract
- **What we built on top** — eleven bundled extensions behind the extension API
- **Keeping up** — nightly prereleases, automated releases, docs in two languages

```{revealjs-notes}
One message: four steps, from the library to the distribution.
```

## Agents are something you assemble

**Using** an agent

- Pick the one with the features you need
- Wait for the feature you are missing
- Live with the defaults

**Assembling** an agent

- Pick a foundation you can read
- Add the parts you need yourself
- Own the defaults

```{revealjs-notes}
One message: agents are becoming something you assemble, and assembling means choosing a foundation.
```

## Tau is three layers

The split is the reason it can be used as a library.

```text
tau_coding   CLI, TUI, tools, settings, sessions
tau_agent    the portable brain: messages, tools, events, the loop
tau_ai       provider-neutral model layer
```

- `tau_ai` speaks to providers, so swapping a model does not touch the agent
- `tau_agent` is the portable brain
- `tau_coding` is the application

```{revealjs-notes}
One message: the middle layer is portable, so Tau is a library and not only an application.
```

## The event stream is the contract

Everything the frontend shows comes from typed events.

- The TUI, `--print`, JSON mode and a custom frontend all consume the same events
- A tool is a schema plus an async function, so adding one does not touch the loop
- Sessions are append-only JSONL, which makes resume, branch and compaction possible

```python
from tau_agent import AgentHarness, AgentHarnessConfig

config = AgentHarnessConfig(model="...", system="...", provider=..., tools=[...])
harness = AgentHarness(config)
async for event in harness.prompt("add tests for cli.py"):
    render(event)
```

```{revealjs-notes}
One message: the typed event stream is the contract, so the frontend is replaceable.
```

## The extension API

The supported seam between your code and the agent.

| What you want | Where it goes |
| --- | --- |
| A tool the model can call | `tau.register_tool(...)` |
| A slash command | `tau.register_command(...)` |
| A permission gate or audit hook | `tau.on("tool_call", ...)` |
| Always-on context for the model | `tau.add_prompt_section(...)` |
| A model provider | `tau.register_provider(...)` |
| A command in headless mode | `tau.register_rpc_command(...)` |

```{revealjs-notes}
One message: the extension API is the supported seam, and it covers tools, commands, hooks, prompts, providers and RPC.
```

## oh-my-tau: a dependency, not a fork

```toml
dependencies = ["tau>=0.5,<0.6"]
```

- Upgrades are a version bump, not a rebase
- Upstream's tests keep guarding the code we build on
- Nothing in the agent core diverges, so a Tau bug stays a Tau bug
- The limit is honest: the agent loop, the TUI core and the provider runtime are out of reach

```{revealjs-notes}
One message: a dependency plus an extension directory beats a fork.
```

## What ships in the box

Eleven extensions, each one a separate unit with its own tests.

| Extension | What it does |
| --- | --- |
| `rtk` | rewrites bash commands through rtk for token savings |
| `web_access` | web search and page reading |
| `plan_mode` | plan first, touch nothing until it is approved |
| `approval_gate` | confirm bash, write and edit before they run |
| `anchored_edit` | an edit that refuses to land on a changed line |
| `memory` | notes that survive the session |
| `lsp` | hover, definition, references, rename |
| `dap` | debugger over the Debug Adapter Protocol |
| `browser` | navigate, read, click, screenshot |
| `curated` | providers, theme and prompt guidelines |
| `omt` | the `/omt` command |

```{revealjs-notes}
One message: eleven extensions ship in the box, and each one is a separate, testable unit.
```

## Keeping up is a mechanism

The distribution is only worth it if upgrades are cheap.

- A weekly job installs the prerelease Tau and runs the suite against it
- The dependency has an upper bound, so a breaking release cannot reach users silently
- Conventional Commits drive Release Please: the version and the changelog come from the messages
- Releases publish to PyPI through OIDC with build provenance attestations

```{revealjs-notes}
One message: keeping up with upstream is a mechanism, not a habit.
```

## The rest of the machinery

A small project still needs gates.

- Required checks: lint, types, tests on three platforms and three Python versions
- Documentation on Read the Docs, translated through Transifex, with Japanese in the repository
- Repository settings and branch rules live in Terraform, not in a settings page
- Architecture decisions are recorded as ADRs, including the one that says "not a fork"

```{revealjs-notes}
One message: the same machinery a library-based project needs — gates, releases, docs, repository settings.
```

## Take this home

- Read the agent core. It is small enough that reading it changes what you build
- Find the seam. If it is exposed as an API, you do not need a fork
- Start with one extension: a command, a hook, a tool. Ship it, then add the next
- Keep the upgrade path cheap, or you will pay for it every release

The distribution is on PyPI: `uv tool install oh-my-tau`.

```{revealjs-notes}
One message: read the library, find the seam, build your agent on it.
```

## Links

- [Tau](https://github.com/huggingface/tau)
- [oh-my-tau](https://github.com/tkoyama010/oh-my-tau)
- [oh-my-tau documentation](https://oh-my-tau.readthedocs.io/)
- [Tau extension guide](https://twotimespi.dev/guides/extensions/)
- [ADR-0001: distribution, not a fork](https://github.com/tkoyama010/oh-my-tau/blob/main/docs/decisions/0001-ship-as-a-distribution-not-a-fork.md)

Thank you. Questions welcome — in the hallway, or as an issue on GitHub.

```{revealjs-notes}
One message: the links are the takeaway.
```
