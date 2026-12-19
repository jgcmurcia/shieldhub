<p align="center"><img src="docs/hero.svg" width="960" alt="Shield Hub — Your TV. Your network. Your rules."></p>

<p align="center">
  <a href="https://github.com/jgcmurcia/shieldhub/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/jgcmurcia/shieldhub?style=flat-square&color=a9ef72"></a>
  <a href="https://github.com/jgcmurcia/shieldhub/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/jgcmurcia/shieldhub/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/jgcmurcia/shieldhub?style=flat-square"></a>
  <img alt="Version" src="https://img.shields.io/badge/version-0.3.1-a9ef72?style=flat-square">
  <img alt="Platform" src="https://img.shields.io/badge/Docker-linux%2Famd64-2496ed?style=flat-square">
</p>

<p align="center"><a href="README.md">English</a> · <b>Español</b> · <a href="https://github.com/jgcmurcia/shieldhub/actions">Compilaciones</a> · <a href="SECURITY.md">Seguridad</a></p>

# Shield Hub

> **Rama de pruebas 0.4.0-beta.2** — El audio se queda en la TV por defecto. Puedes elegir Solo web con confirmación o probar TV + web en Android 13 o superior. Se conservan las cuentas, el doble factor, la cesión de mando, la captura compartida, el modo privado y el historial. Consulta [instalación y límites de la beta](docs/PREVIEW.md). Las instrucciones estables de abajo describen la serie 0.3.

**Tu televisión, tu red, tus reglas.** Centro de control privado para NVIDIA Shield TV desde el navegador. Visualiza y controla el dispositivo en tu red local, sin intermediarios multimedia externos ni cuenta en la nube obligatoria.

> **Versión actual 0.3.1 — pruebas privadas en LAN.** El modo directo se ha probado en hardware NVIDIA Shield con Brave y el perfil solicitado de 1080p/60. No se han medido formalmente latencia, FPS reales ni sincronización audiovisual. No exponer a Internet.

## Galería

Capturas generadas de la interfaz real con una escena de demostración sintética. No incluyen vídeo de una televisión privada ni credenciales.

<p align="center"><img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/desktop.png" alt="Desktop dashboard — synthetic demo" width="960"></p>
<p align="center"><img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/mobile.png" alt="Mobile portrait — synthetic demo" width="245"> <img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/landscape.png" alt="Mobile landscape — synthetic demo" width="500"></p>

**Candidato de seguridad 0.3.2:** elimina las instalaciones npm, fija acciones Node 24 y verifica archivos oficiales. Consulta [CI](https://github.com/jgcmurcia/shieldhub/actions) antes de actualizar. 0.3.1 sigue siendo el punto de restauración.

## Funciones

| Función | Tecnología |
|---|---|
| Directo de baja latencia | scrcpy 4.1, HTTPS y WebCodecs, sin Matroska ni HLS en modo directo |
| Sonido | AAC mediante WebCodecs y Web Audio (experimental) |
| Diseño adaptable | Escritorio, móvil, modo Cine y pantalla completa |
| Ajuste de imagen | Contain sin recorte y cover opcional |
| Mando | Navegación, multimedia, volumen, Power y Despertar |
| Calidad | Perfiles solicitados hasta 1080p/60 |
| Compatibilidad | HLS con FFmpeg y hls.js local |
| Privacidad | Sin telemetría propia ni grabaciones permanentes de vídeo |
| Despliegue | Docker amd64, TLS, ADB y firewall independiente |

## Arquitectura

<img src="docs/architecture.svg" alt="Arquitectura de red de Shield Hub" width="900">

## Instalación segura

Consulta primero [la guía de instalación](deploy/INSTALL.md). Se requiere Docker, nftables, systemd para el arranque endurecido, ADB en red y TLS local de confianza. La imagen auditada se publica en GHCR:

```bash
docker pull ghcr.io/jgcmurcia/shieldhub:0.3.1
```

También puedes utilizar [el artefacto exacto de CI](https://github.com/jgcmurcia/shieldhub/actions/runs/49629812883). No arranques el contenedor antes de preparar las claves, contraseña, certificado y firewall del host. El Compose incluido referencia la etiqueta local verificada; ajusta la referencia si usas GHCR.

## Roadmap

| Versión | Objetivo |
|---|---|
| 0.3.1 | Directo, interfaz adaptable y Wake — disponible |
| 0.4.0 | Usuarios, autenticación, sesiones y permisos — previsto |
| 0.4.1 | Arbitraje jerárquico del mando y delegación — previsto |
| 0.4.2 | Visualización simultánea con una única captura — previsto |
| 0.4.3 | TOTP, invitados temporales y Authentik — previsto |

Las funciones de roadmap no están disponibles todavía. Conservamos 0.3.1 como punto de restauración.

## Manual técnico

Centro de control privado para NVIDIA Shield. Motor directo experimental: protocolo scrcpy 4.1 por túnel ADB local, paquetes H264/AAC sobre HTTPS autenticado y WebCodecs en Brave/Chromium. HLS sigue disponible como alternativa. H.264 + AAC por scrcpy 4.1, remultiplexado a HLS mediante FFmpeg. Safari usa HLS nativo; Chromium y Firefox compatibles con MSE usan hls.js local. Sin servicios de terceros en tiempo de ejecución. No requiere recodificación de vídeo ni grabación persistente.

**Experimental: no apto para exposición pública.** Consulta SECURITY.md y TESTING.md.

### Instalación (Linux amd64, Ubuntu con systemd y Docker)

**No arrancar hasta que la ejecución CI del commit exacto esté verde y exista el artefacto shieldhub-docker-amd64.** No reconstruir una imagen distinta de la auditada para producción. La imagen base seleccionada es Ubuntu 24.04, fijada por digest. Esta versión es un candidato de prueba privada, no una versión estable. El artefacto temporal de GitHub contiene shieldhub-image.tar.gz, shieldhub-source.tar.gz, SHA256SUMS, REVISION, IMAGE_ID, SBOM y el informe Trivy. Cargar con docker load -i shieldhub-image.tar.gz y comprobar la etiqueta shieldhub:0.3.1 y la etiqueta OCI revision. GHCR publica automáticamente la imagen exacta después de CI verde; no usa latest.

La instalación endurecida se describe paso a paso en deploy/INSTALL.md. Se necesita nftables del host y un servicio systemd propio: no se modifica docker.service ni se vacía el firewall existente. El contenedor publica HTTPS únicamente en la IP LAN configurada y tiene reinicio Docker desactivado; systemd lo inicia después de aplicar su tabla nftables. No ejecutar docker compose up directamente ni compartir red con NPM. Acceso por IP privada con certificado local confiable; no requiere Tailscale, Funnel, NPM ni apertura de puertos.

Abre la URL HTTPS en Safari/Chrome. Usuario shield, contraseña en /srv/docker/shieldhub-live/password (consulta localmente con sudo cat, no la compartas). Pulsa **Ver en directo** y, si el navegador bloquea autoplay, pulsa play en el vídeo. Desde Safari: Compartir > Añadir a pantalla de inicio. No hay caché offline de páginas privadas.

### Funcionamiento

- Interfaz fluida adaptada a escritorio, móvil vertical y horizontal. Ajustar (contain) por defecto, sin recortar; Rellenar (cover) opcional. Modo Cine, pantalla completa nativa o alternativa dentro del navegador, y preferencias locales de imagen, calidad, cine y despertar automático. Calidad inicial 1080p/60 solicitada.
- Botón Despertar envía KEYCODE_WAKEUP 224 mediante la API autenticada existente; auto-wake configurable (activado inicialmente), con pausa de 700 ms antes de capturar si se acepta el comando. No desbloquea el dispositivo ni lo enciende si ADB deja de estar accesible. Power conserva su función.

- Directo: una sesión a la vez; sin Matroska, FFmpeg ni segmentación en esa ruta. HTTP streaming POST, no WebSocket ni WebRTC; conserva puerto y autenticación existentes. Audio WebCodecs AAC + Web Audio experimental, sin sincronización A/V garantizada; Android 11 debe estar despierto. No se ha medido latencia física. Si el navegador no ofrece VideoDecoder, selecciona HLS.

- Un proceso de captura compartido, iniciado bajo demanda; el cliente renueva su sesión cada 3 s. Cerrar pestaña o detener deja caducar la sesión (25 s); no se graba en disco. HLS usa segmentos temporales en RAM con nombres exclusivos por generación, evitando caché obsoleta. El FIFO MKV no es un archivo de grabación. Modo automático: si AAC no genera una lista HLS en 18 s se reintenta solo vídeo. Selecciona Solo vídeo para omitir el audio o AAC (prueba) para insistir en sonido. El límite de 60 s sin segmentos nuevos reinicia el motor; pantallas estáticas/codificadores pueden afectar ese límite. La interfaz informa si AAC se solicita, no garantiza que el dispositivo capture audio.
- Calidades 480p/25, 720p/30, 1080p/30 y 1080p/60: límites solicitados, no resolución/FPS garantizados. Intervalo de fotograma clave solicitado de 1 s; depende del codificador. La latencia HLS depende de GOP, búfer y navegador; no se ha medido en Shield.
- Mando ADB con lista cerrada y pulsación larga. Las teclas canal/volumen/encendido dependen de la app y del dispositivo; no se presupone que TiviMate las soporte todas. No se intenta sortear DRM.
- No WebRTC, Authentik, Remote v2 ni IPTV independiente aún. HLS no es equivalente a WebRTC en latencia.

### Diagnóstico

```bash
sudo journalctl -u shieldhub -n 150 --no-pager
docker compose exec shieldhub adb devices -l
docker compose exec shieldhub /opt/scrcpy/scrcpy --version
docker stats shieldhub-live
```

Si ADB aparece unauthorized, acepta el aviso en la Shield. Si no hay imagen/sonido, prueba primero pantalla de inicio y una app con contenido no protegido. No desactives DRM. Si el build falla en SHA, no desactives la verificación. Si el puerto está ocupado, cambia HOST_PORT y el proxy.

### Actualización, respaldo y rollback

Conserva una copia privada cifrada de /srv/docker/shieldhub-live y .env, y una copia de la versión anterior del código. No los incluyas en Git. Antes de actualizar, conserva la imagen auditada anterior, detén el servicio con systemctl stop shieldhub, revisa el nuevo commit y su artefacto CI y conserva las reglas. Para volver atrás usa solo una versión previamente auditada y compatible con el aislamiento. Para desinstalar: systemctl disable --now shieldhub; la retirada explícita de la tabla dedicada se documenta en deploy/INSTALL.md; borrar los datos persistentes es opcional y elimina la autorización/contraseña del contenedor. No revocar todas las claves de la Shield si hay otros clientes.

### Desarrollo

VERSION y CHANGELOG.md documentan el versionado semántico. Ejecuta python3 -m unittest discover -s tests -v y node --check web/app.js. El pipeline de GitHub Actions debe compilar, escanear y generar una SBOM antes de distribuir imágenes. Consulta las ejecuciones en la pestaña Actions. Ninguna prueba automatizada reemplaza las pruebas físicas.


## Licencias y créditos

MIT ([LICENSE](LICENSE)). Componentes de [scrcpy](https://github.com/Genymobile/scrcpy), ADB, [FFmpeg](https://ffmpeg.org/) y [hls.js](https://github.com/video-dev/hls.js) bajo sus respectivas licencias. Proyecto independiente, no afiliado a NVIDIA.

Si te resulta útil, puedes [dar una estrella al proyecto](https://github.com/jgcmurcia/shieldhub).
