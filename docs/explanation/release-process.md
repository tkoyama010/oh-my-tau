# Release Process

Releases are produced by [Release Please](https://github.com/googleapis/release-please)
from the Conventional Commit messages that land on `main`.

## The flow

1. A change is merged into `main` with a Conventional Commit message.
1. Release Please opens a pull request containing the version bump and the
   changelog entry.
1. The maintainer approves the workflow runs on that pull request. Its head
   commit is pushed by a bot, so GitHub starts the runs in the
   `action_required` state, and the required status checks on `main` cannot pass
   until they are approved.
1. Merging the pull request creates the tag and the GitHub release, and the same
   workflow publishes to PyPI.

The release job and the publish job live in one workflow, so no personal access
token is needed to chain them: a release created with `GITHUB_TOKEN` does not
trigger other workflows.

## Why the publishing workflow is still called `publish.yml`

The workflow filename is part of the trusted publisher identity registered on
PyPI, next to the repository and the environment name. Renaming the file would
break publishing until PyPI is updated to match.

## Publishing

The package goes to PyPI through OIDC trusted publishing, with Sigstore build
provenance attestations, from an ephemeral runner with minimal permissions. No
API token is stored in the repository.

The reasoning behind all of this is recorded in
[ADR-0002](../decisions/0002-automate-releases-with-release-please.md).

## Version numbers

Versions follow Conventional Commits: `feat` is a minor release, `fix` is a
patch, and a `!` after the type marks a breaking change. Tags are component
prefixed, for example `oh-my-tau-v0.2.0`.
