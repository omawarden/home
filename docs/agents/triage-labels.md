# Triage Labels

The skills speak in terms of five canonical triage roles. This file maps those roles to the actual label strings used in this repo's issue tracker.

| Label in mattpocock/skills | Label in our tracker | Meaning                                  |
| -------------------------- | -------------------- | ---------------------------------------- |
| `needs-triage`             | `needs-triage`       | Maintainer needs to evaluate this issue  |
| `needs-info`               | `needs-info`         | Waiting on reporter for more information |
| `ready-for-agent`          | `ready-for-agent`    | Fully specified, ready for an AFK agent  |
| `ready-for-human`          | `ready-for-human`    | Requires human implementation            |
| `wontfix`                  | `wontfix`            | Will not be actioned                     |

When a skill mentions a role (e.g. "apply the AFK-ready triage label"), use the corresponding label string from this table.

Project repositories use the same vocabulary so specs and transferred issues stay triageable across the ecosystem.

## Project Labels

Home is the hub: the specs, decisions, and migration plans filed here act on repositories other than home itself. Every issue in `omawarden/home` therefore also carries **exactly one** `project:` label naming the repository the work actually changes.

| Label | Repository |
| ----- | ---------- |
| `project:omawarden` | `omawarden/omawarden` — the **Omawarden Engine** and **Omawarden CLI** |
| `project:omarchy-bitwarden-plugin` | `omawarden/omarchy-bitwarden-plugin` — the **Overlay** |
| `project:omawarden-app` | `omawarden/omawarden-app` — **Omawarden App** |
| `project:home` | `omawarden/home` — documentation and governance |
| `project:ecosystem` | more than one repository; name them in the body |

This is a third, **orthogonal** axis, not a triage role. It never substitutes for the category role (`bug`, `enhancement`) or the state role (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`), and `/triage` must not treat it as one. The triage invariant therefore reads: one category role, one state role, and — in home — one project label.

Pick exactly one. `project:ecosystem` is the fallback for a spec that genuinely spans repositories, such as the multi-repository migration; list the affected repositories in the body rather than stacking labels, so that `--label project:omawarden-app` returns only the issues that really change the app.

Project repositories do not carry this axis: the repository already is the project. When an issue moves from home into a project repository, drop the label. Tickets that `/to-tickets` publishes straight into a project repository need no project label for the same reason; tickets split in home do.
