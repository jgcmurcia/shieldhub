# Instalación de Shield Hub 0.4.0 en una LAN con HTTPS

## Actualización

- **Desde beta.2**, detén el servicio y haz una copia privada del directorio `/srv/docker/shieldhub-live/accounts`. Conserva los montajes, la configuración, los certificados, las claves ADB y las reglas de red. Si el stack ya descarga directamente de GHCR, cambia la imagen a `ghcr.io/jgcmurcia/shieldhub:0.4.0`. Mantén el procedimiento de arranque con firewall.
- **Desde 0.3**, prepara también el directorio de cuentas indicado abajo y usa el montaje de lectura y escritura en `/state` del nuevo [Compose](../compose.yaml). El primer arranque crea al propietario `shield` usando el archivo de contraseña inicial. Posteriormente el acceso usa las cuentas de SQLite.
- Si necesitas volver a beta.2, detén el servicio antes de cambiar la etiqueta y conserva una copia del estado. No vuelvas a versiones sin soporte de doble factor si utilizas TOTP.

## Imagen y fuentes

Para el servicio systemd, utiliza el archivo Compose distribuido con la versión. Este arranca sin descargar imágenes. Prepara la etiqueta local antes de iniciarlo.

```bash
docker pull ghcr.io/jgcmurcia/shieldhub:0.4.0
docker tag ghcr.io/jgcmurcia/shieldhub:0.4.0 shieldhub:0.4.0
docker image inspect shieldhub:0.4.0 --format '{{index .Config.Labels "org.opencontainers.image.revision"}}'
```

Comprueba la revisión con el commit de [v0.4.0](https://github.com/jgcmurcia/shieldhub/releases/tag/v0.4.0). Descarga las fuentes de esa misma versión. También puedes usar el artefacto `shieldhub-docker-amd64` del CI de main mientras esté disponible. Comprueba `sha256sum -c SHA256SUMS` y `REVISION` antes de cargar `docker load -i shieldhub-image.tar.gz`. Verifica `IMAGE_ID` y la revisión OCI.

## Instalación nueva

Instala las fuentes en `/opt/shieldhub` como root, sin sobrescribir instalaciones existentes. Comprueba que el puerto está libre, que dispones de nftables y que no existe una instalación anterior con el mismo puente, tabla o contenedor.

Crea /srv/docker/shieldhub-live (700 root), adb/ (700 UID 10001), genera clave ADB independiente con adb keygen, instala ambas claves con UID/GID 10001 y modo 600. Contraseña aleatoria openssl rand -hex 32, archivo password modo 600 UID 10001. Crea /etc/shieldhub (700 root). No reutilizar claves.

Crea el directorio privado de cuentas antes de arrancar. Se monta en `/state` y debe permitir escritura al proceso.

```bash
sudo install -d -m 0700 -o 10001 -g 10001 /srv/docker/shieldhub-live/accounts
```

Configura /opt/shieldhub/.env (600 root): SHIELD=IP_PRIVADA:5555, LAN_IP=IP_DEL_SERVIDOR, PUBLIC_ORIGIN=https://IP_DEL_SERVIDOR:8097, HOST_PORT=8097. Usa IP fija/reserva DHCP. Determina interfaz física LAN y CIDR real con ip -4 addr e ip route; no adivinar.

Ejecuta sudo bash /opt/shieldhub/deploy/create-lan-tls.sh IP_DEL_SERVIDOR. Exporta SOLO /etc/shieldhub/ca/ca.crt a tu cliente e instala como CA de confianza tras verificar su huella SHA256. Nunca exportar ca.key ni server.key. En iOS habilita confianza completa de esa CA en Ajustes > General > Información > Ajustes de confianza de certificados. El certificado del servidor dura 365 días.

Genera reglas: python3 /opt/shieldhub/deploy/render_guard.py IP_SHIELD:5555 IP_DEL_SERVIDOR CIDR_LAN INTERFAZ_LAN 8097 | sudo tee /etc/shieldhub/guard.nft. chmod 600 y sudo nft -c -f /etc/shieldhub/guard.nft. No flush ruleset. Instala deploy/shieldhub.service en /etc/systemd/system/shieldhub.service (644 root), daemon-reload, systemctl start shieldhub. Nunca docker compose up directamente.

Comprueba nft list table inet shieldhub_guard, docker ps y logs. Abre https://IP_DEL_SERVIDOR:8097 desde la LAN con CA confiable, usuario shield y contraseña local. Acepta nueva clave RSA de Shield Hub en la Shield. Prueba vídeo y audio y el bloqueo de acceso a otros servicios. Solo entonces systemctl enable shieldhub.

No usar Tailscale Serve/Funnel ni NPM, ni abrir puertos en router. No cambiar restart Docker. Si las reglas se vacían, detener el servicio y volver a iniciarlo vía systemd. La protección depende de firewall y kernel. Para desinstalar: systemctl disable --now shieldhub, comprobar contenedor detenido, eliminar exclusivamente la tabla inet shieldhub_guard, quitar unidad, daemon-reload. Eliminar CA de confianza en clientes cuando deje de usarse. No borrar /srv/docker.
