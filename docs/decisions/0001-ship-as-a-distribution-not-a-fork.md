---
status: accepted
date: 2026-12-27
decision-makers: [tkoyama010]
consulted: []
informed: []
---

# Ship as a Distribution over Tau, Not a Fork

## Context and Problem Statement

The project this repository exists for is "oh-my-tau": a batteries-included way to use Tau, the small readable coding agent. The obvious way to build one is the way `oh-my-pi` built its own: fork the agent, add the missing pieces to the fork, and ship the fork. The alternative is to keep the upstream agent untouched and ship a distribution on top of it — a package that depends on Tau and adds extensions, prompts, skills and a theme.

Tau's core is deliberately minimal and its extension API covers tools, slash commands, lifecycle hooks, permission gates, system-prompt sections, providers, RPC commands and custom message renderers. Nearly everything a batteries-included surface needs can be expressed through that API. But some things cannot: the agent loop, the TUI core, and the provider runtime are not reachable from an extension.

Which of the two shapes should this project take?

## Decision Drivers

* Upgrade cost: a fork must be rebased against a fast-moving upstream; a distribution bumps a version.
* Tau is an educational project that changes quickly, so divergence is expensive.
* The value of this project is the assembled surface, not a modified agent core.
* Users may already have Tau installed and configured; the distribution must not fight that.
* Some capabilities (LSP, subagents, plan mode, permission gates) must still be deliverable.

## Considered Options

* Fork Tau and add the missing features to the fork
* Ship a distribution that depends on Tau and uses its extension API
* Contribute the missing features upstream and ship nothing

## Decision Outcome

Chosen option: "Ship a distribution that depends on Tau and uses its extension API", because every capability that was checked is reachable through the extension API, and none of the ones that are not is currently required.

The extension API was audited before choosing, against the published surface of `tau_coding.extensions`:

* subagents ship as a built-in extension (`agent`, `get_subagent_result`, `steer_subagent`);
* slash commands, prompt sections and prompt guidelines are `register_command`, `add_prompt_section` and `add_prompt_guideline`;
* permission gates are the `tool_call` hook, which can rewrite or veto a call;
* a replacement for a built-in tool is a new tool name plus `set_disabled_tools` for the original;
* providers come from `register_provider` and `register_local_backend`;
* headless and RPC entry points already exist as `--print` and `register_rpc_command`.

### Consequences

* Good, because upgrading is `tau>=0.5,<0.6` moving forward instead of a rebase.
* Good, because Tau's own test suite keeps guarding the code this project builds on.
* Good, because nothing in the agent core diverges, so a Tau bug report stays a Tau bug report.
* Good, because a Tau the user already configured keeps working: sessions and credentials stay in `~/.tau`.
* Bad, because capabilities that live in the agent loop, the TUI core or the provider runtime are out of reach, and a fork becomes necessary if one of them is ever required.
* Bad, because the distribution can break when Tau changes the extension API; the weekly prerelease job and the upper bound exist to make that visible early.

### Confirmation

Compliance with this decision is confirmed by:

1. `pyproject.toml` declares `tau` as a dependency and vendors no Tau source.
2. The entry point runs `tau --extension <bundled dir>` rather than patching Tau.
3. Every added capability arrives as an extension under `src/oh_my_tau/extensions/`.
4. A change that requires touching the agent loop is treated as a signal to revisit this record, not as a reason to fork quietly.

## Pros and Cons of the Options

### Fork Tau and add the missing features to the fork

* Good, because any part of the agent is modifiable, including the loop, the TUI and the provider runtime.
* Good, because the shipped experience is exactly the intended one, with no dependency resolution involved.
* Neutral, because the fork can still be published to PyPI under its own name.
* Bad, because every upstream release is a rebase, and Tau moves quickly.
* Bad, because upstream tests only guard the fork to the extent they are kept running against it.
* Bad, because the distribution would ship a second Tau, which competes with the one the user already has.

### Ship a distribution that depends on Tau and uses its extension API

* Good, because upgrades are dependency bumps.
* Good, because the extension API is the documented, supported surface, so relying on it is not relying on internals.
* Good, because the bundled surface stays small and reviewable: one entry point plus one extension directory.
* Neutral, because it constrains the design to what extensions can express.
* Bad, because the extension API can change under the project, which is a real risk for a distribution.

### Contribute the missing features upstream and ship nothing

* Good, because the features would benefit every Tau user, not just users of this distribution.
* Good, because there would be nothing to maintain.
* Neutral, because it is compatible with the chosen option rather than exclusive with it.
* Bad, because it makes the project's existence depend on upstream accepting each change.
* Bad, because it does not deliver a batteries-included surface now.

## More Information

* [ADR-0002](0002-automate-releases-with-release-please.md) — how a dependency bump becomes a release.
* Tau's extension API: [https://twotimespi.dev/guides/extensions/](https://twotimespi.dev/guides/extensions/)
* The fork this decision was weighed against: [https://github.com/can1357/oh-my-pi](https://github.com/can1357/oh-my-pi)
