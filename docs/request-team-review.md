# Request team review

`.github/workflows/request-team-review.yml` asks a team to review pull requests from people outside it. A repo's own workflow calls it on `pull_request_target`. It replaces the [retired Woo external review workflow](https://github.com/woocommerce/.github/pull/122) (`plugin-request-external-review.yml`) and its stored token, such as `SWW_REVIEW_RELEASE_TOKEN`.

- [How it works](#how-it-works)
- [Onboarding](#onboarding)
- [Inputs](#inputs)
- [Errors](#errors)
- [Updating](#updating)

## How it works

1. The workflow's job skips bot authors and the authors in `skip-authors`, then asks GitHub for an OIDC token for the broker, a WordPress.com endpoint (`POST https://public-api.wordpress.com/wpcom/v2/github-actions/request-reviewers`). It sends `{ "pull_number": 42, "team": "chronos" }`.
2. The broker checks the token: a `pull_request_target` run of this workflow, pinned to a full commit SHA, on a GitHub-hosted runner, using the calling repo's default-branch copy of its workflow.
3. With the org's "Team review requests" app, narrowed to the calling repo, the broker checks that the pull request is the run's own (same base and head branch names) and open. Pull requests into any base branch are served, such as a release branch. It requests the team's review unless the author is a bot, the team is already requested, or the author is an active member of the team.
4. The job prints what the broker did. It never checks out or runs the pull request's code.

Draft pull requests are skipped; the run for `ready_for_review` asks once the draft is ready. Pull requests from forks are served: `pull_request_target` runs the caller's workflow from its default branch, never the fork's.

## Onboarding

1. The org has a "Team review requests" app (Pull requests write, Members read) that the broker accepts. For the woocommerce org it's `woocommerce-review-requests`.
2. An org owner adds the repo to the app's repository access. Keep the app on "Only select repositories": on "All repositories" the broker refuses every call with `broker_misconfigured`.
3. The team has at least read access to the repo, or GitHub refuses the request.
4. If the team uses auto-assignment, turn on "Only notify requested team members" in its code review settings. Auto-assignment swaps the team for a member, so a later run (on `reopened` or `ready_for_review`) requests the team again beside that member. Without the setting, that notifies every member of the team.
5. For a public repo, check that the org's Actions event policy allows `pull_request_target` for the caller's workflow file. GitHub doesn't start a `pull_request_target` run in a public repo without it, and the run fails with `startup_failure`. If the policy names files, keep the caller's file name.
6. A PR adds the caller:

```yaml
name: Request team review

on:
  pull_request_target:
    types: [opened, ready_for_review, reopened]

permissions: {}

jobs:
  request-review:
    uses: Automattic/a8c-workflows/.github/workflows/request-team-review.yml@<40-hex sha> # vX.Y.Z
    permissions:
      id-token: write
    with:
      team: my-team
      skip-authors: botwoo
```

Never add `secrets:` or a checkout to this job. Once the repo's runs pass, remove the old token secret from it.

## Inputs

| Input | Required | Description |
| -- | -- | -- |
| `team` | yes | Slug of the team to request, in the repo's org. Secret teams can't be requested: the broker answers as if they didn't exist. |
| `skip-authors` | no | Logins whose pull requests get no request, separated by spaces, commas or line breaks. Accounts GitHub marks as bots are always skipped. |

## Errors

The broker's refusals carry a code and a request ID. Give the request ID when you report a problem.

| Code | HTTP | Meaning |
| -- | -- | -- |
| `not_authorized` | 403 | The token wasn't accepted: the caller isn't a `pull_request_target` run of this workflow pinned to a SHA, from an accepted org, or the run isn't from the default branch. The logs on WordPress.com say which. |
| `app_not_installed` | 403 | The org's app doesn't have this repo in its repository access. |
| `pull_number_mismatch` | 403 | The pull request isn't the run's own. |
| `pull_request_not_found` | 422 | No such pull request in this repo. |
| `pull_request_not_open` | 409 | The pull request was closed before the request. |
| `team_not_found` | 422 | No visible team with that slug in the org. |
| `reviewers_rejected` | 422 | GitHub refused to request the team, most often because the team has no access to the repo. |
| `body_invalid` | 400 | The request wasn't `{ pull_number, team }`. |
| `temporarily_unavailable` | 503 | GitHub or the broker is having trouble. The job tries three times; re-run it later. |
| `rate_limited` | 429 | Too many requests from the repo in 10 minutes. Wait a few minutes and re-run. |
| `broker_misconfigured` | 500 | GitHub refused the broker in a way only its setup explains, such as the app missing a permission or installed on all repositories. Its owners are alerted. |

## Updating

Pin a new release's full commit SHA, with the tag in a comment, and let Dependabot propose bumps ([README](../README.md#versioning)).
