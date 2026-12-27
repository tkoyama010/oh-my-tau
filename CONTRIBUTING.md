# Contributing to oh-my-tau

Thanks for taking the time to contribute. This document explains how to set up
the project, what the review gates are, and how releases are made.

## Code of Conduct

This project follows the [Contributor Covenant Code of Conduct](CODE_OF_CONDUCT.md).
By participating, you are expected to uphold it. Please report unacceptable
behavior as described in that document.

## Getting Started

- [Prerequisites](#prerequisites)
- [Initial Setup](#initial-setup)
- [Development Workflow](#development-workflow)
- [Code Quality](#code-quality)
- [Testing](#testing)
- [Release Process](#release-process)

## Prerequisites

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- [pre-commit](https://pre-commit.com/)
- git

## Initial Setup

```console
git clone https://github.com/tkoyama010/oh-my-tau.git
cd oh-my-tau
uv sync --group dev
pre-commit install
```

`uv sync --group dev` installs the package in editable mode with Tau, the test
runner, the linter and the type checker.

## Development Workflow

### Creating a Branch

`main` is protected: every change lands through a pull request, and direct
pushes are rejected.

```console
git checkout -b feat/short-description
```

### Committing Changes

Commit messages and pull request titles follow
[Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add a new extension
fix: stop passing a missing extension directory to Tau
docs: describe the bundled extension
ci: run tests on every pull request
```

The release tooling derives the next version from these messages, so the type
matters: `feat` is a minor release, `fix` is a patch, and a `!` after the type
marks a breaking change.

### Opening a Pull Request

Every pull request needs to pass the `lint` and `test` jobs before it can be
merged. Squash merging is used, so the pull request title becomes the commit
message on `main`.

## Code Quality

The same checks run locally and in CI:

```console
uvx ruff check .
uvx ruff format --check .
uv run --group dev mypy src/
```

Or run everything at once through pre-commit, which also checks spelling,
`pyproject.toml`, workflow files and the committed `uv.lock`:

```console
pre-commit run --all-files
```

## Testing

```console
uv run pytest tests/ src/
```

`src/` is included so the doctests run too. The full matrix, which is what CI
runs, goes through tox:

```console
uv run --group dev tox
uv run --group dev tox -e lint
```

## Release Process

Releases are automated with [Release Please](https://github.com/googleapis/release-please).
Do not create tags or GitHub releases by hand.

1. Merge changes into `main` with Conventional Commit messages.
1. Release Please opens a pull request containing the version bump and the
   changelog entry.
1. Approve the workflow runs on the release pull request if GitHub asks. Its
   head commit is pushed by a bot, so the runs start in the `action_required`
   state, and the required status checks on `main` cannot pass until they are
   approved.
1. Merge that pull request. The tag is created, and the same workflow publishes
   the package to PyPI with build provenance attestations.

## Reporting Issues

Bug reports and feature requests use the
[issue templates](https://github.com/tkoyama010/oh-my-tau/issues/new/choose).
Security problems go through
[private vulnerability reporting](SECURITY.md) instead of a public issue.
