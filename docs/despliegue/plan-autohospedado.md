# Plan de migración a Aegis autohospedado

**Estado en curso.** Las fases 1 y 2 están implementadas y verificadas con pruebas automatizadas y ensayos de clones. La fase 3 ya implementa conexión dinámica a instancias, validación de identidad, aislamiento por servidor y transferencia sin redirecciones. La APK autocontenida de verificación se instaló y abrió en el Android conectado. Está firmada con la clave de depuración local y conserva la versión instalada mediante actualización. La fase 4 está implementada y pasó la suite automatizada. Siguen pendientes las pruebas reales de PostgreSQL por LAN y Tailscale, la matriz de cambio entre servidores y las restauraciones. La recuperación de copias históricas de la instalación piloto sigue pendiente, por lo que esa instancia aún no se debe actualizar.

## Objetivo y alcance

Cada persona o equipo podrá clonar una versión publicada, levantar su propia instancia y compilar la app con la dirección de esa API. Quienes instalen esa compilación entran con su nombre de usuario y contraseña, sin escribir la URL. Cada instalación controla sus cuentas, claves, catálogo PostgreSQL, destinos autorizados y archivos de copia. Quien mantiene el repositorio distribuye el software y las actualizaciones. El operador de cada instancia administra su disponibilidad y recuperación.

La app usa una instancia predeterminada por compilación y un administrador local inicial. Todas las copias se ejecutan en el servidor Aegis, incluso las manuales, y las credenciales de cada base se guardan cifradas en esa instancia. El teléfono se conecta a la API para autenticarse, administrar proyectos y consultar el historial. El servidor debe poder alcanzar PostgreSQL por sí mismo. El operador aún podrá cambiar la instancia desde ajustes. El funcionamiento completamente desconectado queda fuera de esta entrega.

## Cómo elegir dónde ejecutar la copia

| Dónde se alcanza PostgreSQL | Ejecutor | Ruta y condiciones |
|---|---|---|
| Mismo equipo que Aegis | Servidor propio | Desde Compose, usar el nombre del servicio o una ruta privada comprobada al host. El loopback del contenedor apunta al contenedor. |
| LAN de la instancia | Servidor propio | Autorizar el destino y puerto concretos. Comprobar desde el contenedor la ruta, el cortafuegos y los permisos de PostgreSQL. |
| Tailscale de la instancia | Servidor propio | Dar acceso al ejecutor solo a los equipos y puertos necesarios. Probar resolución y ruta desde el contenedor. |
| Proveedor público | Servidor propio | Autorizar el destino, usar una cuenta con permisos de respaldo y verificar el certificado y el nombre del servidor. |

La LAN o Tailscale debe ser accesible desde el host o contenedor de Aegis. Que solo el teléfono alcance PostgreSQL no basta. Para las copias programadas, instalar Aegis en un equipo que permanezca encendido y tenga acceso a las bases. Si ninguna máquina reúne ambas condiciones, evaluar después un agente local que se conecte hacia la instancia. El agente no es requisito del piloto.

**Compatibilidad de proyectos antiguos.** La app actual ya no ofrece el ejecutor Android ni genera copias directas desde el teléfono. Los proyectos que aún tengan `runner=device` deben migrarse desde sus ajustes. Si la contraseña sigue en el almacenamiento seguro del teléfono, la app la carga para transferirla a Aegis. Si no está disponible, la persona administradora debe volver a escribirla. Aegis la guarda cifrada y, tras guardar correctamente, la app elimina la credencial local.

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

- [x] En [alta](../../mobile/app/projects/new.tsx), [edición](../../mobile/app/projects/%5Bid%5D/edit.tsx) y [servicio de proyectos](../../mobile/services/projects.ts), enviar al backend solo los campos mínimos del ejecutor `device`. La contraseña y la URI completa se excluyen. El backend no reutiliza la contraseña del servidor al cambiar a Android.
- [x] Corregir [el módulo Kotlin](../../mobile/modules/aegis-pgdump/android/src/main/java/com/aegis/mobile/pgdump/AegisPgDumpModule.kt). El modo SSL elegido se pasa de extremo a extremo, se rechazan valores desconocidos y los modos que requieren una CA no configurada se ocultan en Android. Los parámetros se validan antes de invocar `pg_dump`.
- [x] Exigir HTTPS con certificado válido para la API de distribución, incluidas las subidas. Mantener los archivos temporales en almacenamiento privado y limpiar los interrumpidos. HTTP queda disponible solo para desarrollo.
- Para generar una distribución, define `EXPO_PUBLIC_API_URL` en el entorno `preview` de EAS con la URL HTTPS de la instancia. HTTP queda permitido solo durante el desarrollo. En Android, los modos `verify-ca` y `verify-full` siguen bloqueados hasta que la app pueda instalar una CA de confianza.
- [ ] Probar que una transición fallida de ejecutor conserva la configuración operativa. Validar primero la nueva conexión y el guardado seguro. Pedir confirmación antes de retirar la credencial previa o desactivar un horario.

La transición de la interfaz descrita en esa lista se retiró después: las altas y ediciones actuales usan únicamente el ejecutor del servidor. Los proyectos Android anteriores conservan compatibilidad de datos hasta que se migren desde la app.

**Para avanzar**, usar una contraseña ficticia identificable y comprobar que no aparece en peticiones de proyectos Android, registros ni catálogo. Un certificado incorrecto con `verify-full` debe bloquear la conexión. Probar cada modo ofrecido en el binario Android.

## Fase 2 · Instalación reproducible por instancia

**Implementada y verificada** con dos clones temporales aislados del servicio actual. El modo de actualización de instalaciones existentes queda pendiente y sigue siendo un requisito para migrar la instancia piloto.

- [x] Ampliar [Compose](../../docker-compose.yml) con PostgreSQL interno persistente para el catálogo, sin publicar su puerto. Conservar PostgreSQL externo, quitar el nombre de contenedor fijo y permitir versiones de imagen y puertos por proyecto Compose.
- [x] Crear inicialización local para clones nuevos. La versión y el directorio se eligen al clonar. El script genera un identificador persistente y claves independientes, protege sus archivos y se niega a sobrescribir instalaciones existentes. La URL HTTPS y el puerto se configuran por clon.
- [ ] Definir y verificar un modo de actualización para instancias existentes que compruebe claves y datos antes de arrancar. El instalador actual se detiene ante cualquier indicio de instalación previa.
- [x] Añadir un comando local de alta inicial y recuperación del administrador con entrada privada. El [registro actual](../../backend/modules/identity/application/use_cases/register.py) requiere correo y crea administradores. Cerrar el registro público por defecto en el servidor y reflejarlo en la interfaz. Mantener el correo como integración opcional.
- [x] Conservar `/api/health` como señal de proceso. Añadir comprobaciones de disponibilidad del catálogo, migraciones, almacenamiento y herramientas de PostgreSQL. Exponer a la app el identificador estable de instancia, versión de API y estados públicos necesarios.
- [x] Incorporar un modo de mantenimiento en [el arranque](../../backend/main.py) y [la preparación del backend](../../backend/app_module.py). Permite migraciones controladas y diagnósticos con escrituras de usuarios, planificador, ejecución de trabajos, purgas y sincronización externa detenidos.
- [x] Verificar el modo de mantenimiento después de reiniciar el servicio y probarlo con una base de ensayo.

**Aceptación comprobada.** Dos instalaciones de ensayo respondieron listas en puertos distintos, conservaron IDs diferentes, permitieron alta local sin cuenta central ni correo, rechazaron en B el token de A y mantuvieron el modo de mantenimiento tras reiniciar. Los volúmenes temporales se eliminaron al terminar la prueba.

## Fase 3 · Configurar la app para cada instalación

- [x] Configurar una URL HTTPS por clon durante la compilación. La app valida compatibilidad e identidad de instancia al arrancar. El inicio de sesión pide nombre de usuario y contraseña, sin solicitar una URL. El operador conserva el cambio de instancia en ajustes.
- [x] Sustituir la URL fija de [api.ts](../../mobile/services/api.ts) y la dirección de prueba de [EAS](../../mobile/eas.json) por configuración mediante `EXPO_PUBLIC_API_URL` en cada clon. Las peticiones y descargas rechazan redirecciones, y la subida nativa evita seguirlas. La misma configuración sirve para desarrollo y producción.
- [x] Separar [sesiones](../../mobile/services/session.tsx), [credenciales locales](../../mobile/services/deviceCredentials.ts), cachés y trabajos por servidor, instancia, usuario y proyecto. Antes de cambiar de servidor, la app espera las operaciones de red activas, cierra la sesión anterior si es posible y descarta de la interfaz sus sondeos de trabajos. Las claves heredadas sin servidor asociado se eliminan sin reutilizarlas.
- [x] Diferenciar espera agotada, API inaccesible y sesión inválida. Permitir reintentar tras un corte de red sin borrar la sesión por un fallo transitorio.
- [ ] Firmar una distribución con versión creciente y validar la transición de la instalación piloto. La APK actual es de depuración y conserva la versión 1.0.0.

**Verificación de código completada.** El tipado móvil, la exportación Android de producción, las pruebas Kotlin del módulo nativo, la suite de 476 pruebas del backend y el build Android pasaron. La exportación y el APK no contienen la URL ficticia de desarrollo. La APK autocontenida usa la variante `release`, incluye solo `arm64-v8a` y se instaló y abrió en el TECNO conectado. Está firmada con la clave de depuración local, tiene versión 1.0.0 y se instaló como actualización con los datos conservados porque las firmas coincidían. Su ruta es `mobile/android/app/build/outputs/apk/release/app-release.apk`. No es una APK lista para distribuir. Quedan pendientes una clave de publicación, una versión creciente, el cambio entre servidores y las pruebas físicas de conectividad y restauración.

**Para cerrar la fase**, cambiar entre A y B con la misma APK y los mismos IDs numéricos. Comprobar que ninguna petición, archivo, contraseña ni trabajo de A pasa a B. Repetir con dos cuentas en la misma instancia y verificar tanto LAN como Tailscale desde un Android físico.

## Fase 4 · Conexiones y copias verificables

- [x] Renombrar «Aegis en la nube» a «Mi servidor». La app actual siempre usa Aegis para ejecutar y guardar las copias. Se retiró la selección de ejecutor Android y se bloqueó la ejecución local para registros antiguos. Las copias del servidor siguen disponibles en iOS y web.
- [x] Reutilizar [la validación de destinos](../../backend/shared/infrastructure/postgres_client/connection.py). Las redes privadas siguen bloqueadas por defecto. El operador puede autorizar CIDR y puertos concretos mediante `CONNECTION_ALLOWED_NETWORKS` y `CONNECTION_ALLOWED_PORTS`. Se validan todas las IP resueltas y la conexión se fija a la IP comprobada mientras conserva el nombre para TLS.
- [x] Implementar «Probar conexión» desde el servidor Aegis. El host o contenedor debe poder resolver y alcanzar la base. Los mensajes distinguen los fallos habituales sin registrar credenciales.
- [x] Hacer idempotentes las subidas Android por proyecto. Las solicitudes repetidas recuperan la misma entrada de historial, los archivos temporales se limpian y el cliente confirma éxito solo tras recibir la respuesta del almacenamiento cifrado.

**Validación automatizada completada.** Las 476 pruebas del backend pasan, incluidas la política de puertos para redes internas y los reintentos idempotentes. El tipado móvil y las pruebas de unidad del módulo Android pasan. El bundle de producción no contiene la URL ficticia de desarrollo. La APK autocontenida se generó y abrió en el teléfono conectado. Faltan las pruebas de PostgreSQL por LAN y Tailscale con el ejecutor elegido, más las restauraciones completas de la matriz siguiente.

**Para cerrar la fase**, completar la matriz siguiente con datos sintéticos y registrar versión, ejecutor, duración y resultado sin identificadores privados.

| Prueba | Criterio de aceptación |
|---|---|
| LAN, Tailscale y proveedor público desde servidor | Cada ruta autorizada permite copiar y restaurar. Un destino privado no autorizado se rechaza. |
| Android físico con Aegis por LAN y por Tailscale | El móvil solo necesita acceso a la API de Aegis. En cada ruta, verificar que el servidor puede alcanzar PostgreSQL y que la copia se puede recuperar. |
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
