# Feature Support Matrix

Canonical, code-verified feature coverage across **Omawarden Engine** / **Omawarden CLI** (`omawarden/omawarden`), **Omawarden App** (`omawarden/omawarden-app`), and **Overlay** (`omawarden/omarchy-bitwarden-plugin`).

> **Maintenance posture**: Per [ADR 0042](adr/0042-consolidate-desktop-ui-on-omawarden-app.md), **Omawarden App** is the primary desktop client and sole target for new desktop UI features. **Overlay** is in maintenance-only mode (critical bug and security fixes only; no new feature parity).

## Verified against

| Repository | Branch | Commit | Latest release tag |
| --- | --- | --- | --- |
| `omawarden/omawarden` | `develop` | `ef023b6` | `omawarden-0.21.0` |
| `omawarden/omawarden-app` | `develop` | `4d2f11c` | `v0.7.0` |
| `omawarden/omarchy-bitwarden-plugin` | `develop` | `d8eb3ec` | `omarchy-bitwarden-0.20.0` |

*To refresh this matrix incrementally, inspect `git log <commit>..origin/develop` in each repository above, update the affected rows and commit SHAs, and run `python3 -m unittest discover -s tests -v`.*

## Legend

- `✅` **Supported** — implemented and verified in current code.
- `🟡` **Partial** — implemented with platform, scope, or UX caveats noted in the cell or `Notes`.
- `❌` **Not supported** — absent in current code (open tracking issues are linked in `Notes` only).
- `—` **N/A** — not applicable to that frontend or runtime model.

---

## Authentication & Two-Factor

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Master password login & server URL switching | Engine core ([ADR 0008](adr/0008-server-switching-credential-and-cache-invalidation.md)) | ✅ | ✅ | ✅ | Invalidates credentials and cache on server change |
| Authenticator (TOTP) & Email 2FA | Engine core ([ADR 0017](adr/0017-email-and-pluggable-2fa-providers.md)) | ✅ | ✅ | ✅ | Pluggable 2FA provider flow |
| New Device Verification (OTP) | Engine core ([ADR 0016](adr/0016-new-device-verification-otp-authentication.md)) | ✅ | ✅ | ✅ | Email OTP challenge on unrecognized device |
| WebAuthn / FIDO2 security key 2FA | Engine core ([ADR 0018](adr/0018-webauthn-fido2-security-key-two-factor-authentication.md)) | 🟡 | 🟡 | ✅ | Linux: ✅ via optional `libfido2` (`fido2-token`); macOS: ❌ disabled with reason until IOKit HID support |
| Mutual TLS (mTLS) client certificates | Engine core ([ADR 0023](adr/0023-mtls-client-certificate-authentication-for-self-hosted-gateways.md)) | ✅ | ✅ | ✅ | System trust store enforced; insecure TLS rejected ([ADR 0021](adr/0021-tls-system-trust-store-and-rejection-of-insecure-mode.md)) |
| Stable machine-scoped device ID | Engine core ([ADR 0041](adr/0041-stable-device-identifier-across-platforms.md)) | ✅ | ✅ | ✅ | Consistent across Linux and macOS restarts |

## Session, Locking & Quick Unlock

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Resident daemon & shared vault session | `shared_lock_epoch` ([ADR 0028](adr/0028-daemon-wire-protocol-versioning-and-decoupled-lifecycle.md), [ADR 0037](adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md)) | ✅ | ✅ | ✅ | Single daemon session shared across CLI, App, and Overlay |
| Keyring credential persistence & silent re-auth | Engine core ([ADR 0007](adr/0007-keyring-credential-persistence-and-silent-reauth.md), [ADR 0035](adr/0035-pluggable-keyring-provider-architecture.md)) | ✅ | ✅ | ✅ | Linux Secret Service (`libsecret`); macOS Keychain |
| Physical memory locking (`mlock`) & zeroization | Engine core ([ADR 0009](adr/0009-physical-memory-locking-and-memory-protection.md)) | ✅ | ✅ | ✅ | Enforced inside resident daemon |
| Quick Unlock (Polkit / LocalAuthentication) | `macos_quick_unlock` ([ADR 0025](adr/0025-quick-unlock-with-system-authentication.md), [ADR 0043](adr/0043-macos-quick-unlock-with-local-authentication.md)) | ✅ | ✅ | 🟡 | Linux: ✅ Polkit in Engine & App; macOS: ✅ LocalAuthentication (`macos_quick_unlock`) in Engine & App; Overlay keeps legacy Linux toggle in maintenance-only mode |
| Screen-lock / idle / sleep auto-lock sync | Engine core ([ADR 0025](adr/0025-quick-unlock-with-system-authentication.md)) | ✅ | ✅ | ✅ | Daemon monitors D-Bus / logind / idle timeout |
| Master-password re-prompt guard | Engine core | ✅ | ✅ | ✅ | Prompts before revealing/copying protected ciphers |

## Vault Reading, Filtering & Clipboard

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Multi-dimensional scope & folder filtering | Engine core ([ADR 0006](adr/0006-multi-dimensional-vault-and-folder-filtering.md)) | ✅ | ✅ | ✅ | Category tabs, Favorites, Folders, Organizations, Collections |
| Full single-cipher retrieval & offline cache fallback | `vault_get` ([ADR 0037](adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md), [ADR 0039](adr/0039-omawarden-engine-and-cli-workspace-boundary.md)) | ✅ | ✅ | ✅ | Used by Inspector and `omawarden vault get` |
| Live TOTP countdown & auto-refresh | Engine core | ✅ | ✅ | ✅ | 1 s ticker, <5 s danger state, automatic code regeneration |
| Password & Diceware passphrase generator | Engine core | ✅ | ✅ | ✅ | Interactive modal in App & Overlay; `omawarden generate` in CLI |
| Password history viewer | Engine core | ✅ | ✅ | ✅ | View and copy historical passwords |
| Website favicons with privacy isolation | Engine core ([ADR 0014](adr/0014-self-hosted-icon-service-endpoint-and-privacy-isolation.md)) | — | ✅ | ✅ | Opt-in; respects self-hosted icon endpoint policy |
| Sensitive clipboard copy & auto-clear guard | Engine core ([ADR 0030](adr/0030-pluggable-clipboard-provider-architecture.md)) | ✅ | ✅ | ✅ | Best-effort `sensitive` hint + timed clear |
| Auto-Type (focused window credential typing) | Engine core ([ADR 0044](adr/0044-pluggable-typing-provider-and-auto-type.md)) | 🟡 | ❌ | ❌ | Linux Wayland: ✅ via `wtype` (`omawarden type <id>`, built-in Login sequence, fail-closed on `reprompt` / `hidePasswords` / lock change); X11 & macOS providers pending |

## Cipher Authoring & Mutation

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Login & Secure Note create / edit | `cipher_mutation_v3` ([ADR 0033](adr/0033-overlay-cipher-mutation-and-zero-argv-edit-contract.md), [ADR 0034](adr/0034-inspector-embedded-cipher-form-and-type-picker.md)) | ✅ | ✅ | ✅ | Zero-argv secret transport across all frontends |
| Card & Identity create / edit | `cipher_mutation_v3` ([ADR 0036](adr/0036-full-cipher-type-mutation-and-schema-v3.md)) | ✅ | ✅ | ✅ | Full schema-v3 nested payload support |
| SSH Key create / generate / edit | Engine core ([ADR 0005](adr/0005-ssh-key-management-lifecycle.md)) | ✅ | ✅ | ✅ | Ed25519 / RSA keypair generation & vault storage |
| Custom fields & multi-URI authoring | `cipher_mutation_v3` ([ADR 0032](adr/0032-cipher-custom-fields-and-multi-uri-mutation.md)) | ✅ | ✅ | ✅ | Text, hidden, boolean, and linked custom fields |
| Login TOTP seed & per-URI match-rule editing | `login_totp_uri_match` ([ADR 0037](adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md)) | ✅ | ✅ | ✅ | Preserves unset match rules; supports all Bitwarden match types |
| Favorite toggle | Engine core | ✅ | ✅ | ✅ | Supported across all 5 cipher types |
| Stale-revision conflict detection & write reconciliation | `cipher_update_expected_revision` | ❌ | ❌ | ❌ | Optional `expected_revision` precondition on `cipher_update`, per-cipher write lock, and sync-gated recovery on unconfirmed receipts (`omawarden/omawarden#59`; App tracking: `omawarden/omawarden-app#155`) |

## Folders & Trash

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Folder CRUD (create, rename, delete) & item filing | `folder_crud` ([ADR 0037](adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md)) | ✅ | ✅ | ✅ | Folder identity preserved across rename |
| Soft delete to Trash & permanent delete | Engine core | ✅ | ✅ | ✅ | Permanent delete requires explicit confirmation |
| Trash browsing & cipher restore | Engine core | ✅ | ✅ | ❌ | App has dedicated Trash view with restore & permanent delete; Overlay has no Trash browser |

## Attachments

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Attachment download & local preview | `attachment_download` ([ADR 0002](adr/0002-vault-item-attachments-lifecycle.md), [ADR 0037](adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md)) | ✅ | ✅ | ✅ | Daemon-side decryption (no raw key over IPC); native save dialog in App |
| Attachment V2 upload | `attachment_upload` ([ADR 0037](adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md)) | ✅ | ✅ | ✅ | Native file picker in App |
| Attachment V2 deletion | `attachment_delete` ([ADR 0037](adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md)) | ✅ | ✅ | ✅ | Explicit confirmation modal |

## Organizations & Collections

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Organization & Collection discovery (`org_list`) | `org_write` ([ADR 0038](adr/0038-organization-collection-write-boundary-and-permission-policy.md)) | ✅ | ✅ | ✅ | App provides dedicated Organizations & Collections sidebar groups keyed by `org:<id>` / `collection:<id>` |
| Fail-closed `edit` & `hidePasswords` permission policy | `org_write` ([ADR 0038](adr/0038-organization-collection-write-boundary-and-permission-policy.md)) | ✅ | ✅ | ✅ | Read-only & hidden-password indicators enforced consistently |
| Share personal cipher & assign collections | `org_write` ([ADR 0038](adr/0038-organization-collection-write-boundary-and-permission-policy.md)) | ✅ | ✅ | ✅ | Irreversible personal-to-org transfer confirmation |

## Vault Export & Import

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Personal vault export (`encrypted_json`, `account_encrypted_json`, `json`, `csv`) | `vault_export_import` ([ADR 0037](adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md)) | ✅ | ✅ | ❌ | Plaintext export confirmation + timestamped default filename |
| Personal vault import with mandatory dry-run preview | `vault_export_import` ([ADR 0037](adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md)) | ✅ | ✅ | ❌ | Auto-detects format; reports skipped/unsupported items before writing |

## Bitwarden Send

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Text **Send** (`list`, `get`, `create`, `edit`, `remove-password`, `delete`) | `send_text` ([ADR 0045](adr/0045-bitwarden-send-encryption-and-cli-contract.md)) | ✅ | ❌ | ❌ | HKDF-SHA256 E2EE, Rule 11 Zero-Argv, TTY share-URL redaction, session-scoped Clipboard Guard |
| File **Send** (`file/v2` Direct & Azure upload with rollback) | `send_file` ([ADR 0045](adr/0045-bitwarden-send-encryption-and-cli-contract.md)) | ✅ | ❌ | ❌ | Reuses Attachment V2 Direct & Azure chunked/SAS-renew upload pipeline; 100 MiB cap + TOCTOU guard |

## Vault-Backed SSH Agent

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Vault-backed `SSH_AUTH_SOCK` signing & key listing | Engine core ([ADR 0024](adr/0024-vault-backed-ssh-agent.md)) | ✅ | ✅ | ✅ | Keys parsed per signature and zeroized immediately |
| Interactive SSH signing approval prompt (`always` / `first-use` / `never`) | Engine core ([ADR 0024](adr/0024-vault-backed-ssh-agent.md)) | — | ✅ | ✅ | Per-app scoping on Linux & macOS; 600 ms anti-misclick guard |

## Diagnostics, IPC & Desktop Ergonomics

| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |
| --- | --- | --- | --- | --- | --- |
| Direct Unix-socket IPC transport | Engine core ([ADR 0003](adr/0003-omawarden-rust-native-helper-and-daemon-architecture.md), [ADR 0028](adr/0028-daemon-wire-protocol-versioning-and-decoupled-lifecycle.md)) | ✅ | ✅ | 🟡 | App links `omawarden-engine` in-process and uses direct Unix socket; Overlay spawns `omawarden` CLI subprocesses ([benchmark](benchmarks/overlay-vs-omawarden-app-2026-12-03.md)) |
| Daemon capability detection & diagnostics | `ping.capabilities` ([ADR 0037](adr/0037-daemon-capabilities-and-three-tier-protocol-evolution.md)) | ✅ | ✅ | ✅ | App hides unavailable affordances and lists missing capabilities in Settings → Engine |
| Server Capability Discovery & `doctor` diagnostics | Engine core ([ADR 0031](adr/0031-server-capability-discovery-and-feature-matrix.md), [ADR 0004](adr/0004-structured-logging-and-diagnostics.md)) | ✅ | ✅ | ✅ | App includes in-process Log Viewer & Diagnostic Report |
| Close to Tray / resident background mode | Frontend | — | ✅ | ✅ | App: system tray resident mode (0.0% idle CPU); Overlay: `keepLoaded: true` inside `quickshell` |
| Global Quick-Summon hotkey integration | Frontend ([ADR 0042](adr/0042-consolidate-desktop-ui-on-omawarden-app.md)) | — | ❌ | ✅ | App single-instance toggle/focus + Hyprland keybind tracked in [`omawarden-app#104`](https://github.com/omawarden/omawarden-app/issues/104) |
| Cross-platform desktop support (Linux & macOS) | Engine core + Frontend | ✅ | ✅ | ❌ | Overlay requires Omarchy Shell (`quickshell` on Linux) |
