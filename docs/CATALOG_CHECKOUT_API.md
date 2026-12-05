# Storefront catalog and Stripe Checkout contract

All public API responses use the envelope `{ data, meta, error }`. The frontend reads the catalog from Flask and submits product slugs and quantities only. Client prices are display data and are never sent as payment authority.

## Catalog

- `GET /api/v1/products?q=<text>&category=<category-slug>&condition=<condition-slug>&sort=name|price_asc|price_desc&page=1&per_page=12`
  - Returns published product objects with `id` set to the canonical product slug, SKU, name, server price, currency, category, image, description, stock, label fields, country codes, and assigned condition slugs.
  - `meta` contains `page`, `per_page`, `total`, and `pages`. Invalid sort values return 400.
- `GET /api/v1/products/<slug>` returns one published product. The slug is exactly the value in the product object's `id` field.
- `GET /api/v1/categories` and `GET /api/v1/conditions` return `{id: slug, name, description}` records.
- `GET /api/v1/content/articles` returns only published article records; `GET /api/v1/content/articles/<slug>` returns one article. No client-authored or fabricated article data is rendered as catalog content.

## Checkout

1. The browser sends `POST /api/v1/checkout/session` with `email`, an 8–200 character `idempotency_key`, and `items: [{product_id: <canonical slug>, quantity: <integer>}]`. Optional `discount_code` is validated by Flask.
2. Flask resolves published products, checks stock, currency, allowed country overlap and configured discount/shipping rules, then calculates minor-unit amounts from database prices. Any supplied client price is ignored.
3. Flask creates a pending local order snapshot and Stripe Checkout Session. It saves the session ID to `Order.stripe_session_id` and returns `{checkout_url, session_id, order_number}`.
4. The browser redirects to Stripe. The success URL only shows the result page; it does not fulfill an order.
5. Stripe sends events to `POST /api/v1/webhooks/stripe`. The route verifies the raw request body against `STRIPE_WEBHOOK_SECRET`. Completed and asynchronous-success events update payment/order state and decrement inventory once. Async failure does not fulfill; repeated event IDs are idempotent. Inventory conflicts go to manual review. Refund events update refund/payment status.

## Local verification with Stripe test mode

Use a Stripe test secret and `stripe listen --forward-to localhost:5000/api/v1/webhooks/stripe`. Put the listener's `whsec_...` value in `STRIPE_WEBHOOK_SECRET`. Keep live Stripe keys disabled. Start backend and frontend as documented, load `/shop`, open a seeded item, and verify the product URL contains its database slug (for example `/product/daily-fiber-blend`). Add it to the bag and submit the checkout email. Confirm the Checkout Session in Stripe test mode and verify the matching local order has the same `stripe_session_id` while still awaiting payment. Complete a Stripe test payment; verify a signed completion webhook marks it paid and reduces stock once. Replay the same event and confirm stock does not change again. Test decline/async failure, invalid product, zero/insufficient stock, and manipulated client price; failed/unavailable carts must not be fulfilled and client price must not alter the session's line item amount.

The seeded condition rows currently have no product-condition assignments. Their hub pages query the live API and show an honest empty state until the merchant approves and assigns catalog relationships.
