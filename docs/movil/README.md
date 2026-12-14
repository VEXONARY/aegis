# App Expo

`mobile/` contiene el cliente Expo/React Native para iOS, Android y navegador. El cliente se conecta a la API privada mediante `EXPO_PUBLIC_API_URL`; las sesiones usan almacenamiento seguro nativo y el adaptador compatible de Expo cuando corre en navegador.

## Desarrollo

```sh
cd mobile
npm install
npx expo start
npm run typecheck
```

Configura `EXPO_PUBLIC_API_URL` en `mobile/.env` con la URL base de la API, incluido `/api` (por ejemplo, `http://127.0.0.1:8080/api` para navegador y simulador iOS en la misma computadora). En el emulador Android estándar, usa `http://10.0.2.2:8080/api` para acceder al host. El backend de `docker-compose.yml` publica el puerto solo en `127.0.0.1`; por eso un teléfono físico no puede usar esa dirección ni acceder directamente por la LAN. Una opción privada es publicar el puerto local mediante Tailscale Serve (`tailscale serve --bg 8080`) y usar en `EXPO_PUBLIC_API_URL` `https://<nombre-dispositivo>.<tailnet>.ts.net/api`. Tanto el servidor como el teléfono deben estar conectados a la misma tailnet. Después de cambiar el archivo, vuelve a iniciar Expo para que cargue la URL.

En navegador, el backend debe autorizar el origen desde el que se sirve Expo Web mediante `CORS_ALLOWED_ORIGINS` en `backend/.env`. Los valores predeterminados permiten los orígenes locales `http://localhost:8081` y `http://127.0.0.1:8081`; agrega el origen exacto si ejecutas Expo en otro host o puerto. Las llamadas nativas de iOS y Android no aplican las restricciones CORS del navegador.

La app permite registrar una cuenta personal, iniciar sesión, administrar conexiones PostgreSQL propias, importar recursos de Supabase, iniciar backups, consultar historial y descargar archivos.

Las credenciales PostgreSQL se envían al backend por TLS y se cifran en servidor. El cliente no contiene `DATABASE_URL` ni claves de cifrado del backend.
