# oh-my-tau

A batteries-included distribution for [Tau](https://github.com/huggingface/tau),
the small, readable coding agent.

Tau ships a minimal core and an extension API. `oh-my-tau` keeps that core
untouched and adds the things you would otherwise assemble by hand: a curated
extension set, prompt guidelines, skills, and a theme, all installed in one
step.

## Not a fork

`oh-my-tau` is a distribution, not a fork. Tau is a dependency:

```toml
dependencies = ["tau"]
```

Tau's extension API already covers most of what a batteries-included agent
needs — tools, slash commands, lifecycle hooks, permission gates, system-prompt
sections, providers, RPC commands, and custom message renderers. Building on
that API instead of forking means:

- upgrades are a dependency bump, not a rebase;
- Tau's test suite keeps guarding the code we build on;
- nothing in the core diverges from upstream.

A fork is only justified when a change has to live in the agent loop, the TUI
core, or the provider runtime itself.

## Install

```sh
uv tool install oh-my-tau
```

Tau is installed as a dependency, and that installed copy is the one that
runs. Provider credentials and sessions live in Tau's own home (`~/.tau`), so a
Tau you already have keeps working.

## Usage

```sh
oh-my-tau
```

The command runs Tau with this distribution's bundled extensions loaded. Every
Tau flag and subcommand passes through unchanged:

```sh
oh-my-tau --print "explain this repo"
oh-my-tau --mode json "add tests for cli.py"
```

To check which distribution is loaded, run `/omt` inside a session.

## Layout

```
src/oh_my_tau/cli.py                    entry point: execs tau with --extension
src/oh_my_tau/extensions/omt/           bundled extension: the /omt command
```

Bundled extensions are loaded with `tau --extension <dir>`, the same mechanism
any other Tau extension uses. Nothing is patched or monkey-patched.

## Development

```sh
python3 -m doctest src/oh_my_tau/cli.py
uv build
```

## Naming

The console script is `oh-my-tau`. The shorter `omt` is deliberately not used:
it is the release binary of an unrelated project that happens to share the
name.

## License

MIT
