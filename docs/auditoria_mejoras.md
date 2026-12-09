# Auditoría Técnica y Plan de Mejoras — `api-marcaje`

> Documento generado a partir de la revisión completa del repositorio (`main.py`, `v1/router/api/`, `schemas/`, `services/`, `oracleug/`, `aws/`, `utils/`, `scripts/`, `Dockerfile`, `docker-compose.yml` y `pyproject.toml`).

## Fortalezas actuales

- **Consultas parametrizadas en Oracle:** todos los scripts en `oracleug/scripts/` utilizan bind variables (`:1`, `:correlativo`, etc.) y nombres de paquetes/procedimientos literales (sin inyección SQL directa).
- **Manejo correcto de I/O síncrono en FastAPI:** todos los endpoints usan `def` regular, ejecutando llamadas bloqueantes (`oracledb`, `boto3`, `sqlite3`, `urllib`) en el threadpool sin bloquear el event loop.
- **Separación por capas:** routers (`v1/router/api/`), esquemas (`schemas/`), servicios (`services/`) y capa de datos (`oracleug/`, `aws/`).
- **Base de pruebas automatizadas:** 35 pruebas unitarias en `tests/` cubriendo normalización Oracle, validaciones de routers, fotografía y vista raíz.

---

## Resumen de hallazgos por severidad

### Críticos (P0)

| # | Área | Archivo y líneas | Hallazgo |
| --- | --- | --- | --- |
| C1 | Configuración / Docker | `oracleug/oracle_settings.py:9,15-16`, `oracleug/security.py:7` | `OracleSettings` exige que exista `./.env` en disco al importarse `security.py`, pero `.dockerignore` excluye `.env` y `docker-compose.yml` usa `env_file`. Esto rompe el arranque en contenedores o directorios de trabajo distintos a la raíz. |
| C2 | Seguridad / JWT | `oracleug/oracle_settings.py:30-31`, `oracleug/security.py:16,26,31,41` | `SECRET_KEY_UG` tiene default `""` (cadena vacía) sin validación al iniciar, permitiendo falsificar JWT si falta la variable. `ALGORITHM` tampoco se valida contra una lista blanca. |
| C3 | Seguridad / OAuth Microsoft | `services/auth_service.py:265-296` | Tres fallas combinadas: (1) bypass multi-tenant cuando `MICROSOFT_TENANT_ID` está vacío o en `"common"`; (2) `tid` del token no verificado se interpola directamente en la URL de JWKS sin validar UUID; (3) se descarta el retorno de `jwt.decode(...)` (línea 289) y se leen los claims desde `unverified` (línea 293). |
| C4 | Seguridad / Toma de cuenta | `v1/router/api/foto.py:14-86`, `v1/router/api/auth.py:41-66` | Cadena crítica: `GET /foto/{correlativo}` y `GET /fotob64/{correlativo}` ignoran `current_user` (IDOR) permitiendo descargar la foto biométrica de cualquier empleado y usarla en `POST /auth/facial` (sin liveness ni rate limiting). Además `POST /foto/SubirFoto` permite sobrescribir la foto de cualquier `CodigoEmpleado`. |
| C5 | Seguridad / RBAC | `v1/router/api/sync.py:17-25,47-74` | `current_user` no se valida por rol: cualquier usuario autenticado puede borrar colecciones de AWS Rekognition (`DELETE /sync/departamento/{coddepa}/`) o disparar sincronizaciones masivas (`POST /sync/departamento/{coddepa}/`). |
| C6 | Seguridad / Suplantación | `v1/router/api/laboratorio.py:14-169`, `schemas/labs.py:4-36` | Todos los endpoints de `/lab/*` ignoran `current_user` y pasan el campo `Usuario` enviado por el cliente como `PUSUARIOAPLICACION` a Oracle (incluyendo `CargaPapelLab`). |
| C7 | Concurrencia / Oracle | `services/auth_service.py:27-28`, `oracleug/ora_db.py:108-109,315-318` | `__pkg_ci = PkgCi()` y `__empleados = Empleados()` son singletons globales que comparten instancias mutables de `Oradb` (`self.connection`, `self.transaction`) entre hilos concurrentes de FastAPI. |
| C8 | Integridad / Oracle | `oracleug/ora_db.py:356-363,396-403,428-435,437-455` | `commit()` y `commit_transaction()` se ejecutan incondicionalmente en bloques `finally`, provocando commits ante excepciones no-Oracle, `COMMIT` innecesarios en `SELECT`, cierre prematuro de transacciones y fuga de conexiones si `rollback`/`commit` falla. |
| C9 | Concurrencia / SQLite | `services/sqlite_store.py:22-32,35,64,75,81,95,110,124,136` | En Python `with sqlite3.connect(...) as conn:` solo hace commit/rollback, **no cierra la conexión**, fugando descriptores de archivo en cada operación. |
| C10 | Seguridad / Refresh Tokens | `services/auth_service.py:192-215`, `services/sqlite_store.py:93-114` | Condición de carrera (TOCTOU) en `refresh_access_token`: verifica si el token está activo, consulta Oracle y luego revoca con `UPDATE` no atómico sin validar `revoked = 0` ni `rowcount`, permitiendo reutilización concurrente del mismo refresh token. |

---

### Altos (P1)

| # | Área | Archivo y líneas | Hallazgo |
| --- | --- | --- | --- |
| A1 | Docker / Backups | `Dockerfile:16-20`, `docker-compose.yml:16` | `Dockerfile` crea y da permisos a `/data`, pero no a `/backups`. Como el contenedor corre como `appuser` (UID `10001`), `scripts/backup_sqlite.py` falla por permisos al escribir en el volumen montado en `/backups`. |
| A2 | Seguridad / Liveness DoS | `services/liveness_session_service.py:31-64`, `services/sqlite_store.py:134-158` | `consume_liveness_session` marca `used = 1` antes de validar `flow` y `owner`, permitiendo a un tercero invalidar sesiones legítimas (DoS cruzado). Tampoco verifica `expires_at > now` dentro de la transacción `BEGIN IMMEDIATE`. |
| A3 | Seguridad / Uploads | `v1/router/api/auth.py:44-49`, `people.py:42-46,135-139`, `recognize.py:101-107,123-128`, `services/foto_service.py:12-36` | Los 5 endpoints multipart y `SubirFoto` (base64) no limitan el tamaño máximo (riesgo OOM/DoS; Rekognition rechaza >5 MB) y confían únicamente en el header `content_type` sin validar *magic bytes* reales (JPEG/PNG). |
| A4 | Seguridad / IP Spoofing | `services/request_service.py:13-21,30-33` | Toma la primera IP (izquierda) de `X-Forwarded-For` (controlable por el cliente) sin validar formato IP con `ipaddress.ip_address()`, habilitando spoofing e inyección de logs. Además, una entrada malformada en `TRUSTED_PROXY_IPS` invalida toda la lista. |
| A5 | Seguridad / Google OAuth | `services/auth_service.py:245-262` | Envía el `id_token` en el query string al endpoint `tokeninfo` (expone tokens en logs de red/proxies y depende de un endpoint no recomendado para producción) en vez de validar localmente con JWKS de Google. |
| A6 | Seguridad / Enumeración | `services/auth_service.py:159-163,166,182-187` | `login_api` devuelve `404` cuando el usuario no existe y `401` cuando falla la contraseña (enumeración de usuarios). Además utiliza SHA-512 sin salt (evaluar migración coordinada con `PKG_CI`). |
| A7 | Seguridad / Puertas y PII | `v1/router/api/people.py:26-208,263-281`, `v1/router/api/recognize.py:46-139` | Cualquier usuario autenticado puede consultar PII de cualquier `correlativo` (`info_admin`, `info_doc`, `/recognize/*`) y marcar asistencia / abrir puertas (`abrir_puerta: true`) en cualquier departamento/laboratorio. Además `departamento="   "` hace bypass silencioso hacia búsqueda global en todos los departamentos (`people.py:49,93`). |
| A8 | Seguridad / DoS AWS | `v1/router/api/auth.py:136-160` | `POST /auth/facial/liveness/session` es público, realiza llamadas facturables a AWS Rekognition y escribe en SQLite sin rate limiting. |
| A9 | Seguridad / Validación | `v1/router/api/laboratorio.py:42`, `schemas/labs.py:30-36` | `CargaPapel` solo valida `!= 0`, permitiendo cantidades/montos negativos y valores `NaN`/`inf`; `Papel` no valida cadena vacía/espacios. |
| A10 | Seguridad / Fuga errores | `v1/router/api/recognize.py:113-115`, `v1/router/api/sync.py:22-25,95-97`, `oracleug/ora_db.py:291-292,319-320` | Se filtran mensajes internos crudos (`str(e)` de AWS/Oracle) en respuestas HTTP 500, y `ConnectionError` en `Oradb` evade `_oracle_error()` exponiendo host/puerto/TNS. |
| A11 | Rendimiento / Oracle Pool | `oracleug/ora_db.py:95-109,280-292,304-320` | El 100% de consultas normales abre y cierra una conexión TCP/Oracle nueva por operación (sin pooling), mientras que el camino transaccional crea un pool privado por instancia de `Oradb` que nunca se cierra (`disconnect()` jamás se invoca). |
| A12 | Rendimiento / SQLite | `services/sqlite_store.py:31,62-72,80,94`, `services/auth_service.py:39,47` | `PRAGMA journal_mode = WAL` se ejecuta en cada conexión (incluyendo lecturas), generando bloqueos `database is locked`. Además `cleanup_expired()` se invoca por duplicado en `auth_service.py` y `sqlite_store.py`. |
| A13 | Rendimiento / AWS | `services/rekognition_service.py:64-76,93-114`, `aws/aws_settings.py:43-55` | Búsqueda multi-departamento hace `2N` llamadas secuenciales (por `describe_collection` redundante), devuelve la **primera** coincidencia en lugar de la de **mayor similitud**, instancia clientes `boto3` nuevos en cada llamada y carece de timeouts configurados (`Config`). |
| A14 | Bugs / `foto.py` | `v1/router/api/foto.py:11,36-37` | Falta `/` inicial en `@router.get("b64/{correlativo}")`, registrando la ruta como `/api/v1/fotob64/{correlativo}` en vez de `/api/v1/foto/b64/{correlativo}`. |
| A15 | Bugs / `SyncService` | `services/sync_service.py:28-84` | Pasa valores Oracle sin `str(...)` a `indexar_rostro`, el contador `fallidos` y la lista `errores` están desfasados, ejecuta `describe_collection` en cada empleado, deja objetos huérfanos en S3 si falla Rekognition y procesa todo secuencialmente dentro del request HTTP. |
| A16 | Bugs / `foto_service.py` | `services/foto_service.py:48-96`, `oracleug/scripts/fotografia.py:48-78` | Realiza 4 conexiones Oracle por subida descargando el BLOB antes y después del `UPDATE` (carrera TOCTOU). `grabar_foto` ignora `cursor.rowcount` y `get_foto_base64` hace doble codificación base64. |
| A17 | Bugs / `ora_db` y `params` | `oracleug/ora_db.py:238,268-276`, `oracleug/utils/params.py:15-20` | `oracledb.Array` no existe en `oracledb 26.0.1` (`AttributeError`); parámetros escalares `OUT`/`IN-OUT` fallan en `_process_query_params`; `_parse_date` no convierte `hh`/`mm` a `int` (`TypeError` garantizado en fechas con `T`). |
| A18 | Bugs / `laboratorio.py` | `v1/router/api/laboratorio.py:58-94,14-169` | `BuscarPerfilesAgrupados` es idéntico a `BuscarPerfilesLab` (no agrupa); ninguno de los 8 endpoints envuelve llamadas/post-procesamiento en `try/except`; `utils/utils.py:19-20` puede lanzar `KeyError` si faltan `Rol`/`Codigorol`. |
| A19 | Confiabilidad / Excepciones | `services/recognition_service.py:37,74-89`, `services/auth_service.py:203,220,308`, `v1/router/api/sync.py:40-43`, `people.py:263-281` | Excepciones de AWS Rekognition (`InvalidParameterException` cuando no hay rostro, `InvalidImageFormatException`) y errores de conexión Oracle no se capturan y devuelven `500` sin manejo controlado. |
| A20 | Configuración | `oracleug/oracle_settings.py:5,9-10,25-27`, `main.py:18` | `load_dotenv(override=True)` al importar pisa variables de entorno del contenedor; variables de pool vacías lanzan `ValueError`; CORS está hardcodeado a `localhost:5173`. |

---

### Medios (P2)

| # | Área | Archivo y líneas | Hallazgo |
| --- | --- | --- | --- |
| M1 | Bug / `bool` | `utils/utils.py:27-31`, `oracleug/response_string.py:5-8` | `isinstance(data, (int, float))` se evalúa antes de `isinstance(data, bool)`. Como `bool` hereda de `int`, la rama `bool` es código muerto y devuelve `"True"`/`"False"` en lugar de `"true"`/`"false"`. |
| M2 | Integridad / Rekognition | `services/rekognition_service.py:117-135`, `services/recognition_service.py:77,83` | `index_faces` no usa `MaxFaces=1` ni limpia `FaceId` antiguos al re-indexar; el umbral de similitud está hardcodeado en `90.0` (AWS recomienda `>= 99%` para login/control de acceso físico); `departamento_id` no valida el regex `[a-zA-Z0-9_.\-]+`. |
| M3 | Confiabilidad / Liveness | `services/recognition_service.py:36-37`, `v1/router/api/auth.py:80,89-96` | La sesión de liveness se consume antes de confirmar respuesta de AWS; si AWS devuelve `CREATED`/`IN_PROGRESS` o falla por red, la sesión se quema y el endpoint devuelve `200 OK` con `spoof_detected: True`. |
| M4 | Seguridad / Social & JWT | `services/auth_service.py:114,146,232-242,281-283,308`, `oracleug/security.py:32` | Sin caché de JWKS; `_fetch_json` sin límite de bytes; `social_login` consulta `get_usuario_por_email` (que exige `LOGIN_GOOGLE = 1`) también para Microsoft; `decode_access_token` acepta tokens sin claim `token_type`; `datos_usuario` expone la fila cruda de Oracle; `logout` no invalida access tokens activos. |
| M5 | Seguridad / Integridad | `services/sqlite_store.py:86-88,127`, `services/attendance_service.py:70-79` | Upserts en SQLite pueden reactivar registros revocados/usados (`revoked = 0` / `used = 0`); `abrir_puerta` depende de `PSQLCODE == 0` mientras `ora_db.py:241` pre-inicializa `PSQLCODE` en `"0"` (riesgo *fail-open*). |
| M6 | Oracle / Recursos y Contrato | `oracleug/ora_db.py:130-159,208-209,294-343,405,439` | Cursores `SYS_REFCURSOR` nunca se cierran explícitamente (`ORA-01000`); DSN difiere entre `create_pool` (`DB_DNS_ORA`) y `connect` (`makedsn`); `execute_query` declara `List[dict] \| None` pero devuelve `{"OOPS": ...}` en error; `_bind_params` descarta silenciosamente direcciones inválidas; falta timeout en `connect()`/`create_pool()`. |
| M7 | Oracle / Scripts y Modelos | `oracleug/scripts/reconocimiento.py:9-43,73-80`, `empleados.py:5-14,89-99`, `models/pkg_laboratorio.py` | `get_datos_usuario` no tiene `ORDER BY` (usuario principal no determinista); mezcla de placeholders nombrados con lista posicional; `get_empleados()` descarga todas las fotos sin paginar y `_read_rows` normaliza diccionarios dos veces; `PkgLaboratorio` hardcodea `PAPLICACION = ""`. |
| M8 | API / Contratos HTTP | `v1/router/api/laboratorio.py`, `sync.py:28-42`, `people.py:233-235,257`, `schemas/auth.py:13,29,73` | Mensajes de error copiados erróneamente en 5 endpoints de `laboratorio.py` y en `sync.py:23`; HTTP `200 OK` en errores de validación de `/lab/*`; `sync/.../status/` usa `POST` y devuelve esquemas distintos según existencia; `correlativo` es `int` en `TokenMeResponse` pero `str` en `TokenResponse`; falta `response_model` en `auth/logout`, `laboratorio`, `people` y `sync`; `people.py:257` hardcodea `{"0306", "0313"}`. |
| M9 | Observabilidad / Logging | `services/recognition_service.py:14-28`, `v1/router/api/auth.py:69-73,129-133,156-160` | `RotatingFileHandler` creado al importar es inseguro con múltiples workers y carece de timestamps; `auth.py` captura `Exception` sin registrar logs; `request.state.client_ip` está acoplado implícitamente al middleware en lugar de usar `Depends`. |
| M10 | Consistencia de datos | `services/foto_service.py:82-102`, `services/sync_service.py:17-25,66-77` | Actualizar la foto en Oracle no resincroniza S3/Rekognition; `limpiar_metadata` no limpia `\r`/`\n` ni límite de 2 KB de metadata S3 y `put_object` no especifica `ServerSideEncryption`. |

---

### Bajos (P3)

- **Código muerto y dependencias sin uso:**
  - `services/s3_service.py` (prototipo sin uso con `print()`).
  - `oracleug/response_string.py` y `oracleug/scripts/usuarios.py` (nunca importados).
  - `oracleug/utils/generic.py:to_bool`, `oracleug/oracle_settings.py:self.pool` y atributos sin uso en `oracleug/models/*`.
  - Esquemas no usados: `LoginRequest`, `UserPayload` (`schemas/auth.py`), `RecognizeResponse` (`schemas/recognize.py`).
  - `passlib[bcrypt]` en `pyproject.toml` no se usa en ningún módulo; `python-jose` no tiene mantenimiento activo (considerar `PyJWT`).
  - `src/api_marcaje/__init__.py` está vacío aunque `pyproject.toml` declara `[project.scripts] api-marcaje = "api_marcaje:main"`.
- **Duplicación y convenciones modernas de FastAPI:**
  - Validación de subida de imagen duplicada 5 veces entre `auth.py`, `people.py` y `recognize.py`.
  - Helper de lectura case-insensitive de diccionarios duplicado en `auth_service.py`, `attendance_service.py` y `marking_service.py`.
  - Migrar `Depends(...)`/`File(...)`/`Path(...)` con `...` a `Annotated[...]` con alias `CurrentUserDep`, `AdminUserDep` y `ClientIPDep`.
  - Unificar `Optional[T]` → `T | None`, finales de línea LF, rutas consistentes y documentación (`README.md`, `.env.example`, versión `pyproject.toml` `0.1.0` vs `main.py` `1.0.0`).
  - Agregar grupo de desarrollo con `ruff` y `pytest` en `pyproject.toml`.

---

## Hoja de ruta propuesta por fases

### Fase 1 (P0) — Seguridad crítica y arranque en producción
- [ ] Quitar dependencia rígida de `./.env` en `oracleug/oracle_settings.py` y cambiar `load_dotenv(override=False)` con defaults seguros de pool.
- [ ] Exigir `SECRET_KEY_UG` válido y allowlist de `ALGORITHM`; exigir `token_type == "access"` estricto en `oracleug/security.py`.
- [ ] Crear `/backups` con permisos de `appuser` en `Dockerfile` y hacer `CORS_ORIGINS` configurable en `main.py`.
- [ ] Corregir verificación de Microsoft (tenant único obligatorio, validación UUID de `tid`, usar claims retornados por `jwt.decode`, caché JWKS) y migrar Google OAuth de `tokeninfo` a JWKS.
- [ ] Hacer atómica la rotación de refresh tokens en `SQLiteStore` y unificar `401` en `login_api`.
- [ ] Implementar RBAC y control de propiedad en `foto.py`, `sync.py`, `laboratorio.py` (usar `current_user` en vez de `Usuario` del body) y `people.py`, más rate limiting en endpoints públicos de `auth.py`.
- [ ] Agregar límite de tamaño (ej. 5 MB) y validación de *magic bytes* en todos los uploads multipart y base64.

### Fase 2 (P1) — Concurrencia, pool Oracle y SQLite
- [ ] Implementar pool de conexiones compartido y thread-safe en `oracleug/ora_db.py` con timeouts (`tcp_connect_timeout`, `call_timeout`), conexiones locales por operación y cierre en `lifespan`.
- [ ] Corregir `commit()`/`rollback()` en `finally`, cerrar `SYS_REFCURSOR`, capturar `ConnectionError` y reparar `_process_query_params` / `params.py:_parse_date`.
- [ ] Eliminar singletons globales `__pkg_ci` y `__empleados` en `services/auth_service.py`.
- [ ] Cerrar conexiones SQLite en `services/sqlite_store.py` (`contextlib.closing`), mover `PRAGMA journal_mode = WAL` solo a `_initialize_schema()` y eliminar `cleanup_expired()` duplicado.
- [ ] Validar `expires_at`, `flow` y `owner` atómicamente en SQLite antes de consumir sesiones de liveness.
- [ ] Endurecer `services/request_service.py` (parseo derecha-a-izquierda + validación IP) y cerrar conexiones en `scripts/backup_sqlite.py`.

### Fase 3 (P2) — Bugs funcionales y rendimiento AWS/Oracle
- [ ] Corregir rama `bool` en `utils/utils.py:force_strings`.
- [ ] Cachear clientes `boto3` con `botocore.config.Config` (timeouts y retries) en `aws/aws_settings.py`.
- [ ] Optimizar `RekognitionService` (eliminar `describe_collection` redundante, elegir mayor similitud, concurrencia acotada, `MaxFaces=1`, limpieza de `FaceId` previos, umbral configurable) y manejar `ClientError` adecuadamente.
- [ ] Corregir `SyncService` (casts `str`, contadores `fallidos`/`errores`, metadata S3 sanitizada, `ServerSideEncryption`, ejecución asíncrona/acotada).
- [ ] Optimizar `foto_service.py` / `FotografiaOracle` usando `rowcount` y evitando doble descarga/base64.
- [ ] Corregir ruta `/foto/b64/{correlativo}` (con alias si aplica), `BuscarPerfilesAgrupados`, validaciones en `CargaPapel` (`gt=0`, finito), mensajes de error en `laboratorio.py`/`sync.py`, bypass de `departamento="   "` en `people.py`, fuga de `str(e)` en HTTP 500 y `ORDER BY` determinista en `Reconocimiento`.

### Fase 4 (P3) — Modernización FastAPI, limpieza y DX
- [ ] Adoptar `Annotated[...]` con `CurrentUserDep`, `AdminUserDep`, `ClientIPDep` y validador compartido de imágenes.
- [ ] Declarar `response_model` / return types en todos los endpoints y deduplicar esquemas.
- [ ] Eliminar código muerto (`services/s3_service.py`, `oracleug/response_string.py`, `oracleug/scripts/usuarios.py`, esquemas sin uso, `passlib`).
- [ ] Reemplazar `RotatingFileHandler` al importar por logging estructurado a `stdout` con timestamps.
- [ ] Alinear versiones, documentar `.env.example` y `README.md`, y agregar `ruff` + `pytest`.

---

## Decisiones pendientes antes de implementar

1. **Prioridad de fases:** definir si se ejecuta por fases (empezando por Fase 1) o solo un subconjunto.
2. **Compatibilidad con clientes actuales:** confirmar si hay apps en producción que requieran alias temporales para `/api/v1/fotob64/{correlativo}`, `Usuario` en body de `/lab/*`, `POST /auth/facial` sin liveness o códigos `200 OK` en errores.
3. **Modelo RBAC:** confirmar qué campo de Oracle o claim del JWT define roles administrativos (para `/sync/*`, borrado de colecciones Rekognition y acceso a fotos/datos de terceros).
4. **Tenant de Microsoft:** confirmar si se restringe exclusivamente al tenant institucional (`MICROSOFT_TENANT_ID`).
