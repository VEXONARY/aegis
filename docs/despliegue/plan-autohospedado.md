# Plan de migración a Aegis autohospedado

**Estado en curso.** La fase 1 está implementada y tiene pruebas automatizadas. La fase 2 pasó la instalación de dos clones limpios, alta local de administradores, aislamiento de sesiones, readiness y persistencia del modo de mantenimiento al reiniciar. La fase 3 ya implementa conexión dinámica a instancias, validación de identidad, aislamiento local por servidor y transferencia sin redirecciones. Faltan las pruebas del APK en un Android físico y la matriz de cambio entre servidores. La recuperación de copias históricas de la instalación piloto sigue pendiente, por lo que esa instancia aún no se debe actualizar.

## Objetivo y alcance

Cada persona o equipo podrá clonar una versión publicada, levantar su propia instancia y vincular la misma app móvil a su servidor. Cada instalación controla sus cuentas, claves, catálogo PostgreSQL, destinos autorizados y archivos de copia. Quien mantiene el repositorio distribuye el software y las actualizaciones. El operador de cada instancia administra su disponibilidad y recuperación.

La primera versión cubrirá una instancia activa por cliente, un administrador local inicial y los dos ejecutores existentes. El servidor de la instancia podrá programar copias aunque el teléfono esté apagado. Android podrá iniciar copias manuales desde redes que solo alcance el teléfono. La app seguirá necesitando su API para autenticarse, consultar el historial y guardar la copia. El funcionamiento completamente desconectado queda fuera de esta entrega.

## Cómo elegir dónde ejecutar la copia

| Dónde se alcanza PostgreSQL | Ejecutor | Ruta y condiciones |
|---|---|---|
| Mismo equipo que Aegis | Servidor propio | Desde Compose, usar el nombre del servicio o una ruta privada comprobada al host. El loopback del contenedor apunta al contenedor. |
| LAN de la instancia | Servidor propio | Autorizar el destino y puerto concretos. Comprobar desde el contenedor la ruta, el cortafuegos y los permisos de PostgreSQL. |
| Tailscale de la instancia | Servidor propio | Dar acceso al ejecutor solo a los equipos y puertos necesarios. Probar resolución y ruta desde el contenedor. |
| LAN o Tailscale accesible solo desde el móvil | Este Android | El móvil necesita llegar tanto a PostgreSQL como a la API propia. La contraseña permanece en el teléfono. |
| Proveedor público | Servidor propio | Autorizar el destino, usar una cuenta con permisos de respaldo y verificar el certificado y el nombre del servidor. |

Para las copias programadas, instalar Aegis en un equipo que permanezca encendido y tenga acceso a las bases. Si ninguna máquina reúne ambas condiciones, evaluar después un agente local que se conecte hacia la instancia. El agente no es requisito del piloto.

## Fase 0 · Proteger la instalación actual

Antes del ensayo, ejecutar [`scripts/migration-preflight.sh`](../../scripts/migration-preflight.sh). El chequeo valida el estado del repositorio, exclusiones de Git, configuración de Compose y salud del backend. No lee ni imprime valores de configuración. El script deja explícitos como pendientes la instantánea coherente y el ensayo de restauración, que requieren control operativo del catálogo y sus claves.

- [ ] Inventariar versión del código y de la APK, firma, migraciones aplicadas, proyectos por propietario, ejecutores, horarios, trabajos pendientes, archivos y destinos externos. Registrar solo metadatos operativos.
- [ ] Preparar una copia coherente del catálogo y de los archivos de `data/`. Custodiar por separado la configuración y las claves de cifrado y sesión. Ensayar en un entorno aislado la recuperación de una copia histórica y de las conexiones cifradas. No regenerar claves durante una actualización.
- [ ] Registrar la dependencia actual del túnel SSH y del servicio de reenvío por Tailscale. Revisar qué dispositivos pueden alcanzarlo. Restringir el acceso al ejecutor autorizado mientras se valida la ruta definitiva.
- [ ] Conservar el proyecto actual en Android y sin horario durante el ensayo. No asumir que su contraseña está guardada en el teléfono ni que el horario anterior se puede reconstruir. Confirmar ambos con el propietario antes de cambiar de ejecutor.

**Para avanzar**, demostrar que se puede recuperar la instancia anterior sin escribir en producción. Si aún no hay una copia válida, usar una base de ensayo con datos conocidos y documentar esa limitación.

## Fase 1 · Corregir la protección de credenciales

**Implementación completada.** Validación de tipos, pruebas unitarias y pruebas backend específicas pasaron. La verificación física de los modos de conexión Android sigue pendiente.

Estos cambios deben preceder a las pruebas con datos reales.

- [ ] En [alta](../../mobile/app/projects/new.tsx), [edición](../../mobile/app/projects/%5Bid%5D/edit.tsx) y [servicio de proyectos](../../mobile/services/projects.ts), construir una lista explícita de campos permitidos para `device`. Hoy ambos formularios envían la contraseña al backend aunque luego se elimine al persistir. Excluir también la URI completa. Evitar que el backend reutilice una contraseña de servidor al cambiar a Android.
- [ ] Corregir [el módulo Kotlin](../../mobile/modules/aegis-pgdump/android/src/main/java/com/aegis/mobile/pgdump/AegisPgDumpModule.kt). Hoy convierte cualquier valor distinto de `require` en `disable`. Respetar el modo elegido de extremo a extremo, rechazar valores desconocidos y ofrecer verificación de certificado solo cuando se pueda configurar una CA de confianza. Validar los parámetros nativos antes de invocar `pg_dump`.
- [ ] Exigir HTTPS con certificado válido para la API de distribución, incluidas las subidas. La compilación de desarrollo actual usa HTTP y [el móvil sube el volcado](../../mobile/services/deviceBackup.ts) antes del cifrado en el servidor. Mantener los archivos temporales en almacenamiento privado y limpiar también los interrumpidos.
- Para generar una distribución, define `EXPO_PUBLIC_API_URL` en el entorno `preview` de EAS con la URL HTTPS de la instancia. HTTP queda permitido solo durante el desarrollo. En Android, los modos `verify-ca` y `verify-full` siguen bloqueados hasta que la app pueda instalar una CA de confianza.
- [ ] Probar que una transición fallida de ejecutor conserva la configuración operativa. Validar primero la nueva conexión y el guardado seguro. Pedir confirmación antes de retirar la credencial previa o desactivar un horario.

**Para avanzar**, usar una contraseña ficticia identificable y comprobar que no aparece en peticiones de proyectos Android, registros ni catálogo. Un certificado incorrecto con `verify-full` debe bloquear la conexión. Probar cada modo ofrecido en el binario Android.

## Fase 2 · Instalación reproducible por instancia

**Implementada y verificada** con dos clones temporales aislados del servicio actual. El modo de actualización de instalaciones existentes queda pendiente y sigue siendo un requisito para migrar la instancia piloto.

- [x] Ampliar [Compose](../../docker-compose.yml) con PostgreSQL interno persistente para el catálogo, sin publicar su puerto. Conservar PostgreSQL externo, quitar el nombre de contenedor fijo y permitir versiones de imagen y puertos por proyecto Compose.
- [x] Crear inicialización local para clones nuevos. La versión y el directorio se eligen al clonar. El script genera un identificador persistente y claves independientes, protege sus archivos y se niega a sobrescribir instalaciones existentes. La URL HTTPS y el puerto se configuran por clon.
- [ ] Definir y verificar un modo de actualización para instancias existentes que compruebe claves y datos antes de arrancar. El instalador actual se detiene ante cualquier indicio de instalación previa.
- [x] Añadir un comando local de alta inicial y recuperación del administrador con entrada privada. El [registro actual](../../backend/modules/identity/application/use_cases/register.py) requiere correo y crea administradores. Cerrar el registro público por defecto en el servidor y reflejarlo en la interfaz. Mantener el correo como integración opcional.
- [x] Conservar `/api/health` como señal de proceso. Añadir comprobaciones de disponibilidad del catálogo, migraciones, almacenamiento y herramientas de PostgreSQL. Exponer a la app el identificador estable de instancia, versión de API y estados públicos necesarios.
- [x] Incorporar un modo de mantenimiento en [el arranque](../../backend/main.py) y [la preparación del backend](../../backend/app_module.py). Permite migraciones controladas y diagnósticos con escrituras de usuarios, planificador, ejecución de trabajos, purgas y sincronización externa detenidos.
- [ ] Verificar el modo de mantenimiento después de reiniciar el servicio y probarlo con una base de ensayo.

**Aceptación comprobada.** Dos instalaciones de ensayo respondieron listas en puertos distintos, conservaron IDs diferentes, permitieron alta local sin cuenta central ni correo, rechazaron en B el token de A y mantuvieron el modo de mantenimiento tras reiniciar. Los volúmenes temporales se eliminaron al terminar la prueba.

## Fase 3 · Una app para todas las instalaciones

- [x] Añadir «Conectar a mi servidor» antes del inicio de sesión. Admite URL manual y QR local sin tokens ni contraseñas. Comprueba HTTPS en producción, compatibilidad e identidad de instancia antes de mostrar el dominio y pedir credenciales.
- [x] Sustituir la URL fija de [api.ts](../../mobile/services/api.ts) y la dirección de prueba de [EAS](../../mobile/eas.json) por configuración en tiempo de ejecución. Las peticiones y descargas rechazan redirecciones, y la subida nativa evita seguirlas. La variable de compilación queda reservada al desarrollo.
- [x] Separar [sesiones](../../mobile/services/session.tsx), [credenciales locales](../../mobile/services/deviceCredentials.ts), cachés y trabajos por servidor, instancia, usuario y proyecto. Antes de cambiar de servidor, la app espera las operaciones de red activas, cierra la sesión anterior si es posible y descarta de la interfaz sus sondeos de trabajos. Las claves heredadas sin servidor asociado se eliminan sin reutilizarlas.
- [ ] Diferenciar espera agotada, API inaccesible y sesión inválida. Permitir reintentar tras un corte de red sin borrar la sesión por un fallo transitorio. Publicar la APK firmada con versión creciente y verificar el paquete instalado durante el piloto.

**Verificación de código completada.** El tipado móvil, la compatibilidad de dependencias Expo, la exportación Android de producción, las pruebas Kotlin del módulo nativo, la prueba de `/api/instance` y el build Android completo pasaron. La exportación comprobó que una URL de desarrollo ficticia no aparece en el bundle de producción. Se generó y verificó localmente una APK de depuración, firmada con la clave de desarrollo, en `mobile/android/app/build/outputs/apk/debug/app-debug.apk`. No es una APK de publicación. ADB no está disponible en este equipo, así que faltan la instalación en teléfono, la firma de distribución y las pruebas físicas.

**Para cerrar la fase**, cambiar entre A y B con la misma APK y los mismos IDs numéricos. Comprobar que ninguna petición, archivo, contraseña ni trabajo de A pasa a B. Repetir con dos cuentas en la misma instancia y verificar tanto LAN como Tailscale desde un Android físico.

## Fase 4 · Conexiones y copias verificables

- [ ] Renombrar «Aegis en la nube» a «Mi servidor». Mostrar dónde se ejecuta la copia y dónde se guarda. Ofrecer horarios únicamente al ejecutor que los cumple. Mantener el acceso a las copias de servidor desde iOS y web.
- [ ] Reutilizar [la validación de destinos](../../backend/shared/infrastructure/postgres_client/connection.py). Mantener las redes privadas bloqueadas por defecto y permitir al operador habilitar destinos concretos con `CONNECTION_ALLOWED_NETWORKS` y restricciones de puerto. Validar todas las IP resueltas y conectar a la IP aprobada conservando el nombre para TLS. Evitar permisos globales para toda la LAN o Tailscale.
- [ ] Implementar «Probar conexión» desde el ejecutor seleccionado. En Android hoy se omite. Comprobar autenticación y lectura con la misma configuración de la copia. Distinguir fallos de DNS, ruta, TLS, credenciales, permisos y subida. No registrar secretos.
- [ ] Probar un corte durante la subida y la expiración de sesión. Evitar registros duplicados, limpiar parciales y mostrar éxito solo tras confirmar el archivo cifrado y el historial. Un puerto abierto o un HTTP 200 de salud no acreditan una copia.

**Para avanzar**, completar la matriz siguiente con datos sintéticos y registrar versión, ejecutor, duración y resultado sin identificadores privados.

| Prueba | Criterio de aceptación |
|---|---|
| LAN, Tailscale y proveedor público desde servidor | Cada ruta autorizada permite copiar y restaurar. Un destino privado no autorizado se rechaza. |
| Android físico por LAN y por Tailscale | Dos pruebas independientes, con el móvil fuera de la Wi-Fi local en la segunda. La API sigue accesible y cada copia se puede recuperar. |
| Copia programada | Con el móvil apagado se genera exactamente una copia por ejecución prevista. |
| Restauración | Descargar y descifrar cada muestra, restaurarla con `pg_restore` en una base desechable vacía y comparar esquema, recuentos y filas de control. |
| Fallos controlados | Sin VPN, certificado inválido, contraseña errónea, espacio insuficiente y corte de API dan errores diferenciados, sin falsos éxitos ni secretos visibles. |
| Regresión | Ejecutar `npm run typecheck` en `mobile/`, pruebas nativas, build de distribución y `pytest -p no:cacheprovider` en `backend/` con `TEST_DATABASE_URL` dedicada. |

## Fase 5 · Migrar la instancia piloto y poder volver atrás

1. **Ensayo.** Restaurar en una copia aislada del entorno, en modo de mantenimiento y sin salida hacia correo ni almacenamiento externo. Aplicar las migraciones allí primero. Mantener IDs, propietarios, historial, rutas y claves de cifrado. Las instalaciones de terceros comienzan vacías y con claves nuevas.
2. **Corte.** Pausar escrituras y trabajos nuevos, esperar los activos y tomar una instantánea final del catálogo, archivos y configuración. Apagar el planificador anterior. Arrancar la nueva versión con trabajos pausados, verificar el inventario y vincular la app por HTTPS.
3. **Validación.** Habilitar acceso y escrituras solo para el operador del piloto, manteniendo las tareas automáticas pausadas. Probar inicio de sesión, lectura de historial, recuperación de una copia anterior y una copia nueva con restauración. Si se desea recuperar el horario, validar primero la ruta desde el servidor y volver a introducir allí la credencial. Activar un solo planificador y observar un ciclo completo antes de reabrir el acceso general.
4. **Reversión.** Si faltan datos, falla el descifrado o la restauración, se mezclan instancias o aparecen trabajos duplicados, detener el destino y conservar aparte los cambios posteriores al corte. Restaurar juntos versión anterior, catálogo, archivos, configuración y claves correspondientes. Reconectar el cliente compatible, verificar el inventario y reanudar solo el planificador anterior. Conciliar los cambios posteriores antes de reabrir escrituras.
5. **Cierre.** Tras la aceptación, retirar el reenvío temporal de PostgreSQL únicamente si ninguna ruta lo necesita. Comprobar por separado si el túnel SSH sigue siendo necesario para el catálogo. Publicar guía de instalación, actualización, recuperación y compatibilidad entre versiones.

## Referencias de implementación

Consultar [secretos en Compose](https://docs.docker.com/compose/how-tos/use-secrets/), [controles de acceso de Tailscale](https://tailscale.com/docs/features/access-control), [autorización de clientes en PostgreSQL](https://www.postgresql.org/docs/current/auth-pg-hba-conf.html) y [verificación TLS en libpq](https://www.postgresql.org/docs/current/libpq-ssl.html) al implementar las fases 1, 2 y 4.
