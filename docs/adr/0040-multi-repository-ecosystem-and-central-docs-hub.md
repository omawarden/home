# ADR 0040: Multi-Repository Ecosystem and Central Docs Hub

## Status

**Accepted**

## Context

**Omawarden** began as a single repository combining the QML **Overlay** for Omarchy Shell with the pure-Rust **Omawarden Engine** and **Omawarden CLI**. ADR 0039 already separated the engine and CLI into a Cargo workspace, and **Omawarden App** had been developed as a standalone frontend consuming the engine by a pinned git revision. RFC #393 proposed splitting the monorepo into a multi-repository ecosystem under the `omawarden` organization, so that the engine and the Overlay can release independently and the plugin's review surface stays small.

Two risks shaped the decision. First, the native repository transfer is irreversible in practice, so the transfer should happen while the repository is still the complete monorepo, with a hard stop before anything in the transferred repository is changed. Second, once decisions, vocabulary and agent instructions are spread across repositories they drift; project-local copies of ADRs and glossaries would disagree within weeks.

## Decision

### 1. Four repositories with disjoint responsibilities

- **`omawarden/omawarden`** owns the **Omawarden Engine** library and resident daemon together with the **Omawarden CLI**, their release automation, and their AUR packaging.
- **`omawarden/omarchy-bitwarden-plugin`** owns the **Overlay** for Omarchy Shell, its manifest, its frontend checks and its plugin release.
- **`omawarden/omawarden-app`** owns the standalone desktop client; it already exists and continues independently.
- **`omawarden/home`** owns ecosystem-wide documentation: all ADRs, the canonical `GLOSSARY.md`, agent instructions, triage-label vocabulary, contribution guidance and the org overview.

A future website or docs site is a separate repository, not part of home.

### 2. Home is the canonical documentation hub

All existing ADRs keep their original numbers and unchanged bodies; this ADR continues the sequence as 0040. Project repositories do not carry their own ADR or glossary copies. They carry a thin pointer to home and an ADR index so that a single edit in home takes effect everywhere. Where a historical ADR contains path details that no longer apply after the extraction, the index records that this ADR supersedes those details; the historical body is not rewritten.

### 3. Plugin identity and plugin path are the stable cross-repository contract

The plugin ID **`icyleaf.bitwarden`** and the plugin directory path do not change. The engine's existing plugin-aware behaviors — reading the plugin manifest for user-agent identification, installing the system-lock hook, using the plugin-namespaced polkit action identity, and summoning the **Overlay** through the shell — are intentional parts of that contract rather than leftovers of the monorepo. Compatibility between independently upgraded engines and frontends remains governed by the **Daemon Protocol** and **Daemon Capabilities**, not by repository layout.

### 4. Transfer-first migration with a hard stop

The repository is transferred with its content untouched, so that the irreversible step can still be reversed by a reverse transfer. Preparatory work — closing superseded dependency pull requests, closing resolved requests, deleting empty org placeholders — completes before transfer. The engine repository is then extracted from the transferred history into a root-level workspace, with both branches and full history but without historical release tags or workflows, so no publish automation fires during bootstrap. A hard stop follows: no change is made to the transferred plugin repository until the maintainer explicitly authorizes it. Tag prefixes stay `omawarden-<version>` and `omarchy-bitwarden-<version>`; the previous engine release is not recreated, and AUR switches source at the next formal engine release.

## Consequences

### Positive

- Engine, Overlay and app release on independent schedules while users keep the same plugin ID, AUR package names, XDG paths, **Keyring** entries and socket paths.
- ADR numbering and domain vocabulary stay stable, and home is the single place where conventions change.
- The one irreversible operation happens while the repository is intact, and the hard stop gives the maintainer direct control over when the plugin repository changes.

### Negative / Trade-offs

- Commit hashes are rewritten during engine extraction; consumers that pin a revision must be updated once, and historical tags are deliberately not carried into the engine repository.
- Agent instructions in project repositories are pointers rather than local copies, so reading them requires access to home.
- Both repositories retain a period of shared history because the transfer precedes the extraction; this is accepted in exchange for a safer cutover.

## Amendment: historical tags and releases are backfilled

After the engine repository was self-sufficient, the maintainer approved carrying the historical engine release information over instead of leaving it only in the plugin repository. The tag-triggered release workflow is paused during the backfill, so no historical version is rebuilt or republished.

- The 24 historical `omawarden-*` tags are recreated in `omawarden/omawarden` against the rewritten history, preserving annotated messages and tagger dates; lightweight tags stay lightweight.
- The 24 historical `omawarden-*` releases are recreated with their original titles, notes and prerelease flags, and the formal releases keep their published binary assets.
- `omarchy-bitwarden-*` tags and releases stay in the plugin repository. The engine repository carries no plugin tags.
- `omawarden-0.12.2` remains the latest historical release, but it is not rebuilt: AUR switches source at the next formal engine release.
- Release publication dates cannot be set through the API, so migrated releases show their migration date while their notes and asset contents stay unchanged.

This supersedes the "without historical release tags" and "historical tags are deliberately not carried" statements above.
