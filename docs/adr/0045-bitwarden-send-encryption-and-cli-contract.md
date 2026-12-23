# ADR 0045: Bitwarden Send Encryption, File Send v2, and CLI Security Contract

## Status
Accepted

## Context
Users of **Omawarden Engine** and **Omawarden CLI** needed an ephemeral, end-to-end encrypted way to share text and files outside their **Vault** via Bitwarden and Vaultwarden **Send** (`omawarden/home#43`, `omawarden/home#46`).

Unlike **Vault** ciphers, a **Send** is designed to be decrypted by an external recipient who does not hold the sender's `user_key`. Introducing **Send** therefore establishes several hard-to-reverse cryptographic, storage, and security boundaries:
1. **Per-Send Key Derivation**: The share URL fragment itself carries the 128-bit secret seed, while the optional access password gates server-side retrieval rather than payload encryption.
2. **Share-URL & Secret Redaction**: Because `<base_url>/#/send/<accessId>/<seed>` embeds raw key material, printing URLs indiscriminately in list views or terminals exposes decryption keys on screen and in scrollback.
3. **File Send Protocol Boundary**: Bitwarden replaced legacy single-request `POST /api/sends/file` with two-phase `POST /api/sends/file/v2` (supporting both Direct multipart upload and Azure Blob Storage SAS uploads with multi-block chunking and renewal).

## Decision

### 1. Zero-Knowledge Per-Send Encryption & Decoupled Password Hashing
- Generate a fresh 128-bit (16-byte) `send_seed` per **Send** from OS entropy.
- Derive a 64-byte `SymmetricCryptoKey` (`AesCbc256_HmacSha256_B64`) via RFC 5869 `HKDF-SHA256(salt = "bitwarden-send", info = "send", ikm = send_seed)` to encrypt `name`, `notes`, `text.text`, `file.fileName` (`EncString` Type 2) and File **Send** payloads (`EncArrayBuffer` `[0x02][IV:16][MAC:32][CT]`).
- Wrap `send_seed` under the account's `user_key` (`EncString` Type 2) into `send.key` so synced Sends can be decrypted, edited without rotating the share link, and reconstructed on any device. Enforce **Rule 8** (`enc_type == 2` only) when unwrapping `send.key` and decrypting Send fields.
- Derive optional access passwords via `Base64(PBKDF2-HMAC-SHA256(password, salt = send_seed, iterations = 100_000, len = 32))`; the access password never participates in payload encryption.
- Persist encrypted `sends` inside `VaultStorage` (`#[serde(default)]`) so future **Multi-Profile** migration relocates Send state with `data.json` without rework, and purge decrypted Sends on **Soft Lock** and **Hard Lock** while zeroizing `SendItem` / `SendText` on drop.

### 2. Independent Daemon Capabilities (`"send_text"`, `"send_file"`) & Server Capability Gating
- Keep `CURRENT_SCHEMA_VERSION = 3` and advertise two fine-grained **Daemon Capabilities** ([ADR 0037](0037-daemon-capabilities-and-three-tier-protocol-evolution.md)):
  - `"send_text"` for Send read (`send_list`, `send_get`) and Text Send write actions (`send_create`, `send_edit`, `send_remove_password`, `send_delete`).
  - `"send_file"` for File Send creation via `send_create` with `file_path`.
- Gate Send writes against the **Server Capability Matrix** (`bitwarden-send`, defaulting to `Supported` when omitted by servers and re-evaluated on load from cached `feature_states` so upgrading clients do not inherit stale `disabled` cache entries).

### 3. File Send `file/v2`-Only Policy with Rollback
- Support only `POST /api/sends/file/v2`, reusing the Attachment V2 Direct and Azure upload pipeline (`300 s` upload client timeout, Rule 4 same-origin and HTTPS/loopback checks, `is_safe_path_component` validation, and TOCTOU-safe `Read::take(max + 1)` reads capped at `min(max_attachment_size_mb, 100)` MiB).
- Perform best-effort `DELETE /api/sends/{id}` rollback if Phase 2 binary upload fails and surface an explicit warning if rollback also fails.
- Do not implement deprecated v1 `POST /api/sends/file`; HTTP 404 fails closed with a server-version diagnostic.

### 4. Rule 11 Zero-Argv & Share-URL Redaction CLI Contract
- Reject plain `--text` and `--password` argv flags fail-closed; accept secrets only via `--stdin`, `--text-file`, `$EDITOR` (atomic `0600` temp file wiped on every exit), `--password-stdin`, `--password-file`, or `--prompt-password`, rejecting any two `*-stdin` flags together.
- `omawarden send list` displays safe metadata only and never emits share URLs.
- `omawarden send get` redacts `text`, `notes`, and `share_url` on interactive TTY unless `--reveal`, `--url`, or `--copy` (bound to **Clipboard Guard** `ClipboardScope::Session`) is supplied.
- `omawarden send delete` and `send remove-password` require `y/N` confirmation on TTY and `--yes` in non-interactive or `--json` mode.

## Considered Options
- **Single `"send"` Daemon Capability**: Rejected in favor of `"send_text"` and `"send_file"` so clients can degrade File Send independently of Text Send, matching Attachment capabilities.
- **Fallback to legacy v1 `POST /api/sends/file`**: Rejected to avoid maintaining a deprecated multipart-metadata upload path with weaker rollback semantics.
- **Print share URLs in `send list`**: Rejected because the URL fragment carries the raw decryption seed.

## Consequences
- **Omawarden CLI** supports full sender-side Text and File **Send** workflows with zero-knowledge parity across Bitwarden Cloud and Vaultwarden.
- **Omawarden App** can adopt Send UI incrementally by gating on `"send_text"` and `"send_file"` in `ping.capabilities`.
- Anonymous recipient consumption (`omawarden send receive <url>`) remains out of scope for this ADR and can be added later without changing the sender contract.
