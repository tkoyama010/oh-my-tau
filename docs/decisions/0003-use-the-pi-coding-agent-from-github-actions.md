---
status: superseded by ADR-0005
date: 2026-12-29
decision-makers: [tkoyama010]
consulted: []
informed: []
---

# Use the Pi Coding Agent from GitHub Actions

## Context and Problem Statement

Some work on this repository is mechanical: resolving a small issue, adapting to a Tau API change that the weekly prerelease job reported, or turning a written request into a pull request. The maintainer's other repositories run the Pi coding agent from GitHub Actions for exactly this, triggered manually from the Actions tab. Should this repository do the same, and if so, how should the agent be wired so that its access to a write-capable token does not become a liability?

## Decision Drivers

* The agent needs repository write access to open pull requests, which makes its trigger surface a security boundary.
* Secrets must not be reachable from a fork's pull request.
* Commits and pull requests should be attributable to the maintainer rather than to a bot account.
* The capability should be opt-in and reviewable, not automatic.
* Consistency with the maintainer's other repositories.

## Considered Options

* A manually dispatched workflow using `shaftoe/pi-coding-agent-action`
* A workflow triggered by a comment on an issue or pull request
* No agent in CI; run Pi locally when wanted

## Decision Outcome

Chosen option: "A manually dispatched workflow using `shaftoe/pi-coding-agent-action`", because `workflow_dispatch` is only reachable by users with Actions write access, which keeps the write-capable token behind a permission the maintainer already controls.

The workflow checks out with a personal access token belonging to the maintainer so that the commits and the pull request carry the maintainer's identity, and it refuses to check out a pull request head that comes from a fork. The agent can still read a fork's diff through its GitHub tools.

### Consequences

* Good, because the trigger requires Actions write access, so a public repository does not expose the token to anonymous users.
* Good, because the agent's pull requests arrive like any other pull request and go through the same review and CI gates.
* Good, because the prompt is an input, so the same workflow covers issue resolution, review follow-up and ad-hoc tasks.
* Good, because no comment-triggered path exists, which removes the usual prompt-injection route from untrusted issue bodies.
* Bad, because two repository secrets must exist (`PI_TOKEN` for the model provider, `TKOYAMA010_TOKEN` for git and pull requests) before the workflow can be used.
* Bad, because a workflow that runs with a personal access token is a larger blast radius than one that runs with `GITHUB_TOKEN`; the fork check and the manual trigger are the mitigations.
* Neutral, because the agent is unavailable to contributors who are not maintainers, which is acceptable for a single-maintainer project.

### Confirmation

Compliance with this decision is confirmed by:

1. `.github/workflows/pi-agent.yml` triggers only on `workflow_dispatch`, with no comment or label trigger.
2. The workflow rejects fork pull request heads before checking out.
3. The agent's pull requests are authored by the maintainer, not by `github-actions[bot]`.
4. The workflow requests `contents`, `issues` and `pull-requests` write permissions only for the agent job, and the workflow-level permissions are empty.

## Pros and Cons of the Options

### A manually dispatched workflow using `shaftoe/pi-coding-agent-action`

* Good, because only users with Actions write access can start it.
* Good, because it reuses an action the maintainer already operates elsewhere.
* Good, because an optional pull request or issue number lets the agent work on existing context.
* Neutral, because it needs a provider token and a personal access token.
* Bad, because the result depends on a model, so the output needs review like any other contribution.

### A workflow triggered by a comment on an issue or pull request

* Good, because it is convenient: a comment is enough to start the agent.
* Good, because it can be scoped with a permission check on the commenter.
* Neutral, because it requires an extra check that the commenter is trusted.
* Bad, because untrusted issue and comment bodies become part of the agent's context, which is a prompt-injection route to a write-capable token.
* Bad, because the failure mode of a wrong permission check is silent.

### No agent in CI; run Pi locally when wanted

* Good, because there is no token in the repository at all.
* Good, because there is no new workflow to maintain.
* Neutral, because it does not preclude adding the workflow later.
* Bad, because the work has to happen on a machine that has the secrets, which is exactly what the workflow exists to avoid.
* Bad, because it diverges from the maintainer's other repositories for no benefit.

## More Information

* `shaftoe/pi-coding-agent-action`: [https://github.com/shaftoe/pi-coding-agent-action](https://github.com/shaftoe/pi-coding-agent-action)
* [ADR-0001](0001-ship-as-a-distribution-not-a-fork.md) — the weekly prerelease job that produces some of the work this workflow can be pointed at.
* GitHub Actions `workflow_dispatch`: [https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch)
