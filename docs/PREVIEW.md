# 0.4.0-alpha.2 — Local accounts preview

**Experimental, LAN only.** Prepare persistent state before updating:
```bash
sudo install -d -m 0700 -o 10001 -g 10001 /srv/docker/shieldhub-live/accounts
```
Add the bind mount from compose.yaml, then select the audited GHCR tag only once CI has passed. Existing TLS, ADB, password and nftables mounts stay unchanged. First boot creates owner `shield` with the existing password file. Subsequent boots use SQLite only. No HTTP Basic fallback. Change the owner password from Cuenta; the original bootstrap file remains on the host and is not accepted by HTTP after initialization. Back up the entire private accounts directory with service stopped. Never remove/reset it casually.

Login/logout, account creation/editing, role ceilings, revocation, password change, own session list, strict priority and 30-second presence expiry. Visible pages send heartbeats; closing or backgrounding releases priority after timeout. A command in flight can complete before revocation. Direct streaming revalidates view/audio permissions periodically, no shared capture yet. HLS requires view+audio and is restricted to the session owning the lease. Accounts without audio can view direct video with mode off; changing global quality requires priority except initial default profile. Physical tests pending. No audio duplication or new dependencies. Roll back to 0.3.2 if necessary: Basic authentication becomes active again, so protect the bootstrap password and restrict access. Account data remains private on the host.