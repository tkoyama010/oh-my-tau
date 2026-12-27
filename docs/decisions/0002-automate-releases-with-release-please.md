---
status: accepted
date: 2026-12-27
decision-makers: [tkoyama010]
consulted: []
informed: []
---

# Automate Releases with Release Please

## Context and Problem Statement

The first two releases of this package were cut by hand: bump the version, commit, tag `v0.1.1`, create a GitHub release, and let the publishing workflow run. That works once and then becomes a source of small mistakes — a tag that does not match the packaged version, a forgotten changelog, or a release published from a commit that is not on `main`.

The project also has a PyPI trusted publisher registered against a specific workflow filename, environment and repository. Any release automation has to keep those three facts stable, because changing them silently breaks publishing.

How should releases be produced?

## Decision Drivers

* The version, the tag and the changelog must not be able to disagree.
* Publishing must stay on PyPI trusted publishing, with no long-lived token in the repository.
* The trusted publisher identity (owner / repository / workflow filename / environment) must not change.
* The maintainer's other repositories already use Release Please, so the workflow should be familiar.
* A release should be reviewable before it happens.

## Considered Options

* Cut releases by hand with `gh release create`
* Release Please driven by Conventional Commits
* Release on every push to `main`

## Decision Outcome

Chosen option: "Release Please driven by Conventional Commits", because it produces a reviewable release pull request that contains the version bump and the changelog, and it derives both from the commit messages that are already enforced on `main`.

The release job and the publish job live in the *same workflow file*. A release created with the default `GITHUB_TOKEN` does not trigger other workflows, so a separate `release: published` workflow would need a personal access token to fire. Keeping both jobs together removes that token entirely.

The file keeps the name `publish.yml` rather than becoming `release-please.yml`, because the workflow filename is part of the trusted publisher identity registered on PyPI. Renaming it would break publishing until PyPI is updated to match.

### Consequences

* Good, because the version in `pyproject.toml`, the tag and the changelog are produced together and cannot drift.
* Good, because a release is a pull request that can be read before it is merged.
* Good, because no personal access token is needed anywhere in the release path.
* Good, because publishing continues to use OIDC trusted publishing, now with Sigstore build provenance attestations.
* Good, because `main` requires pull requests, so a release cannot be merged without review either.
* Neutral, because tags become component prefixed (`oh-my-tau-v0.2.0`) rather than `v0.2.0`, which is the convention in the maintainer's other repositories but differs from the two hand-made tags that already exist.
* Bad, because release timing is now driven by commit types rather than by a decision to ship, so an unwanted release pull request can appear after a `feat`.
* Bad, because the release pull request is opened by `github-actions[bot]`, so its own checks do not run unless a personal access token is introduced.

### Confirmation

Compliance with this decision is confirmed by:

1. `.github/release-please-config.json` and `.github/.release-please-manifest.json` exist and name `pyproject.toml` as the version file.
2. `.github/workflows/publish.yml` contains the `release-please` job and a `publish` job gated on `release_created`.
3. The publish job runs in the `pypi` environment with `id-token: write` and `attestations: write`, and no API token secret is referenced.
4. `CONTRIBUTING.md` and `AGENTS.md` both say that tags and releases are not created by hand.
5. A repository setting, `can_approve_pull_request_reviews`, is enabled so that Actions can open the release pull request.

## Pros and Cons of the Options

### Cut releases by hand with `gh release create`

* Good, because the maintainer decides exactly when a release happens.
* Good, because there is no automation to debug.
* Neutral, because it is what produced 0.1.0 and 0.1.1 successfully.
* Bad, because the version, tag and changelog are three manual edits that can disagree.
* Bad, because the changelog is only as good as the person writing it at the time.
* Bad, because nothing prevents a release from being cut from a commit that is not on `main`.

### Release Please driven by Conventional Commits

* Good, because the bump and the changelog are derived from the commit messages already enforced on `main`.
* Good, because the release is a pull request, so it is reviewable and revertible before it exists.
* Good, because the release job and the publish job can share one workflow, removing the need for a personal access token.
* Neutral, because it requires the Conventional Commits pull request title check to stay in place.
* Bad, because it introduces a bot-authored pull request that has to be merged for each release.
* Bad, because commit types now influence release cadence.

### Release on every push to `main`

* Good, because there is nothing to merge and nothing to remember.
* Good, because the version is always the latest code.
* Bad, because every commit becomes a release, including documentation-only changes.
* Bad, because it removes the review step from the release path.
* Bad, because version numbers stop carrying meaning for users.

## More Information

* [ADR-0001](0001-ship-as-a-distribution-not-a-fork.md) — why upgrading is a dependency bump, which is what makes frequent small releases cheap.
* Release Please: [https://github.com/googleapis/release-please](https://github.com/googleapis/release-please)
* PyPI trusted publishers: [https://docs.pypi.org/trusted-publishers/](https://docs.pypi.org/trusted-publishers/)
* PyPI attestations: [https://docs.pypi.org/attestations/](https://docs.pypi.org/attestations/)
