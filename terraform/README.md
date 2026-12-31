# Terraform Repository Settings

This directory contains Terraform configuration that manages the repository
settings and the `main` branch ruleset as infrastructure-as-code.

## Resources

- `github_repository.main` — description, homepage, topics, merge strategy and
  security settings.
- `github_repository_vulnerability_alerts.main` — enables Dependabot security
  alerts.
- `github_repository_dependabot_security_updates.main` — enables the pull
  requests that fix an alert.
- `github_repository_ruleset.main` — forbids deletion and force pushes, requires
  a pull request with resolved review threads, and requires the `lint`,
  `check-pr-title` and `test` matrix checks on `main`.

## Usage

```console
cd terraform
terraform init
terraform plan -var="github_token=$GITHUB_TOKEN"
terraform apply -var="github_token=$GITHUB_TOKEN"
```

The token needs administration rights on the repository; `TF_GITHUB_TOKEN` is
the repository secret the workflow uses.

## Workflow

`.github/workflows/terraform.yml` runs `terraform plan` on pull requests that
touch this directory and `terraform apply` on `main`, posting both through
[tfcmt](https://github.com/suzuki-shunsuke/tfcmt). `.github/workflows/tflint.yml`
lints the configuration.

## State

State is local and not committed: `.terraform.lock.hcl` pins the provider, the
state file does not belong in review. The workflow applies from a fresh runner
each time, so the state it writes is thrown away with the runner; that is fine
while these settings change rarely, and a remote backend is the next step once
they do not.

## Notes

- Private vulnerability reporting is enabled on the repository but is not in
  this configuration: the provider has no resource or argument for it. Set it
  by hand, in Settings, Code security.
- Secret scanning validity checks are also manual: the provider's
  `security_and_analysis` block has no argument for them.
- `strict_required_status_checks_policy` is `false`. Changes land as stacks, and
  requiring every branch to be up to date with `main` before merging would make
  a stack unmergeable in the middle.
- The ruleset and the classic branch protection rule overlap until the classic
  one is deleted; the ruleset is the one this directory manages.
