# API specification (JSON)

Base URL: `/api/v1`. Success responses use `{data, meta, error}`; errors use the same envelope. JWT access tokens are sent as `Authorization: Bearer <token>`.

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| GET | `/health` | Public | Readiness check |
| POST | `/auth/register`, `/auth/login` | Public | Account creation and JWT issuance |
| POST | `/auth/password-reset` | Public, rate limited | Request a generic-response reset email |
| POST | `/auth/password-reset/confirm` | Public, rate limited | Apply a strong password with a single-use token; invalidates refresh tokens |
| GET/PATCH | `/users/profile` | Customer | Profile and preferences |
| GET/POST | `/users/addresses` | Customer | Address book |
| GET | `/products`, `/products/:slug` | Public | Search/filter/paginate product catalog |
| GET | `/categories`, `/conditions` | Public | Catalog taxonomies |
| POST | `/quiz` | Public | Save general product preferences |
| GET | `/content/articles`, `/content/articles/:slug` | Public | Education content |
| GET | `/content/policies`, `/content/policies/:slug` | Public | Editable policy/support pages, including clearly labeled unpublished drafts |
| POST | `/checkout/session` | Public | Create hosted Stripe Checkout session |
| POST | `/webhooks/stripe` | Stripe signature | Process payment completion idempotently |
| GET | `/orders` | Customer | Account order history |
| POST | `/orders/:order_number/reorder` | Customer | Return currently available products from an owned order |
| POST | `/marketing/newsletter` | Public, consent required | Subscribe or request double opt-in confirmation |
| POST | `/marketing/newsletter/confirm` | Public | Confirm a newsletter subscription after an explicit customer action |
| GET/POST | `/marketing/preferences` | Signed email link | Read or update email preferences |
| POST | `/marketing/unsubscribe` | Signed email link | Unsubscribe from marketing email |
| POST | `/marketing/abandoned-cart` | Public, explicit consent required | Store an opted-in cart reminder |
| POST | `/marketing/abandoned-cart/restore` | Public, single-use signed-by-secret cart token | Restore currently published and in-stock items from a reminder link |
| GET | `/referrals` | Customer | Get referral link and aggregate referral joins |
| GET/POST/DELETE | `/wishlist` | Customer | Saved products |
| GET/POST | `/reviews/:slug`, `/reviews` | Public/customer | Approved reviews and purchase-verified submission |
| GET | `/admin/dashboard` | Staff | Revenue, orders, AOV, customers, top catalog, traffic, refunds, low stock; conversion rate is `null` until analytics is integrated |
| GET/POST | `/admin/products` | Admin/manager | Search/filter/paginate and create products |
| PATCH/POST | `/admin/products/:id`, `/admin/products/:id/archive` | Admin/manager | Edit and archive products (URLs are used for image assets) |
| GET/POST | `/admin/categories` | Admin/manager | Product categories |
| GET | `/admin/catalog-options` | Admin/manager | Category and condition choices |
| GET/PATCH/POST | `/admin/orders`, `/admin/orders/:id`, `/admin/orders/:id/notes` | Staff | Search/filter, details, status, tracking, internal notes |
| GET | `/admin/orders/export.csv` | Staff | CSV export |
| POST | `/admin/orders/:id/refund` | Admin/manager | Idempotent full refund request for linked Stripe payment |
| GET | `/admin/customers`, `/admin/customers/:id` | Staff | Search, profile, order history, marketing/account fields |
| PATCH | `/admin/customers/:id` | Admin/manager | Update marketing preferences or account status |
| GET | `/admin/customers/export.csv` | Staff | CSV export |
| GET/PATCH | `/admin/reviews`, `/admin/reviews/:id` | Staff | Search/filter, moderation, edits, medical-claim flag |
| DELETE | `/admin/reviews/:id` | Admin/manager | Delete a review |
| GET/POST/PATCH/DELETE | `/admin/discounts`, `/admin/discounts/:id` | Admin/manager | Percentage/fixed discounts, use limits, expiry, product eligibility |
| GET/POST/PATCH/DELETE | `/admin/content`, `/admin/content/:key` | Admin/manager | Articles, conditions, FAQs, banners, homepage content |
| GET/POST/PATCH/DELETE | `/admin/policies`, `/admin/policies/:slug` | Admin/manager | Editable policy and support drafts with a publish gate |
| GET/POST/PATCH | `/admin/staff`, `/admin/staff/:id` | Admin | Staff accounts and admin/manager/support roles |
| GET | `/admin/audit` | Admin | Paginated sensitive-action audit trail |

Admin accounts are provisioned using `flask --app wsgi:app create-admin`; public staff registration is not available. Every admin endpoint requires a valid JWT and an active staff role. Policy content is stored in `PolicyContent`; publishing fails while uppercase bracket placeholders remain or a merchant reviewer is missing. Other CMS blocks, discount metadata/redemptions, and supplemental medical-claim flags use the existing `SiteSetting` JSON store. The current conversion-rate KPI is explicitly unavailable until analytics tracking exists.

Catalog supports `q`, `category`, `condition`, `page` and `per_page` (capped at 50). Production should use shared gateway rate limiting, structured request logging, and generated API contracts. Review operator access regularly.

Lifecycle jobs use a database-backed outbox. Schedule `flask --app wsgi:app schedule-lifecycle-emails` and `flask --app wsgi:app deliver-email-outbox --limit 100`; configure provider credentials and opt-in behavior as described in [Deployment](DEPLOYMENT.md#customer-lifecycle-email). Transactional templates include welcome, order and shipping confirmation, password reset, cart/reorder reminder, and post-delivery review request. Marketing campaigns use active newsletter subscribers and support signed preference/unsubscribe links. No lifecycle email is intended to provide medical advice or make efficacy claims.
