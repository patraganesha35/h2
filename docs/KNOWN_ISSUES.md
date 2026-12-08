# MealPass Known Issues & Pre-Launch Operational Notes

Version: `0.12.0`  
Last Updated: 2026-12-01

## 1. Known Limitations & Architecture Notes

1. **In-Memory Rate Limiter Scope Across Multi-Worker Processes**
   - `scan_rate_limiter` and `auth_rate_limiter` in [rate_limit.py](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/backend/app/core/rate_limit.py) store sliding windows per Python worker process. In production with `--workers 4` (or multiple containers), effective per-IP limits scale per worker.
   - **Mitigation / Next Step**: Enable Nginx `limit_req_zone` or upgrade `SlidingWindowRateLimiter` to use Redis sorted sets before high-traffic public launch.

2. **Local Uploaded Media Storage**
   - `save_food_image` writes validated food images to local disk (`/app/uploads` mounted as a Docker volume `prod_uploads_data` in [docker-compose.prod.yml](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/docker-compose.prod.yml)).
   - **Mitigation / Next Step**: Single-host Docker deployments work cleanly via shared volume; multi-node Kubernetes/ECS deployments should back `/uploads` with S3/R2 or EFS.

3. **Frontend Main Bundle Chunk Size (`~873 kB` minified / `~245 kB` gzipped)**
   - Vite builds cleanly with a chunk-size advisory because all route pages share a single bundle.
   - **Mitigation / Next Step**: Add `React.lazy` route-based code splitting in `AppRoutes.tsx` if targeting ultra-low-bandwidth mobile networks.

4. **Test Database Engine Parity (SQLite vs PostgreSQL RLS)**
   - Automated backend `pytest` runs cleanly against `sqlite+aiosqlite` by default (`conftest.py`) unless `TEST_DATABASE_URL` points to PostgreSQL. PostgreSQL RLS policies (`0003`–`0008` migrations) only execute inside live PostgreSQL.
   - **Pre-Launch Gate**: Run staging deployment (`docker-compose.staging.yml`) against PostgreSQL 16 and verify `alembic upgrade head` + RLS smoke test before opening traffic.

5. **Deferred Channel (`WHATSAPP_ENABLED=False`)**
   - WhatsApp notifications remain intentionally disabled for a future release per Phase 10 specification (`IN_APP`, `EMAIL`, and `PUSH` are active).

6. **Live Payment Activation Gate**
   - `ALLOW_LIVE_PAYMENTS` defaults to `False`. Switching to live Razorpay processing requires explicit production key rotation via secret manager, webhook URL registration (`https://<domain>/api/v1/subscriptions/webhooks/razorpay`), and finance sign-off.
