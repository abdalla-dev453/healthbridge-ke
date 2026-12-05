# Catalog and Stripe Checkout API

All routes below are under `/api/v1`. Successful responses use
`{"data": ..., "meta": ..., "error": null}`; errors include a message in
`error.message`.

## Catalog

`GET /products` accepts `q`, `category`, `condition`, `sort`, `page`, and
`per_page`. `sort` is `name`, `price_asc`, or `price_desc`; page size is capped
by the API. The response `data` is an array of published products and `meta`
contains `page`, `per_page`, `total`, and `pages`. `category` and `condition`
are backend slugs. Search matches product name and description.

`GET /products/{slug}` returns one published product or a 404. Product `id` in
both list and detail responses is the product `slug`; use it in product routes,
cart state, and checkout requests. Price is a major-unit number, while the
server retains integer `price_cents` for all payment calculations. Product
details include category name, image, stock, description, label fields,
country availability, and linked condition slugs.

`GET /categories` and `GET /conditions` return backend-managed rows. Their
`id` values are slugs. Condition pages fetch their product list from
`GET /products?condition={slug}`. A condition with no product associations has
an empty result; associations are managed in the catalog rather than inferred
from product text.

## Checkout and webhook

`POST /checkout/session` accepts:

```json
{
  "idempotency_key": "client-generated-stable-key",
  "email": "buyer@example.com",
  "items": [{ "product_id": "daily-fiber-blend", "quantity": 1 }]
}
```

`product_id` is the product slug. Any client-sent price is ignored. The server
loads current product prices, checks published status, inventory, currency,
shipping configuration, and optional discount rules, then persists an order
snapshot before creating or reusing a Stripe Checkout Session. The response
includes `checkout_url`, `session_id`, and `order_number`. The browser should
redirect to `checkout_url`; a success redirect does not fulfill an order.

`POST /webhooks/stripe` requires Stripe's `Stripe-Signature` header and the
configured `STRIPE_WEBHOOK_SECRET`. Signature verification happens before
event processing. Supported paid Checkout events verify the local order,
session ID, currency, total, and available inventory. Fulfillment and inventory
deduction occur only after a valid paid event; repeated delivery is
idempotent. Failed payment events set `payment_failed` without deducting stock.
Payment amount mismatches are recorded as successful payments requiring
`inventory_review`, without automatic inventory deduction.

## Manual Stripe test-mode walkthrough

1. Apply migrations and seed a test database.
2. Configure Stripe test keys, the webhook signing secret, and HTTPS test
   success/cancel URLs in the backend environment. Keep live keys disabled.
3. Open `/shop`, select an in-stock seeded item, add it to the bag, and submit
   checkout. Confirm the posted item ID is a product slug and no client price
   controls the Stripe amount.
4. Complete or fail the hosted test checkout and deliver the corresponding
   signed webhook. Confirm order and payment state in the database; repeat the
   same event to confirm stock changes only once.
5. Deliver a signature-invalid event and verify the webhook returns 400.

Backend mocked Stripe coverage is in `backend/tests/test_api.py` and includes
seeded checkout, server pricing, duplicate event delivery, invalid signatures,
failed payment, invalid and out-of-stock products, and a paid amount mismatch.
