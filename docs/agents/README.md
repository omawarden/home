# Agent Instructions — Ecosystem Docs Hub

This repository is the canonical source for cross-project engineering conventions. Project repositories (`omawarden/omawarden`, `omawarden/omarchy-bitwarden-plugin`, `omawarden/omawarden-app`) keep a thin pointer here rather than copies.

## Agent skills

### Issue tracker

Org-wide specs, decisions and migration work are tracked as GitHub Issues in `omawarden/home`. Project code issues live in each project repository. See [issue-tracker.md](issue-tracker.md).

### Triage labels

Five canonical roles (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See [triage-labels.md](triage-labels.md).

### Domain docs

Single-context: one canonical [`GLOSSARY.md`](../../GLOSSARY.md) and [`docs/adr/`](../adr/) at this repository root. See [domain.md](domain.md).

### Git & PR Workflow

The canonical branch and release conventions shared by project repositories. Each project keeps a short local copy with its own paths. See [git.md](git.md).

### Security & Guardrails

Mandatory security principles and implementation invariants distilled from past security reviews. See [security.md](security.md).

### CLI & UI Contracts

Unified JSON envelope specifications for CLI commands, daemon IPC, and frontend process invocation rules. See [contracts.md](contracts.md).

### Frontend UI Specifications

UI design standards, dynamic secret containers, process debouncing, and modal ergonomics. See [ui.md](ui.md).
