# ADR 0043: macOS Quick Unlock via Daemon-Side LocalAuthentication and System Auth Provider

## Status

Accepted

## Context

[ADR 0025](0025-quick-unlock-with-system-authentication.md) defines **Quick Unlock** on top of a user key retained in the **Omawarden Engine** daemon's non-dumpable `mlock` memory across **Soft Lock** events, gated by system authentication rather than storing the user key in the **Keyring**. On Linux, that authentication runs inside the daemon via Polkit (`pkcheck`). On macOS, Polkit does not exist, so **Quick Unlock** is unconditionally unavailable and every idle timeout degrades to a **Hard Lock**.

Separately, **Keychain Readiness** ([macos_keychain_readiness_spec.md](../specs/macos_keychain_readiness_spec.md)) handles unlocking the legacy `login.keychain-db` so `MacOsKeychainProvider` can read and write OAuth2 session tokens. Those two concerns are distinct: **Quick Unlock** does not need to store a credential or placeholder item in the macOS **Keychain**.

Three additional macOS daemon gaps also block safe **Quick Unlock** parity today: `omawarden-engine` does not yet detect macOS sleep/suspend drift (**Hard Lock**), macOS screen lock (**Soft Lock**), or enforce `PT_DENY_ATTACH` on the resident daemon process.

## Decision

1. **Introduce a pluggable System Auth Provider**: Generalize the daemon's Linux-only Polkit check into a platform-agnostic **System Auth Provider** abstraction in `omawarden-engine` (mirroring **Keyring Provider** in [ADR 0035](0035-pluggable-keyring-provider-architecture.md) and **Clipboard Provider** in [ADR 0030](0030-pluggable-clipboard-provider-architecture.md)), with `PolkitAuthProvider` on Linux and `MacOsLocalAuthProvider` on macOS.
2. **Use `LocalAuthentication.framework` (`LAContext`) in the daemon**: On macOS, evaluate `LAPolicy::DeviceOwnerAuthentication` inside the **Omawarden Engine** daemon process via macOS-only `objc2` / `objc2-foundation` / `objc2-local-authentication` / `block2` dependencies (zero impact on Linux builds). `DeviceOwnerAuthentication` natively prioritizes Touch ID / Apple Watch and automatically falls back to the macOS login password dialog without writing any item to the macOS **Keychain** and without requiring paid Apple Developer certificates or `keychain-access-groups` entitlements.
3. **Keep authentication inside the daemon trust boundary**: **Omawarden App**, **Omawarden CLI**, and the vault-backed SSH agent continue triggering **Quick Unlock** through the existing `{"action": "quick_unlock"}` **Daemon Protocol** action. The daemon remains the sole authority that releases the retained `mlock` user key.
4. **Gate macOS Quick Unlock on macOS lifecycle invariants**: Before enabling macOS **Quick Unlock**, `omawarden-engine` must enforce macOS suspend drift detection (`CLOCK_UPTIME_RAW` vs `CLOCK_MONOTONIC_RAW` → **Hard Lock**), macOS screen-lock detection (`CGSessionCopyCurrentDictionary` / `CGSSessionScreenIsLocked` → **Soft Lock**), and `ptrace(PT_DENY_ATTACH)` on the daemon process.
5. **Advertise capability fail-closed**: Expose `"macos_quick_unlock"` in **Daemon Capabilities** (`ping.capabilities`, per [ADR 0037](0037-daemon-capabilities-and-three-tier-protocol-evolution.md)) so **Omawarden App** on macOS only enables the **Quick Unlock** setting when connected to a daemon that enforces both `MacOsLocalAuthProvider` and the macOS lock/suspend invariants.

## Considered Options

- **Store a Touch ID-protected item in Data Protection Keychain (`SecAccessControl` + `kSecUseDataProtectionKeychain`)**: Rejected because `DataProtectionKeychain` fails with `errSecMissingEntitlement` (`-34018`) on ad-hoc and open-source local builds without paid Apple Developer signing and `keychain-access-groups` entitlements, and unnecessarily couples **Quick Unlock** to **Keyring** storage contrary to [ADR 0025](0025-quick-unlock-with-system-authentication.md).
- **Run `LAContext` inside `Omawarden App` (NSH Rust bridge) instead of the daemon**: Rejected because trusting a client-asserted "already authenticated" IPC message breaks the daemon's same-UID trust boundary (any local process could invoke unlock without prompting) and leaves **Omawarden CLI** and the SSH agent without macOS **Quick Unlock**.
- **Hand-written raw `objc_msgSend` and Objective-C Block ABI FFI**: Rejected because `LocalAuthentication` is an asynchronous Objective-C block API where manual ABI bindings are brittle and error-prone compared to target-scoped `objc2-local-authentication` + `block2`.

## Consequences

- **Positive**: macOS users gain native Touch ID / Apple Watch + macOS password fallback **Quick Unlock** across **Omawarden App**, **Omawarden CLI**, and SSH agent, working out of the box on ad-hoc and open-source builds with zero Keychain writes.
- **Trade-off (prompt attribution)**: When the resident daemon is a standalone CLI binary outside an `.app` bundle, the macOS authentication dialog identifies the requester as `omawarden` rather than displaying the `Omawarden.app` icon. Bundled app packaging may improve attribution later without changing the security model.
- **Trade-off (session binding)**: If the daemon was initially spawned inside a non-interactive `Background` session (e.g., SSH), `LAContext` reports `NotInteractive` (`Unavailable`); per [ADR 0025](0025-quick-unlock-with-system-authentication.md), `Unavailable` outcomes do not count toward the 3-strike wipe and cleanly fall back to **Master Password** until the daemon runs in an interactive `Aqua` GUI session.
- **Boundary preserved**: **Keychain Readiness** (`login.keychain-db` unlock at startup) and **Quick Unlock** (`LocalAuthentication` for soft-locked **Vault** re-open) remain cleanly separated in both domain language and implementation.
