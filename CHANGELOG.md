# Changelog

## 0.4.0 — Shared viewing and local accounts (2026-12-19)

- Promotes beta.2 without changing its playback engine, permissions or database schema.
- Up to eight viewers share one Direct or HLS capture. Owners can use private mode, manage accounts and delegate the remote temporarily.
- Local cookie sessions, optional TOTP, recovery codes and a bounded activity history replace the previous single Basic login.
- TV audio is the default. Web-only forwarding requires confirmation. Experimental duplication requires Android 13 or later and app support.
- Keep the beta.2 account volume. For 0.3 upgrades, add the private `/state` mount before starting. See the [installation guide](deploy/INSTALL.md).

## 0.4.0-beta.2 — Audio destination
- Direct and HLS start with TV audio and video-only web playback by default. Web-only forwarding requires explicit confirmation on a new capture.
- Offer experimental TV + web duplication after detecting Android 13 or later by ADB. Apps can opt out. Failed duplication never switches to exclusive web audio.
- Keep the audio route fixed for shared viewers. Direct viewers may opt out of receiving audio. Existing account settings and volumes are unchanged.

## 0.4.0-beta.1 — Two-factor authentication
- Optional per-account TOTP, verified enrollment and ten one-time recovery codes.
- Replay prevention, persistent five-attempt cooldown, second factor for password changes and reauthentication for security settings.
- No media engine or runtime dependency changes. Do not downgrade with TOTP enabled: older versions do not enforce it.

## 0.4.0-alpha.5 — Local activity history
- Retry refused HTTPS connections for the three pinned release downloads; keep TLS, bounded retries and mandatory SHA-256 verification.
- Bounded SQLite activity log: 30 days or 10,000 events, automatic schema migration.
- Owner sees all records; other users see only their own actions. Filter by action and result, with paginated history.
- Transactional account and privacy events; best-effort live playback, delegation, viewer and remote activity events. Ordinary remote activity is sampled, not a keystroke log. No media, IP addresses, passwords, tokens or raw requests in the history.
- No new runtime dependencies or changes to transport, audio or network rules.

## 0.4.0-alpha.4 — Temporary control and privacy
- Docker build retries transient APT failures with fresh signed indexes (three bounded attempts). A persistent failure still prevents publication.
- Session-bound, expiring ordinary-remote delegation between present permitted users; priority and special commands stay protected.
- Persistent owner-only private mode, invalidating every playback generation at both transitions.
- Scoped individual viewer management; per-playback authenticated HLS routes and explicit join vs renewal. Kicking one viewer does not revoke the account or interrupt the others.
- Same dependencies, LAN restrictions and account volume. Physical verification pending.

## 0.4.0-alpha.3 — Shared capture preview
- One scrcpy source shared by up to eight direct or HLS playback connections; independent bounded queues, codec/keyframe setup for late joins and slow viewer isolation.
- Per-viewer direct audio filtering; authenticated HLS leases with video-only mode and generation isolation. Existing accounts, priority, LAN restrictions and dependencies preserved.
- Viewer count and active-engine/profile adoption; stopping a viewer does not stop the rest. Physical multi-viewer/audio tests pending. Mixed engines and TV/web audio duplication remain unsupported.

## 0.4.0-alpha.2 — Cookie-authenticated local accounts preview
- Local accounts, roles, session cookies, priority control, permissions, revocation and account UI.

## 0.3.2 — Supply-chain hardening candidate
- Node 24 GitHub actions pinned by commit SHA; no persisted checkout credentials.
- Remove npm and Node build stage; official hls.js release archive verified before extracting the same-version bundle. OSV exact-version gate.
- Trivy official binary pinned by SHA-256; no action installer or shared cache. Preserve strict HIGH/CRITICAL gate; add secret scans. Static screenshot gallery, no npm-based generator in CI.
- No changes to the direct streaming engine or authentication. Candidate must pass CI before publishing.

## 0.3.1 — Interfaz adaptable y despertar
- Ancho fluido, escritorio con vídeo prioritario, móvil y orientación horizontal, modo Cine y fullscreen con salida explícita.
- Ajustar sin recorte por defecto, Rellenar opcional; preferencias locales de calidad, imagen, cine y despertar.
- Botón Wake separado de Power y despertar antes de iniciar (configurable). Perfil 1080p/60 inicial.
- Motor directo scrcpy, audio, autenticación, permisos y firewall sin cambios. Prueba API Wake y controles UI.

## 0.3.0 — Directo experimental
- Paquetes nativos scrcpy 4.1 sobre HTTPS streaming autenticado, WebCodecs H264 y AAC experimental en Brave/Chromium.
- Sin Matroska ni HLS en el motor directo; HLS opcional. Cola y tamaño de paquete acotados, túnel ADB local y captura exclusiva.
- Pruebas unitarias del framing v4.1; validación física y latencia pendientes.

## 0.2.5 — Desconexiones HTTPS durante HLS
- Gestiona EOF TLS, cierre de conexión y timeout durante cabeceras o cuerpo de respuestas, sin desactivar TLS ni ocultar otros errores SSL.
- Añade pruebas de regresión para clientes que cancelan la descarga. No implica que se haya resuelto la reproducción física ni AAC.

## 0.2.4 — Diagnóstico de streaming físico
- Selector de audio: automático (fallback sin audio), solo vídeo, AAC experimental.
- Fallback tras 18 s sin playlist inicial con AAC; watchdog de 60 s y backoff de reconexión.
- Prueba CI que requiere playlist antes de que termine el productor sintético a tiempo real.
- No se modifica la seguridad ni se declara resuelto el streaming AAC físico.

## 0.2.3 — HTTPS en LAN
- Acceso directo por IP LAN:8097 con TLS obligatorio y CA privada local; sin Tailscale/Funnel.
- Filtro de entrada por interfaz/subred y DNAT, protección del puerto en INPUT; aislamiento de salida intacto.
- Prueba CI con espera de disponibilidad de los servicios simulados y verificación de entrada LAN.

## 0.2.2 — Candidato instalable privado
- Runtime Ubuntu 24.04 LTS; las tres bases fijadas por digest observado en CI #5.
- FFmpeg oficial del sistema. Inventario de dependencias y reporte Trivy completo.
- Prueba de ADB con clave de solo lectura; filtro de entrada por reenvío al bridge dedicado.
- Paquete de instalación con imagen exacta, fuentes, revisión y SHA-256, generado solo si pasan los controles.
- No se declara versión estable: prueba física y revisión de binarios estáticos pendientes.

## 0.2.1 — Security hardening (experimental)
- Dedicated bridge and explicit nftables egress allowlist; deny new host connections, no shared proxy network.
- Systemd boot orchestration loads the firewall before starting the application; Docker restart policy disabled deliberately.
- Dedicated ADB key, read-only mounts, no automatic host path creation, loopback-only port, bounded request threads, auth throttling and bounded logs.
- Restrict FFmpeg input to Matroska and local file/pipe protocols; refresh base packages. Strict security gate remains mandatory.

## 0.2.0
- Nueva interfaz responsive inspirada en iOS: vídeo, mando, navegación fija, tema automático y áreas seguras.
- HLS nativo y reproductor hls.js local, perfiles de calidad, sesiones compartidas, identificador único por captura, watchdog y limpieza.
- API de mando con pulsación larga, validación estricta del origen y CSP sin scripts inline.
- Manifest PWA y service worker sin caché privada.
- Pruebas API y pipeline HLS sintético, documentación y CI de seguridad.
- Configuración de red local excluida del repositorio; SHIELD debe configurarse explícitamente.
