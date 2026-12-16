# Multiuser design — work in progress

## Stage 0.4.0: local identity and sessions

Alpha.3 integrates local accounts, session cookies, priority, permissions and shared direct/HLS capture on the preview branch. See [PREVIEW.md](PREVIEW.md) for deployment, limitations and physical test instructions. This is not a stable release and remains LAN-only.

- SQLite in a dedicated UID 10001-owned 0700 host volume; database 0600. No video or audio persisted.
- Single owner bootstrap from the existing protected password file on first boot. No default password. No account registration endpoint.
- Password KDF: Python stdlib scrypt, N=32768/r=8/p=3, randomly generated 128-bit salt. This avoids adding a runtime dependency; Argon2id remains an alternative after packaging review.
- Random 256-bit session tokens, SHA-256 digest in DB, absolute 12-hour expiry, bounded sessions per account; disable/revoke invalidates sessions. HTTP integration uses Secure, HttpOnly, SameSite=Strict cookie, no token in URLs/localStorage, rotate on login, exact Origin + CSRF protection.
- Per-account and global rate limits plus KDF concurrency caps are implemented in the preview HTTP gateway. Never log passwords, tokens or hashes.
- Roles: owner 100, admin 80, advanced 50, user 20, guest 0. Permission ceilings; administrator can manage only strictly lower ranks and cannot grant permissions not held. Owner cannot be disabled by lower role. No UI-only authorization.
- Priority selects highest-ranking present control-capable account; equal-rank tie resolved by oldest active session then numeric ID. Presence heartbeat expires after 30 seconds; ordinary session expiry remains separate. Current core supports strict priority only. Idle-control release/manual delegation/shared policy are later work.
- Control execution needs a single arbiter lock around current permission check and ADB dispatch, including wake/power/quality; revocation and promotion must not race with dispatch. Every direct and HLS request requires view permission; audio permission requires server-side enforcement, not merely muting a browser. Long-lived direct streams need revocation checks.
- Shared direct capture fan-out, per-client bounded queues, codec config and keyframe recovery, slow viewer isolation and shared HLS leases: implemented in alpha.3. One transport at a time; no simultaneous TV/web audio duplication.
- Private mode, audit trail (access/permission events only), invited users, TOTP and Authentik are later work. No internet requirement.

## Release gate

Integration tests: unauthenticated routes, CSRF, session fixation, rate limits, privilege escalation, stale sessions, revocation during capture, wake/power arbitration, media/audio authorization, database permissions/migration/rollback, local-only firewall. Browser test login/logout, admin and normal user. Full Docker CI and physical Brave streaming tests before publishing 0.4.0.

## Current tests

The core and HTTP gateway have tests for account permissions, session revocation, shared packet delivery, audio isolation, late join, slow viewer and lease expiry. HLS remux tests use synthetic FFmpeg sources. Physical multi-viewer playback, latency and browser compatibility remain unverified.
