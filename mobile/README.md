# App móvil de Aegis

Cliente Expo / React Native (TypeScript) para **iOS, Android y navegador**. Permite administrar conexiones PostgreSQL y proveedores Supabase, programar y solicitar copias de seguridad, consultar su historial y descargar los archivos. Se comunica únicamente con la API privada de una instancia de Aegis; no guarda contraseñas de PostgreSQL ni claves de cifrado del servidor.

## Qué hace

- **Conexión a una instancia**: configura la URL de la API mediante `EXPO_PUBLIC_API_URL` (o la pantalla *Conecta tu servidor*, incluido escaneo QR en iOS/Android) y verifica `/api/instance` (versión, compatibilidad e ID de instancia).
- **Cuenta y sesión**: inicio de sesión con usuario y contraseña, código TOTP cuando la cuenta lo requiere, renovación automática de tokens, perfil, cambio de contraseña y cierre de sesión.
- **Bases de datos**: alta de conexiones PostgreSQL (con prueba de conexión), importación de proyectos desde Supabase con PAT, edición de conexión y horario, archivado y reactivación.
- **Copias de seguridad**: copia manual desde cada tarjeta con seguimiento del trabajo, horarios automáticos por proyecto (presets cron o personalizado), estado actual de conexión a la base, historial y descarga en formato `.dump` (para restaurar) o `.sql` (para leer).
- **Migración heredada**: proyectos con ejecutor antiguo de Android (`runner: "device"`) pueden transferir su contraseña al servidor Aegis y borrarla del dispositivo.

## Requisitos

- Node.js y npm; Expo SDK 58 (ver `package.json`).
- Una instancia del backend de Aegis en ejecución y accesible desde el dispositivo.
- `EXPO_PUBLIC_API_URL` configurada en `mobile/.env` antes de iniciar Expo o compilar.

## Configuración y arranque

```sh
cd mobile
npm install
# Crea mobile/.env con EXPO_PUBLIC_API_URL (no se sube a Git)
npx expo start
npm run typecheck
```

Scripts disponibles: `npm start` (`expo start`), `npm run android`, `npm run ios`, `npm run typecheck` (`tsc --noEmit`). `eas.json` define un perfil `preview` con APK interno para Android.

`EXPO_PUBLIC_API_URL` debe apuntar a la API con el prefijo `/api`, por ejemplo:

| Entorno | URL |
|---|---|
| Navegador / simulador iOS en el mismo PC | `http://127.0.0.1:8080/api` |
| Emulador Android estándar | `http://10.0.2.2:8080/api` |
| Teléfono físico (recomendado: Tailscale) | `http://<IP de Tailscale>:8090/api` |
| Producción | `https://<dominio>/api` (HTTPS obligatorio) |

El valor se incluye al generar la app: después de cambiar `mobile/.env` hay que reiniciar `npx expo start` (y recompilar en producción). En compilaciones de producción `http://` se rechaza. Para probar desde un teléfono, ver las opciones de Tailscale, Tailscale Serve o Wi-Fi en [`docs/movil/README.md`](../docs/movil/README.md); el backend debe autorizar el origen de Expo Web en `CORS_ALLOWED_ORIGINS`.

## Estructura

```
mobile/
  app/                  rutas Expo Router (file-based)
    _layout.tsx         SafeAreaProvider, SessionProvider, FeedbackProvider y Stack
    index.tsx           redirige a /(tabs) si hay sesión o a /welcome
    welcome.tsx         bienvenida animada
    connect-server.tsx  verificación de URL / escaneo QR del servidor
    login.tsx           usuario, contraseña y código TOTP
    (tabs)/             Mis bases, Agregar y Mi cuenta
    projects/           alta, detalle/historial y edición de una base
    import/supabase.tsx importación desde Supabase
    profile.tsx, change-password.tsx, backup-settings.tsx
  components/           UI reutilizable (formularios, tarjetas, feedback, selectores)
  services/             acceso a la API y lógica de sesión/descargas
    api.ts              normalización de URL, verifyServer, cliente fetch y ApiError
    session.tsx         SessionProvider: restauración, refresco y cambio de servidor
    projects.ts         llamadas de proyectos, importación, trabajos e historial
    downloads.ts        descarga de copias (web y nativo) y compartir archivo
    storage.ts          expo-secure-store en nativo, localStorage en web
    deviceCredentials.ts, schedule.ts, format.ts, messages.ts, passwordRules.ts
  modules/              módulos nativos propios (autolinking)
  plugins/              with-loopback-api.js (configuración de red Android)
  theme.ts              paleta, espaciado y tipografía
  assets/               iconos, splash, imágenes de marca
  app.json, eas.json, tsconfig.json
```

## Cómo funciona

### Conexión y sesión

`SessionProvider` (`services/session.tsx`) se monta en la raíz. Al arrancar:

1. Borra las claves de sesión heredadas que no estaban ligadas a un servidor.
2. Recupera la instancia guardada (`server.active.v1`); si no existe, valida `EXPO_PUBLIC_API_URL` contra `/api/instance`.
3. Guarda las sesiones en un espacio de nombres derivado de `(apiBaseUrl, instanceId)`, usando `expo-secure-store` en iOS/Android y `localStorage` en web. Así cambiar de servidor no mezcla sesiones ni credenciales.
4. Comprueba que la identidad del servidor no cambió y renueva el access token con el refresh token almacenado.
5. Si la API configurada no responde, reintenta al volver a primer plano y cada 15 segundos sin pedir la URL al usuario.

`services/api.ts` centraliza las peticiones: normaliza la URL base, usa `Authorization: Bearer`, reintenta una vez tras un 401 refrescando tokens, aplica timeouts y expone `verifyExpectedServer` / `withVerifiedServer` para confirmar que no se envían datos a una instancia distinta de la verificada. En rutas delicadas (descargas, inicio de sesión) se verifica la instancia antes de llamar.

### Roles

El backend distingue `admin` y usuarios de solo consulta. Solo `admin` puede agregar o editar bases, iniciar copias, cambiar horarios e importar proyectos; los demás pueden consultar bases, historial y descargar copias. La app oculta o deshabilita esas acciones según `user.rol`.

### Flujo de una copia

La tarjeta de cada base (`components/ProjectCard.tsx`) consulta `/api/projects/{id}/connection` para mostrar el estado de conexión. Al pulsar **Hacer una copia ahora**, `startBackup` envía `POST /api/projects/{id}/backup-jobs` con un `Idempotency-Key` estable por proyecto y solicitud para no duplicar trabajos si se reintenta. El ID del trabajo queda guardado localmente y se sondea `GET /api/backups/jobs/{id}` cada 2,5 s hasta que termina; al completarse se recarga la lista y se notifica el resultado.

En el detalle de la base (`app/projects/[id].tsx`) se muestra el historial y cada copia exitosa permite elegir formato `.dump` o `.sql`: `services/downloads.ts` descarga con el token Bearer, muestra progreso y guarda el archivo en el navegador o abre el menú de compartir/guardar en iOS y Android.

## Seguridad

- El cliente no guarda `DATABASE_URL`, contraseñas de PostgreSQL ni PAT de Supabase, y no contiene claves de cifrado del servidor: esos secretos se envían a la API y se cifran allí.
- Solo se aceptan URLs `http:` en desarrollo; las compilaciones de producción exigen HTTPS con certificado válido.
- El plugin `plugins/with-loopback-api.js` permite tráfico sin TLS en Android únicamente hacia `localhost`, `127.0.0.1` y el host de `EXPO_PUBLIC_API_URL` en desarrollo; el resto queda bloqueado.
- Las sesiones se aíslan por servidor y usuario; cambiar de instancia cierra la sesión anterior y limpia las claves locales correspondientes.
- Ver más en [`docs/seguridad/README.md`](../docs/seguridad/README.md).

## Documentación relacionada

- [App Expo (conectividad, Tailscale, CORS)](../docs/movil/README.md)
- [API del backend](../docs/api/README.md)
- [Despliegue y configuración de la URL](../docs/despliegue/README.md)
- [Arquitectura general](../docs/arquitectura/README.md)
