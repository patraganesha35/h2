# MealPass Database Backup & Disaster Recovery Guide

Version: `0.12.0`  
Last Updated: 2026-12-01

## 1. Critical Data Protected

- **Multi-Tenant Governance & Auth**: `users`, `auth_sessions`, `refresh_tokens`, `hotels`, `hotel_memberships`, `audit_logs`
- **Menus, QR & Attendance**: `food_items`, `menus`, `menu_items`, `hotel_qr_codes`, `attendance_records`
- **Financial & Credit Ledgers**: `meal_plans`, `subscriptions`, `payment_orders`, `payments`, `refunds`, `webhook_events`, `credit_accounts`, `credit_transactions`
- **Platform SaaS Billing**: `platform_plans`, `hotel_platform_subscriptions`, `platform_invoice_payments`

## 2. Automated & Manual Backup Procedure

Use [backup_postgres.sh](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/deploy/scripts/backup_postgres.sh) (uses compressed `pg_dump --format=custom --compress=9` + `.sha256` checksum):

```bash
# Directly on host / DB container network:
POSTGRES_SERVER=127.0.0.1 \
POSTGRES_DB=mealpass_prod \
POSTGRES_USER=mealpass_prod_user \
PGPASSWORD="<db-password>" \
./deploy/scripts/backup_postgres.sh ./backups
```

Or via running Docker Compose Postgres service:
```bash
docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U mealpass_prod_user -d mealpass_prod -Fc -Z 9 \
  > backups/mealpass_prod_$(date -u +%Y%m%dT%H%M%SZ).dump
```

### Recommended Retention Schedule
- **Hourly**: Off-site encrypted object storage sync (WAL / snapshot if managed Postgres RDS).
- **Daily**: Compressed logical `pg_dump` retained for 30 days.
- **Weekly / Pre-Migration**: Verified archive retained for 12 months before any schema migration (`alembic upgrade`).

## 3. Restore & Verification Procedure

Use [restore_postgres.sh](file:///c:/Users/patra/OneDrive/Desktop/coading/food-subscription/deploy/scripts/restore_postgres.sh):

1. Stop API and worker writers cleanly to prevent partial writes during restore:
   ```bash
   docker compose -f docker-compose.prod.yml stop backend worker
   ```
2. Verify checksum and restore inside a single atomic transaction:
   ```bash
   POSTGRES_SERVER=127.0.0.1 \
   POSTGRES_DB=mealpass_prod \
   POSTGRES_USER=mealpass_prod_user \
   PGPASSWORD="<db-password>" \
   ./deploy/scripts/restore_postgres.sh backups/mealpass_mealpass_prod_<timestamp>.dump
   ```
3. Run post-restore sanity checks:
   ```bash
   docker compose -f docker-compose.prod.yml run --rm backend alembic current
   docker compose -f docker-compose.prod.yml start backend worker
   curl -fsS http://127.0.0.1/api/v1/health/ready
   ```
4. Confirm financial/credit integrity: run Super Admin background reconciliation (`POST /api/v1/admin/jobs/run/payment_reconciliation`) and verify ledger totals in `/admin` monitoring.
