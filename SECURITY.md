# Seguridad y límites de confianza

Acceso previsto: red privada + HTTPS. Autenticación HTTP Basic con contraseña aleatoria larga protegida en archivo 0600, sin sesión web local ni Argon2id todavía; el navegador mantiene credenciales. No apto para Internet público. Requiere control de acceso VPN adicional. No se incorpora revocación por usuario, auditoría completa ni rate limiting global de autenticación; los comandos ADB se limitan a un comando concurrente y 120 ms entre ellos. Cambiar el archivo de contraseña y reiniciar revoca la contraseña anterior.

Se exige origen HTTPS configurado y cabecera de control para POST, sin CORS. CSP sin scripts en línea, no iframe, no caché. Los nombres de ficheros multimedia se validan, no se permite shell arbitrario y no se aceptan destinos ADB desde la interfaz. El destino configurado es IPv4 RFC1918. La red Docker no limita por sí sola todas las salidas; el administrador debe aplicar políticas externas si lo precisa. Se protege ADB mediante permisos y se recomienda clave exclusiva. No compartir grabaciones, claves ni logs sensibles. Health solo indica que responde HTTP, no la Shield.

Contenedor no root, sin capacidades, filesystem de solo lectura y RAM temporal. Docker socket no montado. No se incluyen credenciales reales. El software no implementa ninguna evasión DRM.

## Dependencias
- scrcpy 4.1, Apache-2.0: SHA-256 cotejada con doc/linux.md del tag oficial v4.1; el build comprueba hash antes de extraer.
- hls.js 1.6.19, Apache-2.0: distribución local desde npm, versión exacta; scripts de instalación desactivados. Sin CDN en runtime. Integridad npm según metadata del registro; falta lockfile independiente revisado.
- Debian trixie slim, Node 22 (solo build), Python stdlib, FFmpeg (LGPL/GPL según build), ADB (Apache-2.0): orígenes oficiales. Paquetes apt y bases Docker no fijados por digest. Build no bit-reproducible aún. Sin auditoría CVE completa. GitHub Actions usa etiquetas versionadas, no SHA de commits.
- Consultar resultados de CI y SBOM; no asumir que la ausencia de hallazgos garantiza seguridad.
