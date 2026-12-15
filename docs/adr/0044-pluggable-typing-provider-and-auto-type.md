# ADR 0044: Pluggable Typing Provider and Auto-Type Architecture

## Status
Accepted

## Context
Users signing in to desktop applications or web forms currently copy a username, switch windows, paste, return, copy the password, and paste again. Community proposal [`omawarden/omawarden#43`](https://github.com/omawarden/omawarden/issues/43) introduces **Auto-Type** (`omawarden type`) backed by Wayland `wtype`, along with a prototype for per-item custom sequences in `~/.config/omawarden/autotype.json`.

Accepting keyboard injection into the ecosystem introduces non-obvious architectural and security trade-offs:
1. **Frontend secret isolation & reuse**: Per [ADR 0039](0039-omawarden-engine-and-cli-workspace-boundary.md) and [ADR 0042](0042-consolidate-desktop-ui-on-omawarden-app.md), **Omawarden App** is the sole target for new desktop UI features and links `omawarden-engine` in-process, while **Overlay** is in maintenance-only mode. Keeping **Auto-Type** inside **Omawarden Engine** ensures that **Omawarden CLI**, scripts, and **Omawarden App** all share one secret-isolated implementation without any frontend handling plaintext passwords.
2. **Focus-window threat boundary**: Unlike browser autofill, OS-level keystroke injection cannot verify which window holds focus mid-sequence. High-sensitivity guardrails (session lock generation, `hidePasswords`, Master Password `reprompt`) must therefore fail closed.
3. **Cross-platform parity**: **Omawarden Engine** and **Omawarden App** target both Linux (Wayland / X11) and macOS. Hardcoding `wtype` would repeat the platform lock-in resolved for clipboards in [ADR 0030](0030-pluggable-clipboard-provider-architecture.md).
4. **Premature config schema lock-in**: Persisting custom sequences in a new config file (`autotype.json`) commits the ecosystem to a long-term file format before Profile scoping and **Omawarden App** editing workflows are designed.

## Decision

### 1. Place Auto-Type in Omawarden Engine and Expose via Omawarden CLI
- Implement **Auto-Type** orchestration and the **Typing Provider** trait in `omawarden-engine` with zero terminal I/O so both `omawarden-cli` (`omawarden type <id> [--delay-ms <n>]`) and in-process callers (**Omawarden App**) reuse the exact same API.
- Expose provider availability probing publicly so frontends can hide or disable **Auto-Type** affordances cleanly on unsupported platforms and surface actionable diagnostics.

### 2. Pluggable Typing Provider Pattern (Aligned with ADR 0030)
- Model `TypingProvider` after `ClipboardProvider` ([ADR 0030](0030-pluggable-clipboard-provider-architecture.md)):
  - v1 ships Wayland (`wtype`, reading text strictly via `stdin` to uphold Rule 11 Zero-Argv / Zero-Environ), `MockTypingProvider` for in-memory tests, and `UnavailableTypingProvider` with explicit platform/dependency guidance.
  - Resolution supports `OMA_TYPING_PROVIDER` and `OMA_WTYPE_PATH` overrides and integrates provider status into `omawarden doctor` diagnostics.
  - Future X11 (`xdotool`) and macOS (`CGEvent` + Accessibility readiness) providers slot into the same resolution chain without changing callers.

### 3. Phased Rollout: Built-In Sequence First
- **Phase 1 (v1)** ships only the built-in **Login** sequence (`username → Tab → password → Return`).
- Both `username` and `password` are validated before the first keystroke; missing fields or control characters abort before any key is sent (`typed: false`).
- Custom sequences (e.g. password-only, multi-step waits, TOTP, and config storage such as `autotype.json`) are deferred to Phase 2 so Profile scoping and **Omawarden App** UX can be designed holistically.

### 4. Fail-Closed Security & Session Invariants
- **Unlocked daemon session only**: Never prompts for the **Master Password** and never falls back to the offline cache.
- **Exact Cipher ID required**: Partial names and trashed or non-**Login** ciphers are rejected.
- **Session output gate & lock generation**: Acquires the daemon session output gate and verifies the lock generation before each keystroke chunk; if the **Vault** locks mid-sequence, typing stops immediately so `Return` is never sent after a failed step.
- **Organization `hidePasswords` & `reprompt` enforcement**: `hidePasswords` ciphers remain redacted at the vault index boundary. Ciphers with Master Password `reprompt != 0` are **rejected fail-closed by default** in the engine; future frontend flows that complete interactive re-verification may pass an explicit authorization flag.
- **Zero daemon wire churn**: Uses existing daemon actions (`status`, item lookup, session output gate) without requiring a new **Daemon Capability** for v1.

### 5. CLI Output & Parameter Validation Contract
- `omawarden type` MUST follow [docs/agents/contracts.md](../agents/contracts.md):
  - Default mode outputs human-readable text to `stdout` (exit `0`) or `Error: <reason>` to `stderr` (exit `1`).
  - `--json` outputs the unified JSON envelope (`{"ok": true, "name": ...}` / `{"ok": false, "error": ..., "typed": <bool>}`).
  - `--delay-ms` MUST be explicitly validated against a bounded domain (`0..=10000` ms) and rejected with an actionable error on violation — never silently clamped.

## Considered Options
- **Keep Auto-Type outside Omawarden Engine (user scripts or frontend-only)**: Rejected because every caller would have to extract plaintext passwords across process boundaries, bypassing Engine session output gates, lock-generation checks, and Rule 11 hygiene.
- **Ship `autotype.json` custom sequences in v1**: Rejected to keep the initial PR small and avoid locking in a global file schema before multi-Profile isolation and **Omawarden App** sequence configuration are designed.
- **Match current CLI `copy` by skipping `reprompt` checks in v1**: Rejected because keystroke injection into an unverified focused window carries higher blast radius than clipboard copy; failing closed on `reprompt != 0` is safer and easy to relax later for explicitly re-authenticated callers.

## Consequences
- **Omawarden App** can adopt **Auto-Type** in-process once single-instance window hide/focus restoration (`omawarden-app#104`) is ready, with zero JS/TS exposure to plaintext passwords.
- Non-Wayland Linux (X11) and macOS gracefully report unavailability via `UnavailableTypingProvider` and `omawarden doctor` until their providers land.
- `docs/feature-matrix.md` will be updated once the `omawarden/omawarden` implementation PR merges.
