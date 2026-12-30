# a8c-workflows

Public reusable GitHub Actions workflows shared across Automattic.

This repo is public so that any Automattic repo can call its workflows, whatever its org, enterprise or visibility: a public repo can't call a reusable workflow from a private or internal one. Everything here is readable by anyone, so it must never hold a secret.

## Workflows

| Workflow | What it does | Docs |
| -- | -- | -- |
| [`private-dependencies.yml`](.github/workflows/private-dependencies.yml) | Downloads a repo's granted private dependencies through the private dependencies broker on WordPress.com, without a stored token, and hands them to later jobs of the same run in an Actions cache. | [docs/private-dependencies.md](docs/private-dependencies.md) |
| [`request-team-review.yml`](.github/workflows/request-team-review.yml) | Requests a team's review on pull requests from people outside it, through the request reviewers broker on WordPress.com, without a stored token. Callers run it on `pull_request_target`. | [docs/request-team-review.md](docs/request-team-review.md) |

Schemas for config files these workflows read are in [`schemas/`](schemas/).

## Rules for every workflow

- **No secrets.** Nothing in this repo is secret: no tokens, keys, internal hostnames or credentials, not even in examples. A workflow that needs a credential gets it at run time, for example through the caller's OIDC token, never from this repo. Don't declare `secrets:` inputs unless the workflow can't work without one, and say why in its docs.
- **Actions pinned to a full commit SHA,** with the version in a comment: `uses: actions/checkout@<40-hex sha> # v7.0.1`. No tags or branches, including for actions from this repo.
- **Minimal `permissions`.** Set `permissions: {}` at the top of the workflow and grant each job only what it uses.
- **Privileged jobs run no caller code.** A job that holds `id-token: write`, a secret or any write permission doesn't check out or run the caller's code, scripts, dependencies or artifacts, and runs only on GitHub-hosted runners. Work on caller code goes in a separate job without those permissions.
- **Reusable only.** Shared workflows here trigger on `workflow_call`. Callers of `request-team-review.yml` use `pull_request_target`. The review workflow never checks out or runs the pull request’s code. The only other workflows here are [`release.yml`](.github/workflows/release.yml), run by hand, and [`ci.yml`](.github/workflows/ci.yml), which lints pull requests and pushes to `trunk`.
- **Third-party actions need a reason.** Prefer GitHub's own actions (`actions/*`). A third-party action in a privileged job needs a security review.
- **Callers pin to a full commit SHA:** `uses: Automattic/a8c-workflows/.github/workflows/<file>.yml@<40-hex sha>`. Never `@trunk` or a tag: a branch would let a change here reach every caller with no review on their side. Put the release tag in a comment (`@<sha> # v1.2.0`) so Dependabot can propose bumps.
- **Callers don't pass `secrets: inherit`.** A workflow here gets only the secrets it declares and the caller passes explicitly.
- **No untrusted input in `run:`.** Pass inputs and event fields through `env:`, never `${{ }}` inside a script.
- **Each shared workflow has docs** in `docs/<workflow>.md`: what it does, its inputs and outputs, a copy-paste caller example, and every way it can fail.

## Versioning

Releases are tagged `vMAJOR.MINOR.PATCH` for the whole repo, on `trunk`, with release notes that name the workflows that changed. A breaking change to any workflow's inputs, outputs or behaviour bumps the major version. Releases are immutable: once one is published, GitHub won't let its tag be moved or deleted. A tag is never reused.

To release, run the [Release workflow](.github/workflows/release.yml) from `trunk` (Actions → Release → Run workflow) and pick the part of the version to bump. It drafts a release for the next tag on the current `trunk` commit, with notes generated from the merged PRs; the first release is `v1.0.0`. Edit the draft's notes to name the workflows that changed and call out anything breaking. If you edit them through the API, send `tag_name` and `target_commitish` again with the notes: otherwise GitHub drops the draft's tag, and the publish job refuses it. A code owner other than whoever started the run then approves the `release` environment's deployment, and the workflow publishes the release, which creates the tag. If `trunk` moves on before then, or the run is rejected, delete the draft and run the workflow again.

Releases are made only through that workflow. Nothing enforces that yet: anyone with write access, which includes the org's owners, could publish a release or push a tag by hand. Never delete a published release: its tag name can't be used again.

Callers pin the tag's full commit SHA with the tag in a comment, and a `github-actions` entry in their `.github/dependabot.yml` proposes the bumps. Review the diff before merging a bump: a workflow here may hold permissions in your repo.

## Adding a workflow

1. Open an issue or a draft PR that says what the workflow does, who owns it, and which repos will call it.
2. Add the workflow at `.github/workflows/<name>.yml`, its docs at `docs/<name>.md`, a row in the table above, and its owners to `.github/CODEOWNERS`.
3. CI runs [`actionlint`](https://github.com/rhysd/actionlint) (with [`shellcheck`](https://www.shellcheck.net/)), [`zizmor`](https://docs.zizmor.sh/) and `bin/lint-private-dependency-paths`, which fails when a step could cache or upload the private dependencies. Run them locally first.
4. Get a review from the repo's owners and the workflow's owners. Changes to a workflow that holds `id-token: write` or any write permission also need a security review.

In `CODEOWNERS` the last matching line wins, so a workflow's line replaces the repo-wide owners for its files. Listing several teams on one line lets any one of them approve; if two teams must both approve, that needs a separate required-reviewers rule.

Changes to `trunk` go through reviewed pull requests with stale approvals dismissed and the latest push approved. Require code-owner approval for owned files. [CODEOWNERS](.github/CODEOWNERS) exempts Markdown and `docs/` from code-owner review. These rules must apply to everyone without bypasses. The private dependencies broker relies on this protection.
