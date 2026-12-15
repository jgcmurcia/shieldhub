# Instalación 0.3.1 — LAN HTTPS

Solo si CI del commit exacto está verde y existe el artefacto shieldhub-docker-amd64. Descarga y extrae el ZIP. Ejecuta sha256sum -c SHA256SUMS, comprueba REVISION con el commit CI y docker load -i shieldhub-image.tar.gz. Verifica docker image inspect shieldhub:0.3.1, etiqueta OCI revision e IMAGE_ID. No reconstruir. Extrae shieldhub-source.tar.gz a /opt/shieldhub como root, sin sobrescribir instalaciones existentes. Comprueba puerto libre, nft disponible y que no existe br-shieldhub/tabla shieldhub_guard/contenedor previo.

Crea /srv/docker/shieldhub-live (700 root), adb/ (700 UID 10001), genera clave ADB independiente con adb keygen, instala ambas claves con UID/GID 10001 y modo 600. Contraseña aleatoria openssl rand -hex 32, archivo password modo 600 UID 10001. Crea /etc/shieldhub (700 root). No reutilizar claves.

Configura /opt/shieldhub/.env (600 root): SHIELD=IP_PRIVADA:5555, LAN_IP=IP_DEL_SERVIDOR, PUBLIC_ORIGIN=https://IP_DEL_SERVIDOR:8097, HOST_PORT=8097. Usa IP fija/reserva DHCP. Determina interfaz física LAN y CIDR real con ip -4 addr e ip route; no adivinar.

Ejecuta sudo bash /opt/shieldhub/deploy/create-lan-tls.sh IP_DEL_SERVIDOR. Exporta SOLO /etc/shieldhub/ca/ca.crt a tu cliente e instala como CA de confianza tras verificar su huella SHA256. Nunca exportar ca.key ni server.key. En iOS habilita confianza completa de esa CA en Ajustes > General > Información > Ajustes de confianza de certificados. El certificado del servidor dura 365 días.

Genera reglas: python3 /opt/shieldhub/deploy/render_guard.py IP_SHIELD:5555 IP_DEL_SERVIDOR CIDR_LAN INTERFAZ_LAN 8097 | sudo tee /etc/shieldhub/guard.nft. chmod 600 y sudo nft -c -f /etc/shieldhub/guard.nft. No flush ruleset. Instala deploy/shieldhub.service en /etc/systemd/system/shieldhub.service (644 root), daemon-reload, systemctl start shieldhub. Nunca docker compose up directamente.

Comprueba nft list table inet shieldhub_guard, docker ps y logs. Abre https://IP_DEL_SERVIDOR:8097 desde la LAN con CA confiable, usuario shield y contraseña local. Acepta nueva clave RSA de Shield Hub en la Shield. Prueba vídeo y audio y el bloqueo de acceso a otros servicios. Solo entonces systemctl enable shieldhub.

No usar Tailscale Serve/Funnel ni NPM, ni abrir puertos en router. No cambiar restart Docker. Si las reglas se vacían, detener el servicio y volver a iniciarlo vía systemd. La protección depende de firewall y kernel. Para desinstalar: systemctl disable --now shieldhub, comprobar contenedor detenido, eliminar exclusivamente la tabla inet shieldhub_guard, quitar unidad, daemon-reload. Eliminar CA de confianza en clientes cuando deje de usarse. No borrar /srv/docker.

Para actualizar el Stack existente, conservar claves, certificados y firewall, revisar CI/registro y cambiar solo la etiqueta de imagen GHCR a 0.3.1. No recrear archivos secretos ni cambiar política restart. No iniciar con el firewall ausente.
