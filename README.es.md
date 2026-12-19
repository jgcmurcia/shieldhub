<p align="center"><img src="docs/hero.svg" width="960" alt="Shield Hub — Your TV. Your network. Your rules."></p>

<p align="center">
  <a href="https://github.com/jgcmurcia/shieldhub/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/jgcmurcia/shieldhub?style=flat-square&color=a9ef72"></a>
  <a href="https://github.com/jgcmurcia/shieldhub/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/jgcmurcia/shieldhub/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/jgcmurcia/shieldhub?style=flat-square"></a>
  <img alt="Version" src="https://img.shields.io/badge/version-0.4.0-a9ef72?style=flat-square">
  <img alt="Platform" src="https://img.shields.io/badge/Docker-linux%2Famd64-2496ed?style=flat-square">
</p>

<p align="center"><a href="README.md">English</a> · <b>Español</b> · <a href="https://github.com/jgcmurcia/shieldhub/actions">Compilaciones</a> · <a href="SECURITY.md">Seguridad</a></p>

# Shield Hub

**Tu televisión, tu red, tus reglas.** Centro de control privado para NVIDIA Shield TV desde el navegador. Visualiza y controla el dispositivo en tu red local, sin intermediarios multimedia externos ni cuenta en la nube obligatoria.

**[Shield Hub 0.4.0](https://github.com/jgcmurcia/shieldhub/releases/tag/v0.4.0)** incorpora cuentas locales, doble factor opcional y reproducción compartida a la versión estable. Úsalo en una red privada con HTTPS. No lo expongas a Internet.

## Galería

Capturas generadas de la interfaz real con una escena de demostración sintética. No incluyen vídeo de una televisión privada ni credenciales.

<p align="center"><img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/desktop.png" alt="Desktop dashboard — synthetic demo" width="960"></p>
<p align="center"><img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/mobile.png" alt="Mobile portrait — synthetic demo" width="245"> <img src="https://raw.githubusercontent.com/jgcmurcia/shieldhub/docs-screenshots/docs/screenshots/landscape.png" alt="Mobile landscape — synthetic demo" width="500"></p>

## Funciones

| Función | Tecnología |
|---|---|
| Directo de baja latencia | scrcpy 4.1, HTTPS y WebCodecs, sin Matroska ni HLS en modo directo |
| Sonido | Solo TV por defecto, Solo web con confirmación y TV + web experimental desde Android 13 si la aplicación lo permite |
| Reproducción compartida | Hasta ocho espectadores por captura, cesión temporal del mando y modo privado del propietario |
| Cuentas | Permisos, sesiones revocables, TOTP opcional, códigos de recuperación e historial de actividad |
| Diseño adaptable | Escritorio, móvil, modo Cine y pantalla completa |
| Ajuste de imagen | Contain sin recorte y cover opcional |
| Mando | Navegación, multimedia, volumen, Power y Despertar |
| Calidad | Perfiles solicitados hasta 1080p/60 |
| Compatibilidad | HLS con FFmpeg y hls.js local |
| Privacidad | Sin telemetría propia ni grabaciones permanentes de vídeo |
| Despliegue | Docker amd64, TLS, ADB y firewall independiente |

## Arquitectura

<img src="docs/architecture.svg" alt="Arquitectura de red de Shield Hub" width="900">

## Instalación y actualización

Lee la [guía de instalación](deploy/INSTALL.md) y el [modelo de seguridad](SECURITY.md). Prepara una clave ADB independiente, una contraseña inicial, un certificado TLS de confianza y el firewall del servidor. El [Compose incluido](compose.yaml) usa una etiqueta local con descarga automática desactivada.

```bash
docker pull ghcr.io/jgcmurcia/shieldhub:0.4.0
docker tag ghcr.io/jgcmurcia/shieldhub:0.4.0 shieldhub:0.4.0
```

- **Desde beta.2**, guarda una copia privada del directorio de cuentas con el servicio detenido. Conserva los montajes, las claves, los certificados y el firewall. En un stack de Portainer que ya descarga de GHCR basta con cambiar la imagen a `ghcr.io/jgcmurcia/shieldhub:0.4.0`.
- **Desde 0.3 o en una instalación nueva**, crea el directorio privado de cuentas y móntalo en `/state` con escritura. Debe pertenecer a UID y GID 10001 y tener modo 0700. Arranca mediante la unidad systemd que configura el firewall. La primera vez inicia sesión como `shield` con la contraseña inicial. Después se usa la base de datos local.
- **Si utilizas doble factor**, conserva los códigos de recuperación en un lugar seguro. Las versiones anteriores a beta.1 no comprueban TOTP.

## Uso en casa

El primer espectador elige el motor y el destino del sonido. Deja **Solo TV** para ver la imagen en el navegador mientras alguien ve la televisión. Para cambiar el destino, detén todas las reproducciones web. Si necesitas compatibilidad con navegadores sin WebCodecs, inicia HLS primero.

Consulta la [guía de uso](docs/PREVIEW.md) para configurar usuarios, ceder el mando, activar el modo privado o revisar el historial. El contenido protegido puede impedir la captura de vídeo o audio.

## Desarrollo

```bash
python3 -m unittest discover -s tests -v
node --check web/app.js
node --check web/direct.js
node --test tests/audio.test.js
```

[Cambios](CHANGELOG.md) · [Pruebas](TESTING.md) · [Incidencias](https://github.com/jgcmurcia/shieldhub/issues)

Shield Hub se distribuye bajo [licencia MIT](LICENSE). Utiliza scrcpy, ADB, FFmpeg y hls.js con sus licencias originales. Es un proyecto independiente de NVIDIA.
