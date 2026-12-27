# Distribution, Not a Fork

`oh-my-tau` does not modify Tau. It depends on it:

```toml
dependencies = ["tau"]
```

The entry point runs `tau --extension <bundled dir>` and gets out of the way.
Everything this project adds arrives through Tau's extension API.

## Why

A fork of a fast-moving upstream costs a rebase per release, and it ships a
second Tau that competes with the one the user already has. A distribution costs
a version bump instead, and Tau's own test suite keeps guarding the code this
project builds on.

The trade is real: capabilities inside the agent loop, the TUI core or the
provider runtime cannot be reached from an extension. That is the point at which
a fork would become necessary, and the decision is recorded in
[ADR-0001](../decisions/0001-ship-as-a-distribution-not-a-fork.md) together with
the extension API audit that justified it.

## What that buys, concretely

| Concern | Where it lives |
| --- | --- |
| Tools, commands, hooks, providers | `src/oh_my_tau/extensions/` |
| Which Tau version is supported | `dependencies = ["tau>=0.5,<0.6"]` |
| Upstream API drift | the weekly prerelease job (`.github/workflows/nightly.yml`) |

The upper bound stops a breaking Tau from reaching users; the nightly job makes
sure the project notices the breaking change before the bound has to be raised.

## Related

- [ADR-0001: Ship as a Distribution over Tau, Not a Fork](../decisions/0001-ship-as-a-distribution-not-a-fork.md)
- [Add an Extension](../howtos/add-an-extension.md)
