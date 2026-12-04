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
- Keep `docs/feature-matrix.md` aligned with `omawarden/omawarden` and `omawarden/omawarden-app` `develop` branches whenever cross-frontend features or `DAEMON_CAPABILITIES` change; `tests/test_feature_matrix.py` enforces capability coverage in CI.
- Changes to `docs/agents/` affect every project repository because those repositories link here. Keep changes small and explicit.
- Run the gates before opening a pull request:

```bash
python3 -m unittest discover -s tests -v
```

`.github/workflows/gates.yml` runs the same command on push to `main`, on pull requests and on demand, so a contract regression shows up without waiting for a reviewer. The gates read the public repositories through the GitHub API; the AUR secrets gate skips itself until `omawarden/omawarden` has an `AUR_KEY`.

## Contributing to a project

Branch off that project's `develop` branch and follow its own contribution guidance and release workflow. The canonical branch and release conventions live in this repository at `docs/agents/git.md`; project repositories link here instead of keeping copies.
