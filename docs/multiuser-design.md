# Shield Hub 0.4.0 — Multiuser design

This LAN-only release integrates local accounts, shared Direct and HLS capture, temporary control delegation, persistent private mode and viewer management. See the [user guide](PREVIEW.md) for deployment, limitations and physical test instructions.

- SQLite in a dedicated UID 10001-owned 0700 host volume; database 0600. No video or audio persisted.
- Single owner bootstrap from the existing protected password file on first boot. No default password. No account registration endpoint.
- Password KDF: Python stdlib scrypt, N=32768/r=8/p=3, randomly generated 128-bit salt. This avoids adding a runtime dependency; Argon2id remains an alternative after packaging review.
- Random 256-bit session tokens, SHA-256 digest in DB, absolute 12-hour expiry, bounded sessions per account; disable/revoke invalidates sessions. HTTP integration uses Secure, HttpOnly, SameSite=Strict cookie, no token in URLs/localStorage, rotate on login, exact Origin + CSRF protection.
- Per-account and global rate limits plus KDF concurrency caps are implemented in the HTTP gateway. Never log passwords, tokens or hashes.
- Roles: owner 100, admin 80, advanced 50, user 20, guest 0. Permission ceilings; administrator can manage only strictly lower ranks and cannot grant permissions not held. Owner cannot be disabled by lower role. No UI-only authorization.
- Priority selects highest-ranking present control-capable account; equal-rank tie resolved by oldest active session then numeric ID. Presence heartbeat expires after 30 seconds; ordinary session expiry remains separate. Strict priority remains the default. The gateway permits a current priority controller to temporarily delegate ordinary keys to already-authorized present sessions; special permissions remain with the natural controller.
- Control execution needs a single arbiter lock around current permission check and ADB dispatch, including wake/power/quality; revocation and promotion must not race with dispatch. Every direct and HLS request requires view permission; audio permission requires server-side enforcement, not merely muting a browser. Long-lived direct streams need revocation checks.
- Shared direct capture fan-out, per-client bounded queues, codec config and keyframe recovery, slow viewer isolation and shared HLS leases. One transport at a time. TV audio is the default. Opt-in duplication requires Android 13 or later and app support.
- Owner-only private mode persists in SQLite and invalidates capture generations on both transitions. Viewer management is scoped to own or strictly lower-ranking accounts; HLS URLs bind playback ID to session. Local activity history and optional TOTP are available. No external identity provider is required. No internet requirement.

## Original validation plan

Integration tests: unauthenticated routes, CSRF, session fixation, rate limits, privilege escalation, stale sessions, revocation during capture, wake/power arbitration, media/audio authorization, database permissions/migration/rollback, local-only firewall. Browser test login/logout, admin and normal user. Full Docker CI and physical Brave streaming tests before publishing 0.4.0.

## Current tests

The requested stable promotion uses beta.2 playback code. The physical Brave check on this exact build remains outstanding. Do not infer validated device compatibility from automated tests.

The core and HTTP gateway have tests for account permissions, session revocation, shared packet delivery, audio isolation, late join, slow viewer and lease expiry. HLS remux tests use synthetic FFmpeg sources. Physical multi-viewer playback, latency and browser compatibility remain unverified.
