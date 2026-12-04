# Agent Instructions

## Agent skills

### Issue tracker

GitHub Issues in `omawarden/home` hold org-wide specs and decisions; project code issues live in each project's own repository. See `docs/agents/issue-tracker.md`.

### Triage labels

Five canonical roles (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`) shared by the engineering skills, plus an orthogonal `project:` axis naming the repository an issue acts on. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one canonical `GLOSSARY.md`, `docs/feature-matrix.md`, and `docs/adr/` at this repository root; project repositories link here rather than copying. See `docs/agents/domain.md`. When adding or changing user-visible features or `DAEMON_CAPABILITIES` in a project repository, keep `docs/feature-matrix.md` and its `Verified against` baseline updated.

### Git & PR Workflow

Canonical branch and release conventions shared by project repositories; see `docs/agents/git.md`.

### Security & Guardrails

Mandatory security principles and implementation invariants; see `docs/agents/security.md`.

### CLI & UI Contracts

Unified JSON envelope specifications for CLI commands, daemon IPC and frontend invocation; see `docs/agents/contracts.md`.

### Frontend UI Specifications

QML design standards and process lifecycle rules; see `docs/agents/ui.md`.
