# ADR 0041: Machine-Scoped Device Identifier with Cross-Platform Fallback

## Status

Accepted

## Context

Bitwarden scopes a new-device verification OTP to the `deviceIdentifier` that requested the challenge. `get_device_identifier()` only read `/etc/machine-id` and `/var/lib/dbus/machine-id`; on hosts without either file, notably macOS, it generated a fresh random UUID on every call. The challenge and the OTP submission therefore carried different identifiers and the server always answered `Invalid New Device OTP` (issue #31). The same fallback affected Windows and other non-Linux hosts.

## Decision

Resolve the **Device Identifier** in this order: a previously persisted value, a Linux machine-id file, a platform-native machine UUID (`libc::gethostuuid` on macOS), then a generated UUID. Persist every resolved value atomically with `0600` permissions in a `0700` config directory and cache it for the process lifetime. All identity calls share that one value.

## Considered Options

- **Installation-scoped UUID only**: rejected because removing the config directory would turn the same machine into a new device, unlike the existing Linux behavior.
- **IOKit `IOPlatformUUID` or spawning `ioreg`**: rejected because `libc::gethostuuid` is already available through the existing dependency, with no framework link or child process.
- **Fail-closed `Result<String>`**: rejected because an unwritable config directory must not block login while a stable in-process identifier can still be derived.

## Consequences

- Existing macOS users appear as a new device once on their next login and remain stable afterwards.
- The persisted identifier is an identity, not a credential; it is still written atomically with restrictive permissions.
- A process-local cache is a stability backstop, not the source of stability: on macOS the value comes from the platform, so it survives application restarts even if the config directory is removed.
