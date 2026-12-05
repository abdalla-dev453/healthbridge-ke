# Deployment guide

## Clean local setup

The backend supports Python 3.12. From a fresh checkout, create an isolated
environment, install the pinned project requirements, and configure local
PostgreSQL and development secrets:

```sh
cd backend
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
cp .env.example .env
```

Set `APP_ENV=development`, `DATABASE_URL`, `SECRET_KEY`, and `JWT_SECRET_KEY` in
the local environment (or use the Docker Compose values below). Initialize the
schema with the checked-in revisions and seed repeatable catalog content:

```sh
flask --app wsgi:app db upgrade
flask --app wsgi:app db check
flask --app wsgi:app seed
pytest -q
```

The clean PostgreSQL migration and seed verification procedure, expected counts,
and rollback commands are in [`backend/migrations/README`](../backend/migrations/README).

For the frontend, use Node 22 LTS and the lockfile:

```sh
cd frontend
npm ci
npm test
npm run build
```

`npm ci` gives a reproducible install from `package-lock.json`. Keep the
Vite development server for local work only; production uses compiled static
assets.

## Docker Compose development

Compose runs PostgreSQL, the Flask/Gunicorn backend, and the Vite development
server. It does not require `.env` files and does not apply database migrations
at startup. From the repository root:

```sh
docker compose config
docker compose up --build -d
docker compose exec backend flask --app wsgi:app db upgrade
docker compose exec backend flask --app wsgi:app seed
```

The storefront is at `http://localhost:5173`, and the API is at
`http://localhost:5000/api/v1`. Use `docker compose down` to stop the stack;
named database and review-upload volumes persist. For a disposable empty local
database, `docker compose down -v` removes those volumes and their data.

## Frontend production image

Build `frontend/` with the `production` target. The build stage runs `npm ci`
and `npm run build`; Nginx serves the resulting SPA on port 8080, including
client-side route fallback. `VITE_*` values are compiled into the browser bundle
at image build time, so set them then, not only at container runtime:

```sh
docker build -t healthbridge-frontend \
  --build-arg VITE_API_URL=https://api.example.com/api/v1 \
  --build-arg VITE_WHATSAPP_URL= \
  frontend
```

`VITE_API_URL` defaults to `/api/v1`, which requires the hosting edge to proxy
that path to the backend. Set an absolute API URL when frontend and backend use
separate origins. Configure `VITE_WHATSAPP_URL`, `VITE_GA4_ID`, and
`VITE_META_PIXEL_ID` only with verified business details and consent behavior.

## Backend — Render, Railway, or container host

Deploy `backend/` using Python 3.12 or the included Dockerfile. The container
runs as a non-root user and starts Gunicorn with
`gunicorn -b 0.0.0.0:5000 wsgi:app`; set the host's port as required. Database
migrations are a release/pre-deploy action, not an application startup action:

```sh
flask --app wsgi:app db upgrade
```

Set `APP_ENV=production`, a managed PostgreSQL `DATABASE_URL`, unique strong
`SECRET_KEY` and `JWT_SECRET_KEY`, exact `FRONTEND_ORIGIN` values, and a shared
`RATELIMIT_STORAGE_URI` (Redis recommended). Configure `STRIPE_SECRET_KEY`,
`STRIPE_WEBHOOK_SECRET`, HTTPS `STRIPE_SUCCESS_URL` and `STRIPE_CANCEL_URL`, an
email provider (`resend`, `sendgrid`, or `mailgun`) with `EMAIL_API_KEY` and a
verified `EMAIL_FROM` address, and `MAILGUN_DOMAIN` when using Mailgun. Production
startup rejects missing required settings and in-memory rate limiting. Keep
Stripe credentials server-side and start with test-mode credentials.

Set `REVIEW_UPLOAD_DIR` to writable persistent storage mounted into every
backend instance; review images are stored outside the database. Back up the
database and media together. Provision the first administrator after migration
with `flask --app wsgi:app create-admin` (interactive prompts; password must be
at least 12 characters). Create subsequent staff accounts in `/admin` with
least-privilege roles. Run `flask --app wsgi:app seed` only when you want to add
missing starter content; it does not replace existing rows.

## Stripe Checkout and webhooks

Use Stripe test keys first. Configure:

- `STRIPE_SECRET_KEY` on the backend only.
- `STRIPE_WEBHOOK_SECRET` from the Stripe endpoint signing secret.
- `STRIPE_SUCCESS_URL` ending at the customer confirmation route. The backend appends `session_id={CHECKOUT_SESSION_ID}` when absent; the redirect must never trigger fulfillment.
- `STRIPE_CANCEL_URL`.
- `STRIPE_ALLOWED_COUNTRIES`, a comma-separated set of ISO alpha-2 codes also available for every item in the cart. There is no default country set: leaving it empty disables checkout instead of silently assuming US/GB/CA. Set it only with founder-approved shipping countries.
- `SHIPPING_CONFIGURED=true` must be set explicitly once the founder has approved shipping rates; until then checkout is disabled and the storefront shows a clear "shipping is not yet calculated" notice.
- `SHIPPING_AMOUNT_CENTS` and optional `FREE_SHIPPING_THRESHOLD_CENTS` (only effective when `SHIPPING_CONFIGURED=true`); amounts are integer minor units and evaluated server-side.
- Tax is never calculated automatically. Stripe Tax is NOT enabled and must not be enabled without explicit founder approval; the storefront states that applicable taxes are confirmed by the store team before any charge.

Register `https://api.example.com/api/v1/webhooks/stripe` as a Stripe webhook endpoint. Subscribe to `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `checkout.session.expired`, `charge.refunded`, `refund.created`, `refund.updated`, and `refund.failed`. Stripe Checkout collects payment details directly; HealthBridge never receives or stores raw card data. The endpoint verifies Stripe's signature against the raw request body and returns retryable errors for local state conflicts.

Cart prices and quantities, discount-code validity, shipping, and total are derived from local catalog/configuration. A deterministic local order is committed before the Checkout Session call; its unique `stripe_session_id` and order state protect webhook retries. Paid events lock inventory rows and deduct once. If paid stock is no longer available or the Stripe amount differs from the local total, the order enters `inventory_review` for operator action; inventory is not made negative. Refund events update payment/order refund state, but refunds are not initiated automatically and returned stock is not automatically restocked.

Reconcile recent Stripe Sessions with local orders using the read-only management command:

```bash
flask --app wsgi:app reconcile-stripe --since-hours 168 --limit 500
```

The command reports missing local orders, amount/currency mismatches, and payment-state mismatches as JSON. It does not create orders or change fulfillment state. For local event forwarding, run `stripe listen --forward-to localhost:5000/api/v1/webhooks/stripe` and place the printed signing secret in `STRIPE_WEBHOOK_SECRET`. Configure Stripe Dashboard retry delivery and alert on webhook 5xx responses. Test duplicate events, asynchronous payment methods, signature failures, and inventory conflicts in test mode before live traffic.

Shipping address is collected by Stripe and persisted with the local order.
The merchant still needs to confirm shipping coverage, carrier, rates, delivery
estimates, packing process, and customer notifications before fulfilling real
shipments. Shipping fee configuration is separate from carrier fulfillment.
Founder-approved inputs required before launch: supported shipping countries
(`STRIPE_ALLOWED_COUNTRIES`), shipping rates (`SHIPPING_CONFIGURED`,
`SHIPPING_AMOUNT_CENTS`, `FREE_SHIPPING_THRESHOLD_CENTS`), tax/VAT rules
(manual; Stripe Tax requires explicit approval), and the store currency
(product-level `currency` values must all match per order).

## Launch checks

Use HTTPS, restrictive CORS, strong separate secrets, database backups,
monitoring, error reporting, and shared rate limiting. Confirm product data,
shipping zones and rates, tax treatment, returns, privacy/terms, transactional
email, and customer support processes with the operator. The application
records payment and refund events; operators must define and rehearse fulfillment
and refund processes before launch. Do not enable live payments until the
merchant's settings, provider integrations, and operational flow are verified.

## Customer lifecycle email

Set `EMAIL_PROVIDER` to `resend`, `sendgrid`, or `mailgun`, then set `EMAIL_API_KEY` and a verified `EMAIL_FROM` address. For Mailgun, also set `MAILGUN_DOMAIN`. These credentials belong only in the backend environment. `console` is for local development and is rejected by production configuration. The provider adapter sends HTML messages over HTTPS; HealthBridge does not store card data.

`NEWSLETTER_DOUBLE_OPT_IN=true` is the default. Set it to `false` only if your consent and local requirements support single opt-in. Password reset links expire after 30 minutes and can be used once. Existing refresh tokens are invalidated after a successful reset. Preference links are signed and time-limited; marketing and abandoned-cart mail is checked against current subscription/consent before delivery.

Set `FRONTEND_BASE_URL` to the public storefront origin. Optional settings are `WELCOME_DISCOUNT_CODE` (must match a configured discount for the admin-managed welcome message), `ABANDONED_CART_DELAY_HOURS` (default 24), and `REORDER_REMINDER_DAYS` (default 30; product-specific frequency can be set in admin product metadata). Cart reminders are queued only after the customer explicitly opts in at checkout. Review requests are queued five days after an order is marked delivered.

Run these commands through a scheduler/worker using the same application environment and database. A practical starting schedule is to call `schedule-lifecycle-emails` daily and `deliver-email-outbox --limit 100` every few minutes. Both commands are safe to rerun; delivery uses leases, retry backoff, and idempotency keys. The database outbox is queue-ready for replacement with a dedicated worker broker. Provider delivery is at least once if a provider accepts a message and the worker crashes before recording success, so the adapter passes an idempotency key where supported.

```sh
flask --app wsgi:app schedule-lifecycle-emails
flask --app wsgi:app deliver-email-outbox --limit 100
```

Newsletter templates and campaigns are managed in the admin Email section. Keep copy supportive and educational; do not include health advice or product efficacy claims. Review provider suppression/bounce dashboards and ensure the unsubscribe route remains available. Marketing campaign sends are limited to active subscribers; unsubscribes are rechecked when queued messages are delivered.

## Admin dashboard

Serve the frontend as an SPA so `/admin` resolves to `index.html`. Set `VITE_API_URL` to the API v1 base, for example `https://api.example.com/api/v1`. Staff authenticate through the existing `/api/v1/auth/login` endpoint; the admin API then checks the active account and role on every request. Roles are: `admin` (all operations and audit), `manager` (catalog, orders/refunds, customers, reviews, discounts, content), and `support` (read and support operations for dashboard, orders, customers, reviews). The browser stores the access token in local storage; enforce HTTPS and a strict Content Security Policy at the edge.

Admin changes are written to `AuditLog`. Content blocks and product/discount metadata use the existing JSON `SiteSetting` table; review medical-claim flags and discount usage records use that same table. Dashboard conversion rate is returned as `null` until analytics event tracking is connected; traffic sources remain empty unless `analytics.page_view` events are recorded.
