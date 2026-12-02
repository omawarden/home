# Issue tracker: GitHub

Org-wide specs, decisions, and migration plans for the omawarden ecosystem live as GitHub issues in `omawarden/home`. Project code issues live in each project repository (`omawarden/omawarden`, `omawarden/omarchy-bitwarden-plugin`, `omawarden/omawarden-app`). Use the `gh` CLI for all operations.

## Conventions

- **Create an issue**: `gh issue create --title "..." --body "..."`. Use a heredoc for multi-line bodies.
- **Read an issue**: `gh issue view <number> --json number,title,body,labels,comments`.
- **List issues**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'` with appropriate `--label` and `--state` filters.
- **Make an issue a sub-issue of a parent**: `gh issue create --parent <parent> ...`, or `gh issue edit <parent> --add-sub-issue <child>` afterwards (`gh` 2.94+). Older `gh`: `gh api --method POST repos/<owner>/<repo>/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>`. Without sub-issues, put `Part of #<parent>` at the top of the child body.
- **Comment on an issue**: `gh issue comment <number> --body "..."`
- **Apply / remove labels**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`. Every issue in this repository also gets exactly one `project:` label — `project:omawarden`, `project:omarchy-bitwarden-plugin`, `project:omawarden-app`, `project:home`, or `project:ecosystem` for cross-repository work. See `triage-labels.md`.
- **Close**: `gh issue close <number> --comment "..."`

Infer the repo from `git remote -v`; `gh` does this automatically when run inside a clone.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_

## When a skill says "publish to the issue tracker"

Create a GitHub issue in `omawarden/home` and give it exactly one `project:` label, as described under **Apply / remove labels** above.

## When a skill says "fetch the relevant ticket"

Read it as in **Read an issue** above.
