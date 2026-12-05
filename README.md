# HealthBridge

**HealthBridge** is a mobile-first health and wellness e-commerce platform designed to help people discover practical products, education, and everyday support for chronic-condition care.

It is built for a health consultant who already reaches customers through TikTok, Instagram, and Facebook. The platform turns social-media attention into a trusted shopping and education experience for customers managing conditions such as diabetes, hypertension, arthritis, hemorrhoids, digestive issues, and general wellness needs.

> **Important:** HealthBridge is not a medical diagnosis, prescription, or telemedicine platform. It does not provide medical advice and does not claim that any product cures, treats, prevents, or reverses a disease. Customers should consult a qualified healthcare professional before using any product, especially if they are pregnant, breastfeeding, have a medical condition, or take prescription medication.

## Project status

**Status:** V1 implementation and local verification are complete; merchant, legal, infrastructure, and live integration configuration still block public launch.

The repository currently includes:

- A responsive React storefront
- Product discovery and product-detail experiences
- Persistent guest cart
- Product finder
- Education pages
- Checkout flow
- Mobile navigation
- Medical disclaimer
- Flask REST API
- SQLAlchemy data models
- Seed data
- JWT authentication
- Catalog and customer endpoints
- Review moderation
- Admin-gated operations
- Rate limiting
- Stripe Checkout and webhook integration
- Setup and deployment documentation
- Docker files
- Compliance guidance
- Starter backend and frontend tests

Before public launch, the owner must supply and approve the business, product,
policy, and infrastructure facts listed in [the merchant fact checklist](docs/MERCHANT-FACT-CHECKLIST.md).
The checked-in policy and support pages are explicitly unpublished drafts.
Shipping fees can be configured; tax behavior must be confirmed and configured
with the payment provider and applicable jurisdictions. Refunds and fulfillment
still require the merchant's operating process and integrations.

## What HealthBridge does

HealthBridge helps customers:

- Browse products by health goal and chronic-condition category
- Learn about wellness topics through educational content
- Receive non-diagnostic product recommendations through a product finder
- Add products to a persistent cart
- Check out securely through Stripe
- Create an account and manage orders
- Reorder products
- Leave reviews after verified purchases
- Contact support through WhatsApp
- Access clear shipping, return, privacy, terms, and medical-disclaimer policies

For the business owner, HealthBridge provides:

- A central storefront beyond social media
- A catalog that can be managed through the backend
- Customer and order data
- Review moderation
- Product and category organization
- Stripe payment integration
- A foundation for future email, referral, subscription, and analytics features

## Core user journeys

### Visitor journey

1. A visitor arrives from TikTok, Instagram, Facebook, search, or a shared link.
2. They browse the home page, condition hubs, products, or educational articles.
3. They use the product finder or browse by condition.
4. They view a product page, review ingredients and warnings, and add the product to the cart.
5. They proceed to checkout as a guest or create an account.
6. They complete payment through Stripe Checkout.
7. They receive an order confirmation and can track their order once fulfillment data is available.

### Returning customer journey

1. The customer logs into their account.
2. They view order history and previous purchases.
3. They reorder a product.
4. They update their profile, address, wishlist, or communication preferences.
5. They leave a review after receiving an eligible order.

### Admin journey

1. An administrator logs into the protected admin area.
2. They manage products, categories, conditions, inventory, orders, customers, reviews, discounts, and content.
3. They review orders and update fulfillment status.
4. They moderate customer reviews.
5. They monitor sales, customers, products, and conversion metrics.

## Implemented features

### Storefront

- Responsive, mobile-first React storefront
- Home page with product discovery and educational content
- Product catalog and product listing pages
- Product detail pages
- Product search
- Product filtering and sorting
- Condition-based product discovery
- Product finder quiz
- Persistent guest cart
- Cart quantity updates and item removal
- Checkout flow
- Stripe Checkout integration
- Order confirmation flow
- Mobile navigation
- Education and content pages
- Medical disclaimer
- WhatsApp support entry point
- Social-media-friendly product and content pages

### Customer accounts

- Email and password registration
- Customer login
- JWT-based authentication
- Customer profile management
- Order history
- Order details
- Wishlist functionality
- Review submission for eligible purchases
- Address persistence
- Reorder support
- Marketing and communication preferences

### Product catalog

- Products, categories, conditions, and product-condition relationships
- Product images
- Product variants
- Inventory and stock status
- Product pricing
- Product descriptions
- Product ingredients and specifications
- Product warnings and safety information
- Product availability
- Product search and filtering
- Product slugs for clean URLs
- Seed catalog data for development and testing

### Reviews

- Customer review submission
- Star ratings
- Review titles and bodies
- Review moderation
- Admin review controls
- Medical-claim filtering safeguards
- Review display on product pages

### Payments

- Stripe Checkout integration
- Server-side checkout session creation
- Stripe webhook endpoint
- Webhook signature verification
- Payment status handling
- Order and payment records
- Reconciliation command for Stripe order verification

### Security and platform controls

- JWT authentication
- Password hashing
- Role-based admin authorization
- Admin-gated operations
- Rate limiting
- Input validation
- Secure API patterns
- Environment-based configuration
- Audit-oriented admin controls
- Stripe webhook security controls

### Developer experience

- Flask backend API
- SQLAlchemy ORM models
- Alembic migration support
- Seed-data commands
- pytest test foundation
- Vitest and React Testing Library test foundation
- Docker development setup
- Environment-variable examples
- Deployment documentation
- Compliance documentation
- API documentation structure

## Website structure

### Public pages

| Page | Purpose |
|---|---|
| Home | Introduces HealthBridge, highlights products, conditions, education, and trust signals |
| Shop | Displays the available product catalog |
| Product detail | Shows product information, pricing, ingredients, safety details, reviews, and purchase options |
| Condition hubs | Organizes products and education around chronic-condition support areas |
| Product finder | Provides a short, non-diagnostic guided product discovery experience |
| Cart | Lets customers review and manage selected products |
| Checkout | Collects delivery details and initiates Stripe Checkout |
| Order confirmation | Confirms a completed checkout attempt |
| Order tracking | Lets customers view order and fulfillment status where available |
| Education hub | Provides supportive health and wellness education |
| Article page | Displays individual educational articles |
| Login / Register | Allows customers to access or create an account |
| Account dashboard | Lets customers manage profile, orders, addresses, wishlist, and preferences |
| Contact / Support | Provides customer-support access |
| FAQ | Answers common customer questions |
| Policies | Displays shipping, returns, privacy, terms, and medical-disclaimer information |
| 404 / 500 | Provides friendly error states |

### Condition hubs

The platform is organized around customer needs rather than generic product categories:

- Diabetes Support
- Blood Pressure and Heart Health
- Joint and Arthritis Comfort
- Hemorrhoid and Digestive Comfort
- Immune Support
- Sleep and Stress Support
- General Wellness

Each condition hub is intended to provide:

- A plain-language explanation of the support area
- Educational content
- Relevant product categories
- Featured products
- Frequently asked questions
- Safety notices
- Product-finder access
- A clear medical disclaimer

Condition hubs do **not** diagnose customers or promise treatment outcomes.

## Product finder

The product finder is a short guided experience designed to help customers discover relevant products without receiving a diagnosis.

It may ask about:

- Primary wellness goal
- Area of interest
- Dietary preferences
- Budget
- Shipping country
- One-time purchase or recurring-support preference

The finder recommends products, bundles, and educational content. It does not diagnose medical conditions, prescribe treatment, or replace advice from a licensed healthcare professional.

## Cart and checkout

The cart supports:

- Adding products
- Updating quantities
- Removing products
- Persistent guest cart storage
- Cart summaries
- Promo-code field
- Checkout initiation
- Stripe Checkout handoff
- Order confirmation after payment

For signed-in customers, cart and order data can be associated with their account. Guest checkout remains supported so social-media visitors can purchase without creating an account first.

## Stripe integration

HealthBridge uses Stripe Checkout for payment processing.

The intended flow is:

1. Customer adds products to the cart.
2. Customer starts checkout.
3. Backend validates the cart and creates a Stripe Checkout Session.
4. Customer is redirected to Stripe’s hosted checkout experience.
5. Stripe processes payment.
6. Stripe sends a webhook event to the HealthBridge backend.
7. Backend verifies the webhook signature.
8. Backend updates the order and payment status.
9. Backend performs fulfillment-related updates, including inventory deduction where applicable.
10. Customer can view order status in their account.

Stripe webhook events must be treated as the source of truth for payment completion. The customer-facing success redirect should not be used as the sole trigger for fulfillment. Stripe also recommends idempotent webhook handling so repeated or replayed events do not create duplicate orders or inventory changes. [47][48][50]

## Admin capabilities

The backend includes admin-gated operations for:

- Product management
- Category and condition management
- Inventory management
- Order management
- Customer management
- Review moderation
- Discount management
- Content management
- Site settings
- Analytics-oriented endpoints

The admin interface supports dashboard, catalog, order, customer, review,
discount, content, policy, and lifecycle-email operations. Conversion reporting
remains unavailable until analytics event collection is connected.

## Technical architecture

HealthBridge uses a separated frontend and backend architecture.

```text
React frontend
├── Customer storefront
├── Product discovery
├── Cart and checkout
├── Customer account area
└── Education content

Flask REST API
├── Authentication
├── Catalog
├── Cart
├── Orders
├── Payments
├── Reviews
├── Content
├── Customer endpoints
├── Admin endpoints
└── Stripe webhooks

PostgreSQL database
├── Users and roles
├── Products and inventory
├── Orders and payments
├── Reviews
├── Content
├── Addresses
└── Referrals and quiz data
```

### Backend

- **Framework:** Flask
- **Language:** Python
- **Database ORM:** SQLAlchemy
- **Migrations:** Alembic
- **Authentication:** JWT
- **Payments:** Stripe
- **Testing:** pytest
- **Architecture:** Blueprint-based modular API

### Frontend

- **Framework:** React
- **Build tool:** Vite
- **Language:** TypeScript
- **Routing:** React Router
- **Data fetching:** React Query / TanStack Query
- **Styling:** Tailwind CSS
- **State:** Zustand or Context API
- **Testing:** Vitest and React Testing Library

### Infrastructure

- **Database:** PostgreSQL
- **Containerization:** Docker and Docker Compose
- **File storage:** Cloudinary or S3-compatible storage abstraction
- **Email:** Provider abstraction for Resend, SendGrid, or Mailgun
- **Analytics:** Google Analytics 4 and Meta Pixel integration points
- **Support:** WhatsApp Business integration point

## Design system

HealthBridge uses a calm, credible, mobile-first healthcare-commerce design language.

### Color palette

| Purpose | Color | Hex |
|---|---|---|
| Primary brand | Deep teal-blue | `#16697A` |
| Deep trust navy | Navy | `#123C4F` |
| Calm accent | Teal | `#489FB5` |
| Soft accent | Mint | `#82C0CC` |
| Page background | Light background | `#F7FAFB` |
| Surface | White | `#FFFFFF` |
| Primary CTA | Warm amber | `#FFA62B` |
| Success | Green | `#2E7D32` |
| Warning | Amber | `#B45309` |
| Error | Red | `#B3261E` |
| Primary text | Neutral | `#1F2937` |
| Muted text | Gray | `#4B5563` |
| Border | Gray | `#E5E7EB` |

### Design principles

- Clean, calm, and trustworthy
- Mobile-first and accessible
- Easy to read for older users
- Clear product education
- Simple navigation
- Large touch targets
- Clear loading, empty, and error states
- No exaggerated health claims
- No miracle-cure visuals
- No aggressive discount messaging

### Typography

- **Headings:** Plus Jakarta Sans or Inter
- **Body:** Inter
- **Fallback:** system-ui, sans-serif

Body text should remain at least 16px on mobile, with generous line height and sufficient color contrast.

## Repository structure

```text
healthbridge/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── seed/
│   │   ├── utils/
│   │   ├── config.py
│   │   ├── extensions.py
│   │   └── __init__.py
│   ├── migrations/
│   ├── tests/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── .env.example
│   └── wsgi.py
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── features/
│   │   ├── pages/
│   │   ├── layouts/
│   │   ├── hooks/
│   │   ├── services/
│   │   ├── store/
│   │   ├── types/
│   │   ├── utils/
│   │   └── styles/
│   ├── public/
│   ├── tests/
│   ├── package.json
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   └── .env.example
├── docs/
│   ├── DEPLOYMENT.md
│   └── COMPLIANCE_CHECKLIST.md
├── docker-compose.yml
└── README.md
```

## Local development

### Prerequisites

Install the following before starting:

- Python 3.12
- Node.js 22 LTS
- PostgreSQL 16 or newer
- Docker and Docker Compose, optional but recommended
- Stripe account and test API keys

### Backend setup

From the repository root:

```bash
cp backend/.env.example backend/.env
cd backend

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements-dev.txt
```

Create a strong local `SECRET_KEY` and `JWT_SECRET_KEY`, then configure `DATABASE_URL`.

For a local PostgreSQL database, use a URL similar to:

```env
DATABASE_URL=postgresql+psycopg://healthbridge:healthbridge@localhost:5432/healthbridge
```

For Docker Compose PostgreSQL, use the database URL configured for the backend container.

### Database migration

The repository already contains a reviewed Alembic history. For a clean local
database, configure `DATABASE_URL` and apply the checked-in revisions:

```bash
cd backend
flask --app wsgi:app db upgrade
flask --app wsgi:app db check
```

Never run `flask db init` on this checkout. New model changes should be captured
in a new migration, reviewed, and applied as a release step. See
[`backend/migrations/README`](backend/migrations/README) and
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

### Seed data

```bash
cd backend
flask --app wsgi:app seed
```

Run the seed command again to verify repeatability:

```bash
flask --app wsgi:app seed
```

Seeding should be idempotent and should not duplicate products, categories, conditions, users, or content.

### Backend tests

```bash
cd backend
pytest -q
```

### Frontend setup

From the repository root:

```bash
cd frontend
cp .env.example .env
npm ci
```

### Frontend tests

```bash
cd frontend
npm test
```

### Frontend production build

```bash
cd frontend
npm run build
```

### Run locally

Start the backend:

```bash
cd backend
source .venv/bin/activate
flask --app wsgi:app run --port 5000
```

Start the frontend in a second terminal:

```bash
cd frontend
npm run dev
```

Open the frontend development URL shown by Vite, commonly:

```text
http://localhost:5173
```

## Docker development

From the repository root:

```bash
cp backend/.env.example backend/.env
docker compose up --build
```

The compose stack uses development mode and does not migrate automatically. In
a second terminal, apply migrations and seed the local database:

```bash
docker compose exec backend flask --app wsgi:app db upgrade
docker compose exec backend flask --app wsgi:app seed
```

The frontend container uses Vite for development. The production Docker image
builds static assets and serves the SPA with Nginx. Set `VITE_API_URL` at image
build time to the deployed API v1 base, such as
`https://api.example.com/api/v1`; Vite values are compiled into the assets.
See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for clean setup and production
instructions.

## Environment variables

Never commit real secrets, API keys, database credentials, or private tokens to the repository.

Use `.env` files locally and secret-management tools or hosting-provider environment variables in production.

Common variables include:

```env
FLASK_ENV=development
SECRET_KEY=replace-with-a-long-random-secret
JWT_SECRET_KEY=replace-with-a-long-random-secret
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/healthbridge
CORS_ORIGINS=http://localhost:5173

STRIPE_SECRET_KEY=sk_test_replace_me
STRIPE_PUBLISHABLE_KEY=pk_test_replace_me
STRIPE_WEBHOOK_SECRET=whsec_replace_me

CLOUDINARY_CLOUD_NAME=replace_me
CLOUDINARY_API_KEY=replace_me
CLOUDINARY_API_SECRET=replace_me

EMAIL_API_KEY=replace_me
EMAIL_FROM_ADDRESS=no-reply@yourdomain.com

WHATSAPP_SUPPORT_NUMBER=replace_me

GOOGLE_ANALYTICS_ID=replace_me
META_PIXEL_ID=replace_me
```

Flask recommends separate configurations for development and production, and production deployments should not use the built-in development server or debug mode. [61][62][69]

## API overview

The backend exposes versioned REST endpoints under:

```text
/api/v1/
```

Major endpoint groups include:

| Area | Endpoint group | Purpose |
|---|---|---|
| Health | `/api/v1/health` | Service health check |
| Authentication | `/api/v1/auth` | Register, login, refresh, profile, and account operations |
| Catalog | `/api/v1/products` | Product listing, detail, search, filtering, and categories |
| Conditions | `/api/v1/conditions` | Condition hubs and related products |
| Cart | `/api/v1/cart` | Cart creation, updates, and retrieval |
| Orders | `/api/v1/orders` | Order creation, history, details, and status |
| Checkout | `/api/v1/checkout` | Stripe Checkout Session creation |
| Reviews | `/api/v1/reviews` | Review creation, retrieval, and moderation |
| Wishlist | `/api/v1/wishlist` | Saved products |
| Users | `/api/v1/users` | Profile, addresses, preferences, and account data |
| Content | `/api/v1/content` | Articles, FAQs, and educational content |
| Quiz | `/api/v1/quiz` | Product-finder submissions and recommendations |
| Referrals | `/api/v1/referrals` | Referral links, codes, and rewards |
| Admin | `/api/v1/admin` | Protected administrative operations |
| Stripe webhooks | `/api/v1/webhooks/stripe` | Stripe event processing |

Detailed endpoint documentation should be maintained in:

```text
docs/API_SPECIFICATION.md
```

## Testing

### Backend tests

Run:

```bash
cd backend
pytest -q
```

Backend tests should cover:

- Authentication and authorization
- Product catalog endpoints
- Cart behavior
- Order creation
- Stripe webhook processing
- Review moderation
- Admin authorization
- Rate limiting
- Database models and migrations
- Seed repeatability

### Frontend tests

Run:

```bash
cd frontend
npm test
```

Frontend tests should cover:

- Page rendering
- Product discovery
- Cart behavior
- Checkout flow
- Authentication state
- API service contracts
- Mobile navigation
- Accessibility basics
- Error and loading states

### Production build

Run:

```bash
cd frontend
npm run build
```

A successful production build is required before deployment.

## Deployment

Deployment documentation is available at:

```text
docs/DEPLOYMENT.md
```

Before deploying:

1. Create a production PostgreSQL database.
2. Configure all production environment variables.
3. Set strong, unique secrets.
4. Configure allowed CORS origins.
5. Run database migrations.
6. Load verified seed data only where appropriate.
7. Build the React frontend.
8. Deploy the frontend to a static hosting provider or CDN.
9. Deploy the Flask backend behind a production web server.
10. Configure Stripe webhook endpoints and secrets.
11. Verify Stripe test-mode payments and webhooks.
12. Configure email, file storage, analytics, and WhatsApp details.
13. Complete the compliance checklist.
14. Enable live payments only after full verification.

Do not use Flask’s development server in production. Use a dedicated production WSGI server and proper production configuration. [62][64][73]

## Compliance principles

HealthBridge must follow strict health-commerce communication standards.

### Required disclaimers

The platform must display a clear medical disclaimer across:

- Home page
- Condition hubs
- Product pages
- Product finder
- Educational articles
- Checkout
- Email communications where relevant

Example disclaimer:

> This website does not provide medical advice. Consult a qualified healthcare professional before using any product, especially if you are pregnant, breastfeeding, have a medical condition, or take prescription medication.

### Product claims

Do not use claims such as:

- “Cures diabetes”
- “Treats hypertension”
- “Reverses arthritis”
- “Guaranteed hemorrhoid relief”
- “Replaces medication”
- “Clinically proven” without valid substantiation

Use cautious language such as:

- “Supports everyday wellness”
- “May help support”
- “Designed for daily wellness routines”
- “As part of a healthy lifestyle”
- “Consult a healthcare professional before use”

### Product data requirements

Before a product is sold, verify and document:

- Legal permission to sell it in each target country
- Supplier and manufacturer details
- Ingredients and allergens
- Dosage or usage instructions
- Warnings and contraindications
- Batch or lot information where applicable
- Expiry information where applicable
- Quality or certification documentation
- Accurate product images
- Shipping restrictions
- Return and refund eligibility
- Approved marketing claims

## Known launch gaps

This repository is a strong V1 foundation, but the following work remains before public launch:

### Launch blockers

- Complete the merchant fact checklist and replace policy drafts with approved content.
- Verify every product's supplier, label, dosage, warnings, claims, evidence, and shipping eligibility.
- Configure production domain, PostgreSQL, shared rate-limit storage, persistent review uploads, email, and support channels.
- Exercise Stripe test checkout, webhook retries, refunds, and fulfillment operations with the merchant's real workflow before enabling live payments.
- Confirm shipping charges, tax handling, countries, currencies, returns, privacy retention, and customer support processes.
- Obtain required legal, regulatory, and qualified health-content review.

### Future enhancements

- Expand product, inventory, order, refund, and support operations tooling
- Connect production email delivery and rehearse customer lifecycle messaging
- Add analytics event collection and consent management
- Expand multi-country product availability controls
- Define referral reward rules and fraud prevention before adding referrals
- Reconcile checkout tax behavior with the operator's Stripe and jurisdiction setup

## Roadmap

### V1.1 — Launch readiness

- Merchant-approved products, policies, support details, and operating processes
- Production infrastructure and external provider configuration
- End-to-end test-mode checkout, fulfillment, refund, email, and support rehearsal

### V1.2 — Operations

- Full admin dashboard
- Product and inventory management UI
- Order fulfillment workflow
- Refund workflow
- Discount management UI
- Content management UI
- Customer support tools
- Analytics dashboard

### V1.3 — Growth

- Email welcome series
- Abandoned-cart recovery
- Reorder reminders
- Referral program
- Loyalty rewards
- Bundles
- Advanced product recommendations
- Multi-currency support
- Localization

### V2 — Scale

- Subscription products
- Practitioner or affiliate portal
- Mobile app or PWA
- Advanced personalization
- Marketplace-style supplier onboarding
- Advanced analytics and cohort reporting

## Support and maintenance

For development questions, review:

- `README.md`
- `docs/DEPLOYMENT.md`
- `docs/COMPLIANCE_CHECKLIST.md`
- `docs/API_SPECIFICATION.md`
- `docs/DATABASE_SCHEMA.md`
- Backend and frontend test files

For customer support, configure a real support email address and WhatsApp Business number before launch.

## Maintainer

Maintained by the HealthBridge product owner and development team.

## License

Add an appropriate license before making the repository public or accepting external contributions.

```text
License: TBD
```

## Final launch reminder

Do not enable live payments or public marketing until:

- All critical tests pass
- The production build succeeds
- Database migrations are reviewed and verified
- Stripe webhooks are verified in test mode
- Product labels and claims are merchant-verified
- Legal, shipping, tax, refund, privacy, and support processes are finalized
- A qualified healthcare or regulatory reviewer has approved health-related content where required
