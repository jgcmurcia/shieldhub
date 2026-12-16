# 0.4.0-alpha.4 — control temporal, modo privado y espectadores

**Experimental, solo LAN.** Actualizar desde alpha.2/alpha.3 conserva cuentas, sesiones y montajes; SQLite crea una pequeña tabla de privacidad automáticamente, sin borrar datos. Mantén TLS, ADB, contraseña y nftables. En una instalación nueva prepara el estado privado:

```bash
sudo install -d -m 0700 -o 10001 -g 10001 /srv/docker/shieldhub-live/accounts
```

Usa el montaje de compose.yaml y selecciona la etiqueta GHCR solo después de CI verde. En el primer arranque se crea el propietario `shield` a partir del fichero de contraseña existente; después se usa SQLite. HTTP Basic no está disponible. Conserva una copia privada del directorio accounts con el servicio detenido.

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
6. Verificar los dos motores, iPhone/Safari, consumo y latencia. No se ha medido el rendimiento físico multiusuario y el audio simultáneo TV/web continúa pendiente.

Rollback a alpha.3: conserva los mismos datos, pero **alpha.3 desconoce el modo privado y la cesión**. No confíes en la privacidad al bajar de versión; detén/restringe el acceso si la necesitas. La serie 0.3 usa Basic auth.
