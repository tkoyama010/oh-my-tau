# oh-my-tau

[![Documentation Status](https://readthedocs.org/projects/oh-my-tau/badge/?version=latest)](https://oh-my-tau.readthedocs.io/en/latest/?badge=latest)
[![PyPI](https://img.shields.io/pypi/v/oh-my-tau)](https://pypi.org/project/oh-my-tau/)
[![standard-readme compliant](https://img.shields.io/badge/readme%20style-standard-brightgreen.svg)](https://github.com/RichardLitt/standard-readme)

A batteries-included distribution of [Tau](https://github.com/huggingface/tau),
the readable coding agent, for Pythonistas.

Tau ships a minimal core and an extension API. `oh-my-tau` keeps that core
untouched and adds the things you would otherwise assemble by hand: a curated
extension set, prompt guidelines, skills, and a theme, all installed in one
step. It is deliberately a distribution rather than a fork, so upgrading is a
dependency bump instead of a rebase.

## Table of Contents

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Table of Contents](#table-of-contents)
- [Install](#install)
- [Usage](#usage)
  - [Running from a checkout](#running-from-a-checkout)
- [Not a fork](#not-a-fork)
- [Layout](#layout)
- [Development](#development)
- [Naming](#naming)
- [Contributing](#contributing)
- [License](#license)

<!-- mdformat-toc end -->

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

### Running from a checkout

`uv sync --group dev` installs the package in editable mode, so inside a clone
of this repository the console script runs this working tree, extensions
included:

```sh
uv run oh-my-tau
```

Tau flags pass through here too, which is the loop to use while changing the
bundled extensions:

```sh
uv run oh-my-tau --print "explain this repo"
```

Edit `src/oh_my_tau/extensions/`, run the command again, and the change is
live. The wrapper also puts the Tau installed next to the package first on
`PATH`, so the version you exercise is the one in `uv.lock` rather than
whatever `tau` happens to be on your `PATH`.

No install is needed beyond the sync: nothing has to be built or copied for
the checkout to run.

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

## Layout

```
src/oh_my_tau/cli.py                       entry point: execs tau with --extension
src/oh_my_tau/extensions/omt/              bundled extension: the /omt command
src/oh_my_tau/extensions/rtk/              bundled extension: bash rewrites via rtk
src/oh_my_tau/extensions/web_access/       bundled extension: web_search, web_fetch
```

The extensions are loaded with `tau --extension`, so they are ordinary Tau
extensions that happen to ship here. See the
[CLI reference](https://oh-my-tau.readthedocs.io/en/latest/cli/) for what each
one does and what it needs.

Bundled extensions are loaded with `tau --extension <dir>`, the same mechanism
any other Tau extension uses. Nothing is patched or monkey-patched.

## Development

```console
uv sync --group dev
pre-commit install
uv run pytest tests/ src/
uv run --group dev tox
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full setup and the review gates.

## Naming

The console script is `oh-my-tau`. The shorter `omt` is deliberately not used:
it is the release binary of an unrelated project that happens to share the
name.

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and
the [Code of Conduct](CODE_OF_CONDUCT.md) first.

- `main` is protected: every change lands through a pull request.
- Commit messages and pull request titles follow
  [Conventional Commits](https://www.conventionalcommits.org/).
- Releases are automated with Release Please; tags are never created by hand.

## License

MIT
