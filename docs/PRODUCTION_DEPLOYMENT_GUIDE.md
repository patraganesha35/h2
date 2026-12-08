# MealPass Production Deployment Guide

Version: `0.12.0`  
Last Verified: 2026-12-01

## 1. Architecture Topology

Production runs as five isolated services defined in [docker-compose.prod.yml](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/docker-compose.prod.yml) (and staging in [docker-compose.staging.yml](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/docker-compose.staging.yml)):

| Service | Image / Build | Purpose | Health Check |
|---|---|---|---|
| `postgres` | `postgres:16-alpine` | Primary multi-tenant transactional DB with PostgreSQL RLS | `pg_isready` |
| `redis` | `redis:7-alpine` | Optional job queue & notification coordination store | `redis-cli ping` |
| `backend` | [backend/Dockerfile.prod](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/backend/Dockerfile.prod) | FastAPI async API running as non-root user `mealpass` (`--workers 4`) | `GET /api/v1/health/ready` |
| `worker` | [backend/Dockerfile.prod](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/backend/Dockerfile.prod) | Dedicated background automation runner (`app.worker --daemon`) | Process supervisor |
| `frontend` | [frontend/Dockerfile.prod](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/frontend/Dockerfile.prod) | Multi-stage Vite build served by `nginx:1.27-alpine` with [nginx.conf](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/deploy/nginx/nginx.conf) | `GET /health-ui` |

> [!IMPORTANT]
> Never deploy live payment credentials automatically. Both [.env.staging.example](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/.env.staging.example) and [.env.production.example](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/.env.production.example) keep `ALLOW_LIVE_PAYMENTS=False` and `RAZORPAY_MODE=razorpay_test_api` by default.

## 2. Environment Variables & Startup Guardrails

At container startup, `Settings.validate_runtime_security()` in [config.py](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/backend/app/core/config.py) enforces fail-fast guardrails when `ENVIRONMENT` is `staging` or `production`:

1. `SECRET_KEY` must be at least 32 characters and must not contain template defaults (`change-this`).
2. `RAZORPAY_WEBHOOK_SECRET` and `POSTGRES_PASSWORD` must not retain default CI/local strings.
3. `DEBUG` must be `False` in `production`, and `COOKIE_SECURE` cannot be explicitly forced to `False`.
4. `CORS_ORIGINS` must list explicit HTTPS origins (wildcards `*` are rejected outside development).
5. `ALLOW_LIVE_PAYMENTS=True` is blocked if `RAZORPAY_MODE=sandbox_local` or `rzp_test_*` / placeholder secrets are present.
6. OpenAPI/Swagger (`/api/v1/docs`, `/api/v1/redoc`, `/api/v1/openapi.json`) are disabled automatically in `production` unless `ALLOW_SWAGGER_DOCS_IN_PRODUCTION=True`.

## 3. Database Migration Procedure (Alembic)

Migrations `0001` through `0009` (`0009_phase11_platform_admin_billing.py`) live in `backend/alembic/versions/`.

1. Take a pre-migration PostgreSQL backup using `deploy/scripts/backup_postgres.sh`.
2. Verify current head before applying migrations:
   ```bash
   docker compose -f docker-compose.prod.yml run --rm backend alembic current
   ```
3. Apply migrations forward (executed automatically on `backend` container boot, or explicitly beforehand):
   ```bash
   docker compose -f docker-compose.prod.yml run --rm backend alembic upgrade head
   ```
4. Confirm readiness:
   ```bash
   curl -fsS http://127.0.0.1/api/v1/health/ready
   ```

## 4. Staging & Production Rollout Steps

### Staging Deployment
```bash
cp .env.staging.example .env.staging
# Populate staging secrets from secret manager (keep ALLOW_LIVE_PAYMENTS=False)
docker compose -f docker-compose.staging.yml up -d --build
```

### Production Deployment
```bash
cp .env.production.example .env.production
# Inject production secrets from Vault / cloud secret manager
docker compose -f docker-compose.prod.yml up -d --build
```

Put TLS termination (e.g., AWS ALB, Cloudflare, or Let's Encrypt reverse proxy passing `X-Forwarded-Proto: https`) in front of Nginx port 80 so `COOKIE_SECURE=True`, HSTS headers, and smartphone camera permissions (`getUserMedia` requires HTTPS outside localhost) operate cleanly.

## 5. CI/CD Pipeline

[ci.yml](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/.github/workflows/ci.yml) executes on pushes/PRs to `main` and `develop`:
1. `backend-tests`: installs Python 3.12 dependencies and executes `pytest tests -v`.
2. `frontend-verification`: runs `npm ci`, `npm run lint` (`tsc --noEmit` + `scripts/lint-audit.mjs`), `npm run build`, and `npm test` (`vitest run`).
3. `docker-build-check`: verifies both `Dockerfile.prod` images compile cleanly.

## 6. Health Checks & Monitoring

- **Liveness**: `GET /api/v1/health/live` returns `200 OK` while the ASGI process is responsive.
- **Readiness**: `GET /api/v1/health/ready` verifies database connectivity and returns `503 Service Unavailable` if PostgreSQL is unreachable.
- **Structured Logging**: Outside `development` (or when `LOG_FORMAT=json`), [logging.py](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/backend/app/core/logging.py) emits single-line JSON logs with automatic bearer/password/secret redaction and `X-Request-ID` response tracing.
- **Super Admin Console**: `/admin` displays live database/Redis/failed-job status, security events, failed payment events, and immutable audit logs (`GET /api/v1/admin/monitoring`).
