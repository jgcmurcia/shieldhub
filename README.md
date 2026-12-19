<p align="center"><img src="docs/hero.svg" width="960" alt="Shield Hub — Your TV. Your network. Your rules."></p>

<p align="center">
  <a href="https://github.com/jgcmurcia/shieldhub/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/jgcmurcia/shieldhub?style=flat-square&color=a9ef72"></a>
  <a href="https://github.com/jgcmurcia/shieldhub/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/jgcmurcia/shieldhub/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/jgcmurcia/shieldhub?style=flat-square"></a>
  <img alt="Version" src="https://img.shields.io/badge/version-0.4.0-a9ef72?style=flat-square">
  <img alt="Platform" src="https://img.shields.io/badge/Docker-linux%2Famd64-2496ed?style=flat-square">
</p>

<p align="center"><b>English</b> · <a href="README.es.md">Español</a> · <a href="https://github.com/jgcmurcia/shieldhub/actions">Builds</a> · <a href="SECURITY.md">Security</a></p>

# Shield Hub

**A private, browser-based command center for NVIDIA Shield TV.** Watch and control your device over your own network, without a cloud media relay or mandatory external account.

Shield Hub combines the official scrcpy 4.1 server with direct H.264 delivery over authenticated HTTPS and WebCodecs decoding in compatible browsers. Its responsive interface brings the video, remote control and power controls together in one place.

**[Shield Hub 0.4.0](https://github.com/jgcmurcia/shieldhub/releases/tag/v0.4.0)** brings local accounts, optional two-factor authentication and shared playback to the stable channel. Use it on a private LAN over HTTPS. Keep the service off the public Internet.

## Interface

The gallery below is generated from the real dashboard with synthetic demo imagery, not from anyone's private television feed. [Preview provenance](docs/screenshots-provenance.md).

<p align="center"><img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/desktop.png" alt="Desktop dashboard — synthetic demo" width="960"></p>
<p align="center"><img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/mobile.png" alt="Mobile portrait — synthetic demo" width="245"> <img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/landscape.png" alt="Mobile landscape — synthetic demo" width="500"></p>

## Highlights

| Experience | Implementation |
|---|---|
| Direct low-latency video | Native scrcpy packets → HTTPS → WebCodecs; no Matroska or HLS in direct mode |
| Audio destination | TV by default, web only with confirmation, experimental TV + web on Android 13 and later if the source app allows it |
| Shared viewing | Up to eight viewers on a single capture, temporary remote control delegation and owner-only private mode |
| Accounts | Local roles and permissions, session revocation, optional TOTP and recovery codes, activity history |
| Full-screen & theater mode | Responsive layout, contain by default, optional cover |
| Remote control | Direction pad, media, volume, power, dedicated Wake and configurable auto-wake |
| Quality profiles | 480p/25, 720p/30, 1080p/30, 1080p/60 requested |
| Compatibility fallback | Local FFmpeg HLS remux and bundled hls.js |
| Privacy | No application telemetry, cloud relay or persistent video recording |
| Deployment | Docker on Linux amd64, TLS, dedicated ADB identity, host firewall |

## Architecture

<img src="docs/architecture.svg" alt="Shield Hub network architecture: local browser, HTTPS, isolated container, ADB, NVIDIA Shield" width="900">

All viewers share one capture and one quality profile. Start HLS first when a viewer needs it. HLS keeps temporary segments in RAM. The direct audio path is experimental and does not guarantee perfect A/V sync. DRM-protected content may not be visible; Shield Hub does not attempt to bypass DRM.

## Install

**Prerequisites:** Linux amd64, Docker Compose, nftables, systemd for the hardened startup procedure, ADB network debugging enabled on the Shield, and a trusted local TLS certificate.

1. Follow the [installation guide](deploy/INSTALL.md) and review the [security model](SECURITY.md). Prepare a dedicated ADB key, password, trusted TLS certificate and host firewall.
2. Pull the versioned image. The supplied [Compose file](compose.yaml) uses a local tag and disables automatic pulls.

```bash
docker pull ghcr.io/jgcmurcia/shieldhub:0.4.0
docker tag ghcr.io/jgcmurcia/shieldhub:0.4.0 shieldhub:0.4.0
```

3. Mount a private, writable account directory at `/state`, owned by UID and GID 10001 with mode 0700. Start the service through the firewall-aware systemd unit. Approve the new ADB key on the television.
4. Sign in as `shield` with the bootstrap password on the first launch. Subsequent logins use the local database. Choose **Solo TV** to watch the picture without moving sound away from the TV.

**Upgrading from beta.2** — Back up the private accounts directory with the service stopped and keep the existing mounts, keys, certificates and firewall. For a Portainer stack that already pulls from GHCR, change the image to `ghcr.io/jgcmurcia/shieldhub:0.4.0`. If upgrading from 0.3, add the accounts mount before starting. Releases before beta.1 cannot enforce TOTP.

For Brave/Chromium, choose **Direct**. A trusted HTTPS origin and WebCodecs H.264 support are required. HLS remains available if direct decoding is unsupported. Brave on iOS may behave differently from desktop. Wake requires an already reachable, authorized ADB endpoint.

## Security & privacy

- HTTPS, local scrypt password hashes, revocable cookie sessions, per-user permissions and origin checks for control requests.
- Read-only container, non-root UID, dropped capabilities, no Docker socket or host networking.
- Dedicated bridge and host nftables rules intended to restrict new connections to the configured Shield endpoint.
- Dedicated credentials and certificates mounted read-only; media is not persistently recorded by the application.
- No third-party CDN at runtime. README badges are external GitHub documentation assets, not part of the application.
- CI tests, SBOM, Trivy vulnerability gate and versioned GHCR publishing. Static libraries bundled with scrcpy require additional review; a passing scan is not a security guarantee.

See [SECURITY.md](SECURITY.md), [TESTING.md](TESTING.md), and the [deployment guide](deploy/INSTALL.md) for limitations, backup and rollback. Never publish your local credentials or private CA key.

## Using shared playback

The first viewer chooses the audio destination. New viewers cannot change it. End every web playback session to switch the shared destination. On Android 11, wake and unlock the device before requesting web audio. See the [user guide in Spanish](docs/PREVIEW.md) for audio, users, private mode, control delegation and recovery codes.

## Development

```bash
python3 -m unittest discover -s tests -v
node --check web/app.js
node --check web/direct.js
node --test tests/audio.test.js
```

See [changelog](CHANGELOG.md) · [test matrix](TESTING.md) · [issues](https://github.com/jgcmurcia/shieldhub/issues). If Shield Hub is useful to you, consider [starring the repository](https://github.com/jgcmurcia/shieldhub).

## Credits & license

Shield Hub is MIT-licensed ([LICENSE](LICENSE)). Built on [scrcpy](https://github.com/Genymobile/scrcpy), [ADB](https://developer.android.com/tools/adb), [FFmpeg](https://ffmpeg.org/) and [hls.js](https://github.com/video-dev/hls.js). Third-party components retain their own licenses. NVIDIA and Shield are trademarks of their respective owner; this is an independent project.
