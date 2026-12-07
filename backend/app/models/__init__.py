"""SQLAlchemy models for HealthBridge V1.

Keep durable data rules here so ORM writes and direct database writes share the
same constraints. Alembic migrations are the production source of schema state.
"""
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Index, UniqueConstraint, func
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db


def now() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=now,
        server_default=func.now(),
        nullable=False,
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=now,
        onupdate=now,
        server_default=func.now(),
        nullable=False,
    )


class User(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, index=True, nullable=False)
    name = db.Column(db.String(160), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="customer", server_default="customer", nullable=False)
    marketing_opt_in = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    is_active = db.Column(db.Boolean, default=True, server_default=db.true(), nullable=False)

    addresses = db.relationship("Address", back_populates="user", cascade="all, delete-orphan")
    orders = db.relationship("Order", back_populates="user")

    __table_args__ = (
        CheckConstraint("role IN ('customer', 'admin', 'manager', 'support')", name="ck_user_role"),
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Category(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    slug = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text, default="", server_default="", nullable=False)

    products = db.relationship("Product", back_populates="category")


class Condition(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    slug = db.Column(db.String(140), unique=True, nullable=False)
    description = db.Column(db.Text, default="", server_default="", nullable=False)

    products = db.relationship("Product", secondary="product_condition", back_populates="conditions")


class ProductCondition(db.Model):
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), primary_key=True)
    condition_id = db.Column(db.Integer, db.ForeignKey("condition.id", ondelete="CASCADE"), primary_key=True)

    __table_args__ = (Index("ix_product_condition_condition", "condition_id"),)


class Product(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(80), unique=True, nullable=False)
    name = db.Column(db.String(180), nullable=False)
    slug = db.Column(db.String(200), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=False)
    price_cents = db.Column(db.Integer, nullable=False)
    currency = db.Column(db.String(3), default="USD", server_default="USD", nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), index=True)
    image_url = db.Column(db.Text, default="", server_default="", nullable=False)
    stock = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    ingredients = db.Column(db.Text, default="See product label", server_default="See product label", nullable=False)
    suggested_use = db.Column(
        db.Text,
        default="Follow directions on product packaging.",
        server_default="Follow directions on product packaging.",
        nullable=False,
    )
    warnings = db.Column(
        db.Text,
        default="Review label; consult a healthcare professional before use.",
        server_default="Review label; consult a healthcare professional before use.",
        nullable=False,
    )
    allergens = db.Column(db.Text, default="See package label", server_default="See package label", nullable=False)
    countries = db.Column(db.Text, default="US,GB,CA", server_default="US,GB,CA", nullable=False)
    is_published = db.Column(db.Boolean, default=True, server_default=db.true(), nullable=False)

    category = db.relationship("Category", back_populates="products")
    conditions = db.relationship("Condition", secondary="product_condition", back_populates="products")
    images = db.relationship("ProductImage", back_populates="product", cascade="all, delete-orphan")
    variants = db.relationship("ProductVariant", back_populates="product", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("price_cents >= 0", name="ck_product_price_nonnegative"),
        CheckConstraint("stock >= 0", name="ck_product_stock_nonnegative"),
        CheckConstraint("length(currency) = 3", name="ck_product_currency_length"),
        Index("ix_product_published_name", "is_published", "name"),
    )

    def public(self) -> dict:
        return {
            "id": self.slug,
            "sku": self.sku,
            "name": self.name,
            "price": self.price_cents / 100,
            "currency": self.currency,
            "category": self.category.name if self.category else "Wellness",
            "image": self.image_url,
            "description": self.description,
            "stock": self.stock,
            "ingredients": self.ingredients,
            "suggested_use": self.suggested_use,
            "warnings": self.warnings,
            "allergens": self.allergens,
            "countries": self.countries.split(","),
            "conditions": [condition.slug for condition in self.conditions],
            **self.rating_summary(),
        }

    def rating_summary(self) -> dict:
        """Aggregate moderated, verified-purchase reviews for public display."""
        row = (
            db.session.query(func.count(Review.id), func.avg(Review.rating))
            .filter(Review.product_id == self.id, Review.status == "approved")
            .one()
        )
        count, average = row[0] or 0, row[1]
        return {
            "review_count": count,
            "average_rating": round(float(average), 1) if average is not None else None,
        }


class Address(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(100))
    line1 = db.Column(db.String(200), nullable=False)
    line2 = db.Column(db.String(200))
    city = db.Column(db.String(100), nullable=False)
    region = db.Column(db.String(100))
    postal_code = db.Column(db.String(32))
    country = db.Column(db.String(2), nullable=False)
    is_default = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)

    user = db.relationship("User", back_populates="addresses")

    __table_args__ = (CheckConstraint("length(country) = 2", name="ck_address_country_length"),)


class Order(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.String(40), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), index=True)
    email = db.Column(db.String(255), nullable=False, index=True)
    status = db.Column(db.String(30), default="pending", server_default="pending", nullable=False)
    currency = db.Column(db.String(3), default="USD", server_default="USD", nullable=False)
    subtotal_cents = db.Column(db.Integer, nullable=False)
    discount_cents = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    tax_cents = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    shipping_cents = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    total_cents = db.Column(db.Integer, nullable=False)
    shipping_address = db.Column(db.JSON)
    stripe_session_id = db.Column(db.String(255), unique=True)

    user = db.relationship("User", back_populates="orders")
    items = db.relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    payments = db.relationship("Payment", back_populates="order", cascade="all, delete-orphan")
    shipments = db.relationship("Shipment", back_populates="order", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("subtotal_cents >= 0", name="ck_order_subtotal_nonnegative"),
        CheckConstraint("discount_cents >= 0", name="ck_order_discount_nonnegative"),
        CheckConstraint("tax_cents >= 0", name="ck_order_tax_nonnegative"),
        CheckConstraint("shipping_cents >= 0", name="ck_order_shipping_nonnegative"),
        CheckConstraint("total_cents >= 0", name="ck_order_total_nonnegative"),
        CheckConstraint("length(currency) = 3", name="ck_order_currency_length"),
        Index("ix_order_status_created", "status", "created_at"),
    )


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), index=True)
    product_name = db.Column(db.String(180), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price_cents = db.Column(db.Integer, nullable=False)

    order = db.relationship("Order", back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_item_quantity_positive"),
        CheckConstraint("unit_price_cents >= 0", name="ck_order_item_price_nonnegative"),
        Index("ix_order_item_order", "order_id"),
    )


class Payment(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id", ondelete="CASCADE"), nullable=False, unique=True)
    provider = db.Column(db.String(30), default="stripe", server_default="stripe", nullable=False)
    provider_ref = db.Column(db.String(255), unique=True)
    status = db.Column(db.String(30), default="pending", server_default="pending", nullable=False)
    amount_cents = db.Column(db.Integer, nullable=False)

    order = db.relationship("Order", back_populates="payments")

    __table_args__ = (CheckConstraint("amount_cents >= 0", name="ck_payment_amount_nonnegative"),)


class Shipment(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id", ondelete="CASCADE"), nullable=False, index=True)
    carrier = db.Column(db.String(100))
    tracking_number = db.Column(db.String(150))
    tracking_url = db.Column(db.Text)
    status = db.Column(db.String(30), default="pending", server_default="pending", nullable=False)

    order = db.relationship("Order", back_populates="shipments")


class Review(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False, index=True)
    rating = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(180))
    body = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default="pending", server_default="pending", nullable=False)
    medical_claim_flag = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    photo_filename = db.Column(db.String(80))

    reviewer = db.relationship("User", foreign_keys=[user_id], lazy="joined")

    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_review_rating_range"),
        UniqueConstraint("order_id", "product_id", "user_id", name="uq_review_order_product_user"),
        Index("ix_review_product_status", "product_id", "status"),
    )


class WishlistItem(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), nullable=False)
    product = db.relationship("Product")

    __table_args__ = (UniqueConstraint("user_id", "product_id", name="uq_wishlist_user_product"),)


class DiscountCode(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    percent_off = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    amount_off_cents = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    active = db.Column(db.Boolean, default=True, server_default=db.true(), nullable=False)

    __table_args__ = (
        CheckConstraint("percent_off >= 0 AND percent_off <= 100", name="ck_discount_percent_range"),
        CheckConstraint("amount_off_cents >= 0", name="ck_discount_amount_nonnegative"),
        CheckConstraint(
            "(percent_off > 0 AND amount_off_cents = 0) OR "
            "(percent_off = 0 AND amount_off_cents > 0)",
            name="ck_discount_exactly_one_type",
        ),
    )


class Referral(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    referrer_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    referred_email = db.Column(db.String(255))
    status = db.Column(db.String(20), default="created", server_default="created", nullable=False)


class QuizSubmission(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), index=True)
    answers = db.Column(db.JSON, nullable=False)
    email = db.Column(db.String(255))


class Article(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(220), nullable=False)
    slug = db.Column(db.String(240), unique=True, nullable=False)
    summary = db.Column(db.Text, nullable=False)
    body = db.Column(db.Text, nullable=False)
    author = db.Column(db.String(120), default="HealthBridge Education Team", server_default="HealthBridge Education Team", nullable=False)
    reviewed_by = db.Column(db.String(120), default="", server_default="", nullable=False)
    reading_minutes = db.Column(db.Integer, default=5, server_default="5", nullable=False)
    published = db.Column(db.Boolean, default=True, server_default=db.true(), nullable=False, index=True)

    __table_args__ = (CheckConstraint("reading_minutes > 0", name="ck_article_reading_minutes_positive"),)


class ArticleCategory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    article_id = db.Column(db.Integer, db.ForeignKey("article.id", ondelete="CASCADE"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id", ondelete="CASCADE"), nullable=False)

    __table_args__ = (
        UniqueConstraint("article_id", "category_id", name="uq_article_category"),
        Index("ix_article_category_category", "category_id"),
    )


class PolicyContent(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(120), unique=True, nullable=False)
    title = db.Column(db.String(180), nullable=False)
    body = db.Column(db.Text, nullable=False)
    published = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False, index=True)
    reviewed_by = db.Column(db.String(120), default="", server_default="", nullable=False)


class EmailTemplate(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(80), unique=True, nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)


class EmailEvent(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), index=True)
    email = db.Column(db.String(255), nullable=False)
    event = db.Column(db.String(80), nullable=False)
    metadata_json = db.Column(db.JSON)

    __table_args__ = (Index("ix_email_event_type_created", "event", "created_at"),)


class SiteSetting(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.JSON)


class AuditLog(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), index=True)
    action = db.Column(db.String(100), nullable=False)
    entity = db.Column(db.String(100), nullable=False)
    entity_id = db.Column(db.String(100))
    metadata_json = db.Column(db.JSON)

    __table_args__ = (
        Index("ix_audit_entity_created", "entity", "created_at"),
        Index("ix_audit_action_created", "action", "created_at"),
    )


class Role(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(40), unique=True, nullable=False)
    description = db.Column(db.String(200), default="", server_default="", nullable=False)


class ProductImage(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), nullable=False)
    url = db.Column(db.Text, nullable=False)
    alt_text = db.Column(db.String(250), default="", server_default="", nullable=False)
    position = db.Column(db.Integer, default=0, server_default="0", nullable=False)

    product = db.relationship("Product", back_populates="images")

    __table_args__ = (
        CheckConstraint("position >= 0", name="ck_product_image_position_nonnegative"),
        Index("ix_product_image_product_position", "product_id", "position"),
    )


class ProductVariant(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), nullable=False)
    sku = db.Column(db.String(80), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    price_cents = db.Column(db.Integer, nullable=False)
    stock = db.Column(db.Integer, default=0, server_default="0", nullable=False)

    product = db.relationship("Product", back_populates="variants")

    __table_args__ = (
        CheckConstraint("price_cents >= 0", name="ck_product_variant_price_nonnegative"),
        CheckConstraint("stock >= 0", name="ck_product_variant_stock_nonnegative"),
        Index("ix_product_variant_product", "product_id"),
    )


class Ingredient(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), unique=True, nullable=False)
    description = db.Column(db.Text, default="", server_default="", nullable=False)


class ProductIngredient(db.Model):
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), primary_key=True)
    ingredient_id = db.Column(db.Integer, db.ForeignKey("ingredient.id", ondelete="CASCADE"), primary_key=True)
    amount = db.Column(db.String(80), default="", server_default="", nullable=False)


class Inventory(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), nullable=False, unique=True)
    quantity = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    reserved = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    location = db.Column(db.String(120), default="default", server_default="default", nullable=False)

    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_inventory_quantity_nonnegative"),
        CheckConstraint("reserved >= 0 AND reserved <= quantity", name="ck_inventory_reserved_range"),
    )


class Cart(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), unique=True)
    session_key = db.Column(db.String(120), unique=True)
    currency = db.Column(db.String(3), default="USD", server_default="USD", nullable=False)

    __table_args__ = (
        CheckConstraint("user_id IS NOT NULL OR session_key IS NOT NULL", name="ck_cart_owner_present"),
        CheckConstraint("length(currency) = 3", name="ck_cart_currency_length"),
    )


class CartItem(TimestampMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    cart_id = db.Column(db.Integer, db.ForeignKey("cart.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)

    __table_args__ = (
        UniqueConstraint("cart_id", "product_id", name="uq_cart_item_cart_product"),
        CheckConstraint("quantity > 0", name="ck_cart_item_quantity_positive"),
    )
