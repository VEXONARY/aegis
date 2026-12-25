# App Expo

`mobile/` contiene el cliente Expo/React Native para iOS, Android y navegador. El cliente se conecta a la API privada mediante `EXPO_PUBLIC_API_URL`; las sesiones usan almacenamiento seguro nativo y el adaptador compatible de Expo cuando corre en navegador.

## Desarrollo

```sh
cd mobile
npm install
npx expo start
npm run typecheck
```

Configura `EXPO_PUBLIC_API_URL` en `mobile/.env` con la URL base de la API, incluido `/api` (por ejemplo, `http://127.0.0.1:8080/api` para navegador y simulador iOS en la misma computadora). En el emulador Android estándar, usa `http://10.0.2.2:8080/api` para acceder al host. El backend de `docker-compose.yml` publica el puerto por defecto solo en `127.0.0.1`, así que un teléfono físico no puede usar esa dirección. El archivo `.env` no va a Git y el usuario de la app no escribe esta URL al iniciar sesión.

Si la API configurada no responde al abrir la app, Aegis vuelve a intentar la conexión al regresar a primer plano y cada 15 segundos. El login aparece sin pedir una URL y se habilita cuando la instancia está disponible.

Para probar desde un teléfono hay dos opciones. La recomendada es **Tailscale**: copia `docker-compose.override.example.yml` como `docker-compose.override.yml` (no se sube a Git) con la IP de Tailscale del PC (`tailscale ip -4`), ejecuta `docker compose up -d` y pon `EXPO_PUBLIC_API_URL=http://<IP de Tailscale>:8090/api` en `mobile/.env`. La API sigue escuchando en `127.0.0.1` y además en esa IP: solo llegan tus dispositivos de la tailnet, también fuera de casa, y el tráfico va cifrado por Tailscale. Si Tailscale no está conectado cuando arranca Docker, el contenedor no arranca: conéctalo y repite `docker compose up -d`.

La otra opción es la red Wi-Fi: en el `.env` de la raíz pon `API_BIND_ADDRESS` igual a la IP local del PC (por ejemplo `192.168.0.114`; cambia si el router asigna otra) y, si el 8080 está ocupado, `API_PORT=8090`. Reinicia el contenedor con `docker compose up -d` y usa `EXPO_PUBLIC_API_URL=http://<IP local>:8090/api`. La API queda accesible para cualquier equipo de esa red y sin cifrado TLS: úsalo solo en una red de confianza. El cortafuegos de Windows debe permitir conexiones entrantes a Docker en el perfil de red activo.

Después de cambiar `mobile/.env` hay que reiniciar `npx expo start`: la dirección se fija al generar la app. Si falta, la app lo dice en lugar de pedir que revises la conexión.

Otra opción privada es publicar el puerto local mediante Tailscale Serve (`tailscale serve --bg 8080`) y usar en `EXPO_PUBLIC_API_URL` `https://<nombre-dispositivo>.<tailnet>.ts.net/api`. Tanto el servidor como el teléfono deben estar conectados a la misma tailnet. Después de cambiar el archivo, vuelve a iniciar Expo para que cargue la URL. Una compilación de producción necesita volver a generarse para incluir la nueva configuración.

En navegador, el backend debe autorizar el origen desde el que se sirve Expo Web mediante `CORS_ALLOWED_ORIGINS` en `backend/.env`. Los valores predeterminados permiten los orígenes locales `http://localhost:8081` y `http://127.0.0.1:8081`; agrega el origen exacto si ejecutas Expo en otro host o puerto. Las llamadas nativas de iOS y Android no aplican las restricciones CORS del navegador.

Al abrir la app sin sesión (o al cerrar sesión) aparece una bienvenida en la que se construye el logo de Aegis y, debajo, los botones «Iniciar sesión» y «Crear cuenta»; tocar la pantalla salta la animación, que solo se ve una vez por arranque. Con sesión, la app va directo a tus bases.

La app permite registrar una cuenta personal con usuario, correo y contraseña (al salir del campo de usuario o de correo avisa si ya está en uso, y la contraseña muestra sus requisitos: 12 caracteres, minúscula, mayúscula, número y carácter especial); confirmar el correo con el código de 6 números que llega por correo (con opción de pedir otro); iniciar sesión con nombre de usuario y contraseña; recuperar el acceso con «¿Olvidaste tu contraseña?», que envía un código al correo; desde «Mi cuenta» se puede editar el nombre de usuario en el perfil, cambiar la contraseña desde «Seguridad» (requiere la actual y luego volver a iniciar sesión) y consultar los horarios de backup en «Copias automáticas», por base; (las pantallas de acceso muestran el logo arriba y el formulario en una hoja inferior; los códigos de 6 números se escriben en casillas y se envían solos al completarse, también al pegarlos); administrar conexiones PostgreSQL propias, importar recursos de Supabase, iniciar backups, consultar historial y descargar archivos.

Las credenciales PostgreSQL se envían al backend por TLS y se cifran en servidor. El cliente no contiene `DATABASE_URL` ni claves de cifrado del backend.
