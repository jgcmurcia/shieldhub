# Runtime security experiment (2026-12-15)

Deployment remains blocked. No exemptions or ignored severities.

| CI run | Runtime | HIGH | CRITICAL |
| --- | --- | ---: | ---: |
| 49471785737 | Debian full | 100 | 3 |
| 49472683722 | Debian updated | 93 | 3 |
| 49473643560 | Debian reduced | 72 | 0 |

The last run passed Python, JS, Docker build, container smoke, synthetic H264/AAC remux using the shipped binary, and permitted/forbidden destination-port network tests. The 72 package-level findings represent 21 distinct CVE identifiers; the table provided no fixed versions. Static binaries and embedded dependencies are not fully assessed by the OS package scanner. Zero detected critical findings is not a security certification.

Next: compare supported Ubuntu 24.04 and 26.04 images, with distribution-packaged FFmpeg for vulnerability visibility. The existing minimal Debian Dockerfile remains unchanged for comparison. Each candidate independently builds, runs the same smoke/remux/network tests, generates SBOM and complete JSON vulnerability report, and must pass HIGH/CRITICAL security gate. Neither candidate exports a deployment image. This workflow on the experimental branch is for evaluation, not for merging unchanged into main.

If base OS findings persist, use individual vendor advisory review and affected-code analysis; no blanket ignore-unfixed or suppression. A passing package scan is necessary under current policy but not sufficient: upstream scrcpy statically linked components, physical Shield, host firewall persistence, and packaging must also be assessed. 
