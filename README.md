

# HealthBridge

**HealthBridge** is a mobile-first health and wellness e-commerce platform designed to help people discover practical products, education, and everyday support for chronic-condition care.

It is built for a health consultant who already reaches customers through TikTok, Instagram, and Facebook. The platform turns social-media attention into a trusted shopping and education experience for customers managing conditions such as diabetes, hypertension, arthritis, hemorrhoids, digestive issues, and general wellness needs.

> **Important:** HealthBridge is not a medical diagnosis, prescription, or telemedicine platform. It does not provide medical advice and does not claim that any product cures, treats, prevents, or reverses a disease. Customers should consult a qualified healthcare professional before using any product, especially if they are pregnant, breastfeeding, have a medical condition, or take prescription medication.

## Project status

**Status:** V1 foundation — substantial but not yet production-launch ready.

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

The following areas still require completion or verification before public launch:

- Full admin dashboard screens
- Password reset
- Full CMS
- Email campaigns
- Tax and shipping calculations
- Refund and fulfillment integrations
- Merchant verification of all seed-product labels and policies
- Initial Alembic migration review
- Full backend and frontend test execution
- Frontend production-build verification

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
- Environment-variable
