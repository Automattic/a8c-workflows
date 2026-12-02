# a8c-workflows

Public reusable GitHub Actions workflows shared across Automattic.

This repo is public so that any Automattic org can call its workflows: a reusable workflow in a private repo can only be called from its own org. Everything here is readable by anyone, so it must never hold a secret.

## Workflows

| Workflow | What it does | Docs |
| -- | -- | -- |
| [`private-dependencies.yml`](.github/workflows/private-dependencies.yml) | Downloads a repo's granted private dependencies through the private dependencies broker on WordPress.com, without a stored token, and hands them to later jobs as a one-day artifact. | [docs/private-dependencies.md](docs/private-dependencies.md) |

Schemas for config files these workflows read are in [`schemas/`](schemas/).

## Rules for every workflow

- **No secrets.** Nothing in this repo is secret: no tokens, keys, internal hostnames or credentials, not even in examples. A workflow that needs a credential gets it at run time, for example through the caller's OIDC token, never from this repo. Don't declare `secrets:` inputs unless the workflow can't work without one, and say why in its docs.
- **Actions pinned to a full commit SHA,** with the version in a comment: `uses: actions/checkout@<40-hex sha> # v7.0.1`. No tags or branches, including for actions from this repo.
- **Minimal `permissions`.** Set `permissions: {}` at the top of the workflow and grant each job only what it uses.
- **Callers pin to a full commit SHA:** `uses: Automattic/a8c-workflows/.github/workflows/<file>.yml@<40-hex sha>`. Never `@trunk` or a tag: a branch would let a change here reach every caller with no review on their side. Callers bump the SHA by hand or through Dependabot.
- **Callers don't pass `secrets: inherit`.** A workflow here gets only the secrets it declares and the caller passes explicitly.
- **No untrusted input in `run:`.** Pass inputs and event fields through `env:`, never `${{ }}` inside a script.
- **Each workflow has docs** in `docs/<workflow>.md`: what it does, its inputs and outputs, a copy-paste caller example, and every way it can fail.

## Adding a workflow

1. Open an issue or a draft PR that says what the workflow does, who owns it, and which repos will call it.
2. Add the workflow at `.github/workflows/<name>.yml`, its docs at `docs/<name>.md`, a row in the table above, and its owners to `.github/CODEOWNERS`.
3. Check it with [`actionlint`](https://github.com/rhysd/actionlint) and [`shellcheck`](https://www.shellcheck.net/).
4. Get a review from the repo's owners and the workflow's owners. Changes to a workflow that holds `id-token: write` or any write permission also need a security review.
