# AGENTS.md

Guidance for coding agents working in this repository.

## Commands

```console
# Run the test suite (includes doctests in src/)
uv run pytest tests/ src/

# Run a single test file
uv run pytest tests/test_cli.py

# Run the full matrix (py312, py313, py314, lint) — this is what CI runs
uv run --group dev tox

# Lint and type-check Python (same as tox -e lint)
uvx ruff check . && uvx ruff format --check . && uv run --group dev mypy src/

# Pre-commit hooks (ruff, codespell, pyproject-fmt, uv-lock check, zizmor, ...)
pre-commit run --all-files

# Build the distribution
uv build
```

## Testing

- Tests live in `tests/` and are plain pytest functions with a one-line
  docstring each.
- `pytest` is configured with `--doctest-modules`, so examples in `src/`
  docstrings are tests too.
- `filterwarnings = ["error"]` and `xfail_strict = true`: a new warning or a
  test that unexpectedly passes fails the suite.
- Anything touching the Tau API should be testable without a model provider.

## Project structure

```
src/oh_my_tau/cli.py                    console entry point (execs tau)
src/oh_my_tau/extensions/omt/           bundled Tau extension
tests/                                  pytest suite
.github/workflows/publish.yml           release-please + PyPI publish
.github/workflows/test.yml              lint and test matrix
```

Tau is a dependency, not a vendored copy. Add features through the extension
API (`tau_coding.extensions`) rather than by forking or patching Tau.

## Code style

- ruff with `select = ["ALL"]`; exemptions are per-file and each one has a
  comment saying why.
- Type annotations everywhere in `src/`; mypy runs on `src/` only.
- Docstrings on every public function, including tests.
- No comments that restate the code. Comments explain why.

## Git workflow

- `main` is protected: pull requests only, no direct pushes.
- Conventional Commits for commit messages and pull request titles.
- Releases are created by Release Please. Never tag or publish by hand.
- Release Please opens its pull request with `TKOYAMA010_TOKEN`, not with
  `GITHUB_TOKEN`: a pull request that `GITHUB_TOKEN` created does not start the
  workflows that run on it, so the required checks on `main` would never report
  and the release pull request would sit blocked until the maintainer approved
  every run by hand. Do not replace that token with the default one.
- Do not try to attach the release pull request's checks from another workflow:
  a check run produced by a dispatched workflow is not associated with the pull
  request, so it does not satisfy branch protection.

## Boundaries — never do these

- Do not add a dependency that duplicates the standard library or Tau itself.
- Do not file issues or pull requests upstream in Tau. A capability the
  extension API does not cover is tracked in this repository, in the roadmap
  issue that names it, and built here once the API ships. See ADR-0001.
- Do not pin Tau with an exact version; the upper bound in `pyproject.toml` is
  the policy.
- Do not rename `.github/workflows/publish.yml`: the file name is part of the
  trusted publisher identity registered on PyPI.
- Do not commit `dist/`, `coverage.xml` or `.tox/`.

## Further reading

- [Tau](https://github.com/huggingface/tau) — the agent this distribution wraps
- [Tau extension API](https://twotimespi.dev/guides/extensions/)
- [CONTRIBUTING.md](CONTRIBUTING.md)
