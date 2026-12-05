# Customer orders, addresses, tracking, and reviews

All routes use `/api/v1`.

## Customer order access

- `GET /orders` requires a customer access token and returns that customer's
  real order history.
- `GET /orders/{number}` requires a customer token and checks order ownership.
- `POST /orders/lookup` and `POST /orders/track` accept an order number plus the
  checkout email for guest access. Both are rate limited.
- Order details include order number/date, item names and quantities, item
  prices, subtotal, discount, tax, shipping, total, payment and fulfillment
  status, shipping address, and support details. Carrier, tracking number, and
  tracking URL are returned only when stored. No delivery estimate or tracking
  events are inferred.
- Customer status aliases are `pending_payment`, `paid`, `processing`,
  `shipped`, `delivered`, `cancelled`, `refunded`, and `payment_failed`.
  Internal payment setup and manual-review states are normalized in the
  customer API.
- `POST /orders/{number}/reorder` uses current published catalog data and
  returns unavailable items separately. The frontend adds only available
  products to the cart.

## Addresses

Authenticated address routes are `GET/POST /users/addresses`,
`PATCH/DELETE /users/addresses/{id}`. The API scopes every lookup to the signed
in user and validates required address fields and two-letter country codes.
Guest checkout can continue without an account and can enter its address in
Stripe Checkout.

## Verified reviews and photos

`POST /reviews` requires authentication, a product and order containing that
product, and an order in a paid/complete state. The database enforces one
review per user/product/order. Text is screened for profanity; obvious disease
treatment claims are flagged and cannot be approved by the moderation API.
Every new review is private until a staff member approves it.

An optional multipart `photo` field accepts JPEG, PNG, or WebP up to 2 MB. Files
are stored under `REVIEW_UPLOAD_DIR`, or under the Flask instance's
`review-uploads` directory by default. Configure `REVIEW_UPLOAD_DIR` to a
persistent private filesystem location in deployments. Submitted photos are
not publicly served until their review is approved. Staff review images through
`GET /admin/reviews/{id}/photo`; public approved reviews receive a photo URL
from `GET /reviews/{product-slug}`.

## Manual QA

1. Sign in as a customer with an order and open account order history.
2. Open an order and confirm the order number, date, item prices and totals,
   payment/fulfillment statuses, shipping address, and support link.
3. Track an order without shipment data and confirm no carrier or tracking
   details are shown. Add those values as staff and confirm only supplied
   tracking fields appear.
4. Save, update, set default, and delete an address. Attempt an address ID
   belonging to another account and confirm it is inaccessible.
5. Submit a review for an unpaid order and for a product absent from an order;
   both should be rejected. Submit a paid-order review with profanity and
   confirm rejection. Submit a disease-treatment claim and confirm it is flagged
   and cannot be approved.
6. Submit an optional image with a valid paid-order review. Confirm it is
   unavailable publicly before approval, visible to authorized moderators, and
   publicly served only after approval. Confirm unsupported and oversized
   uploads are rejected.
7. Reorder an old order and confirm current product availability and pricing
   drive the cart; unavailable products are reported instead of added.
