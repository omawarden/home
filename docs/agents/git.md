> Canonical branch and release conventions for all project repositories, which link here instead of keeping copies.

# Git & Pull Request Workflow

All implementation and bugfix tasks must follow a strict branch-and-PR workflow so that GitHub Release notes and changelogs are populated automatically by `git-cliff` from commit history and merged Pull Requests.

## Rules

1. **Branch Strategy (`main` vs `develop`)**:
   - `main`: **Production / Stable Release Branch** and the default GitHub branch. End-users install plugins and download releases from `main`. Direct commits are strictly forbidden. Only Release PRs (from `develop`) or emergency hotfixes merge into `main`.
   - `develop`: **Active Integration Branch**. All feature branches, bugfixes, refactors, and chores must branch off `develop` and target `develop` for PRs.
   - Always branch off `develop` before starting any work:
     ```bash
     git checkout develop && git pull
     git checkout -b <type>/<short-description-or-issue>
     ```
   - Standard branch naming conventions:
     - Features: `feat/<issue-number>-<description>` (e.g., `feat/38-structured-logging`)
     - Fixes: `fix/<description>` (e.g., `fix/upgrade-text-file-busy`)
     - Chores / Refactors: `chore/<description>` or `refactor/<description>`

2. **Verify before pushing**:
   - Run the complete project test suite (Rust checks, Python workflow validation, `qmllint`, and QML unit test runner) before opening a PR:
     ```bash
     ./scripts/test-all.sh
     ```
   - Or run individual backend checks (wrap `cargo test` with `timeout` so interactive/PTY tests fail fast instead of hanging):
     ```bash
     cargo fmt --check
     cargo clippy --all-targets --all-features -- -D warnings
     XDG_RUNTIME_DIR=/tmp timeout --kill-after=10s 180s cargo test
     ```

3. **Commit with Conventional Commits**:
   - Format: `<type>(<scope>): <summary>` or `<type>(<scope>)!: <summary>` for breaking changes.
   - **Allowed Types & Release Notes Category Mapping**:
     - `feat`: Features
     - `fix`: Bug Fixes
     - `perf`: Features
     - `refactor`: Features
     - `style`: Styling
     - `docs`: Documentation
     - `chore(deps)`: Dependencies
     - `chore`: Miscellaneous Tasks
     - `sec` / `fix(security)` / `feat(security)`: Security
     - `ci` / `test`: Skipped (internal only)
   - **Scopes**: Always specify a concise scope when applicable (e.g., `ui`, `qml`, `daemon`, `clipboard`, `vault`, `crypto`, `auth`, `attachment`, `logging`, `cli`, `install`).
   - **Breaking Changes**:
     - Mark breaking changes with a `!` before the colon (e.g., `feat(daemon)!: switch to binary protocol`).
     - Alternatively, include `BREAKING CHANGE:` in the commit message footer explaining the migration requirements.
     - Breaking changes are automatically rendered with `[BREAKING]` in release notes.

4. **Create Pull Request via `gh` CLI**:
   - Push branch to remote:
     ```bash
     git push -u origin HEAD
     ```
   - **Crucial Rule**: Every new feature, bugfix, or UI change **MUST** be placed on its own dedicated branch off `develop`. Do not combine unrelated tasks or reuse old merged branches.
   - **Wait for Developer Verification**: Agents must **NEVER** proactively open a Pull Request without explicit confirmation or verification from the developer/user. Wait until the developer completes local verification and gives explicit instruction to submit the PR.
   - Create PR targeting `develop` (referencing the issue if applicable):
     ```bash
     gh pr create --base develop --title "<type>(<scope>): <summary>" --body "Refs #<issue_number>

     ## Summary of Changes
     - ..."
     ```
     Use `Refs`, **not** `Closes`/`Fixes`/`Resolves`. GitHub honours closing keywords only when the PR targets the repository's **default branch**, which is `main`. On a `develop`-targeted PR the keyword is silently ignored — no linked issue, no autoclose on merge — so `Closes #N` reads as a promise nothing keeps. Close the issue manually after the merge lands on `develop` and its CI is green.
   - **Stacked PRs**: when a slice builds on work that is not merged yet, branch off that parent branch and set the PR base to it instead of `develop`. Targeting `develop` from a child branch makes the PR diff repeat every parent commit. Once the parent merges, drop its commits and retarget:
     ```bash
     git fetch origin develop
     git rebase --onto origin/develop <parent-branch-tip> <your-branch>
     git push --force-with-lease origin HEAD
     gh api -X PATCH "repos/<owner>/<repo>/pulls/<number>" -F base=develop
     ```
     Use the REST call above for retargeting: `gh pr edit --base` needs the `read:org` token scope and fails on this repo's token.

5. **Merge PR & Clean Up**:
   - **Crucial Rule**: Agents must **NEVER** proactively merge a Pull Request (`gh pr merge` or `git merge`) without explicit user permission and instruction. PR reviews, approvals, and merges are strictly controlled by the developer/owner.
   - If the developer explicitly instructs to merge via CLI:
     ```bash
     gh pr merge --squash --delete-branch
     ```
   - Sync local `develop`:
     ```bash
     git checkout develop && git pull
     ```
   - Close the linked issue yourself once `develop` is green. The PR description only carries `Refs #<issue_number>`, so nothing closes it automatically:
     ```bash
     gh issue close <issue_number> --reason completed
     ```
   - Exception: a hotfix PR targeting `main` (§8) *does* use `Closes #<issue>`, because `main` is the default branch and the keyword works there. Do not add a second manual close for those.

6. **Release Lifecycle (Promoting `develop` to `main`)**, per repository:
   - Each repository releases on its own cadence. The engine (`omawarden/omawarden`) and the Overlay (`omawarden/omarchy-bitwarden-plugin`) never share a bump commit.
   - To prepare a release on `develop`, run the task inside the repository you are releasing:
     ```bash
     # Engine: writes the workspace version and refreshes Cargo.lock
     mise run bump <version>            # e.g., 0.20.1

     # Overlay: writes manifest.json
     mise run bump <version>            # e.g., 0.20.1

     git push origin develop
     ```
   - Pushing a `bump:` commit to `develop` triggers that repository's **Auto Release PR** workflow (`.github/workflows/auto-release-pr.yml`), which opens or updates a Release PR from `develop` to `main` with a changelog preview scoped to that repository.
   - Review and merge the Release PR on GitHub using **Merge commit** (to preserve full Git commit history between `develop` and `main`).
     > **Warning**: **Never use Squash merge on Release PRs targeting `main`!** A squash merge preserves the *content* — the tagged commit's tree is byte-identical to the release PR head's tree — so it silently corrupts the two things that are not content:
     >
     > 1. **History.** The PR's commits collapse into one with a single parent, so no `develop` commit is reachable from the tag. `origin/main` then stops being an ancestor of `develop` (`git merge-base --is-ancestor origin/main origin/develop` exits non-zero) and the branches stay diverged.
     > 2. **Release notes.** `git-cliff` walks the commits between the previous tag and this one, so it only sees what squash left on `main`'s line. PR #24's 45 commits became one, the range held 9 commits, and cliff's filters kept 2 — `omawarden-0.20.0` shipped that two-entry body. 33 of the 35 commit links in the hand-edited replacement point at `develop` commits the tag cannot reach.
     >
     > The divergence is not cosmetic. Because the trees are identical but the histories are not, git's merge base for the next `develop` → `main` PR is the pre-squash `main` tip, so both sides look like they changed the same lines: before the branches were reconnected, merging `develop` into `main` conflicted in 4 files on content that was already correct.
   - Upon merging to `main`, that repository's **Auto Tag on Release** workflow (`.github/workflows/auto-tag.yml`) tags the release — `omawarden-<version>` in the engine, `omarchy-bitwarden-<version>` in the Overlay — and dispatches its build and packaging workflows. It does nothing else: the engine's workflow has no sync step, and although the Overlay's still carries one, treat the sync as a separate step you perform and verify yourself.
   - Syncing `main` back into `develop` is a **manual** step, not part of tagging. Do it before starting the next release cycle, and use a real merge:
     ```bash
     git checkout develop && git pull
     git merge --no-ff origin/main -m "chore: sync main back to develop"
     git push origin develop
     ```
     Afterwards, confirm the histories are aligned:
     ```bash
     git merge-base --is-ancestor origin/main origin/develop && echo aligned
     ```
     Do **not** use `git merge -s ours` as a shortcut. It does record the merge, so `main` becomes an ancestor of `develop` and the check above passes, but it takes nothing from `main`: anything that exists only there is dropped without a conflict to review, and the next release then deletes it from `main` silently. A real merge surfaces that assumption as a conflict instead of hiding it.
   - Release identity is repository-local: engine tags never appear in the plugin repository (and vice versa), and a plugin release does not wait for an engine release.
   - **Feature Matrix synchronization**: whenever a PR in `omawarden/omawarden` or `omawarden/omawarden-app` adds or changes user-visible capabilities, platform support, or `DAEMON_CAPABILITIES`, update `docs/feature-matrix.md` (including its `Verified against` commit baseline) in `omawarden/home` — or open a `documentation` issue in `omawarden/home` referencing the PR before cutting a release. `omawarden/home`'s `gates.yml` workflow verifies `DAEMON_CAPABILITIES` coverage against `develop` on CI and on its daily schedule.

7. **Initiating Next Development Cycle (`bump-dev`)**, per repository:
   - Once a release is tagged and `main` is synced back to `develop`, start the next development cycle in the repository that released:
     ```bash
     git checkout develop && git pull
     mise run bump-dev <next_version>-dev   # e.g., 0.20.1-dev
     git push origin develop
     ```
   - `mise run bump-dev` creates a `bump(dev):` commit. The **Auto Release PR** workflow explicitly ignores `-dev` bumps, preventing premature Release PRs.
   - Development builds automatically display a `DEV` pill badge in the Overlay footer and Settings view, and update notifications are suppressed.

8. **Emergency Hotfix Lifecycle (Patching `main` directly)**:
   - When a critical bug in production requires an immediate patch release while `develop` contains unreleased next-version features:
     1. Branch directly off `main` in the affected repository:
        ```bash
        git checkout main && git pull
        git checkout -b fix/<description>
        ```
     2. Implement the fix and run the repository's tests (`mise run test` in the Overlay, `cargo test` in the engine).
     3. Bump the patch version on the hotfix branch:
        ```bash
        mise run bump <patch_version>   # e.g., 0.20.1
        ```
     4. Push and open PR targeting `main`:
        ```bash
        git push -u origin HEAD
        gh pr create --base main --title "fix: <description>" --body "Closes #<issue>"
        ```
        `Closes` is correct here and only here: `main` is the default branch, so GitHub links the issue and closes it on merge. A hotfix PR does not need the manual close described in §5.
     5. After review and merge with Merge commit, `auto-tag.yml` tags the patch release and publishes artifacts. It does not sync `main` back into `develop` — do that manually as described in §6.
     6. `develop` retains its ongoing `-dev` cycle without disruption.
