# Omawarden App: macOS Keychain Readiness & Unlock Specification

> **Target Repositories**: `omawarden/omawarden` (engine prerequisites), `omawarden/omawarden-app` (UI & diagnostics)
> **Tracking Issue**: omawarden/home#32
> **Status**: Proposed
> **Primary Goal**: Detect locked or non-interactive macOS Keychain sessions at startup (before the user enters credentials), guide native or CLI unlock cleanly, and preserve exact `Security.framework` `OSStatus` diagnostics.

---

## 1. Background & Root Cause

On macOS, `omawarden-engine` stores session tokens via `MacOsKeychainProvider` (`Security.framework` `kSecClassGenericPassword` items in the default `login.keychain-db`). NSH itself does not provide a Keychain or system keystore API (`nsh` `Storage` is plain app-data storage), so credential storage and unlock remain owned by the Rust engine.

Two failure modes currently produce a silent startup pass followed by a generic login error (`"Failed to store access token in system keyring."`):

1. **Locked Keychain / Non-interactive `Background` session (`OSStatus -25308`, `errSecInteractionNotAllowed`)**:
   - `MacOsKeychainProvider::is_available()` unconditionally returns `true` on `#[cfg(target_os = "macos")]`.
   - When `login.keychain-db` is locked — especially when `nsh dev` / `nsh run` is launched from a `Background` launchd session (SSH, remote terminal multiplexer, or headless agent pane) — `Security.framework` refuses to present an unlock prompt and immediately returns `-25308`.
   - Because `MacOsKeychainProvider::store()` discards the `Err(OSStatus)` via `.is_ok()` without logging it, the user only discovers the problem after typing email, master password, and 2FA, with no error code in the `Log Viewer` and no remediation guidance.
2. **Ad-hoc signature changes across rebuilds (`-25244` / `-25293` / `-128`)**:
   - By default `nsh run` and `nsh package --target macos` sign ad hoc, so every Rust rebuild changes the binary's CDHash and causes macOS to re-prompt for Keychain access on existing items.
   - NSH 0.8 supports `nsh run --sign "<identity>"` (matching `nsh package --sign "<identity>"`) so development hosts and packaged `.app` bundles keep a stable signing identity across rebuilds.

---

## 2. Domain Model

Canonical terminology follows `GLOSSARY.md` (`Keyring Provider` and `Keychain Readiness` — always **macOS Keychain**, never "keystore").

### `KeychainReadiness` states

| State | Meaning | Platforms | Blocks startup (`DependencyCheckView`)? |
| --- | --- | --- | --- |
| `ready` | Default Keychain is unlocked and accessible for read/write. | macOS | No |
| `locked` | Default Keychain is locked, and the process is in an interactive `Aqua` GUI session that can present macOS's native unlock dialog. | macOS | Yes |
| `interactionNotAllowed` | Default Keychain is locked or inaccessible and macOS forbids UI prompts (`-25308` / `Background` launchd session, e.g. SSH or remote terminal). | macOS | Yes |
| `unsupported` | Platform does not use macOS Keychain (e.g. Linux, which uses `secret-tool`). | Linux, others | No (Linux uses its own `secret-tool` check) |

---

## 3. Repository Boundary

### 3.1 Engine prerequisites (`omawarden/omawarden`)

To be implemented first in `omawarden-engine` and then pulled into `omawarden-app` via `mise run bump-engine`:

1. **Keychain readiness probe**:
   - Add a non-destructive macOS probe on `MacOsKeychainProvider` (e.g. `SecKeychainGetStatus` on the default keychain + session interactivity / `errSecInteractionNotAllowed` classification) returning `KeychainReadiness` plus optional `os_status: Option<i32>` and human-readable detail.
   - Must perform **zero writes** and **zero password prompts** during passive probing.
2. **Structured `OSStatus` logging & error surfacing**:
   - Stop swallowing `Err(status)` with `.is_ok()` in `MacOsKeychainProvider::{store, lookup, clear, erase_credential_slot}`.
   - Log the numeric `OSStatus` and sanitized `SecCopyErrorMessageString` via `crate::log_error!` so it appears in the app's `Log Viewer` and stderr.
   - Distinguish `-25308` (`errSecInteractionNotAllowed`) in auth error messages when token storage fails.
3. **Explicit unlock helper (Aqua only)**:
   - Expose a macOS-only `unlock_keychain()` entry point that invokes `SecKeychainUnlock(NULL, 0, NULL, FALSE)` when triggered explicitly by the user in an `Aqua` session.
   - Returns the updated `KeychainReadiness` (if called in a `Background` session, returns `InteractionNotAllowed` cleanly without hanging).
4. **Update fallback on ACL/signature mismatch**:
   - In `NativeMacOsKeychainBackend::upsert`, when `SecItemAdd` returns `ERR_SEC_DUPLICATE_ITEM` (`-25299`) and `SecItemUpdate` fails with an ACL/owner error (`-25244` / `-25293`), fall back to `SecItemDelete` followed by `SecItemAdd`.

### 3.2 App integration (`omawarden-app`)

Once the engine pin carries §3.1:

1. **Rust bridge (`src/diagnostics.rs`, `src/types.rs`, `src/lib.rs`)**:
   - Extend `DependencyStatusView` with `keychain: KeychainReadinessView` (`state`, `osStatus`, `detail`, `unlockCommand`).
   - Add a bridge method `unlock_macos_keychain() -> KeychainReadinessView` that calls the engine's explicit unlock helper (mockable via `DiagnosticsEngine` and `Host::MacOs`).
   - Include macOS Keychain readiness in `Settings → Diagnose` (`real_health()`), replacing the current unconditional pass.
2. **Startup gate (`components/DependencyCheckView.tsx`)**:
   - On macOS, when `keychain.state` is `locked` or `interactionNotAllowed`, stay on `DependencyCheckView` instead of advancing to `AuthView`:
     - **`locked` (Aqua)**: explain that the macOS login Keychain is locked; show **Unlock Keychain** (triggers native macOS dialog and re-probes on success) and **Re-check**.
     - **`interactionNotAllowed` (`Background` session)**: explain that the app is running in a non-interactive background session (such as SSH or a remote terminal) where macOS blocks Keychain prompts; display a copyable command:
       ```sh
       security unlock-keychain ~/Library/Keychains/login.keychain-db
       ```
       plus **Copy Command** and **Re-check** buttons (and note that launching from the desktop GUI / Finder uses an interactive Aqua session).
   - When `keychain.state` is `ready` (the normal unlocked desktop case), the probe completes in <1 ms and `DependencyCheckView` is skipped as today.
3. **Auth error clarity (`components/AuthView.tsx`)**:
   - If Keychain locks mid-session before a login write, surface the engine's actionable reason (referencing `OSStatus -25308` when applicable) instead of only `"Failed to store access token in system keyring."`.
4. **Developer signing documentation (`README.md`, `docs/specs/macos_support_spec.md`)**:
   - Document NSH 0.8's `nsh run --sign "<Apple Development identity>"` workflow so macOS developers avoid repeated Keychain prompts across ad-hoc Rust rebuilds.

---

## 4. Test & Verification Plan

### Deterministic cross-platform tests (Linux + macOS CI)
- Mock `Host::MacOs` with `KeychainReadiness::{Ready, Locked, InteractionNotAllowed}` in `src/diagnostics.rs` unit tests and headless `App.test.tsx`:
  - `Ready` on macOS advances past `DependencyCheckView` normally.
  - `Locked` on macOS holds on `DependencyCheckView`, renders **Unlock Keychain** and **Re-check**, and advances once mock unlock transitions to `Ready`.
  - `InteractionNotAllowed` on macOS holds on `DependencyCheckView`, renders the non-interactive explanation and copyable `security unlock-keychain` command (hiding the Aqua-only native unlock button), and advances on **Re-check** once `Ready`.
  - Linux (`Host::Linux`) reports `Unsupported` for `keychain` and never renders macOS Keychain UI.

### Real macOS verification
- In a `Background` session (SSH / remote terminal) with a locked `login.keychain-db`: verify startup lands on `DependencyCheckView` with `InteractionNotAllowed` and the copyable command; unlock via `security unlock-keychain`, click **Re-check**, and confirm transition to login + successful token storage.
- In an `Aqua` desktop session with a locked `login.keychain-db`: verify **Unlock Keychain** triggers the native macOS Keychain prompt and advances on unlock.
- Verify `nsh run --sign "<identity>"` retains Keychain access across a Rust rebuild without re-prompting.

---

## 5. Out of Scope

- Replacing `Security.framework` with NSH `Storage` (not a secure credential store).
- macOS Touch ID / `LocalAuthentication` Quick Unlock (separate future feature; `Quick Unlock` on macOS remains hidden per `GLOSSARY.md`).
- App Sandbox / iCloud Keychain Data Protection entitlements (`kSecUseDataProtectionKeychain`), which require paid Apple Developer provisioning profiles.
