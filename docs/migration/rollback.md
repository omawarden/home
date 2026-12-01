# Migration runbook: rollback paths

This records how to undo each phase of the move to the multi-repository
ecosystem ([ADR 0040](../adr/0040-multi-repository-ecosystem-and-central-docs-hub.md)),
in reverse order, and what cannot be undone.

The migration's invariant is that **no user-facing contract changed**: plugin
identity `icyleaf.bitwarden`, plugin path, XDG paths, Keyring service names,
socket names, the Daemon Protocol, AUR package names and installed paths are all
untouched. That is why every rollback below is a repository operation, not a
user migration: no user has to do anything in any scenario.

## Phase 5 — App engine dependency

State: `omawarden/omawarden-app` pins the engine at
`omawarden/omawarden` (`package = "omawarden-engine"`).

Rollback: revert the app pull request. The previous pin
(`icyleaf/omarchy-bitwarden.git`, rev `2cdd69fd…`) still resolves through
GitHub's transfer redirect, so a reverted `Cargo.toml` builds without further
changes. Re-run `mise run check` afterwards.

Irreversible: nothing. The app never shipped a release on the new pin until a
release is cut, so no installed copy depends on either URL.

## Phase 4 — Plugin slim and the 0.20.0 release

State: the plugin repository contains only the Overlay, its manifest, QML
tests, frontend CI and plugin release tooling.

Rollback before 0.20.0 is published: revert the slim merge (`#503`) and the
changelog-scope merge (`#504`) on `develop`. Every removed file is still in the
repository's history at `a1af37c`, so the revert is a normal `git revert` and
does not need the engine repository.

Rollback after 0.20.0 is published: **do not delete the release.** Publish a
follow-up version instead. Deleting a published plugin release breaks the
update check for every installed Overlay and is not a rollback.

The engine sources removed from the plugin repository are not lost: the engine
repository carries them with rewritten history, and the pre-split tree remains
at the `omarchy-bitwarden-0.15.0` tag in the plugin repository.

## Engine tags and releases backfill

State: `omawarden/omawarden` carries the 24 historical `omawarden-*` tags and
24 migrated releases with 184 formal assets.

Rollback: delete the migrated tags and releases in the engine repository. The
original releases, their notes, flags and assets stay untouched in the plugin
repository, so the backfill is a copy and never the only record. Deleting the
tags does not affect any published artifact: the old download URLs resolve to
the plugin repository, not to the engine repository.

## Phase 2 — Engine bootstrap

State: `omawarden/omawarden` is the engine workspace at its root, with `main`,
`develop`, CI, packaging and release workflows.

Rollback: delete the repository. Nothing external points at it while the app
still pins the old URL and AUR still consumes the 0.12.2 artifact, so deleting
it restores the pre-split world with no user impact. This requires the
`delete_repo` token scope, which the current automation token does not have.

## Phase 1 — Repository transfer

State: `icyleaf/omarchy-bitwarden` was transferred to
`omawarden/omarchy-bitwarden-plugin`.

Rollback: transfer the repository back to `icyleaf`. GitHub reverses the
redirect and the full history, issues, pull requests, tags and releases move
with it. The old URL keeps working in both directions.

Caveat: a transfer back requires the old name to be free and the destination
account to have repository capacity; it is the only phase whose rollback has an
external precondition.

## Phase 0 — Preparation

State: branches and documents prepared for the move.

Rollback: delete the branches. No repository, tag or release exists yet.

## What cannot be rolled back

- **Issue and pull-request numbers in the plugin repository.** Native transfer
  moves issues and keeps their numbers; transferring back keeps them too, but
  issues transferred *out* to the engine repository (`#496`–`#250` became
  `omawarden/omawarden#10`–`#21`) do not return to their original numbers.
- **Publication timestamps and download counters** of migrated releases. The
  GitHub API cannot set them, so migrated releases show their migration date.
- **Commit hashes in the engine repository.** The extraction rewrote history;
  reverting the bootstrap cannot restore the original hashes.

## Follow-up work recorded by the migration

- AUR publishing credentials (`AUR_USERNAME`, `AUR_KEY`, `AUR_EMAIL`) must be
  recreated in `omawarden/omawarden`; transfer does not carry secrets.
- The organization currently blocks GitHub Actions from creating or approving
  pull requests, so `auto-release-pr.yml` fails and release PRs are opened
  manually until the org setting is changed.
- The engine repository's dependency-update pull requests opened during the
  migration were left open for review.
