# omawarden

Documentation and governance hub for the **Omawarden** ecosystem.

| Repository | Role |
| --- | --- |
| [`omawarden/omawarden`](https://github.com/omawarden/omawarden) | Omawarden Engine and Omawarden CLI — zero-knowledge core, resident daemon, terminal frontend and AUR packaging |
| [`omawarden/omarchy-bitwarden-plugin`](https://github.com/omawarden/omarchy-bitwarden-plugin) | Omarchy Bitwarden — the QML Overlay for Omarchy Shell (maintenance-only; see [ADR 0042](docs/adr/0042-consolidate-desktop-ui-on-omawarden-app.md)) |
| [`omawarden/omawarden-app`](https://github.com/omawarden/omawarden-app) | Omawarden App — primary standalone desktop client |
| [`omawarden/home`](https://github.com/omawarden/home) | This repository — ADRs, glossary, agent instructions, triage labels and org overview |

## Canonical docs

- [GLOSSARY.md](GLOSSARY.md) — the ecosystem's domain vocabulary.
- [docs/feature-matrix.md](docs/feature-matrix.md) — code-verified feature support across Omawarden Engine / CLI, Omawarden App, and Overlay.
- [docs/adr/](docs/adr/) — every architecture decision, with stable numbering.
- [docs/agents/](docs/agents/) — issue-tracker, triage-label, domain, git, security, contract and UI conventions consumed by engineering agents.
- [docs/benchmarks/](docs/benchmarks/) — reproducible performance harnesses and comparison reports.
- [docs/migration/](docs/migration/) — the one-time move to the multi-repository layout and its per-phase rollback paths.
- [CONTRIBUTING.md](CONTRIBUTING.md) — where contribution guidance lives and how to change shared docs.

Project repositories link to these documents instead of copying them, so a correction here applies everywhere.
