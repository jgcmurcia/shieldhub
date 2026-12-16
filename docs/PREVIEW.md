# 0.4.0-alpha.3 — Captura compartida / shared capture

**Experimental, LAN only.** Upgrading directly from alpha.2 needs no database migration or new mount. Preserve the existing accounts directory, TLS, ADB, password and nftables configuration. First-time preview users must prepare persistent state:
```bash
sudo install -d -m 0700 -o 10001 -g 10001 /srv/docker/shieldhub-live/accounts
```
Add the bind mount from compose.yaml, then select the versioned GHCR tag only once CI has passed. First boot creates owner `shield` with the existing password file. Subsequent boots use SQLite only. No HTTP Basic fallback. Change the owner password from Cuenta; the original bootstrap file remains on the host and is not accepted by HTTP after initialization. Back up the entire private accounts directory with service stopped. Never remove/reset it casually.

## Alpha.3 behavior
- One capture, up to 8 playback connections (not necessarily distinct users). Direct viewers each have a bounded 64-packet/8 MiB queue; slow viewers are disconnected without blocking the source. Late viewers receive current codec configuration and a cached IDR if available, then wait for the next keyframe if necessary. No permanent media writes.
- Join existing quality; the first viewer selects the engine, capture profile and audio mode. Direct and HLS cannot run simultaneously; compatible browsers automatically adopt the active engine. A browser without WebCodecs needs HLS. Choose HLS for the first viewer if mixed browser compatibility is needed.
- Direct audio is filtered server-side per connection. A silent viewer can join an audio-enabled direct capture without receiving AAC. If the source was started without audio, all viewers see silent video. HLS uses a single segment set, so an audio-containing capture requires both view and audio permissions; video-only HLS is available when the source itself was started with audio off. Video-only remux explicitly excludes audio, and stale generations cannot be served after an audio-mode change.
- The highest-priority present account retains command authority; a new viewer cannot change the active profile. HLS permits authorized configuration changes only when there is one remaining lease. A direct profile change requires closing the current capture first. Joining does not automatically wake the Shield if a capture already exists.
- Stopping or logging out affects that viewer; the last direct subscriber closes scrcpy. HLS leases expire after 25 seconds if a page vanishes; segment access requires a current lease belonging to the authenticated session. Revoked direct sessions are checked about once per second; a data write already in flight can complete.
- Viewer count is shown in the interface; permissions, account management and priority from alpha.2 are unchanged. No new dependencies, no npm/npx, no changes to host network exposure. The TV/web simultaneous audio limitation is not addressed.

## Verify on physical hardware
1. Keep the existing alpha.2 image and private state backup as a rollback option.
2. Open two independent browsers or private windows; sign in as owner and a guest with view/audio permission. Start the same capture on both. Both should display the same content and show two viewers.
3. Stop one view; the other should continue. Restart the first; confirm it can join again without changing the source quality. Stop the last; verify scrcpy exits.
4. Sign in as a guest with only view permission. Verify direct audio is not received even if the owner listens. Test HLS only with an audio-off source.
5. Revoke the guest session from the owner while both stream; the guest must lose access and the owner must continue. Verify that only the priority controller can use the remote.
6. Repeat in HLS, including an iPhone/Safari browser if direct is unavailable, and check CPU, latency and logs. Actual Shield and browser playback remain to be verified.

Rollback to alpha.2 uses the same account data; no state reset. Stable 0.3.2 uses Basic auth; protect the bootstrap password and restrict access if rolling back that far.
