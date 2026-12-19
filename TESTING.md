# Validación de Shield Hub 0.4.0

El candidato estable conserva los motores de beta.2. Ejecuta `python3 -m unittest discover -s tests -v` y `node --test tests/audio.test.js`. La prueba de versión compara el panel y Compose con `VERSION`. El CI de main construye y comprueba la imagen, verifica el aislamiento y publica en GHCR solo si supera sus controles.

La prueba física de esta compilación en Brave con una Shield sigue pendiente. Consulta la [lista de comprobaciones](docs/PREVIEW.md#prueba-física-recomendada) y los casos de audio al final de este documento. Los resultados históricos siguientes corresponden a sus versiones respectivas.

## Validación 0.2.0

En el paquete previo se ejecutó python -m unittest discover -s tests -v: 8 pruebas OK. Incluye servidor HTTP real en loopback (auth, CSRF, validación de entradas, sesiones, lista de comandos; ADB simulado) y FIFO Matroska -> HLS real con FFmpeg, fuente sintética H.264/AAC y comprobación con ffprobe. node --check web/app.js y node --check web/sw.js: OK. El repositorio debe volver a ejecutar estas pruebas; el test FFmpeg no valida que scrcpy pueda escribir a FIFO en la Shield.

Pendiente: construir imagen y escanear, verificar ADB y streaming sobre Shield, comprobar audio y vídeo en Safari, Chrome y PWA, medir latencia/consumo, cambiar calidad, probar desconexión y cierre automático. No asumir que una prueba sintética acredita DRM o captura física.

Inspección visual previa: renderizado estático del HTML/CSS real en Chromium a 393 y 1280 px, sin desbordamiento horizontal. La navegación del navegador al servidor local fue bloqueada por la política del entorno; no se ha verificado el comportamiento JS en navegador ni Safari.

## 0.2.1
Se añaden pruebas de limitación de autenticación y renderizado de reglas; CI incluye prueba de red real aislada en runner Linux. No se consideran superadas hasta observar el resultado del commit. El host del usuario no se ha modificado.

## Experimental minimal runtime
CI now tests the actual container remux binary with a synthetic MKV over FIFO and verifies H.264/AAC via ffprobe on the runner. Results are pending until the candidate CI completes. This still does not validate physical Shield capture.

## 0.2.2
CI #5 confirmó Ubuntu 24.04/26.04: compilación, 11 pruebas Python, remux real sintético, red y escáner HIGH/CRITICAL correctos. La nueva versión fija las bases y añade prueba de daemon ADB con clave de solo lectura y empaquetado. No se declaran superadas las nuevas pruebas hasta verificar su ejecución. No hay prueba física de Shield, Safari ni latencia todavía.

## 0.2.3
La ejecución #6 pasó build, ADB con clave de solo lectura y remux, pero el test de red falló por ConnectionRefusedError en el destino de prueba; se añade espera explícita a ambos servidores simulados. CI comprueba HTTPS con certificado confiable y acceso LAN al puerto publicado. Resultados pendientes. Prueba física pendiente.

## 0.2.4
Prueba física del usuario: H264 1280x720 válido, FIFO sin audio generó dos segmentos a los 10 s; FIFO con AAC LC 48 kHz estéreo no generó segmentos durante los primeros 15 s, solo uno al finalizar. Causa exacta de segmentación/intercalado sin confirmar (la pantalla puede haber cambiado menos durante la segunda prueba). Fallback y selector de modo no son una corrección definitiva de AAC. Se añade prueba sintética a tiempo real antes de EOF. Validación física y CI pendientes.

## 0.3.0 experimental
Directo: fixtures de framing de scrcpy 4.1 (incluido session metadata), audio, vídeo, límites y comandos. Pruebas físicas pendientes: Brave de escritorio y móvil con certificado confiable, H264, AAC y sincronía, latencia, desconexión, pantalla estática, retorno HLS. No se garantiza soporte WebCodecs en Brave iOS ni audio AAC en todos los sistemas.

## 0.3.1
Prueba automatizada del comando Wake 224 y controles HTML. Pruebas visuales pendientes en Brave escritorio, móvil vertical/horizontal y pantalla completa. Confirmar despertar desde reposo real, conservación de preferencias y ausencia de regresiones en directo 1080p/60. El comando Wake requiere ADB accesible y no confirma por sí solo el estado de pantalla.

## 0.4.0-alpha.3
Pruebas automatizadas de fan-out con fuente simulada, configuración y keyframe para nuevas conexiones, aislamiento de espectadores lentos, límites, filtrado AAC, control de acceso a segmentos, expiración/stop de leases, revocación durante directo, exclusión de motores y limpieza al salir el último. Remux sintético FFmpeg verifica que el modo sin audio excluye AAC incluso con fuente audiovisual. Pendiente CI de imagen, prueba física con varios navegadores y medición de rendimiento.

## 0.4.0-alpha.4
Pruebas HTTP con ADB simulado de cesión, expiración, prioridad, revocación, heartbeat, sesiones nuevas, recuperación y separación de funciones especiales; modo privado persistente, transición de generaciones HLS, bloqueo de administradores, limpieza de directo y expulsión individual con otros espectadores activos. Comprobar playlists con segmentos relativos a las URLs por reproducción. Pendientes CI y pruebas físicas.

Validación local alpha.4: pruebas unittest (incluido FFmpeg sintético) y migración de SQLite y sintaxis de los cinco JavaScript correcta. Se intentó un smoke test Chromium de la nueva interfaz, pero el ejecutable del navegador no está instalado en este entorno; no se declara válida la interacción visual real.

Alpha.4 CI #30: Python/JS passed; Docker build failed downloading four Ubuntu Python 3.12 packages with HTTP 404. Added bounded fresh-index APT retry for both image stages. Mock tests verify recovery, three-attempt failure, and refusal to continue after index update failure. The exact image still requires full CI and the unchanged security gate.

## 0.4.0-alpha.5

Pruebas del historial: migración sin pérdida de cuentas ni sesiones, acceso según rol, filtros y paginación, límites de tiempo y filas, anonimización de fallos de acceso, transacciones de cuenta, ciclo de reproducción HLS y directo, y ausencia de renovaciones duplicadas. Prueba física: véase [PREVIEW.md](docs/PREVIEW.md).

## 0.4.0-beta.1

Validar vectores RFC 6238, caducidad de enrolamiento, revocación, replay, recuperación concurrente de un uso, bloqueo persistente, cambios de contraseña, HTTP 428 sin cookie, acceso no autenticado y controles de origen. En dispositivo real activar TOTP con una cuenta secundaria, guardar códigos, probar login, recuperación y desactivación.

## 0.4.0-beta.2

Ejecutar `python3 -m unittest discover -s tests -v` y `node --test tests/audio.test.js`. Las pruebas simulan la detección de Android, comprueban los argumentos de scrcpy en ambos motores y verifican los permisos y la confirmación al iniciar una captura.

Prueba física pendiente en Directo y HLS con contenido que permita capturas.

1. Reproducir un vídeo con sonido en la TV. Abrir la web, dejar Solo TV e iniciar el directo. Verificar que la TV sigue sonando y la web solo muestra vídeo.
2. Detener, elegir Solo web y cancelar el aviso. La selección debe volver a Solo TV y no debe empezar la captura. Repetir y aceptar cuando se pueda silenciar la tele. Comprobar AAC, un segundo espectador y el retorno del sonido al cerrar la última sesión.
3. En Android 11 o 12 comprobar que no se ofrece TV + web. En Android 13 o superior probar TV + web con una aplicación compatible y otra que excluya su audio. Verificar que en ninguno de los casos se activa Solo web automáticamente.
