# Contributing to the omawarden ecosystem

This repository holds the conventions shared by the ecosystem. Code changes belong in their own repositories:

| Repository | What belongs there |
| --- | --- |
| `omawarden/omawarden` | Omawarden Engine, Omawarden CLI, daemon protocol, AUR packaging |
| `omawarden/omarchy-bitwarden-plugin` | Overlay for Omarchy Shell and its plugin release |
| `omawarden/omawarden-app` | Standalone desktop client |
| `omawarden/home` | ADRs, glossary, agent instructions, triage labels, org overview |

## Contributing to the docs hub

- Propose architecture decisions as a new numbered ADR. Never renumber or rewrite an existing ADR; use the ADR index to note when a newer decision supersedes stale details.
- Use the vocabulary in `GLOSSARY.md` when writing specs, issue titles and ADRs. If a concept is missing, add it through the domain-modeling workflow rather than inventing a synonym.
- Changes to `docs/agents/` affect every project repository because those repositories link here. Keep changes small and explicit.
- Run the docs-hub gate before opening a pull request:

```bash
python3 -m unittest discover -s tests -v
```

## Contributing to a project

Branch off that project's `develop` branch and follow its own `CONTRIBUTING.md` and release workflow. The shared branch and release conventions are in `docs/agents/git.md`; project repositories keep a local copy with their own paths.
