<p align="center"><img src="docs/hero.svg" width="960" alt="Shield Hub — Your TV. Your network. Your rules."></p>

<p align="center">
  <a href="https://github.com/jgcmurcia/shieldhub/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/jgcmurcia/shieldhub?style=flat-square&color=a9ef72"></a>
  <a href="https://github.com/jgcmurcia/shieldhub/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/jgcmurcia/shieldhub/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/jgcmurcia/shieldhub?style=flat-square"></a>
  <img alt="Version" src="https://img.shields.io/badge/version-0.3.1-a9ef72?style=flat-square">
  <img alt="Platform" src="https://img.shields.io/badge/Docker-linux%2Famd64-2496ed?style=flat-square">
</p>

<p align="center"><b>English</b> · <a href="README.es.md">Español</a> · <a href="https://github.com/jgcmurcia/shieldhub/actions">Builds</a> · <a href="SECURITY.md">Security</a></p>

# Shield Hub

> **Preview branch 0.4.0-beta.2** — Audio stays on the TV by default. Choose web-only with confirmation or try TV + web on Android 13 and later. Shared viewing, accounts, two-factor authentication, control delegation, private mode and activity history remain available. See [preview deployment and limitations](docs/PREVIEW.md). The stable instructions below describe the 0.3 series.

**A private, browser-based command center for NVIDIA Shield TV.** Watch and control your device over your own network, without a cloud media relay or mandatory external account.

Shield Hub combines the official scrcpy 4.1 server with direct H.264 delivery over authenticated HTTPS and WebCodecs decoding in compatible browsers. Its responsive interface brings the video, remote control and power controls together in one place.

> **Current release: 0.3.1 — private LAN testing.** Direct video has been exercised on physical NVIDIA Shield hardware with Brave at the requested 1080p/60 profile. Actual frame rate, latency and audio synchronization are not benchmarked. Do not expose this service to the public Internet.

## Interface

The gallery below is generated from the real dashboard with synthetic demo imagery, not from anyone's private television feed. [Preview provenance](docs/screenshots-provenance.md).

<p align="center"><img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/desktop.png" alt="Desktop dashboard — synthetic demo" width="960"></p>
<p align="center"><img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/mobile.png" alt="Mobile portrait — synthetic demo" width="245"> <img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/landscape.png" alt="Mobile landscape — synthetic demo" width="500"></p>

**Security maintenance candidate 0.3.2:** removes npm installation, pins Node 24 CI actions and verifies release archives. See [CI](https://github.com/jgcmurcia/shieldhub/actions) for publication status. The verified 0.3.1 remains the rollback point.

## Highlights

| Experience | Implementation |
|---|---|
| Direct low-latency video | Native scrcpy packets → HTTPS → WebCodecs; no Matroska or HLS in direct mode |
| Audio | AAC via WebCodecs + Web Audio (experimental; Android 11 must be awake) |
| Full-screen & theater mode | Responsive layout, contain by default, optional cover |
| Remote control | Direction pad, media, volume, power, dedicated Wake and configurable auto-wake |
| Quality profiles | 480p/25, 720p/30, 1080p/30, 1080p/60 requested |
| Compatibility fallback | Local FFmpeg HLS remux and bundled hls.js |
| Privacy | No application telemetry, cloud relay or persistent video recording |
| Deployment | Docker on Linux amd64, TLS, dedicated ADB identity, host firewall |

## Architecture

<img src="docs/architecture.svg" alt="Shield Hub network architecture: local browser, HTTPS, isolated container, ADB, NVIDIA Shield" width="900">

Direct mode supports one active capture. HLS is the compatibility engine; it has higher latency and temporary segments in RAM. The direct audio path is experimental and does not guarantee perfect A/V sync. DRM-protected content may not be visible; Shield Hub does not attempt to bypass DRM.

## Install

**Prerequisites:** Linux amd64, Docker Compose, nftables, systemd for the hardened startup procedure, ADB network debugging enabled on the Shield, and a trusted local TLS certificate.

1. Read the [hardened installation guide](deploy/INSTALL.md) and [security model](SECURITY.md). Prepare a dedicated ADB key, password, TLS certificate and host firewall before starting the container.
2. Download the audited image from GHCR or the exact [CI deployment artifact](https://github.com/jgcmurcia/shieldhub/actions/runs/49629812883):

```bash
docker pull ghcr.io/jgcmurcia/shieldhub:0.3.1
```

3. Use the supplied [Compose definition](compose.yaml) and installation guide. The local Compose file uses the verified local image tag; if using GHCR, follow the guide and set the matching image reference. Do not start before applying the dedicated firewall. Do not change the restart policy without a fail-closed boot procedure.
4. Open the configured LAN HTTPS URL, for example `https://192.168.1.10:8097` (example only). Log in as `shield` with the generated local password; approve the new ADB key on the television.

For Brave/Chromium, choose **Direct**. A trusted HTTPS origin and WebCodecs H.264 support are required. HLS remains available if direct decoding is unsupported. Brave on iOS may behave differently from desktop. Wake requires an already reachable, authorized ADB endpoint.

## Security & privacy

- HTTPS and HTTP Basic authentication in 0.3.1; origin checks for control requests.
- Read-only container, non-root UID, dropped capabilities, no Docker socket or host networking.
- Dedicated bridge and host nftables rules intended to restrict new connections to the configured Shield endpoint.
- Dedicated credentials and certificates mounted read-only; media is not persistently recorded by the application.
- No third-party CDN at runtime. README badges are external GitHub documentation assets, not part of the application.
- CI tests, SBOM, Trivy vulnerability gate and versioned GHCR publishing. Static libraries bundled with scrcpy require additional review; a passing scan is not a security guarantee.

See [SECURITY.md](SECURITY.md), [TESTING.md](TESTING.md), and the [deployment guide](deploy/INSTALL.md) for limitations, backup and rollback. Never publish your local credentials or private CA key.

## Roadmap

| Milestone | Status |
|---|---|
| Direct streaming and responsive dashboard | Available in 0.3.1 |
| Local accounts, password hashing, revocable sessions and granular permissions | 0.4.0 — planned |
| Priority-based control, idle release and temporary delegation | 0.4.1 — planned |
| One capture, multiple viewers and independent bounded queues | 0.4.2 — planned |
| Optional TOTP, expiring guests and Authentik integration | 0.4.3 — planned |

The 0.3.1 image remains the rollback point. Roadmap items are not current features.

## Development

```bash
python3 -m unittest discover -s tests -v
node --check web/app.js
node --check web/direct.js
```

See [changelog](CHANGELOG.md) · [test matrix](TESTING.md) · [issues](https://github.com/jgcmurcia/shieldhub/issues). If Shield Hub is useful to you, consider [starring the repository](https://github.com/jgcmurcia/shieldhub).

## Credits & license

Shield Hub is MIT-licensed ([LICENSE](LICENSE)). Built on [scrcpy](https://github.com/Genymobile/scrcpy), [ADB](https://developer.android.com/tools/adb), [FFmpeg](https://ffmpeg.org/) and [hls.js](https://github.com/video-dev/hls.js). Third-party components retain their own licenses. NVIDIA and Shield are trademarks of their respective owner; this is an independent project.
