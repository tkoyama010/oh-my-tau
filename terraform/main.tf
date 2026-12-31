terraform {
  required_version = ">= 1.6.0"

  required_providers {
    github = {
      source  = "integrations/github"
      version = "~> 6.0"
    }
  }
}

provider "github" {
  token = var.github_token
  owner = var.github_owner
}

# Repository settings
resource "github_repository" "main" {
  name                        = var.github_repository
  description                 = "Batteries-included distribution of Tau, the readable coding agent, for Pythonistas."
  homepage_url                = "https://oh-my-tau.readthedocs.io/"
  visibility                  = "public"
  has_issues                  = true
  has_projects                = false
  has_wiki                    = false
  has_discussions             = false
  delete_branch_on_merge      = true
  allow_squash_merge          = true
  allow_merge_commit          = false
  allow_rebase_merge          = false
  allow_auto_merge            = false
  allow_update_branch         = true
  squash_merge_commit_title   = "PR_TITLE"
  squash_merge_commit_message = "BLANK"
  merge_commit_title          = "MERGE_MESSAGE"
  merge_commit_message        = "PR_TITLE"
  topics = [
    "agent",
    "ai-agent",
    "cli",
    "coding-agent",
    "llm",
    "python",
    "tau",
    "terminal",
  ]

  security_and_analysis {
    secret_scanning {
      status = "enabled"
    }
    secret_scanning_push_protection {
      status = "enabled"
    }
    # Pinned to the value the repository has today. The provider can declare
    # this one; it cannot declare secret scanning validity checks at all, so
    # that setting stays a manual one.
    secret_scanning_non_provider_patterns {
      status = "disabled"
    }
  }
}

# Dependabot security alerts
resource "github_repository_vulnerability_alerts" "main" {
  repository = github_repository.main.name
  enabled    = true
}

# Dependabot security updates: the pull requests that fix an alert
resource "github_repository_dependabot_security_updates" "main" {
  repository = github_repository.main.name
  enabled    = true
}

# Main ruleset: deletion, non-fast-forward, pull requests, required checks
resource "github_repository_ruleset" "main" {
  repository  = github_repository.main.name
  name        = "main"
  target      = "branch"
  enforcement = "active"

  conditions {
    ref_name {
      include = ["refs/heads/main"]
      exclude = []
    }
  }

  rules {
    deletion         = true
    non_fast_forward = true

    pull_request {
      required_approving_review_count   = 0
      require_code_owner_review         = false
      dismiss_stale_reviews_on_push     = false
      require_last_push_approval        = false
      required_review_thread_resolution = true
      allowed_merge_methods             = ["squash"]
    }

    # strict_required_status_checks_policy stays false: this repository lands
    # changes as stacks, and requiring every branch to be up to date with main
    # before merging would make a stack unmergeable in the middle.
    required_status_checks {
      strict_required_status_checks_policy = false
      do_not_enforce_on_create             = false

      required_check {
        context        = "check-pr-title"
        integration_id = 15368
      }
      required_check {
        context        = "lint"
        integration_id = 15368
      }
      required_check {
        context        = "test (macos-latest, 3.13)"
        integration_id = 15368
      }
      required_check {
        context        = "test (ubuntu-latest, 3.12)"
        integration_id = 15368
      }
      required_check {
        context        = "test (ubuntu-latest, 3.13)"
        integration_id = 15368
      }
      required_check {
        context        = "test (ubuntu-latest, 3.14)"
        integration_id = 15368
      }
      required_check {
        context        = "test (windows-latest, 3.12)"
        integration_id = 15368
      }
      required_check {
        context        = "test (windows-latest, 3.13)"
        integration_id = 15368
      }
      required_check {
        context        = "test (windows-latest, 3.14)"
        integration_id = 15368
      }
    }
  }
}
