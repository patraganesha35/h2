# MealPass — Campus Food Subscription Platform

MealPass is a multi-tenant food subscription platform engineered for campus dining halls and partner mess/hotels.

## Implementation Status

- **Phase 1 — Full-Stack Project Foundation**: Complete (FastAPI async API, PostgreSQL + Alembic, React + TypeScript + Vite + Tailwind + shadcn/ui).
- **Phase 2 — Authentication and Authorization**: Complete
  - **User Registration & Identity**: Full name, unique normalized email and phone number, password confirmation, and Argon2id password hashing (`argon2-cffi`).
  - **Session & Token Security**: Short-lived JWT access tokens (`Authorization: Bearer`, stored in memory on the client), rotating opaque refresh tokens stored as SHA-256 hashes in `auth_sessions` / `refresh_tokens` via `HttpOnly` cookies, reuse detection revoking compromised sessions, double-submit CSRF protection (`X-CSRF-Token`), logout/session revocation (`POST /api/v1/auth/logout`, `POST /api/v1/auth/logout-all`, `DELETE /api/v1/auth/sessions/{id}`), `GET /api/v1/auth/me`, and single-use password reset tokens (`POST /api/v1/auth/password-reset/request`, `POST /api/v1/auth/password-reset/confirm`).
  - **Multi-Tenant Roles & Dependencies**: Platform role (`SUPER_ADMIN`) and hotel-scoped membership roles (`HOTEL_OWNER`, `HOTEL_MANAGER`, `HOTEL_STAFF`, `STUDENT`) via `hotels` and `hotel_memberships`, allowing a user to hold different roles at different hotels. Reusable FastAPI dependencies in `backend/app/api/deps.py` (`get_current_user`, `require_platform_admin`, `require_hotel_owner`, `require_hotel_manager`, `require_hotel_staff`, `require_hotel_member`, `require_hotel_student`, `require_student`).
  - **Frontend Auth & RBAC**: Live `/register`, `/login`, `/forgot-password`, `/reset-password`, `/dashboard`, `/unauthorized` (401), `/forbidden` (403), `ProtectedRoute` guards, silent refresh & session-expiration handling in Axios, and role/hotel-scoped workspace switching in `DashboardLayout`.
  - **Tests**: Backend `pytest` suite (`14` Phase 1+2 tests) and frontend `vitest` suite.
- **Phase 3 — Multi-Hotel Management**: Complete
  - **Hotel Onboarding & Lifecycle**: `POST /api/v1/hotels/onboard` collects hotel name, owner info, phone, email, full address, city, state, PIN code, description, logo/images, and 7-day operating hours. Hotels begin in `PENDING` status (`APPROVED`, `REJECTED`, `SUSPENDED` transitions via `SUPER_ADMIN` at `/api/v1/admin/hotels/{id}/approve|reject|suspend`). New hotels are never publicly bookable or discoverable until `APPROVED`.
  - **Hotel Owner Dashboard & Staff Management**: Overview (`GET /api/v1/hotels/{id}/overview`), profile editing (`PATCH /profile`), operating hours (`PUT /operating-hours`), owner-only settings (`GET/PUT /settings`), staff invitations (`POST /staff/invite`), role switching (`PATCH /staff/{membership_id}`), deactivation (`DELETE /staff/{membership_id}`), and audited staff activity (`GET /staff/activity`). `HOTEL_STAFF` and `HOTEL_MANAGER` are blocked (`403`) from owner-only settings and payments.
  - **Student Discovery**: `GET /api/v1/discover/hotels`, `GET /api/v1/discover/hotels/cities`, and `GET /api/v1/discover/hotels/{id}` provide paginated browsing, name search, city filter, operating hours, and published meal plans exclusively for `APPROVED` active hotels.
  - **Multi-Tenancy & PostgreSQL RLS**: Tenant isolation enforced via `require_hotel_*` dependencies, explicit `hotel_id` scoping, and transaction-local PostgreSQL Row-Level Security (`set_config('app.current_hotel_id', ..., true)` in `backend/app/core/tenancy.py` + `0003_phase3_multi_hotel_rls.py`) across `meal_plans`, `menus`, `subscriptions`, `attendance_records`, `payments`, `hotel_invitations`, `audit_logs`, and `hotel_memberships`.
  - **Tests**: Backend `pytest` suite (`18` tests including onboarding approval gating, discovery filtering/pagination, staff permissions, and strict cross-hotel isolation across students, subscriptions, attendance, menus, payments, and reports) and frontend `vitest` suite (`11` tests).
- **Phase 4 — Meal Plans and Menu Management**: Complete
  - **Food Item Catalog & Media**: Create/edit food items, vegetarian/non-vegetarian tagging, pricing, availability notes, archive/restore (`POST /api/v1/hotels/{id}/food-items/{item_id}/archive|restore`), and image uploads (`POST /api/v1/hotels/{id}/uploads/image`, served under `/uploads`).
  - **Meal Types**: Auto-seeded standard meal types (`BREAKFAST`, `LUNCH`, `EVENING_SNACKS`, `DINNER`) plus custom hotel-specific meal types (`POST /api/v1/hotels/{id}/meal-types`).
  - **Daily & Weekly Menus with Historical Accuracy**: Date-based daily menu publishing (`PUT /api/v1/hotels/{id}/menus/daily`), 7-day weekly menu scheduling (`POST /api/v1/hotels/{id}/menus/weekly`), multiple food items per slot with per-slot availability, portion caps, and optional customization options. Past dates (`menu_date < today`) are strictly locked, and `menu_items` snapshot food item details so past published menus retain historical accuracy.
  - **Subscription Plans & Meal Selection Preparation**: `WEEKLY`, `MONTHLY`, `CUSTOM`, `FIXED_CREDIT`, and `CALENDAR_BASED` plans (`POST /api/v1/hotels/{id}/plans`) defining included meal types, credits or eligible days, validity, credit expiry, rollover policy, cancellation deadline, and meal selection policy (`DAILY_SELECTION`, `WEEKLY_SELECTION`, `FIXED_HOTEL_MENU`, `HYBRID_SELECTION`). Meal selections (`POST /api/v1/hotels/{id}/meal-selections`) enforce item availability, portion counts, and required customizations. No payment processing in this phase.
  - **Frontend**: Added `/hotel/foods` (food catalog & image upload), `/hotel/menus` (menu calendar & custom meal types), `/hotel/plans` (plan creation & `SubscriptionPlanCard`s), and `/student/menus` (`StudentMenuBrowser` integrated into discovery & student portal).
  - **Tests**: Backend `pytest` suite (`22` total tests) and frontend `vitest` suite (`15` total tests).
- **Phase 5 — Subscriptions and Payments**: Complete
  - **Subscription Lifecycle & Rules**: Students select an `APPROVED` partner hotel and published plan, review validity/expiry/rollover/cancellation rules, select a start date (`>= today`), review credit/validity breakdown, confirm terms, and create a `PENDING_PAYMENT` subscription order (`POST /api/v1/subscriptions/orders`). Supports `PENDING_PAYMENT`, `ACTIVE`, `EXPIRED`, `CANCELLED`, `SUSPENDED`, and `REFUNDED`, date-based expiry transitions (`ACTIVE -> EXPIRED`), and automatic `STUDENT` hotel membership provisioning upon verified payment.
  - **Razorpay Test Integration & Provider Abstraction**: `PaymentProvider` abstraction (`RazorpayTestProvider` in `backend/app/services/payment_provider.py`) enforces `ALLOW_LIVE_PAYMENTS=False` (rejecting `rzp_live_*` keys unless explicitly permitted), creates server-side orders, verifies Razorpay checkout HMAC-SHA256 signatures (`POST /api/v1/subscriptions/{id}/verify-payment`), and handles signed idempotent webhooks (`POST /api/v1/subscriptions/webhooks/razorpay` via `webhook_events`).
  - **Critical Financial Controls**: Never trusts client-side success alone, never issues credits twice (`credits_issued` guard inside DB transactions), never activates paid passes without verified online capture or `HOTEL_OWNER` manual offline confirmation, maintains an append-only immutable `payments` & `refunds` ledger, and provides owner-only manual offline payments (`POST /api/v1/hotels/{id}/payments/manual`), refunds (`POST /api/v1/hotels/{id}/payments/{payment_id}/refund`), and order reconciliation (`POST /api/v1/hotels/{id}/payments/reconcile`).
  - **Frontend**: Added `/checkout`, `/payments/status/:subscriptionId`, `/subscriptions/:subscriptionId/confirmation`, `/student/subscriptions`, and owner-only `/hotel/payments`.
  - **Tests**: Backend `pytest` suite (`26` total tests, including `4` Phase 5 test suites covering duplicate webhooks, failed payments, checkout verification, double-credit prevention, manual payments, refunds, reconciliation, date expiry, and tenant isolation) and frontend `vitest` suite (`18` total tests).
- **Phase 6 — Meal Credit and Cancellation Engine**: Complete
  - **Credit Accounts & Immutable Ledger**: Every activated credit subscription receives a `CreditAccount` (`credit_accounts`) and an append-only `CreditTransaction` ledger (`credit_transactions` guarded by SQLAlchemy immutability hooks and PostgreSQL RLS) supporting `INITIAL_CREDIT`, `MEAL_CONSUMED`, `MEAL_CANCELLED`, `HOTEL_CLOSED`, `ADMIN_ADJUSTMENT`, `REFUND_ADJUSTMENT`, and `EXPIRY` with `account_id`, signed `amount`, `balance_after`, `transaction_type`, `reference_id`, `description`, timestamp, and `created_by_user_id`.
  - **Credit Accounting & Rollover**: Handles initial credit issuance, credit deduction, cancellation restoration, owner-only manual adjustments, hotel closures, refund clearing, date-based & grace-period expiry (`EXPIRE_ON_END`, `EXPIRE_AFTER_GRACE_DAYS`, `CARRY_FORWARD_LIMITED`), rollover policies (`NO_ROLLOVER`, `PARTIAL_ROLLOVER`, `FULL_ROLLOVER`), and ledger-sum reconciliation using row locking (`SELECT ... FOR UPDATE`) and unique idempotency constraints.
  - **Cancellation System & Hotel-Local Timezone Settings**: Enforces cancellations strictly before the hotel-local deadline (`ZoneInfo` timezone configurable by `HOTEL_OWNER` alongside per-meal service windows/cutoff deadlines, expiry/rollover defaults, service days, and validity bounds), explains missed deadlines clearly, blocks duplicate cancellations, consumed meals, and post-service cancellations, prevents duplicate credit restoration under simultaneous requests, and updates hotel expected meal counts.
  - **Frontend**: Added `/student/wallet` (`MealWalletPage` with balance KPIs, immutable ledger history, upcoming meals, cancellation confirmation, and credit restoration confirmation) and extended `HotelDashboard` Owner Settings with timezone, per-meal cutoffs, rollover/expiry policies, service days, and validity bounds.
  - **Tests**: Backend `pytest` suite (`30` total tests across `7` test modules) and frontend `vitest` suite (`20` total tests across `5` test files).
- **Phase 7 — Permanent Hotel QR & Attendance System**: Complete
  - **Permanent Single-QR Counter Architecture (No Dynamic Rotation)**: Each `APPROVED` hotel receives exactly one permanent opaque QR code (`mp_qr_<secrets.token_urlsafe(24)>` in `hotel_qr_codes`), never auto-rotated daily or every 30–60s. Only an opaque token / scan URL (`/student/scanner?qr=<token>`) is encoded—never student, subscription, or sensitive hotel data. Owners can download printable SVG/PNG assets or revoke & replace compromised QRs (`POST /api/v1/hotels/{id}/qr/revoke-replace`) with mandatory reason and audit logs.
  - **Student Scan & Atomic Check-In Flow**: `POST /api/v1/attendance/scan` resolves the permanent QR token, checks rate limits (`SCAN_RATE_LIMIT_PER_MINUTE`), and returns only the authenticated student's active subscriptions at that hotel along with current meal eligibility. `POST /api/v1/attendance/check-in` runs a 12-point server-side check under row locking (`SELECT ... FOR UPDATE`), records `attendance_records` with client idempotency key support (`uq_attendance_student_idempotency`) and one-per-meal-per-date unique protection (`uq_attendance_sub_date_meal`), and atomically deducts `MEAL_CONSUMED (-1)` from the credit account.
  - **Frontend**: Added `/student/scanner` (`StudentScannerPage` with HTML5 camera QR scan & fallback code input, multi-subscription selector, meal confirmation, and server result) and owner-only `/hotel/attendance` (`HotelAttendancePage` with permanent QR display, SVG/PNG download, print card, revoke & replace dialog, service open/close toggles, and live attendance summary).
- **Phase 8 — Hotel Owner and Staff SaaS Dashboard**: Complete
  - **SaaS Sidebar & Role Differentiation (`HOTEL_OWNER` vs `HOTEL_MANAGER` vs `HOTEL_STAFF`)**: Complete responsive sidebar navigation (`Overview`, `Students`, `Subscriptions`, `Meal Plans`, `Food Items`, `Weekly Menus`, `QR Attendance`, `Attendance History`, `Meal Credits`, `Payments`, `Reports`, `Staff Management`, `Hotel Settings`) scoped strictly per hotel role on both backend (`require_hotel_*`) and frontend (`ProtectedRoute` + sidebar visibility):
    - **`HOTEL_OWNER`**: Full access across all 13 sections including Monthly Revenue KPI, `QR Attendance`, `Attendance History` & CSV/Excel exports, `Payments` & refunds, `Reports` (all 6 datasets), owner manual credit adjustments, staff management/invitations, and `Hotel Settings`.
    - **`HOTEL_MANAGER`**: Operations access across `Overview` (revenue hidden), `Students` (attendance history hidden), `Subscriptions`, `Meal Plans`, `Food Items`, `Weekly Menus`, `Meal Credits` (hotel closures only), and `Staff Management` (no settings, payments, QR attendance, or reports).
    - **`HOTEL_STAFF`**: Frontline shift access restricted to `Overview` (revenue hidden), `Students` directory & credits (attendance history hidden), and `Weekly Menus`.
  - **Real Backend Analytics, Directory, Exports & Reports**:
    - `GET /api/v1/hotels/{id}/dashboard/overview`: Live active students, today's expected meals, checked-in students, cancelled meals, pending arrivals, active & expiring subscriptions (7d), 7-day daily trend, expiring-soon student list, and owner-only monthly revenue.
    - `GET /api/v1/hotels/{id}/dashboard/students` & `/{student_user_id}`: Searchable, filterable (`all|active|expiring|inactive`) student directory plus student profile view with subscription history, credit ledger, and owner-only attendance history.
    - `GET /api/v1/hotels/{id}/dashboard/subscriptions`: Searchable & status-filterable hotel subscriptions table.
    - `GET /api/v1/hotels/{id}/dashboard/attendance/history` & `/export`: Date-range, meal-type, and student-search filtered attendance history table with downloadable CSV and Excel (`.xls`) exports (`HOTEL_OWNER` only).
    - `GET /api/v1/hotels/{id}/dashboard/reports`: Owner-only comprehensive reports engine returning daily attendance, monthly attendance, meal consumption, subscription, payment, and credit ledger datasets.
  - **Tests**: Backend `pytest` suite (`35` passed across `9` test modules) and frontend `vitest` suite (`26` passed across `7` test files).
- **Phase 9 — Student Application & PWA**: Complete
  - **Mobile-First 9-Item Navigation & PWA**: Responsive mobile drawer + bottom quick-nav bar (`Home`, `Explore Hotels`, `My Subscriptions`, `My Meals`, `Scan QR`, `Meal Wallet`, `Attendance History`, `Payments`, `Profile`), installable Progressive Web App (`manifest.webmanifest`, `pwa-icon.svg`, network-first `sw.js` bypassing `/api/`, and `beforeinstallprompt` install hook).
  - **Live Student Experience (Zero Fake Data)**:
    - **Home (`/student`)**: Real welcome banner, remaining meal credits KPI, active subscriptions, live today's published menus across subscribed hotels, upcoming meals with cutoff deadlines, and Quick Scan QR action.
    - **Explore Hotels (`/discover` & `/student/explore`)**: Hotel photos gallery, starting plan price (`min_plan_price_paise`), food options catalog (`food_options`), operating hours, meal plans, and direct checkout flow (`/checkout` -> `/payments/status/:subscriptionId` -> `/subscriptions/:subscriptionId/confirmation`).
    - **My Meals (`/student/menus`)**: Daily & 7-day Weekly menu browser, meal item selection, upcoming/selected meal list with hotel-local cancellation deadlines, meal status (`AVAILABLE`, `RESERVED`, `CANCELLED`, `CONSUMED`, `HOTEL_CLOSED`), and inline meal cancellation.
    - **Meal Wallet (`/student/wallet`)**: Real ledger totals for Available, Consumed, Restored, and Expired credits alongside Reserved/Rollover balances and immutable ledger transaction history.
    - **Camera QR Scanner (`/student/scanner`)**: Dual-engine `BarcodeDetector` + `jsqr` camera frame decoder with explicit permission/device/HTTPS error guidance and fallback QR entry.
    - **Attendance History (`/student/attendance`)**: Backed by `GET /api/v1/attendance/history`, displaying Date, Hotel, Meal Type, Food Served from published menus, and Check-In Status.
    - **Payments (`/student/payments`)**: Backed by `GET /api/v1/subscriptions/my-payments`, listing online Razorpay captures, offline manual receipts, failed attempts, and refunds.
  - **Tests**: Backend `pytest` suite (`36` passed across `10` test modules, including full registration-to-check-in student journey in `test_student_app.py`) and frontend `vitest` suite (`29` passed across `8` test files, including `student_app.test.tsx`).
- **Phase 10 — Notifications and Automation**: Complete
  - **10 Notification Events (`notifications`)**: `ACCOUNT_REGISTRATION`, `SUBSCRIPTION_PURCHASE`, `PAYMENT_CONFIRMATION`, `SUBSCRIPTION_EXPIRY_REMINDER`, `MEAL_CANCELLATION`, `CREDIT_RESTORATION`, `SUCCESSFUL_ATTENDANCE`, `WEEKLY_MENU_PUBLICATION`, `HOTEL_CLOSURE`, and `SUBSCRIPTION_RENEWAL`.
  - **Multi-Channel Delivery (`notification_deliveries` & `push_subscriptions`)**: Supports `IN_APP` (real-time bell badge & `/notifications` center), `EMAIL` (`log` or SMTP transport), and Browser `PUSH` (Service Worker `push` handler + `POST /api/v1/notifications/push-subscriptions` + VAPID config), with `WHATSAPP` reserved as an optional deferred channel (`WHATSAPP_ENABLED=False`). Includes exponential-backoff retries (`RETRYING`), error logging, and `dedup_key` duplicate prevention.
  - **6 Background Jobs (`job_service.py` & standalone `app/worker.py`)**: Implements `expiry_reminders`, `daily_meal_prep_summaries`, `qr_session_cleanup` (never deactivates active permanent hotel QR codes), `scheduled_notifications`, `monthly_report_generation` (`generated_reports`), and `payment_reconciliation` with optional Redis queue/distributed locks (`redis>=5.0.0`), automatic retries, `job_key` duplicate prevention, and Super Admin console triggers (`GET /api/v1/admin/jobs/runs`, `POST /api/v1/admin/jobs/run/{job_name}`). Critical attendance, credit, and payment operations execute atomically without depending on background jobs.
  - **Extended Reporting & CSV/Excel Exports**: `GET /api/v1/hotels/{id}/dashboard/reports` & `GET /api/v1/hotels/{id}/dashboard/reports/export?format=csv|excel` cover Daily Attendance, Weekly Meal Consumption, Monthly Subscriptions, Revenue, Unused Meal Credits, and Cancellation Statistics.
  - **Tests**: Backend `pytest` suite (`38` passed across `11` test modules) and frontend `vitest` suite (`32` passed across `9` test files).
- **Phase 11 — Platform Super Admin (`SUPER_ADMIN`)**: Complete
  - **Platform Overview & Growth (`GET /api/v1/admin/overview`)**: Total registered hotels, approved/pending/rejected/suspended hotel counts, total users, active student subscriptions, active hotel SaaS plans, strictly separated hotel SaaS `platform_revenue_paise` vs `student_food_gmv_paise`, MoM growth percentages, and 6-month `monthly_growth` telemetry.
  - **Partner Hotel Lifecycle & Profile Inspection**: Inspect complete hotel profiles (`GET /api/v1/admin/hotels/{hotel_id}/profile` showing owner, staff/student counts, meal plans, permanent QR status, platform SaaS plan, and audit logs), approve/reject/suspend hotels, reactivate suspended or rejected hotels (`POST /api/v1/admin/hotels/{hotel_id}/reactivate`), and suspend/reactivate user accounts (`POST /api/v1/admin/users/{user_id}/status`) with automatic active session revocation.
  - **Separate Platform SaaS Billing (`platform_plans`, `hotel_platform_subscriptions`, `platform_invoice_payments`)**: Auto-seeded 5-tier SaaS plans for partner hotels (`FREE`, `BASIC`, `GROWTH`, `BUSINESS`, `ENTERPRISE`), plan configuration & creation (`GET/POST /api/v1/admin/platform-plans`, `PATCH /api/v1/admin/platform-plans/{plan_id}`), and hotel subscription management (`GET /api/v1/admin/hotel-subscriptions`, `POST /api/v1/admin/hotels/{hotel_id}/platform-subscription`, `PATCH /api/v1/admin/hotel-subscriptions/{sub_id}`) kept completely separate from student food subscriptions (`meal_plans`, `subscriptions`, `payments`).
  - **Audit, Monitoring & Audited Adjustments**: Live monitoring (`GET /api/v1/admin/monitoring`) surfacing platform activity, hotel onboarding activity, security events (failed logins, session revocations, suspensions, password resets), failed payment events, suspended accounts, and database/Redis/background-job health. Super Admin never silently mutates historical attendance, credit, or payment records—credit corrections execute through `POST /api/v1/admin/hotels/{hotel_id}/audited-credit-adjustment` requiring a mandatory reason and appending immutable `ADMIN_ADJUSTMENT` + `audit_logs` records.
  - **Frontend**: Upgraded `AdminDashboard` (`/admin`) with overview KPIs, 6-month growth chart, hotel profile inspection & reactivation, 5-tier Platform SaaS Billing management, user governance, monitoring console, and audited adjustment workflow (`SUPER_ADMIN` sidebar includes `Platform Billing`).
  - **Tests**: Backend `pytest` suite (`40` passed across `12` test modules, enforcing `403 Forbidden` across `STUDENT`, `HOTEL_OWNER`, `HOTEL_MANAGER`, and `HOTEL_STAFF` on every admin endpoint) and frontend `vitest` suite (`34` passed across `10` test files).
- **Phase 12 — Production Readiness Audit & Deployment**: Complete
  - **Security & Runtime Hardening**: Added fail-fast production startup guardrails in `Settings.validate_runtime_security()`, explicit credentialed CORS origin validation, structured JSON logging with secret redaction, HTTP security headers + `X-Request-ID` middleware (`nosniff`, `DENY`, `Permissions-Policy: camera=(self)`, HSTS outside dev, `no-store` on auth routes), production Swagger disablement, PNG/JPEG/WebP binary magic-byte upload checks, and auth endpoint rate limiting (`AUTH_RATE_LIMIT_PER_MINUTE`).
  - **Health Probes & Frontend Resilience**: Added `/api/v1/health/live` and `/api/v1/health/ready` (`503` when DB unreachable), React `ErrorBoundary`, Vite `/uploads` dev proxy, and `npm run lint` (`tsc --noEmit` + XSS/token static security audit).
  - **Deployment, CI/CD & Documentation**: Added multi-stage non-root `backend/Dockerfile.prod`, Nginx `frontend/Dockerfile.prod`, [deploy/nginx/nginx.conf](deploy/nginx/nginx.conf), `docker-compose.staging.yml`, `docker-compose.prod.yml`, `.env.staging.example`, `.env.production.example` (`ALLOW_LIVE_PAYMENTS=False`), `.github/workflows/ci.yml`, `deploy/scripts/backup_postgres.sh` / `restore_postgres.sh`, and the 5 deliverables under `docs/`:
    - [Production Deployment Guide](docs/PRODUCTION_DEPLOYMENT_GUIDE.md)
    - [Security Audit Report](docs/SECURITY_AUDIT_REPORT.md)
    - [Testing Report](docs/TESTING_REPORT.md)
    - [Known Issues](docs/KNOWN_ISSUES.md)
    - [Backup & Recovery Guide](docs/BACKUP_AND_RECOVERY_GUIDE.md)
  - **Tests**: Full backend `pytest` suite (`42` passed across `13` test modules, including 15-step E2E workflow & security audit suite in `test_production_e2e_security.py`), frontend `npm run lint` (`0` issues), production `npm run build`, and frontend `vitest` suite (`37` passed across `11` test files including `production_readiness.test.tsx`).

- **Attendance Model**: Students scan the hotel's permanent static counter QR code (`POST /api/v1/attendance/scan` -> `POST /api/v1/attendance/check-in`) using their own smartphone camera (`BarcodeDetector` + `jsqr`) or manual token entry. (No dynamic 30–60s token rotation; QR & attendance controls remain `HOTEL_OWNER`-only).
- **Optional Services**: Redis is configured as an optional Docker Compose profile (`--profile optional`).

---

## Prerequisites

- **Node.js**: v20+ (tested on Node v22.18.0, npm 10.9.3)
- **Python**: 3.11+ (tested on Python 3.13.9)
- **Docker & Docker Compose**: (tested on Docker 29.8+)
- **OS**: Windows (PowerShell) / Linux / macOS

---

## Option A: Run via Docker Compose (Recommended)

1. **Clone & Navigate**:
   ```powershell
   cd food-subscription
   ```

2. **Configure Environment**:
   ```powershell
   Copy-Item .env.example .env
   ```

3. **Verify Configuration**:
   ```powershell
   docker compose config
   ```

4. **Start PostgreSQL, Backend & Frontend**:
   ```powershell
   docker compose up --build
   ```
   *To also run optional Redis, add `--profile optional`:*
   ```powershell
   docker compose --profile optional up --build
   ```

5. **Run Alembic Database Migrations inside Container**:
   ```powershell
   docker compose exec backend alembic upgrade head
   ```

6. **Access Applications**:
   - **Frontend**: [http://localhost:5173](http://localhost:5173)
   - **Backend API Docs (Swagger)**: [http://localhost:8000/api/v1/docs](http://localhost:8000/api/v1/docs)
   - **Health Endpoint**: [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health)

---

## Option B: Run Locally on Windows PowerShell

### 1. Database Setup (PostgreSQL)

You can run PostgreSQL either locally or via a lightweight Docker container:
```powershell
# Start only PostgreSQL via Docker
docker compose up -d postgres
```
*(Wait 5 seconds for `mealpass-postgres` to report healthy).*

### 2. Backend Setup (FastAPI)

1. Open PowerShell and navigate to `backend`:
   ```powershell
   cd c:\Users\patra\OneDrive\Desktop\coading\food-subscription\backend
   ```

2. Create & activate Python virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. Install backend dependencies:
   ```powershell
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. Apply Alembic migrations to PostgreSQL:
   ```powershell
   alembic upgrade head
   ```

5. Run automated test suite:
   ```powershell
   pytest tests -v
   ```

6. Start FastAPI development server:
   ```powershell
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

Verify backend health at: [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health)

### 3. Frontend Setup (React + Vite)

1. Open a new PowerShell window and navigate to `frontend`:
   ```powershell
   cd c:\Users\patra\OneDrive\Desktop\coading\food-subscription\frontend
   ```

2. Install dependencies:
   ```powershell
   npm install
   ```

3. Verify TypeScript and production build:
   ```powershell
   npm run build
   ```

4. Start Vite development server:
   ```powershell
   npm run dev
   ```

Open your browser at: [http://localhost:5173](http://localhost:5173)

---

## Available Application Routes

| Route | View | Description |
|---|---|---|
| `/` | Public Landing Page | Value proposition, architecture breakdown, live backend status. |
| `/discover` & `/student/explore` | Explore Hotels | Browse approved hotels, photos gallery, starting prices, food options, operating hours & meal plans. |
| `/register` | Sign Up | Full name, email, phone, password & confirmation backed by `POST /api/v1/auth/register`. |
| `/login` | Sign In | Email/password login issuing JWT access token + `HttpOnly` refresh & CSRF cookies. |
| `/forgot-password` | Password Recovery | Request a single-use password reset token. |
| `/reset-password` | Confirm Reset | Confirm password reset and revoke all existing sessions. |
| `/dashboard` & `/student/profile` | Profile & Sessions | Protected profile, hotel memberships, PWA installation status & active session revocation controls. |
| `/hotels/onboard` | Hotel Onboarding | Submit a new partner hotel application (`PENDING` until Super Admin approval). |
| `/student` | Student Home | Protected (`STUDENT`) welcome overview, active passes, live today's menus, credits, upcoming meals & quick QR scan. |
| `/student/menus` | My Meals | Protected (`STUDENT`) daily & 7-day weekly menu browser, dish selection, deadlines & meal cancellation. |
| `/student/subscriptions` | My Subscriptions | Protected (`STUDENT`) active/pending/expired meal passes and cancellation controls. |
| `/student/wallet` | Meal Wallet | Protected student credit wallet (available, consumed, restored, expired credits) & immutable ledger history. |
| `/student/scanner` | Scan QR | Protected camera QR scanner (`BarcodeDetector` + `jsqr`) with permission diagnostics & permanent QR check-in. |
| `/student/attendance` | Student Attendance History | Protected student meal check-in history showing date, hotel, meal type, food served & status. |
| `/student/payments` | Student Payments | Protected payment receipts ledger (Razorpay, offline & refunds) per subscription. |
| `/notifications` | Notifications Center | Protected in-app notification feed, delivery statuses, mark-read & browser push opt-in. |
| `/checkout` | Subscription Checkout | Protected plan rule review, start date selection, order creation & Razorpay verification. |
| `/payments/status/:subscriptionId` | Payment Status | Protected payment verification tracker & immutable transaction ledger per order. |
| `/subscriptions/:subscriptionId/confirmation` | Subscription Confirmation | Protected verified active subscription confirmation card and quick navigation. |
| `/hotel` | Hotel Workspace Overview | Protected (`HOTEL_OWNER`, `HOTEL_MANAGER`, `HOTEL_STAFF`) live KPI overview, 7-day trend chart, profile, hours, staff & owner settings (`?tab=staff|settings`). |
| `/hotel/students` | Hotel Students | Protected (`HOTEL_OWNER`, `HOTEL_MANAGER`, `HOTEL_STAFF`) searchable/filterable student directory & student profile detail. |
| `/hotel/subscriptions` | Hotel Subscriptions | Protected (`HOTEL_OWNER`, `HOTEL_MANAGER`) searchable/filterable student subscriptions table. |
| `/hotel/foods` | Food Catalog | Protected (`HOTEL_OWNER`, `HOTEL_MANAGER`) hotel food item creation, image upload, dietary tagging & archiving. |
| `/hotel/menus` | Menu Calendar | Protected (`HOTEL_OWNER`, `HOTEL_MANAGER`, `HOTEL_STAFF`) 7-day menu calendar, weekly publishing, customization & custom meal types. |
| `/hotel/plans` | Meal Plans | Protected (`HOTEL_OWNER`, `HOTEL_MANAGER`) meal subscription plan creator & subscription plan cards. |
| `/hotel/attendance` | Permanent QR & Attendance | Protected (`HOTEL_OWNER` only) permanent hotel QR SVG/PNG download, print, revoke & replace, service toggles & live check-ins. |
| `/hotel/attendance/history` | Attendance History & Exports | Protected (`HOTEL_OWNER` only) filterable daily/date-range attendance log with CSV and Excel downloads. |
| `/hotel/credits` | Meal Credits & Closures | Protected (`HOTEL_OWNER`, `HOTEL_MANAGER`) hotel credit accounts, hotel closures, and owner-only manual adjustments. |
| `/hotel/payments` | Hotel Payments | Protected (`HOTEL_OWNER` only) payment ledger, manual offline payment recording, reconciliation & refunds. |
| `/hotel/reports` | Hotel Reports & Analytics | Protected (`HOTEL_OWNER` only) 6-part analytical dashboard covering attendance, consumption, subscriptions, payments & credits. |
| `/admin` | Super Admin Console | Protected (`SUPER_ADMIN`) hotel approval/rejection/suspension queue & system telemetry. |
| `/unauthorized` | 401 Unauthorized | Session expiration / authentication required recovery page. |
| `/forbidden` | 403 Forbidden | Insufficient role or hotel membership notice. |

### Frontend Tests

```powershell
cd c:\Users\patra\OneDrive\Desktop\coading\food-subscription\frontend
npm test
```

---

## Project Structure

```text
food-subscription/
├── .env.example
├── .gitignore
├── docker-compose.yml
├── README.md
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   │   ├── 0001_initial_user_foundation.py
│   │   │   ├── 0002_phase2_auth_and_roles.py
│   │   │   ├── 0003_phase3_multi_hotel_rls.py
│   │   │   ├── 0004_phase4_menus_and_plans.py
│   │   │   ├── 0005_phase5_subscriptions_payments.py
│   │   │   ├── 0006_phase6_credit_cancellation.py
│   │   │   ├── 0007_phase7_permanent_qr_attendance.py
│   │   │   ├── 0008_phase10_notifications_automation.py
│   │   │   └── 0009_phase11_platform_admin_billing.py
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py
│   │   │   └── v1/
│   │   │       ├── endpoints/
│   │   │       │   ├── admin.py
│   │   │       │   ├── attendance.py
│   │   │       │   ├── auth.py
│   │   │       │   ├── credits.py
│   │   │       │   ├── discovery.py
│   │   │       │   ├── health.py
│   │   │       │   ├── hotels.py
│   │   │       │   ├── menus_plans.py
│   │   │       │   ├── notifications.py
│   │   │       │   └── subscriptions.py
│   │   │       └── api.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── cors.py
│   │   │   ├── database.py
│   │   │   ├── exceptions.py
│   │   │   ├── logging.py
│   │   │   ├── rate_limit.py
│   │   │   ├── security.py
│   │   │   ├── tenancy.py
│   │   │   └── timezone_utils.py
│   │   ├── models/
│   │   │   ├── auth.py
│   │   │   ├── base.py
│   │   │   ├── hotel.py
│   │   │   ├── notification.py
│   │   │   ├── platform.py
│   │   │   ├── tenant.py
│   │   │   └── user.py
│   │   ├── schemas/
│   │   │   ├── attendance.py
│   │   │   ├── auth.py
│   │   │   ├── common.py
│   │   │   ├── credit.py
│   │   │   ├── health.py
│   │   │   ├── hotel.py
│   │   │   ├── hotel_dashboard.py
│   │   │   ├── menu_plan.py
│   │   │   ├── notification.py
│   │   │   ├── platform_admin.py
│   │   │   └── subscription_payment.py
│   │   ├── services/
│   │   │   ├── attendance_service.py
│   │   │   ├── auth_service.py
│   │   │   ├── credit_service.py
│   │   │   ├── hotel_dashboard_service.py
│   │   │   ├── hotel_service.py
│   │   │   ├── job_service.py
│   │   │   ├── menu_plan_service.py
│   │   │   ├── notification_service.py
│   │   │   ├── payment_provider.py
│   │   │   ├── platform_admin_service.py
│   │   │   └── subscription_payment_service.py
│   │   ├── worker.py
│   │   └── main.py
│   └── tests/
│       ├── conftest.py
│       ├── test_auth.py
│       ├── test_authorization.py
│       ├── test_credit_and_cancellation.py
│       ├── test_health.py
│       ├── test_hotel_dashboard.py
│       ├── test_menus_and_plans.py
│       ├── test_multi_hotel.py
│       ├── test_notifications_and_jobs.py
│       ├── test_permanent_qr_attendance.py
│       ├── test_platform_admin.py
│       ├── test_production_e2e_security.py
│       ├── test_student_app.py
│       └── test_subscriptions_and_payments.py
├── deploy/
│   ├── nginx/nginx.conf
│   └── scripts/
│       ├── backup_postgres.sh
│       └── restore_postgres.sh
├── docs/
│   ├── BACKUP_AND_RECOVERY_GUIDE.md
│   ├── KNOWN_ISSUES.md
│   ├── PRODUCTION_DEPLOYMENT_GUIDE.md
│   ├── SECURITY_AUDIT_REPORT.md
│   └── TESTING_REPORT.md
└── frontend/
    ├── Dockerfile
    ├── Dockerfile.prod
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── vitest.config.ts
    ├── tailwind.config.js
    ├── public/
    │   ├── manifest.webmanifest
    │   ├── pwa-icon.svg
    │   └── sw.js
    ├── src/
    │   ├── components/
    │   │   ├── auth/
    │   │   │   └── ProtectedRoute.tsx
    │   │   ├── common/
    │   │   │   ├── BackendStatusBadge.tsx
    │   │   │   ├── DevPlaceholder.tsx
    │   │   │   ├── ErrorBoundary.tsx
    │   │   │   └── LoadingSpinner.tsx
    │   │   ├── dashboard/
    │   │   │   ├── DataTable.tsx
    │   │   │   ├── SimpleBarChart.tsx
    │   │   │   └── StatCard.tsx
    │   │   ├── hotel/
    │   │   │   ├── OperatingHoursEditor.tsx
    │   │   │   ├── StudentMenuBrowser.tsx
    │   │   │   └── SubscriptionPlanCard.tsx
    │   │   ├── layout/
    │   │   │   ├── DashboardLayout.tsx
    │   │   │   └── PublicLayout.tsx
    │   │   └── ui/
    │   ├── context/
    │   │   └── AuthContext.tsx
    │   ├── pages/
    │   │   ├── ForbiddenPage.tsx
    │   │   ├── NotFoundPage.tsx
    │   │   ├── UnauthorizedPage.tsx
    │   │   ├── dashboards/
    │   │   │   ├── AccountDashboard.tsx
    │   │   │   ├── AdminDashboard.tsx
    │   │   │   ├── CheckoutPage.tsx
    │   │   │   ├── FoodManagementPage.tsx
    │   │   │   ├── HotelAttendanceHistoryPage.tsx
    │   │   │   ├── HotelAttendancePage.tsx
    │   │   │   ├── HotelCreditsPage.tsx
    │   │   │   ├── HotelDashboard.tsx
    │   │   │   ├── HotelOnboardingPage.tsx
    │   │   │   ├── HotelPaymentsPage.tsx
    │   │   │   ├── HotelReportsPage.tsx
    │   │   │   ├── HotelStudentsPage.tsx
    │   │   │   ├── HotelSubscriptionsPage.tsx
    │   │   │   ├── MealPlansPage.tsx
    │   │   │   ├── MealWalletPage.tsx
    │   │   │   ├── MenuCalendarPage.tsx
    │   │   │   ├── MySubscriptionsPage.tsx
    │   │   │   ├── NotificationsPage.tsx
    │   │   │   ├── PaymentStatusPage.tsx
    │   │   │   ├── StudentAttendancePage.tsx
    │   │   │   ├── StudentDashboard.tsx
    │   │   │   ├── StudentMenusPage.tsx
    │   │   │   ├── StudentPaymentsPage.tsx
    │   │   │   ├── StudentScannerPage.tsx
    │   │   │   └── SubscriptionConfirmationPage.tsx
    │   │   └── public/
    │   │       ├── DiscoverHotelsPage.tsx
    │   │       ├── ForgotPasswordPage.tsx
    │   │       ├── LandingPage.tsx
    │   │       ├── LoginPage.tsx
    │   │       ├── RegisterPage.tsx
    │   │       └── ResetPasswordPage.tsx
    │   ├── routes/
    │   │   └── AppRoutes.tsx
    │   ├── services/
    │   │   ├── api.ts
    │   │   ├── attendanceService.ts
    │   │   ├── authService.ts
    │   │   ├── creditService.ts
    │   │   ├── healthService.ts
    │   │   ├── hotelDashboardService.ts
    │   │   ├── hotelService.ts
    │   │   ├── menuPlanService.ts
    │   │   ├── notificationService.ts
    │   │   ├── platformAdminService.ts
    │   │   └── subscriptionPaymentService.ts
    │   ├── test/
    │   │   ├── auth.test.tsx
    │   │   ├── credit_and_cancellation.test.tsx
    │   │   ├── hotel_dashboard.test.tsx
    │   │   ├── menus_and_plans.test.tsx
    │   │   ├── multi_hotel.test.tsx
    │   │   ├── notifications_and_jobs.test.tsx
    │   │   ├── permanent_qr_attendance.test.tsx
    │   │   ├── platform_admin.test.tsx
    │   │   ├── production_readiness.test.tsx
    │   │   ├── setup.ts
    │   │   ├── student_app.test.tsx
    │   │   └── subscriptions_and_payments.test.tsx
    │   ├── types/
    │   │   ├── attendance.ts
    │   │   ├── auth.ts
    │   │   ├── credit.ts
    │   │   ├── hotel.ts
    │   │   ├── hotelDashboard.ts
    │   │   ├── menuPlan.ts
    │   │   ├── notification.ts
    │   │   ├── platformAdmin.ts
    │   │   └── subscriptionPayment.ts
    │   ├── utils/
    │   │   ├── cn.ts
    │   │   └── pwa.ts
    │   ├── App.tsx
    │   └── main.tsx
```
