# Shield Hub Live 0.2.0

Centro de control privado para NVIDIA Shield. H.264 + AAC por scrcpy 4.1, remultiplexado a HLS mediante FFmpeg. Safari usa HLS nativo; Chromium y Firefox compatibles con MSE usan hls.js local. Sin servicios de terceros en tiempo de ejecución. No requiere recodificación de vídeo ni grabación persistente.

**Experimental: no apto para exposición pública.** Consulta SECURITY.md y TESTING.md.

## Instalación (Linux amd64)

Clona este repositorio y comprueba que la Shield está autorizada mediante adb devices -l. Usa una carpeta nueva si tienes una versión anterior.

```bash
git clone https://github.com/jgcmurcia/shieldhub.git
cd shieldhub
sudo install -d -m 700 -o 10001 -g 10001 /srv/docker/shieldhub-live/adb
sudo test -e /srv/docker/shieldhub-live/adb/adbkey || sudo install -m 600 -o 10001 -g 10001 ~/.android/adbkey /srv/docker/shieldhub-live/adb/adbkey
sudo test -e /srv/docker/shieldhub-live/adb/adbkey.pub || sudo install -m 600 -o 10001 -g 10001 ~/.android/adbkey.pub /srv/docker/shieldhub-live/adb/adbkey.pub
sudo sh -c 'umask 077; test -s /srv/docker/shieldhub-live/password || openssl rand -hex 32 > /srv/docker/shieldhub-live/password'
sudo chown 10001:10001 /srv/docker/shieldhub-live/password
cp .env.example .env
```

Preferir una clave ADB independiente para aislamiento; reutilizar la clave del host da al contenedor sus permisos. Nunca publiques estos archivos.

Edita .env: SHIELD es la IP privada y puerto ADB de tu dispositivo; PUBLIC_ORIGIN debe coincidir exactamente con la URL HTTPS (sin ruta). El puerto por defecto es 8097 y solo se publica en loopback.

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs -f
```

Si existiera un contenedor anterior llamado shieldhub-live, detén y retira **solo ese contenedor** con el compose anterior antes de arrancar la nueva versión. No modifiques otros servicios.

Acceso privado HTTPS: revisa tailscale serve status antes de usar sudo tailscale serve --bg 8097 para evitar conflictos. Requiere HTTPS habilitado en tu tailnet y acceso autorizado. Alternativamente, en Nginx Proxy Manager conectado a una red Docker compartida, añade el servicio Shield Hub a dicha red y configura el upstream shieldhub:8097 (HTTP interno), HTTPS al cliente y sin caché para /media/. No publiques el puerto sin TLS. Si NPM corre en un contenedor, 127.0.0.1 dentro de NPM no es el host. No hace falta abrir ADB a Internet.

Abre la URL HTTPS en Safari/Chrome. Usuario shield, contraseña en /srv/docker/shieldhub-live/password (consulta localmente con sudo cat, no la compartas). Pulsa **Ver en directo** y, si el navegador bloquea autoplay, pulsa play en el vídeo. Desde Safari: Compartir > Añadir a pantalla de inicio. No hay caché offline de páginas privadas.

## Funcionamiento

- Un proceso de captura compartido, iniciado bajo demanda; el cliente renueva su sesión cada 3 s. Cerrar pestaña o detener deja caducar la sesión (25 s); no se graba en disco. HLS usa segmentos temporales en RAM con nombres exclusivos por generación, evitando caché obsoleta. El FIFO MKV no es un archivo de grabación. El límite de 35 s sin segmentos reinicia el motor; pantallas estáticas/codificadores pueden afectar ese límite.
- Calidades 480p/25, 720p/30, 1080p/30 y 1080p/60: límites solicitados, no resolución/FPS garantizados. Intervalo de fotograma clave solicitado de 1 s; depende del codificador. La latencia HLS depende de GOP, búfer y navegador; no se ha medido en Shield.
- Mando ADB con lista cerrada y pulsación larga. Las teclas canal/volumen/encendido dependen de la app y del dispositivo; no se presupone que TiviMate las soporte todas. No se intenta sortear DRM.
- No WebRTC, Authentik, Remote v2 ni IPTV independiente aún. HLS no es equivalente a WebRTC en latencia.

## Diagnóstico

```bash
docker compose logs --tail 150
docker compose exec shieldhub adb devices -l
docker compose exec shieldhub /opt/scrcpy/scrcpy --version
docker stats shieldhub-live
```

Si ADB aparece unauthorized, acepta el aviso en la Shield. Si no hay imagen/sonido, prueba primero pantalla de inicio y una app con contenido no protegido. No desactives DRM. Si el build falla en SHA, no desactives la verificación. Si el puerto está ocupado, cambia HOST_PORT y el proxy.

## Actualización, respaldo y rollback

Conserva una copia privada cifrada de /srv/docker/shieldhub-live y .env, y una copia de la versión anterior del código. No los incluyas en Git. Antes de actualizar, construye la nueva imagen, conserva la anterior y revisa cambios. Para volver atrás, detén la nueva versión y usa la carpeta/imagen anterior con los mismos datos, respetando su configuración. Para desinstalar: docker compose down; borrar los datos persistentes es opcional y elimina la autorización/contraseña del contenedor. No revocar todas las claves de la Shield si hay otros clientes.

## Desarrollo

VERSION y CHANGELOG.md documentan el versionado semántico. Ejecuta python3 -m unittest discover -s tests -v y node --check web/app.js. El pipeline de GitHub Actions debe compilar, escanear y generar una SBOM antes de distribuir imágenes. Consulta las ejecuciones en la pestaña Actions. Ninguna prueba automatizada reemplaza las pruebas físicas.
