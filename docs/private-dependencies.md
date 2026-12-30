# Private dependencies

`.github/workflows/private-dependencies.yml` gives a repo's CI the private dependencies it was granted, without a long-lived token in the repo.

- [How it works](#how-it-works)
- [Private consumers: onboarding](#private-consumers-onboarding)
  - [WooCommerce plugins](#woocommerce-plugins)
  - [Onboarding with the script](#onboarding-with-the-script)
- [Public consumers](#public-consumers)
- [Grants](#grants): for owners of a dependency
- [Looking up a repo ID](#looking-up-a-repo-id)
- [Errors](#errors)
- [Reporting a problem](#reporting-a-problem)
- [Updating](#updating)

## How it works

1. The workflow's job asks GitHub for an OIDC token for the broker, a WordPress.com endpoint (`POST https://public-api.wordpress.com/wpcom/v2/github-actions/private-dependencies`).
2. The broker checks the token, then reads the calling repo's `.github/a8c-apps.json` from the head of its default branch to see what it wants.
3. For each entry, the broker checks the dependency repo's grants, also in its `.github/a8c-apps.json`, and returns a short-lived download link. It never returns a token.
4. The job downloads each file, checks its digest, SHA and size, and saves all files to an Actions cache for this run.
5. The caller's test jobs restore that cache. They never hold `id-token: write`.

The broker serves this workflow only when it's called pinned to a full commit SHA (`@<40 hex characters>`), for `push`, `pull_request`, `schedule` and `workflow_dispatch` events, on GitHub-hosted runners. Pull requests from forks get nothing.

Links expire quickly: release assets after about an hour, tag archives and plugin packages after 5 minutes. The job downloads them right away, and the link values are masked in the log.

## Private consumers: onboarding

Start with [the onboarding script](#onboarding-with-the-script). Public repos also need the [public consumer checks](#public-consumers).

**Migrating from a secret or token?** Trace how CI passes it through callers, reusable workflows, scripts and Composer. Check for renamed and inherited secrets. If a dependency is public, try installing it without credentials before requesting a grant. Once the broker supplies the private files, remove obsolete secret mappings from both the caller and the reusable workflow.

Tests in a release workflow can use the broker on the [supported events](#how-it-works). The GitHub `release` event itself isn't supported. Check release and deploy jobs and Dependabot configuration separately. The broker supplies files to Actions jobs. It can't authenticate a deployment or a Dependabot registry.

### Updating an existing config

If your repo already uses the broker, edit `privateDependencies` by hand in a config PR. Before merging, confirm the app is installed on each new dependency, its [branch protection and grants](#grants) are in place, and the grant covers the files you need. The broker reads the entire list from the default branch on every request. One unavailable dependency can stop existing CI from downloading any files.

### First-time setup

1. Merge a PR with the consumer's `.github/a8c-apps.json` ([setup step 4](#setup-steps)). The broker reads the default branch, so it can't use config added in the PR that switches CI.
2. In parallel, request app access and grants. Check each dependency's [required protection](#grants). The script lists who needs to do what.
3. Once both are ready, switch CI in a separate PR. Verify that the tests needing private files actually ran.

### WooCommerce plugins

[Woo's shared workflows](https://github.com/woocommerce/.github#caller-contracts) handle downloads and cache cleanup. Complete steps 1–4 below, then use the appropriate shared workflow in place of the custom jobs in step 5.

| Tests needing private files | Workflow in `woocommerce/.github` |
| --- | --- |
| Pull requests | `plugin-pr-ci-private-deps.yml` |
| Scheduled tests | `plugin-cron-ci-private-deps.yml` |
| Default branch pushes | `plugin-trunk-ci-private-deps.yml` |
| Manual Test Runner | `plugin-test-runner-private-deps.yml` |
| Release E2E | `plugin-release.yml` already uses the broker when needed. Follow [Woo's release retry instructions](https://github.com/woocommerce/.github#updating-the-plugin-callers) for a pinned candidate. |

If you use both PR and cron CI, switch their callers together. Pin each workflow to a full commit SHA from `woocommerce/.github`'s `trunk`. Follow the caller contracts for permissions, E2E hooks and PHPStan stubs. Check for versions used only in scheduled or manual tests. If you set `downloadWorkflows`, include `Automattic/a8c-workflows/.github/workflows/private-dependencies.yml`.

Before moving custom CI to the shared workflows, check whether `config.woo` and `bin/hooks` cover your tests and whether the repo owners can update the required check names. If the shared workflows don't fit, use the jobs in step 5.

### Setup steps

1. **Look up the repo ID** of each dependency ([how](#looking-up-a-repo-id)), and of your own repo for the grants.
2. **Get a grant from each dependency.** Its owners add your repo to `privateDependencyGrants` in the dependency's `.github/a8c-apps.json` ([Grants](#grants)). For `woocommerce/all-plugins`, follow [All-plugins grants](#all-plugins-grants).
3. **Ask for the broker's GitHub App on your repo and each dependency.** Post the request printed by the script on the Systems Requests P2 and cc Quality Ops. For the `woocommerce` org, also cc `@nerrad` and `@rtiodev`. An org owner installs the app (`woocommerce-private-deps` for WooCommerce) on selected repositories. It has read-only access to contents, metadata, pull requests and, on public repos, Actions settings.
4. **Add `.github/a8c-apps.json` to your repo** and merge it. The broker reads it from the head of the default branch, so a change takes effect only once it merges. Keep any other top-level keys the file already has.

   ```json
   {
     "privateDependencies": [
       { "repo": "woocommerce/automatewoo", "repoId": 111111111, "release": "gha-dev-build", "asset": "automatewoo.zip" },
       { "repo": "woocommerce/my-library", "repoId": 222222222, "archive": "1.4.1" },
       { "repo": "woocommerce/all-plugins", "repoId": 444444444, "slugs": ["woocommerce-memberships"] }
     ]
   }
   ```

   Each entry has `repo`, `repoId` and exactly one kind:

   | Kind | Keys | You get |
   | -- | -- | -- |
   | Release asset | `release`: a tag name, or `latest` for the latest published release; `asset`: the file name | The asset. Its sha256 digest is checked. |
   | Tag archive | `archive`: a tag name (not `latest`) | GitHub's source ZIP of the commit the tag points at. Its commit is checked. |
   | Plugin package | `slugs`: plugin slugs, only for `woocommerce/all-plugins` | `product-packages/<slug>/<slug>.zip` for each slug. Its Git blob SHA is checked. |

   At most 20 entries and 20 slugs per entry. Keep the list short: tag archives and plugin packages must be downloaded within 5 minutes of the request, and the workflow fetches files one after another. The broker refuses any key it doesn't know, so check the file against [`schemas/a8c-apps.schema.json`](../schemas/a8c-apps.schema.json) before it merges.

   Optional: `downloadWorkflows` replaces the list of workflows allowed to download for your repo. You don't need it to use this workflow. A path in your own repo counts only while an org ruleset requires reviewed PRs on your default branch. That protects the config, not the workflow: the version of that workflow file on any branch or pull request can download, so anyone who can push a branch can run their own code with the files.

5. **For custom CI, call the workflow once per run.** Have the test jobs depend on the download job. Replace `<sha>` with the full commit SHA of a release tag from this repo and put the tag in a comment (`@<sha> # vX.Y.Z`). Never use a commit you only saw in a fork or a pull request. Copy the `uses:` path exactly. The broker compares it case-sensitively.

   The workflow below is an example of the shape, not a file to copy whole. Use the release pin in `deps` and list all jobs that use the files in `cleanup.needs`. The `test` job stands in for your own jobs.

   ```yaml
   name: Tests
   on:
     pull_request:
     push:
       branches: [trunk]

   permissions: {}

   jobs:
     # Replace <sha> and vX.Y.Z with the release commit and tag.
     deps:
       name: Private dependencies
       permissions:
         id-token: write
       uses: Automattic/a8c-workflows/.github/workflows/private-dependencies.yml@<sha> # vX.Y.Z

     # Example: your own test jobs. Each one that needs the files keeps `needs: deps` and the cache restore step.
     test:
       needs: deps
       runs-on: ubuntu-24.04
       permissions:
         contents: read
       steps:
         - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
           with:
             persist-credentials: false
         # Keep the path: the cache matches only the path it was saved with. Any current actions/cache release restores it.
         - uses: actions/cache/restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9 # v6.1.0
           with:
             key: ${{ needs.deps.outputs.cache-key }}
             path: ${{ runner.temp }}/private-dependencies
             fail-on-cache-miss: true
         # Unpack the example tag archive. Use the path for your dependency.
         - run: unzip -q "$RUNNER_TEMP/private-dependencies/woocommerce/my-library/archives/1.4.1.zip" -d "$RUNNER_TEMP/my-library"
         # ... your tests

     # Keep as is, with every job that uses the files in `needs`.
     # Deletes this run's private dependencies cache once the tests are done, and any that earlier runs left
     # behind. Without it a cache stays until GitHub evicts it, a week after its last use. A pull request run
     # (ref refs/pull/…) keeps its cache when a job that uses it failed or was cancelled, so "Re-run failed jobs"
     # can restore it; every other run deletes it whatever happened. A missing cache counts as deleted. Any other
     # error deleting this run's cache fails the job.
     cleanup:
       needs: [deps, test]
       if: >-
         always() && needs.deps.outputs.cache-key != '' &&
         (!startsWith(github.ref, 'refs/pull/') || !(contains(needs.*.result, 'failure') || contains(needs.*.result, 'cancelled')))
       runs-on: ubuntu-24.04
       permissions:
         actions: write
       steps:
         - shell: bash
           env:
             GH_TOKEN: ${{ github.token }}
             KEY: ${{ needs.deps.outputs.cache-key }}
           run: |
             delete_cache() {
               local error
               if error=$(gh api --silent --method DELETE "repos/$GITHUB_REPOSITORY/actions/caches$1" 2>&1); then
                 return 0
               fi
               # A previous attempt may have already deleted this cache.
               [[ $error == *'(HTTP 404)' ]] && return 0
               printf '%s\n' "$error" >&2
               return 1
             }

             deleted=0
             delete_cache "?key=$KEY" || deleted=1
             # Older than 6 hours: past the window for Re-run failed jobs.
             gh cache list --repo "$GITHUB_REPOSITORY" --key "${KEY%-*-*}-" --limit 100 --json id,createdAt \
               --jq '.[] | select((.createdAt | sub("\\.[0-9]+"; "") | fromdateiso8601) < now - 21600) | .id' |
               while read -r id; do
                 delete_cache "/$id" || echo "::warning::Couldn't delete the old cache $id."
               done || echo "::warning::Couldn't list old caches to delete."
             exit "$deleted"
   ```

   - If the jobs that use the files have an `if:`, give `deps` the same one, so runs that use no files don't call the broker.
   - If `deps` fails, the jobs that need it are skipped, not failed, and GitHub counts a skipped job as passing in required checks. Make sure a required check fails then, such as a last job with `if: always()` that fails when `deps` failed or was cancelled.
   - Runs for other events, such as `pull_request_review` or `merge_group`, are refused: keep the jobs that need the files off them.
   - Grant `id-token: write` on the calling job only, never workflow-wide, and never to a job that runs your code.
   - Don't pass `secrets: inherit`. The workflow needs no secrets.
   - Your own jobs' `permissions` are up to you: the broker doesn't check them. Give each what its steps need: under a workflow-wide `permissions: {}`, as in the example, a job that checks out a private repo needs `contents: read`.
   - Keep the files, the ZIPs and anything you unpack from them, outside the workspace, under `${{ runner.temp }}`. If a tool needs one in the workspace, use a gitignored folder (see wp-env below). Never upload them as an artifact or save them to another cache. Anyone who can read the repo can download an artifact.
   - The cache has no download in the UI or the API: only workflow runs in your repo can restore it. A run can restore caches saved on its own ref and on the default branch, so a cache saved by a default-branch run (`push`, `schedule`, a dispatch on trunk) is open to every branch's runs until cleanup deletes it. Keep the cleanup job.
   - Keep fork pull request workflows off for private repos (the org's Actions setting). With them on, anyone who can read the repo could fork it, and their pull request's workflow could restore caches saved on its base branch.
   - For the custom jobs above, use **Re-run failed jobs** within 6 hours if a job using the files fails on a pull request. Use **Re-run all jobs** for other failures. Shared workflows have their own retry instructions.
   - Before you make a private repo public, delete its `private-dependencies-*` caches under Actions > Caches.

   **wp-env** mounts plugins from paths in its config, and takes absolute paths but not local ZIP files. Unzip each plugin under `$RUNNER_TEMP` and point an untracked `.wp-env.override.json` at it, so the files stay out of the workspace:

   ```yaml
   - run: |
       unzip -q "$RUNNER_TEMP/private-dependencies/woocommerce/woocommerce-subscriptions/releases/latest/woocommerce-subscriptions.zip" -d "$RUNNER_TEMP/plugins"
       jq -n --arg p "$RUNNER_TEMP/plugins/woocommerce-subscriptions" '{ plugins: [".", $p] }' > .wp-env.override.json
   ```

   `plugins` in the override replaces the list in `.wp-env.json`, so list every plugin there. If a plugin has to sit in the workspace instead, use a gitignored folder, and check that no cache or artifact upload in the workflow includes it.

### Onboarding with the script

[`bin/private-dependencies-onboard`](../bin/private-dependencies-onboard) runs from a clone of this repo with `jq` and an authenticated GitHub CLI (`gh`). `discover` only reads the repo. `prepare` checks for write access even with `--dry-run`.

Start with `discover`, to work out what to list:

```sh
bin/private-dependencies-onboard discover woocommerce/my-plugin
```

It reads your default branch's `.github/` (workflows, actions, scripts), `bin/` (hooks included), and the `composer.json` at the top and in `tools/*/` (where PHPStan's stubs are often installed), and lists each private repo they fetch from, with the file and line. It only finds candidates: check what each line fetches, and whether CI still needs it, before you name it to `prepare`. It sorts them into:

- **downloads the broker serves:** release assets, tag archives and `all-plugins` packages;
- **Composer packages installed from private repos:** a release asset or tag archive can often take their place, through a Composer `path` repository;
- **repo names built at run time,** such as `repository: ${{ matrix.repo }}`, to work out and check by hand;
- **checkouts, clones, file reads and branch archives** the broker can't replace. [Report them](#reporting-a-problem), so we know what it should support next;
- **fetches in workflows that don't name `ORG_DOWNLOADS`.** Check what the caller passes and whether the job still needs private files. A reusable workflow can inherit secrets.

`discover` and `prepare` also search for the specific secret name `ORG_DOWNLOADS`. If your CI uses a different name, search for it separately. The script reads workflow and action YAML directly and uses code search elsewhere. Search can miss files. Follow any references to scripts outside the scan, such as helpers in `tests/`.

It leaves out public repos, which need no token, and comment lines. It misses commands split over several lines and some names built at run time, such as with `format()`.

Substitute your repo and the private files you need. Start with a dry run.

```sh
bin/private-dependencies-onboard prepare woocommerce/my-plugin --dry-run \
  --release woocommerce/automatewoo gha-dev-build automatewoo.zip \
  --archive woocommerce/my-library 1.4.1 \
  --slugs woocommerce/all-plugins woocommerce-memberships
```

Review the output, then repeat without `--dry-run` to open the config PR. If `privateDependencies` already exists, `prepare` stops. Follow the [instructions for existing consumers](#updating-an-existing-config) before merging your changes. After the config PR merges, run `guide` against the updated config.

**What `prepare` does**

1. **Checks your default branch's protection,** and warns if any of these is missing. The broker doesn't need it to serve your repo, but it keeps your config and workflows reviewed. A repo or org ruleset counts; classic branch protection doesn't.
   - One ruleset that requires pull requests. In the woocommerce org: with code owner review and stale approvals dismissed. Elsewhere: with at least one approval, stale approvals dismissed, approval of the latest push and code owner review. The message lists what the closest ruleset lacks.
   - In the woocommerce org, `CODEOWNERS` ends with lines that give `.github/a8c-apps.json`, the `CODEOWNERS` file itself and `.github/workflows/` only to woocommerce teams, as [Grants](#grants) describes for dependencies. Elsewhere, it gives `.github/a8c-apps.json` and `.github/workflows/` an owner.

   When no ruleset does, an owner of your org adds the repo to an org ruleset that requires this; don't add one yourself. Who can bypass a ruleset is for org owners to keep in check; the script doesn't check it. Add missing `CODEOWNERS` lines in the PR `prepare` opens (step 2), not a separate one: GitHub asks for review only from the code owners on the base branch, so lines that land with the config need no review from the teams they add (unless the base branch's `CODEOWNERS` already names them for those files), while a later config change would.
   For a public repo it also stops unless fork pull request workflows need approval from every external contributor (a repo admin has to run it then), and warns about outside collaborators and default-branch workflows that outsiders can trigger ([Public consumers](#public-consumers)).
2. **Opens a draft PR** that adds `privateDependencies` to `.github/a8c-apps.json`. `--dry-run` prints the file instead. Fill in your repo's pull request template and labels before you mark it ready. The branch is always `add/private-dependencies`: if an earlier run left one, you can still use `--dry-run` and update the existing PR.
3. **Prints what others have to do before CI can download,** in the PR too, each with who does it: merging this PR, the app request to post, each dependency's grant with the code owners of its grants file, and each dependency the broker would refuse for its protection. A dependency whose protection passes gets an `OK` line instead.
4. **Prints instructions for a separate CI PR.** For [WooCommerce plugins](#woocommerce-plugins), the script looks for the standard `uses:` lines for `plugin-pr-ci.yml` and `plugin-cron-ci.yml` on the default branch. If it finds either, it suggests the corresponding `-private-deps.yml` variants. Otherwise it prints example download, restore and cleanup steps for custom CI, file paths, and any reusable calls or unsupported events it finds. Check trunk, manual and release callers yourself. The script doesn't edit workflow files.

For custom CI, check the generated pin against the [published releases](https://github.com/Automattic/a8c-workflows/releases). If the latest release lookup fails, the script falls back to a commit marked `# trunk`. Resolve the lookup error and rerun before copying that example.

**After the config PR**

- `bin/private-dependencies-onboard request-app woocommerce/my-plugin` prints the app request again. It lists every repo, because it can't tell which ones have the app already. Org owners also get the app's settings page, to add the repos themselves.
- `bin/private-dependencies-onboard guide woocommerce/my-plugin` prints the CI steps again, from your repo's config.

**Using an agent?** Point it at this guide and, for Woo plugins, [the shared workflow caller contracts](https://github.com/woocommerce/.github#caller-contracts). Ask it to run `discover`, trace the downloads through scripts and hooks, then preview the config with `--dry-run` for the dependencies still needed. Have it report any blockers and warnings, who can grant access and what to change in the separate CI PR. If the script stops, ask the repo owners for help. Leave settings, rulesets, app installations and other repos (including grants) to their owners.

### Inputs and outputs

| | Name | Default | |
| -- | -- | -- | -- |
| Input | `cache-key-prefix` | `private-dependencies` | Prefix of the cache key: 1 to 64 letters, digits, `.`, `_` and `-`. Don't save your own caches as `<prefix>-<number>-<number>`. |
| Output | `cache-key` | | The cache key: `<prefix>-<run ID>-<run attempt>`. A key alone doesn't confirm the cache was saved. Caches can't be overwritten, so each run and attempt gets its own. Empty when the job failed before saving the cache, such as when the broker refused the request, so `cleanup` skips. |

### What's in the cache

| Kind | Path |
| -- | -- |
| Release asset | `<owner>/<repo>/releases/<release>/<asset>` |
| Tag archive | `<owner>/<repo>/archives/<tag>.zip` |
| Plugin package | `<owner>/<repo>/<slug>.zip` |

`<release>` is the tag or `latest`, as written in your config. A `/` in a tag becomes `%2F`, so `release/v1.2` is `releases/release%2Fv1.2/`. Tag archives are GitHub source ZIPs: one top-level folder named `<owner>-<repo>-<short sha>`.

## Public consumers

The workflow serves public repos with the same jobs. What's different:

- **Anyone can read the run's logs and list its cache keys.** The workflow masks the links and never prints the files. Don't print or upload them in your own jobs either: a public repo's artifacts are public.
- **Fork pull requests can restore caches saved on the branch they target.** A fork pull request's workflow runs in your repo, so it can restore the `private-dependencies-*` cache of a `push`, `schedule` or release run on trunk until cleanup deletes it. (A pull request run's cache is scoped to that pull request, and no fork can restore it.) So:
  - Set **Approval for running fork pull request workflows from contributors** to **Require approval for all external contributors**, in the repo's or the org's Settings > Actions > General. The broker refuses a public repo without it.
  - Before you approve a fork pull request's run, read its whole diff, not just `.github/`. The run's code can restore the cache whatever file it's in: a test, a Composer or npm script, or a hook can read the cache token from the runner, and wait hours for a trunk run's cache to appear.
  - Org members don't need approval. Grant a public consumer only dependencies that every org member can already read.
  - GitHub asks for approval based on who opens the pull request, not who owns the fork. A pull request that an org member opens from an outsider's branch runs without approval, so opening one is approving its run: read the whole diff first.
  - Outside collaborators on the repo don't need approval either. Don't add any who can't read the dependencies.
- **Workflows outsiders can trigger run on your branches without approval.** `pull_request_target` runs the target branch's workflow, and `issue_comment` and `workflow_run` run the default branch's, so they can restore those branches' caches. Make sure none of them, on any branch, runs code from a pull request or a comment.
- **Grants need `"visibility": "public"`**, which each dependency's owners have to agree to ([Grants](#grants)).

[The onboarding script](#onboarding-with-the-script) checks the approval setting, and warns about outside collaborators and about default-branch workflows that outsiders can trigger.

## Grants

For owners of a dependency. A grant in your repo's `.github/a8c-apps.json` lets one consumer repo download from yours. Each grant names the consumer by both `owner/name` and repo ID, so a deleted and recreated repo with the same name gets nothing.

```json
{
  "privateDependencyGrants": [
    { "consumer": "woocommerce/automatewoo-birthdays", "consumerId": 123456789, "release": { "assets": ["automatewoo.zip"] } },
    { "consumer": "woocommerce/woocommerce-shipping-ups", "consumerId": 456789012, "archive": true }
  ]
}
```

| Key | |
| -- | -- |
| `consumer` | The consumer's `owner/name`, as GitHub spells it now. After a rename or transfer, update it. |
| `consumerId` | The consumer's repo ID ([how](#looking-up-a-repo-id)). |
| `visibility` | `private` (the default), `internal` or `public`. Must equal the consumer's visibility. If the consumer's visibility changes, its grant stops working until you update this. |
| `release` | `{ "assets": [names] }`: these asset names, from **every** release that has them, pre-releases and `latest` included. |
| `archive` | `true`: the source archive of **any tag** in your repo. That's your whole repo's history, as tagged. |
| `slugs` | Only in `woocommerce/all-plugins`: these plugin slugs' `product-packages/<slug>/<slug>.zip`. |

Each grant has exactly one of `release`, `archive` or `slugs`. At most 500 grants, 50 asset names and 20 slugs per grant.

**Before you approve a grant:**

- **A grant is read access.** Anyone who can make the consumer's CI run, and any code that runs in its test jobs, gets the granted files on every run. Copies can't be revoked.
- **One malformed grant breaks every grant in the file.** The broker then refuses all consumers alike. Check the file against [`schemas/a8c-apps.schema.json`](../schemas/a8c-apps.schema.json) before it merges.
- **Public consumers expose what you grant to every job they run.** Be especially careful with stubs: granting a stubs package to a public consumer exposes vendors' API signatures to its test jobs, and through them to any code those jobs run. Don't grant stubs to a public consumer unless every vendor whose API is in them has agreed.
- **Your default branch must be protected by an org ruleset.** The broker checks this on every request and serves nothing from a repo without it. A repo ruleset doesn't count, because a repo admin controls it. The ruleset requires pull requests, and either:
  - at least one approval, stale approvals dismissed and approval of the most recent push; or
  - in the woocommerce org, code owner review with stale approvals dismissed, and your `CODEOWNERS` file ends with lines that give `.github/a8c-apps.json`, the `CODEOWNERS` file itself and `.github/workflows/` only to woocommerce teams. Every member of those teams can approve a grant. For example (any teams):

    ```
    /.github/workflows/ @woocommerce/your-team
    /.github/a8c-apps.json @woocommerce/your-team
    /.github/CODEOWNERS @woocommerce/your-team
    ```

    Or a closing `* @woocommerce/your-team`. The last matching line wins, so these lines come last, and the broker counts only literal paths and `*` there. No user can be an owner on them: a user who owns a path can merge their own change to it with no review. GitHub ignores a team that is secret or can't write to the repo, and so does the broker.

    GitHub takes code owners from a pull request's base branch, so the pull request that adds these lines doesn't need those teams' review. Add them in the same pull request as your first grants: once they're on the default branch, a grants change needs those teams' review. The broker reads `CODEOWNERS` only at the head of your default branch and can't tell whether grants already in the file were reviewed. When the lines land, the teams should read the grants file as it stands.

### All-plugins grants

`woocommerce/all-plugins` holds every Marketplace extension, so its grants name plugin slugs (or release assets, such as `php-stubs.zip`), and the broker never serves an archive of it. Its grants are in its own `.github/a8c-apps.json`, like any dependency's.

1. **Propose the grant.** With Maintain or Admin access, push a branch and open a PR against `master`. The `woocommerce/automatticians` team has Maintain here. If you have Write access, ask a maintainer to open the PR or request approval for the blocked push using the link in GitHub's rejection message.
2. **Get one approval from `@woocommerce/all-plugins-repo-grants`.** The [organization review rule](https://github.com/organizations/woocommerce/settings/rules/28983194) requires this team for changes to `.github/a8c-apps.json`. The author cannot approve their own PR. Changes to the diff dismiss stale approvals, and someone other than the last pusher must approve the latest push.
3. **Merge the reviewed PR.** Only grants on `master` take effect. Close abandoned PRs and delete their branches.

The Marketplace publisher (`woodeploybot`) bypasses the PR rule to publish packages directly. It has Write access and no bypass on the [grants push rule](https://github.com/organizations/woocommerce/settings/rules/28983173). That rule blocks new grants commits across branches and forks, but does not recheck a merge of existing commits. Keep the publisher out of grants merges.

The broker requires `master` as the default branch, a qualifying organization review rule and an organization push rule that lists the exact grants path with no ignored paths. It cannot verify bypass lists and does not check the team approval itself. Missing required protections make all-plugins downloads unavailable.

## Looking up a repo ID

```sh
gh api repos/<owner>/<name> -q .id
```

## Errors

The job fails on any refusal and prints the broker's `code`, `message` and request ID. Quote the request ID when you ask the broker's owners for help: they can find the detail under it in WordPress.com's logs.

### From the broker

| Code | What it means | What to do |
| -- | -- | -- |
| `not_authorized` | The request was refused before your repo was verified. Deliberately vague. | First check that the broker's app is installed on your repo: until it is, every run gets this. An org owner can see it; otherwise ask, as in [setup](#setup-steps) step 3. Then check that you call the workflow pinned to a full commit SHA, from a `push`, `pull_request`, `schedule` or `workflow_dispatch` event, on a GitHub-hosted runner. Pull requests from forks, `merge_group`, `pull_request_review`, `pull_request_target` and `workflow_run` are always refused. If all of that holds, ask the broker's owners, with the request ID. |
| `temporarily_unavailable` | The broker couldn't reach GitHub. | The workflow tries twice more on its own. If it still fails, rerun the job. |
| `rate_limited` | Too many requests from your repo or run. | Wait a few minutes and rerun. |
| `config_missing` | Your default branch has no `.github/a8c-apps.json`. | Add one ([onboarding](#private-consumers-onboarding)) and merge it. |
| `config_invalid` | Your `.github/a8c-apps.json` breaks a rule. The message names the entry and field. | Fix it and check it against the schema. A change takes effect once it's on the default branch. |
| `dependency_org_not_accepted` | A dependency's org isn't served by the broker. The message lists the orgs that are. | Remove the entry, or ask the broker's owners about that org. |
| `dependency_unavailable` | The dependency doesn't exist, isn't granted to you, or the broker can't read it. Deliberately the same for all of those. | Check the `repo` name and `repoId`. Ask Quality Ops whether the broker's app is installed on the dependency. Otherwise ask the dependency's owners to add the grant shown in the message; for `woocommerce/all-plugins`, ask its grant editors ([All-plugins grants](#all-plugins-grants)). If the grant is already there, the dependency's default branch may lack the org ruleset or the `CODEOWNERS` lines ([Grants](#grants)): `prepare` lists them. |
| `grant_names_old_repo` | A grant has your repo ID under another name, usually after a rename or transfer. | Ask the dependency's owners to change `consumer` to the name in the message. |
| `fork_approval_required` | Your repo is public, and some external contributors' fork pull request runs start without approval. | Set **Require approval for all external contributors** ([Public consumers](#public-consumers)). |
| `grant_visibility_mismatch` | You're granted for another visibility than your repo has now. | Ask the dependency's owners to update the grant's `visibility`. |
| `grant_not_covered` | You're granted something, but not what this entry asks for. The message lists what you're granted. | Ask for one of those, or ask the owners to extend the grant. |
| `dependency_missing` | You're granted it, but the tag, release, asset or package doesn't exist. | Check the tag and asset name in your config. |
| `method_not_allowed`, `body_invalid` | The request was malformed. | A bug in this workflow: tell its owners. |

### From the workflow

For Woo's shared workflows, follow [their retry instructions](https://github.com/woocommerce/.github#updating-the-plugin-callers). In particular, once Publish release pins a candidate, it rejects **Re-run all jobs**. The retry advice below applies to the custom jobs in this guide.

| Message | What to do |
| -- | -- |
| No OIDC token is available | Give the calling job `permissions: id-token: write`. |
| The broker's answer has an unexpected shape: … release asset with no sha256 digest | The asset was uploaded before GitHub computed digests, and the workflow refuses an unverifiable file. Ask the dependency's owners to upload it again. |
| The broker's answer has an unexpected shape: … (anything else) | Rerun. If it persists, tell this workflow's owners, with the request ID printed above the error. |
| Downloading … failed | Re-run all jobs: links expire after a few minutes. If it keeps failing on a large config, split it. |
| Failed to restore cache entry (in your job's restore step) | No cache has the run's key: cleanup deleted it, GitHub evicted it, or `deps` couldn't save it (see its save step's warnings). Re-run all jobs. |
| … doesn't match the release asset's sha256 digest / its blob SHA, … isn't the archive of the commit the broker resolved, … bytes; the broker said … | The file changed in transit or on GitHub's side. Rerun. If it persists, tell the dependency's owners. |
| … is or holds a Git LFS pointer | The dependency stores the file in Git LFS, which these links don't resolve. Its owners have to commit the file itself, or attach it to a release. |

## Reporting a problem

When something in these docs, the script or the workflow is wrong, missing or confusing, tell this repo's owners, with:

- the SHA of this repo you ran the script from, or the `uses:` SHA of the workflow;
- the repo you were onboarding, and its visibility;
- the command and the message it printed, or the broker's `code` and request ID;
- what you expected, and what you tried.

## Updating

A new version of this workflow reaches your repo only when you bump the SHA in your `uses:` line, by hand or through Dependabot ([Versioning](../README.md#versioning)). Review the diff of this file before you bump: the job it changes holds `id-token: write` in your repo. Only bump to a commit on this repo's `trunk`: GitHub also resolves commits that exist only in a fork, and the broker can't tell them apart.
