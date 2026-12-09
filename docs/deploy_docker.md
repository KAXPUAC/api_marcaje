# Despliegue con Docker (Beta y Producción)

La aplicación utiliza **una sola imagen Docker multi-stage** ([Dockerfile](../Dockerfile)) y archivos override de Compose para aislar completamente **Beta** y **Producción** (contenedores, redes, puertos y volúmenes SQLite separados).

Cada entorno se despliega desde su propia carpeta o servidor con su archivo **`.env` independiente en la raíz del proyecto** (nunca se comparte entre ambientes ni se copia dentro de la imagen Docker; `.dockerignore` excluye `.env` y Docker Compose lee `./.env` desde la raíz del proyecto en el host).

> **Requisito:** Docker Compose v2 (`docker compose`, versión `2.4+`) para soporte nativo de `name:` y `deploy.resources.limits`.

| Ambiente | Proyecto Compose | Contenedor | Puerto por defecto | Docs (`/docs`) | Archivo de entorno |
| --- | --- | --- | --- | --- | --- |
| **Beta** | `api-marcaje-beta` | `api-marcaje-beta` | `8001 -> 8000` | Habilitado (`true`) | `./.env` (propio de Beta) |
| **Producción** | `api-marcaje-prod` | `api-marcaje-prod` | `8000 -> 8000` | Deshabilitado (`false`) | `./.env` (propio de Producción) |

---

## 1. Preparar el archivo `.env` en cada entorno

En la raíz del proyecto de **cada entorno** (Beta y Producción por separado, fuera de Git):

```bash
cp .env.example .env
chmod 600 .env
```

Configura en cada `.env` valores propios y aislados:
- **Claves JWT (`SECRET_KEY_UG`):** es una clave propia de esta API (no proviene de Oracle/UG); genera una distinta por ambiente con `openssl rand -hex 32`.
- **Puertos (`API_PORT`):** `8001` en Beta y `8000` en Producción (si hay Nginx/Traefik en el mismo host, deja `API_BIND_IP=127.0.0.1` y configura `TRUSTED_PROXY_IPS`, por ejemplo `127.0.0.1,172.16.0.0/12`, que también se pasa a Uvicorn vía `--forwarded-allow-ips`).
- **CORS (`CORS_ORIGINS`):** dominios exactos del frontend de cada ambiente separados por coma.
- **Documentación (`ENABLE_DOCS`):** `true` en Beta y `false` en Producción (en producción es `false` por defecto).
- **Zona horaria (`TZ`):** `America/Guatemala` por defecto en la imagen.
- **Etiqueta de imagen (`IMAGE_TAG`):** déjala comentada en `.env` para que cada ambiente use su etiqueta natural (`:beta` y `:prod`) sin sobrescribirse; pásala por consola solo cuando promuevas una versión etiquetada (Opción B).
- **Oracle / AWS S3 / Cognito:** apunta el `.env` de Beta a los recursos/bucket de pruebas si corresponde. `COGNITO_IDENTITY_POOL_ID` es obligatoria al iniciar la API (formato `region:uuid`).

---

## 2. Desplegar Beta (desde la raíz del proyecto de Beta)

```bash
docker compose -f docker-compose.yml -f docker-compose.beta.yml up -d --build
```

Verificar estado, salud y logs:

```bash
docker compose -f docker-compose.yml -f docker-compose.beta.yml ps
docker compose -f docker-compose.yml -f docker-compose.beta.yml logs -f api
curl -s http://127.0.0.1:8001/health/live
curl -s http://127.0.0.1:8001/health
```

> **Healthchecks:** Docker valida periódicamente `GET /health/live` (proceso + SQLite local, sin abrir conexiones a Oracle cada 30s). Usa `GET /health` para diagnóstico completo incluyendo conectividad a Oracle.

---

## 3. Desplegar Producción (desde la raíz del proyecto de Producción)

### Opción A: Construir y levantar Producción directamente

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

### Opción B (Recomendada si ambos corren en el mismo servidor): Promover la misma imagen probada en Beta

```bash
# 1. En la carpeta de Beta: construir una versión etiquetada (ej. 1.0.0) y probar
IMAGE_TAG=1.0.0 docker compose -f docker-compose.yml -f docker-compose.beta.yml up -d --build

# 2. En la carpeta de Producción: promover exactamente esa imagen sin reconstruir
IMAGE_TAG=1.0.0 docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --no-build
```

Verificar Producción:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
curl -s http://127.0.0.1:8000/health/live
curl -s http://127.0.0.1:8000/health
```

---

## 4. Respaldos de SQLite por ambiente

Cada ambiente tiene sus propios volúmenes (`api-marcaje-beta_api_sqlite*` y `api-marcaje-prod_api_sqlite*`) con permisos para `appuser` (UID `10001`):

```bash
# Respaldo de Producción (desde la carpeta de Producción)
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T api python scripts/backup_sqlite.py

# Respaldo de Beta (desde la carpeta de Beta)
docker compose -f docker-compose.yml -f docker-compose.beta.yml exec -T api python scripts/backup_sqlite.py
```

> **Nota sobre volúmenes migrados:** los volúmenes creados por primera vez heredan automáticamente permisos `10001:10001`. Si reutilizas un volumen creado con una versión anterior de la imagen (donde `/backups` pertenecía a `root`), ajusta su propietario una sola vez a `10001:10001`.

---

## 5. Detener o reiniciar un ambiente sin afectar al otro

```bash
# Reiniciar solo Beta (desde la carpeta de Beta)
docker compose -f docker-compose.yml -f docker-compose.beta.yml restart

# Reiniciar solo Producción (desde la carpeta de Producción)
docker compose -f docker-compose.yml -f docker-compose.prod.yml restart
```
