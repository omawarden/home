# ADR 0042: Consolidate Desktop UI Investment on Omawarden App

## Status

Accepted

## Context

The ecosystem has maintained two desktop frontends on top of **Omawarden Engine**: the QML **Overlay** (`omawarden/omarchy-bitwarden-plugin`, hosted inside Omarchy Shell's shared `quickshell` process) and the standalone **Omawarden App** (`omawarden/omawarden-app`).

Three findings make dual-frontend feature parity unsustainable and favor consolidation:

1. **Performance and scaling ([2026-12-03 benchmark](../benchmarks/overlay-vs-omawarden-app-2026-12-03.md))**: **Omawarden App** `0.6.0` uses **45.4–52.7 MB `Pss_Anon`** (169.6–177.0 MB painted RSS) across locked to 5,000-cipher vaults (+1.5 KB/cipher, 0.0% idle CPU) — less private anonymous memory than **Overlay**'s unlocked marginal footprint inside `quickshell` (+87.7 MB `Pss_Anon`). Direct Unix-socket IPC is **3.1×–12.3× faster** than **Overlay**'s CLI subprocess path and eliminates the **76.6 MB** transient child RSS spike on 5,000-cipher `vault list` refreshes.
2. **Fault isolation**: Because **Overlay** shares the persistent `quickshell` host process (~1.4 GB RSS across all shell plugins), any shell restart, upgrade, or unrelated plugin crash takes the password manager down with it. **Omawarden App** runs as an isolated process decoupled from the desktop shell lifecycle.
3. **Distribution bottleneck**: The upstream Omarchy plugin marketplace submission (`omacom/omarchy-plugin-marketplace#12849`) has remained unreviewed, removing the sole distribution advantage of maintaining a Quickshell plugin.

## Decision

Promote **Omawarden App** (`omawarden/omawarden-app`) from experimental to the primary desktop client and the sole target for new desktop UI features and cross-platform polish.

Place **Overlay** (`omawarden/omarchy-bitwarden-plugin`) into maintenance-only mode: critical bug and security fixes remain permitted, and the repository is **not archived yet**, but new feature parity with **Omawarden App** stops. Do not rewrite **Overlay** into a thin Quickshell launcher shell.

To replace **Overlay**'s quick-summon ergonomics without reintroducing Quickshell coupling, **Omawarden App** will rely on its existing `Close to Tray` resident mode (0.0% idle CPU) paired with single-instance window toggle/focus activation and documented Hyprland global-keybind / floating-window integration.

## Considered Options

- **Continue dual-frontend feature parity**: rejected because maintaining two full UI stacks duplicates engineering effort while **Overlay** remains constrained by Quickshell lifecycle coupling and CLI-subprocess IPC overhead.
- **Reduce Overlay to a thin Quickshell launcher shell**: rejected because a launcher wrapper reintroduces `quickshell` restart coupling into the summon path, still requires maintaining a third repository against upstream shell API changes, and provides no marketplace distribution benefit while `#12849` remains stalled. System tray + Hyprland keybinds already cover window summoning natively.
- **Archive `omawarden/omarchy-bitwarden-plugin` immediately**: deferred until **Omawarden App**'s single-instance quick-summon workflow is complete and existing Overlay users have a smooth migration path.

## Consequences

- New desktop UI capabilities, UX refinements, and cross-platform packaging land exclusively in `omawarden/omawarden-app`.
- `omawarden/omarchy-bitwarden-plugin` stays live and unarchived for existing users in maintenance-only mode until a separate archival decision is taken.
- Historical Overlay ADRs and [docs/agents/ui.md](../agents/ui.md) remain preserved as the contract for any maintenance fixes in `omawarden/omarchy-bitwarden-plugin`.
- **Omawarden Engine** (`omawarden/omawarden`) and **Omawarden CLI** remain shared, frontend-agnostic foundations.
