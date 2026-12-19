# 0.4.0-beta.2 — destino del audio

**Experimental, solo LAN.** Actualizar desde alpha.2/alpha.3/alpha.4/alpha.5 conserva cuentas, sesiones y montajes; SQLite crea las tablas de privacidad, historial y doble factor que falten, sin borrar datos. Mantén TLS, ADB, contraseña y nftables. En una instalación nueva prepara el estado privado:

```bash
sudo install -d -m 0700 -o 10001 -g 10001 /srv/docker/shieldhub-live/accounts
```

Usa el montaje de compose.yaml y selecciona la etiqueta GHCR solo después de CI verde. En el primer arranque se crea el propietario `shield` a partir del fichero de contraseña existente; después se usa SQLite. HTTP Basic no está disponible. Conserva una copia privada del directorio accounts con el servicio detenido.

## Beta.2 — Destino del audio

La primera persona que inicia una captura elige dónde se escucha. La opción inicial es **Solo TV** aunque la sesión anterior utilizara audio web. La selección se aplica a Directo y HLS. No hace falta cambiar puertos, volúmenes o permisos para actualizar desde beta.1.

| Opción | TV | Navegador | Disponibilidad |
| --- | --- | --- | --- |
| Solo TV | Mantiene el sonido | Solo vídeo | Todas las versiones |
| Solo web | Se silencia mientras se captura | AAC si la aplicación y el navegador lo admiten | Android 11 o superior, con confirmación al iniciar la captura |
| TV + web | Mantiene el sonido | Intenta duplicar el audio de las aplicaciones compatibles | Android 13 o superior detectado, opción experimental |

La versión se lee por ADB en el dispositivo configurado. Si la consulta falla se oculta la duplicación y se vuelve a intentar. En Android 11 la Shield debe estar despierta y desbloqueada para capturar audio. [scrcpy 4.1](https://github.com/Genymobile/scrcpy/blob/v4.1/doc/audio.md#duplication) permite que las aplicaciones excluyan su audio de la duplicación. Si falla, Shield Hub nunca reintenta en Solo web por su cuenta.

**Si la TV se ha quedado muda**, detén las reproducciones web de todos los espectadores y vuelve a iniciar con Solo TV. Silenciar una pestaña conserva la captura. Si se ha cerrado una pestaña HLS sin detenerla, su permiso de reproducción puede tardar hasta 25 segundos en caducar.

Para unirse a un directo con sonido, elige Escuchar aquí o TV + web según la sesión. En Directo también puedes entrar con Sin audio aquí. HLS comparte los mismos segmentos entre espectadores y exige el mismo destino y el permiso de audio cuando corresponda. Ningún espectador nuevo puede cambiar el destino de una captura ya iniciada.

### Investigación independiente para Android 11

Una posible prueba futura consistiría en usar [AudioPlaybackCapture con MediaProjection](https://developer.android.com/media/platform/av-capture) desde una aplicación Android con permiso de grabación y consentimiento en pantalla. Sería necesario comprobar la compatibilidad con el firmware de la Shield, las restricciones de la aplicación de origen, la sincronización con el vídeo y el cierre al revocar el permiso. Esta beta no instala ninguna aplicación en Android ni promete sonido simultáneo en Android 11.

## Beta.1 — Doble factor

En Cuenta → Mi cuenta → Autenticación de doble factor, introduce tu contraseña y configura manualmente la clave Base32 en una aplicación TOTP (nombre Shield Hub, SHA-1, seis dígitos, 30 segundos). Confirma con el código actual. La preparación caduca a los cinco minutos y se vincula a la sesión que la inició. Guarda los diez códigos de recuperación (cada uno es de un solo uso, se muestran una vez). Si necesitas iniciar sesión inmediatamente, espera al siguiente código del autenticador.

Se requiere contraseña y TOTP o código de recuperación en los nuevos accesos y cambios de contraseña cuando 2FA está activado. Para renovar códigos o desactivar 2FA, se requiere reautenticación con contraseña y segundo factor. La activación, desactivación y renovación revocan las otras sesiones. Después de cinco intentos de segundo factor incorrectos, el usuario debe esperar cinco minutos; conserva el límite global de intentos. El reloj del servidor debe estar sincronizado. No hay restablecimiento de 2FA por otros usuarios ni servicio de recuperación externo. No se incluye generador QR: la configuración es manual.

El secreto TOTP se guarda en la base SQLite del volumen privado (no cifrado por la aplicación); los códigos de recuperación solo se guardan mediante hashes de códigos aleatorios de 128 bits. Protege las copias del volumen. La aplicación no registra secretos ni códigos en el historial. No uses versiones anteriores si hay 2FA activado: no conocen estas tablas y no exigirán el segundo factor. Haz copia de seguridad antes de actualizar.

## Alpha.5 — Historial local

Abre **Cuenta → Historial de actividad**. El propietario con permiso de seguridad ve registros de todas las cuentas, incluido el acceso fallido anónimo; cualquier otra cuenta (incluso un administrador) solo ve las acciones propias. Puedes filtrar por acción y resultado, actualizar y cargar páginas de 50 registros anteriores. El reloj se muestra en la zona horaria del navegador.

- Registra altas, accesos, salidas explícitas, cambios de contraseña y usuarios, revocaciones, modo privado, cesión/recuperación explícita de mando, inicio y fin de reproducciones web, expulsiones y uso general del mando (sin registrar teclas concretas).
- Inicios de reproducción indican autorización, no garantía de que se haya mostrado vídeo. Los finales pueden faltar tras apagado abrupto. No registra caducidad de cada sesión ni renovación de HLS, segmentos o presencia. Las acciones de mando y denegaciones repetidas se agrupan (máximo una por usuario, tipo y resultado por minuto); los accesos fallidos no identificados se limitan a uno cada cinco segundos y no guardan el nombre introducido.
- Hasta 30 días visibles y 10.000 eventos totales; limpieza al iniciar y al guardar eventos. Sin IP, contraseña, token, contenido de pantalla, audio, texto introducido ni solicitudes completas. Los registros de una cuenta incluyen nombres de destinatarios de acciones autorizadas.
- Los cambios de cuenta y privacidad se guardan en la misma transacción; los eventos del directo se intentan guardar sin interrumpir una limpieza o acción ya ejecutada si falla SQLite. Se muestra un aviso al propietario durante ese arranque. No es un registro forense inmutable; el administrador del servidor tiene acceso al fichero SQLite y a sus copias. Las copias anteriores pueden conservar datos más tiempo. Informa a quien usa el servicio de que existe este historial.

## Alpha.4 — Cuenta y permisos

- **Cesión del mando:** el controlador prioritario puede ceder las teclas normales a otro usuario presente que ya tenga permiso de mando (5, 15, 30 o 60 minutos). No cede encendido, despertar, calidad ni administración; no se gana ningún permiso nuevo. El cedente conserva las funciones especiales que ya posea; puede recuperar el mando, y el receptor también puede devolverlo. Caduca al concluir el plazo, al perder presencia la sesión cedente o todas las sesiones receptoras autorizadas originalmente, al revocar permisos/sesiones o aparecer un controlador prioritario distinto. Los nuevos inicios de sesión del receptor no heredan la cesión. Reiniciar cancela la cesión.
- **Modo privado:** solo el propietario con permiso de seguridad puede activarlo/desactivarlo. Bloquea vídeo, audio y mando web para todos los demás, incluso administradores. Se conserva tras reiniciar. En cada transición se cierran TODAS las reproducciones web (incluida la del propietario, que puede volver a iniciarla) y se invalida la generación para no reutilizar fotogramas/segmentos privados al reabrir el acceso. No cambia la reproducción física de la TV ni puede borrar contenido que ya haya llegado al navegador; una transferencia en curso puede terminar.
- **Espectadores:** el propietario/administrador con permiso de gestión puede ver y desconectar reproducciones de cuentas estrictamente inferiores. Cada cuenta puede gestionar sus propias reproducciones. El identificador de reproducción es opaco y no sustituye la cookie de sesión. El resto de espectadores continúa. Expulsar no revoca la cuenta: puede iniciar una nueva reproducción manualmente si conserva sus permisos. Las renovaciones HLS de una reproducción expulsada/caducada no crean una nueva; los segmentos HLS llevan el identificador de reproducción y exigen su sesión.
- Sin cambios en dependencias, red o audio simultáneo TV/web.

## Alpha.3 — captura compartida

Una captura por dispositivo y hasta 8 reproducciones simultáneas. Mismo motor para todos (Directo o HLS); los navegadores compatibles adoptan el motor activo. Para combinar navegadores que no soportan WebCodecs, inicia HLS primero. Cada espectador directo tiene una cola independiente acotada; el lento no corta la fuente. Las conexiones nuevas reciben configuración de códec y fotograma clave. No hay grabación permanente.

El directo filtra AAC en el servidor por permiso y modo de la conexión; HLS solo comparte segmentos con audio entre cuentas con permiso de audio. Un HLS iniciado sin audio excluye AAC del remux. La calidad se comparte y no puede modificarse mientras haya otros espectadores HLS; el directo requiere cerrar la captura para modificarla. La última desconexión directa libera scrcpy; los leases HLS caducan tras 25 segundos. Se verifica la sesión directa periódicamente y en cada lectura HLS.

## Prueba física recomendada

1. Abrir la cuenta del propietario y otro usuario en ventanas independientes. Iniciar vídeo sin audio si se está usando la TV. Confirmar que ambos ven la misma imagen, el contador muestra dos espectadores y los permisos de la alpha.3 siguen funcionando.
2. Como propietario, ceder mando durante 5 minutos desde Cuenta a un usuario conectado con permiso de mando. Confirmar que ese usuario maneja las teclas normales y no las funciones especiales. Recuperar el mando; comprobar que vuelve la prioridad. Repetir y cerrar la sesión receptora.
3. En Cuenta, expulsar únicamente al otro espectador. Su vídeo debe cerrarse; el resto debe seguir. Confirmar que su cuenta sigue activa y puede volver a iniciar vídeo manualmente.
4. Activar modo privado: todas las reproducciones web se detienen, el propietario puede reiniciar, los demás no ven ni controlan. Desactivarlo, comprobar que deben iniciar de nuevo. Repetir con HLS.
5. Reiniciar el contenedor en modo privado y comprobar que el modo sigue activo. Desactivarlo al acabar.
6. Abrir el historial como propietario y como invitado: comprobar las acciones y los filtros, confirmar que el invitado no ve acciones ajenas y que los inicios/fin de vídeo no se duplican al renovar HLS. Reiniciar y comprobar persistencia.
7. Verificar los dos motores, iPhone/Safari, consumo y latencia. Comprobar el audio simultáneo en hardware con Android 13 o superior y una aplicación que permita la captura.

Rollback a alpha.3: conserva los mismos datos, pero **alpha.3 desconoce el modo privado y la cesión**. No confíes en la privacidad al bajar de versión; detén/restringe el acceso si la necesitas. La serie 0.3 usa Basic auth.
