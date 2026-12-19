# Omawarden App: macOS Quick Unlock Specification

> **Target Repositories**: `omawarden/omawarden` (engine prerequisites & `System Auth Provider`), `omawarden/omawarden-app` (UI, Settings & Diagnose)
> **Governing ADRs**: [ADR 0025](../adr/0025-quick-unlock-with-system-authentication.md), [ADR 0037](../adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md), [ADR 0043](../adr/0043-macos-quick-unlock-with-local-authentication.md)
> **Status**: Implemented
> **Primary Goal**: Bring **Quick Unlock** to macOS using daemon-side `LocalAuthentication` (Touch ID / Apple Watch prioritized with native macOS login password fallback), full macOS **Soft Lock** / **Hard Lock** lifecycle parity, and clean **Omawarden App** integration—without requiring paid Apple Developer certificates, `DataProtectionKeychain`, or Keychain placeholder writes.

---

## 1. Scope & Domain Boundary

Canonical terminology follows [GLOSSARY.md](../../GLOSSARY.md):

- **Quick Unlock** (in scope): Re-opening a **Soft-Locked** **Vault** using the user key retained in **Omawarden Engine**'s non-dumpable `mlock` memory, gated by a platform **System Auth Provider**.
- **Keychain Readiness** (out of scope, unchanged): Detecting and unlocking macOS `login.keychain-db` at startup so `MacOsKeychainProvider` can persist OAuth2 tokens ([macos_keychain_readiness_spec.md](macos_keychain_readiness_spec.md)).
- **Trust execution point**: System authentication executes inside **Omawarden Engine** (the resident daemon), never inside **Omawarden App**'s frontend process. **Omawarden App**, **Omawarden CLI**, and the vault-backed SSH agent all invoke the existing `{"action": "quick_unlock"}` **Daemon Protocol** action.

---

## 2. Engine Prerequisites (`omawarden/omawarden`)

To be implemented first in `omawarden-engine` and then pulled into `omawarden-app` via `mise run bump-engine`:

### 2.1 Pluggable `System Auth Provider`
Generalize `omawarden-engine/src/polkit.rs` into a cross-platform `system_auth` module mirroring `keyring` ([ADR 0035](../adr/0035-pluggable-keyring-provider-architecture.md)) and `clipboard` ([ADR 0030](../adr/0030-pluggable-clipboard-provider-architecture.md)):

- **Unified outcome enum** (`SystemAuthOutcome`, replacing `PolkitOutcome`):
  - `Authorized`: User presence verified; release retained key and decrypt vault.
  - `Denied`: Explicit negative user action or failed auth; increments the 3-strike counter (3 denials trigger **Hard Lock** and zeroize the retained key).
  - `Unavailable(String)`: Infrastructure/session cannot prompt; **does not** increment the 3-strike counter and falls back to **Master Password**.
- **Platform adapters**:
  - **Linux (`PolkitAuthProvider`)**: Preserves existing `pkcheck` + policy registration behavior verbatim.
  - **macOS (`MacOsLocalAuthProvider`)**:
    - Uses target-scoped dependencies under `[target.'cfg(target_os = "macos")'.dependencies]`: `objc2`, `objc2-foundation`, `objc2-local-authentication`, `block2` (zero impact on Linux builds).
    - Evaluates `LAContext` with `LAPolicy::DeviceOwnerAuthentication` (Touch ID / Apple Watch first, automatic native macOS login password fallback).
    - Must run without blocking the daemon's accept/watchdog invariants and enforce the existing 120 s timeout (`DEFAULT_CHECK_TIMEOUT`).
    - Localized reason string: e.g. `"Unlock your Omawarden vault"`.
    - Passive availability probe (`canEvaluatePolicy` with `LAPolicy::DeviceOwnerAuthentication` and `interactionNotAllowed` / Aqua session check) without prompting the user.

### 2.2 macOS `LAError` → `SystemAuthOutcome` Mapping

| `LAError` / Condition | Mapped Outcome | Counts toward 3-strike wipe? | Notes |
| --- | --- | --- | --- |
| `evaluatePolicy` returns `true` | `Authorized` | No | Resets strike counter; decrypts vault from retained key |
| `LAError::AuthenticationFailed` (`-1`) | `Denied` | **Yes** | Failed biometric/password verification |
| `LAError::UserCancel` (`-2`) | `Denied` | **Yes** | User dismissed the system dialog |
| `LAError::UserFallback` (`-3`) | `Denied` | **Yes** | Defensive mapping if fallback is ever surfaced instead of handled internally |
| `LAError::NotInteractive` (`-1004`) | `Unavailable` | No | Daemon running in non-interactive `Background` session (e.g., SSH) |
| `LAError::PasscodeNotSet` (`-5`) | `Unavailable` | No | Device has no login password / passcode configured |
| `LAError::SystemCancel` (`-4`) / `AppCancel` (`-9`) | `Unavailable` | No | OS or external focus interruption; do not punish user |
| `LAError::BiometryNotAvailable` (`-6`) / `BiometryNotEnrolled` (`-7`) / `BiometryLockout` (`-8`) when `DeviceOwnerAuthentication` itself cannot proceed | `Unavailable` | No | Normally `DeviceOwnerAuthentication` falls back to password automatically |
| 120 s timeout or unexpected framework error | `Unavailable` | No | Surface generic unavailable reason; fall back to **Master Password** |

### 2.3 Mandatory macOS Lifecycle & Security Invariants (Hard Prerequisites)
macOS **Quick Unlock** must not ship until the resident daemon enforces the same [ADR 0025](../adr/0025-quick-unlock-with-system-authentication.md) invariants on macOS as on Linux:

1. **Suspend drift detection (**Hard Lock**)**:
   - Implement `boot_delta_secs()` on `#[cfg(target_os = "macos")]` in `daemon/state.rs` using `clock_gettime(CLOCK_MONOTONIC_RAW)` vs `clock_gettime(CLOCK_UPTIME_RAW)` (where `CLOCK_MONOTONIC_RAW` advances during sleep and `CLOCK_UPTIME_RAW` pauses during sleep).
   - Sleep/suspend delta above threshold immediately triggers **Hard Lock** (zeroizing the retained `mlock` user key).
2. **Screen-lock detection (**Soft Lock**)**:
   - Implement macOS screen-lock probing in `daemon/lock_detect.rs` using CoreGraphics `CGSessionCopyCurrentDictionary()` checking `CGSSessionScreenIsLocked == true`.
   - When **Quick Unlock** is enabled and usable, screen lock transitions the vault to **Soft Lock** (purging decrypted items/attachments/previews while retaining the user key in `mlock` memory). When disabled, screen lock triggers **Hard Lock**.
3. **Process anti-attach hardening (`disable_dumpable`)**:
   - Implement `#[cfg(target_os = "macos")]` in `locked.rs` calling `libc::ptrace(libc::PT_DENY_ATTACH, 0, std::ptr::null_mut(), 0)` for the resident daemon (preserving testability via existing opt-out/test hooks so debuggers work during unit tests).

### 2.4 Daemon Protocol & Capability Negotiation
- Keep existing IPC actions unchanged: `quick_unlock`, `set_quick_unlock`, `wipe_quick_unlock`, and `ping` fields (`quick_unlock`, `quick_unlock_enabled`).
- Add `"macos_quick_unlock"` to `DAEMON_CAPABILITIES` in `omawarden-engine/src/daemon/protocol.rs` once §2.1–§2.3 are implemented (fail-closed per [ADR 0037](../adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md)).
- Update `docs/feature-matrix.md` and its `Verified against` baseline when shipped.

---

## 3. App Integration (`omawarden-app`)

Once the engine pin carries §2:

### 3.1 Cross-Platform System Auth Readiness (`src/polkit.rs` → `src/system_auth.rs`)
- Generalize host readiness classification from Linux-only `PolkitState` into a cross-platform `SystemAuthState` (preserving all Linux Polkit states and one-click `pkexec` policy registration):
  - **Linux**: `Ready`, `PkcheckMissing`, `PolicyMissing { can_register }`.
  - **macOS**:
    - `Ready`: Daemon advertises `"macos_quick_unlock"` and macOS `LocalAuthentication` (`DeviceOwnerAuthentication`) is available in the current session.
    - `DaemonUpgradeRequired`: Connected daemon does not advertise `"macos_quick_unlock"` (older daemon binary or stale running daemon).
    - `Unavailable { reason }`: Non-interactive `Background` session (e.g., daemon started over SSH) or no macOS device passcode set.
  - **Other platforms**: `Unsupported`.
- Keep mockability via `Host::MacOs` / `Host::Linux` and `MockState` so every state is deterministically testable on both Linux and macOS CI.

### 3.2 Settings UI (`components/SettingsView.tsx` & `src/settings.rs`)
- On macOS, **unhide** the **Quick Unlock** toggle (still opt-in / off by default):
  - Copy: macOS-native wording (*"Unlock with Touch ID or macOS password"*), with zero mention of Linux Polkit or `.policy` registration.
  - Toggling `false -> true` directly dispatches `{"action": "set_quick_unlock", "enabled": true}` (no `pkexec` registration step).
  - If `SystemAuthState` is `DaemonUpgradeRequired`, disable the toggle and show actionable guidance to restart or update the `omawarden` daemon.
  - If `SystemAuthState` is `Unavailable`, disable the toggle and show the concise reason (e.g. non-interactive session).

### 3.3 Unlock Flow (`components/AuthView.tsx` & `src/auth.rs`)
- When the vault is **Soft-Locked** and `ping.quick_unlock == true`:
  - Show a primary **Quick Unlock** trigger (macOS label: *"Unlock with Touch ID or Password"*).
  - Dispatch `{"action": "quick_unlock"}` asynchronously so the AppKit/NSH UI thread never blocks while the macOS authentication sheet is visible.
  - Always keep the **Master Password** input available as an immediate fallback.
  - On `Denied` (after 3 strikes), refresh snapshot so the UI cleanly transitions to the **Hard-Locked** (**Master Password** only) state.
  - On `Unavailable`, surface the generic system-authentication-unavailable message and focus the **Master Password** fallback.

### 3.4 Startup Gate & Diagnostics (`components/DependencyCheckView.tsx`, `src/diagnostics.rs`)
- **Startup gate (`DependencyCheckView`)**: Never block macOS startup on **Quick Unlock** / `LocalAuthentication` availability (it is an optional feature with **Master Password** fallback; only **Keychain Readiness** gates macOS startup).
- **`Settings → Diagnose`**: Include a cross-platform **System Auth (Quick Unlock)** health row reporting `Ready (Touch ID / macOS Password)`, `Daemon upgrade required`, or `Unavailable` with diagnostic detail.

---

## 4. Test & Verification Plan

### Deterministic cross-platform tests (Linux + macOS CI)
- **Engine (`omawarden`)**:
  - Unit tests for `LAError` → `SystemAuthOutcome` mapping (`Authorized`, `Denied`, `Unavailable`) and 3-strike counting vs non-counting behavior.
  - Unit tests for suspend-drift calculation (`CLOCK_MONOTONIC_RAW - CLOCK_UPTIME_RAW`) triggering **Hard Lock** and screen-lock signal triggering **Soft Lock** vs **Hard Lock**.
  - Protocol tests confirming `"macos_quick_unlock"` presence in `DAEMON_CAPABILITIES`.
- **App (`omawarden-app`)**:
  - Rust unit tests + headless `App.test.tsx` with `Host::MacOs` covering `Ready`, `DaemonUpgradeRequired`, and `Unavailable` states:
    - macOS Settings renders the **Quick Unlock** toggle with macOS copy (no Polkit copy/buttons).
    - `DaemonUpgradeRequired` disables the toggle fail-closed.
    - `DependencyCheckView` never blocks startup when macOS `SystemAuthState` is `Unavailable`.
    - Soft-locked `AuthView` triggers `quick_unlock`, handles `Authorized` / `Denied` (3-strike Hard Lock) / `Unavailable` cleanly.

### Real macOS verification
- **Ad-hoc build (`nsh run` / unsigned `omawarden` binary)**:
  - Verify Touch ID prompt appears on a Touch ID-equipped Mac when unlocking a **Soft-Locked** vault; verify clicking *"Use Password…"* falls back cleanly to the macOS login password prompt and unlocks the vault.
  - Verify 3 consecutive cancellations/failures wipe the retained key (**Hard Lock**) and hide the Quick Unlock button until the next **Master Password** unlock.
  - Verify screen lock (`Cmd+Ctrl+Q`) transitions an unlocked vault to **Soft Lock** when **Quick Unlock** is enabled.
  - Verify sleep/wake triggers **Hard Lock** (retained key wiped; **Master Password** required).
  - Verify daemon started from an SSH `Background` session returns `Unavailable` without incrementing strikes and falls back cleanly to **Master Password**.

---

## 5. Out of Scope

- Storing any **Quick Unlock** key or placeholder item in the macOS **Keychain** or `DataProtectionKeychain` (`kSecUseDataProtectionKeychain` / `keychain-access-groups`).
- Paid Apple Developer ID signing or provisioning profiles (remains an optional packaging improvement tracked separately in `omawarden-app/docs/upstream/02-keychain-access-group.md`).
- Custom macOS `.app` helper bundle wrapping for standalone CLI daemon prompt icon attribution (deferred unless real-device UX testing shows it is needed).
