# Architecture Decision Records

All architecture decisions for the omawarden ecosystem live in this repository. Numbers are stable and reused across project repositories; do not renumber an existing ADR.

## Index

- [ADR 0001–0039](.) — original decisions, preserved with their original numbering and unchanged bodies, except where an ADR's own Status block records a revision. ADR-0038 Section 2 carries two recorded revisions: the hidden-password read redaction invariant and the Card `code` / SSH `privateKey` upstream boundary.
- [ADR 0040: Multi-Repository Ecosystem and Central Docs Hub](0040-multi-repository-ecosystem-and-central-docs-hub.md) — accepted boundary between the engine, plugin, app and home repositories.
- [ADR 0041: Machine-Scoped Device Identifier with Cross-Platform Fallback](0041-stable-device-identifier-across-platforms.md) — accepted stable identifier resolution for Bitwarden new-device verification on non-Linux hosts.
- [ADR 0042: Consolidate Desktop UI Investment on Omawarden App](0042-consolidate-desktop-ui-on-omawarden-app.md) — promotes **Omawarden App** to the primary desktop client and moves **Overlay** to maintenance-only mode (unarchived).
- [ADR 0043: macOS Quick Unlock via Daemon-Side LocalAuthentication and System Auth Provider](0043-macos-quick-unlock-with-local-authentication.md) — extends **Quick Unlock** to macOS via a pluggable **System Auth Provider** (`LocalAuthentication`) inside the daemon without Keychain writes or paid entitlements.
- [ADR 0044: Pluggable Typing Provider and Auto-Type Architecture](0044-pluggable-typing-provider-and-auto-type.md) — introduces **Auto-Type** in **Omawarden Engine** and **Omawarden CLI** via a pluggable **Typing Provider** (v1 Wayland `wtype`, built-in sequence only, fail-closed `reprompt`, Dual-Mode CLI contract).
- [ADR 0045: Bitwarden Send Encryption, File Send v2, and CLI Security Contract](0045-bitwarden-send-encryption-and-cli-contract.md) — defines per-**Send** HKDF-SHA256 encryption, decoupled PBKDF2 password hashing, `"send_text"` / `"send_file"` **Daemon Capabilities**, `file/v2`-only upload with rollback, and Rule 11 share-URL redaction.

## Reading older decisions

ADR 0040 supersedes path and repository-layout details recorded in earlier ADRs (notably the workspace-path notes in ADR 0039) after the engine was extracted to its own repository root. The older ADR bodies are deliberately not rewritten; read 0040 alongside them for the current repository layout. Project repositories link to this index instead of keeping copies of these records.
