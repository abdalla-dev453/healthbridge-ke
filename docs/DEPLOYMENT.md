# Deployment guide

## Frontend — Vercel or Netlify

Deploy `frontend/` as the project root with Node 20. Build command: `npm install && npm run build`; output: `dist`. Set `VITE_API_URL=https://api.example.com/api/v1`, `VITE_WHATSAPP_URL`, `VITE_GA4_ID`, and `VITE_META_PIXEL_ID` as needed. Configure SPA rewrites to serve `index.html` for client routes. Change canonical and sitemap domains to the public domain.

## Backend — Render or Railway

Deploy `backend/` with Python 3.12 and start command `gunicorn -b 0.0.0.0:$PORT wsgi:app`. Set `APP_ENV=production`, a managed PostgreSQL `DATABASE_URL`, unique `SECRET_KEY` and `JWT_SECRET_KEY`, `FRONTEND_ORIGIN` to the exact production frontend origin, a shared `RATELIMIT_STORAGE_URI` (Redis recommended), Stripe keys and webhook secret, plus email/storage configuration. Apply the checked-in baseline and subsequent reviewed revisions with `flask --app wsgi:app db upgrade` as a release/pre-deploy command. Do not run `db init` on an existing checkout. Seed with `flask --app wsgi:app seed` only when appropriate. Provision the first administrator after migrations with `flask --app wsgi:app create-admin` (interactive prompts; password must be at least 12 characters). This command hashes the password and does not expose staff registration publicly. Create subsequent staff accounts in `/admin` with least-privilege roles.

## Stripe Checkout and webhooks

Use Stripe test keys first. Configure:

- `STRIPE_SECRET_KEY` on the backend only.
- `STRIPE_WEBHOOK_SECRET` from the Stripe endpoint signing secret.
- `STRIPE_SUCCESS_URL` ending at the customer confirmation route. The backend appends `session_id={CHECKOUT_SESSION_ID}` when absent; the redirect must never trigger fulfillment.
- `STRIPE_CANCEL_URL`.
- `STRIPE_ALLOWED_COUNTRIES`, a comma-separated set of ISO alpha-2 codes also available for every item in the cart.
- `SHIPPING_AMOUNT_CENTS` and optional `FREE_SHIPPING_THRESHOLD_CENTS`; amounts are integer minor units and evaluated server-side.

Register `https://api.example.com/api/v1/webhooks/stripe` as a Stripe webhook endpoint. Subscribe to `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `checkout.session.expired`, `charge.refunded`, `refund.created`, `refund.updated`, and `refund.failed`. Stripe Checkout collects payment details directly; HealthBridge never receives or stores raw card data. The endpoint verifies Stripe's signature against the raw request body and returns retryable errors for local state conflicts.

Cart prices and quantities, discount-code validity, shipping, and total are derived from local catalog/configuration. A deterministic local order is committed before the Checkout Session call; its unique `stripe_session_id` and order state protect webhook retries. Paid events lock inventory rows and deduct once. If paid stock is no longer available or the Stripe amount differs from the local total, the order enters `inventory_review` for operator action; inventory is not made negative. Refund events update payment/order refund state, but refunds are not initiated automatically and returned stock is not automatically restocked.

Reconcile recent Stripe Sessions with local orders using the read-only management command:

```bash
flask --app wsgi:app reconcile-stripe --since-hours 168 --limit 500
```

The command reports missing local orders, amount/currency mismatches, and payment-state mismatches as JSON. It does not create orders or change fulfillment state. For local event forwarding, run `stripe listen --forward-to localhost:5000/api/v1/webhooks/stripe` and place the printed signing secret in `STRIPE_WEBHOOK_SECRET`. Configure Stripe Dashboard retry delivery and alert on webhook 5xx responses. Test duplicate events, asynchronous payment methods, signature failures, and inventory conflicts in test mode before live traffic.

**Fulfillment limitation:** shipping address is collected by Stripe but this V1 schema does not persist it on the local order. Add and migrate an order shipping-address field plus tested persistence before fulfilling real shipments.

## Launch checks

Use HTTPS, restrictive CORS, strong separate secrets, database backups, monitoring, error reporting, and a rate-limiting layer. Confirm product data, shipping zones, taxes, returns, privacy/terms, transactional email and customer support processes with the operator. The starter checkout creates a Stripe session; fulfillment and refund operations need merchant-specific integration before launch.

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
