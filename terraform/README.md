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

`terraform.tfstate` is committed, next to the configuration it describes. Without
it every run starts from nothing and tries to create resources that already
exist, which is how the workflow failed: `4 to add` against a repository that was
already there, and `POST /user/repos: 401` because the token was missing too. The
state holds resource ids, not secrets.

A remote backend is the next step if concurrent applies ever become a problem.

## Token

The workflow needs `TF_GITHUB_TOKEN`: a token with administration rights on this
repository, which the default `GITHUB_TOKEN` does not have. Without it both jobs
skip with a warning instead of failing.

## Notes

- Private vulnerability reporting is enabled on the repository but is not in
  this configuration: the provider has no resource or argument for it. Set it
  by hand, in Settings, Code security.
- Secret scanning validity checks and non-provider pattern scanning are manual:
  the provider has no argument for the first, and for the second it accepts the
  block but never reads it back, so declaring it would leave the plan showing a
  change on every run.
- `strict_required_status_checks_policy` is `false`. Changes land as stacks, and
  requiring every branch to be up to date with `main` before merging would make
  a stack unmergeable in the middle.
- The classic branch protection rule was deleted once the ruleset existed; the
  ruleset is the only thing managing `main` now.
