"""Server-authoritative Stripe Checkout, webhook, and reconciliation workflows."""
from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import stripe
from sqlalchemy import func

from ..extensions import db
from ..models import Address, DiscountCode, Order, OrderItem, Payment, Product, SiteSetting, User

FULFILLED_STATES = {"paid", "processing", "shipped", "delivered", "partially_refunded", "refunded"}
class CheckoutInputError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class WebhookRetryError(RuntimeError):
    """Raised when Stripe should retry because local state is not ready."""


def _minor_amount(value: int | float | Decimal) -> int:
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _order_number(idempotency_key: str) -> str:
    digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()[:20].upper()
    return f"HB-{digest}"


def _success_url() -> str:
    url = os.getenv("STRIPE_SUCCESS_URL", "").strip()
    if not url:
        raise CheckoutInputError("Checkout success URL is not configured.", 503)
    parts = urlparse(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.setdefault("session_id", "{CHECKOUT_SESSION_ID}")
    return urlunparse(parts._replace(query=urlencode(query, safe="{}")))


def _allowed_countries(products: list[Product]) -> list[str]:
    """Supported shipping countries must be configured explicitly by the founder.

    There is deliberately no default country set: an unset or empty
    STRIPE_ALLOWED_COUNTRIES disables checkout rather than silently assuming
    US/GB/CA availability.
    """
    raw = os.getenv("STRIPE_ALLOWED_COUNTRIES", "").strip()
    configured = {
        country.strip().upper()
        for country in raw.split(",")
        if country.strip()
    }
    if not configured:
        raise CheckoutInputError(
            "Shipping countries have not been configured yet, so checkout is "
            "unavailable. Please contact support.",
            503,
        )
    available = configured
    for product in products:
        available &= {country.strip().upper() for country in product.countries.split(",") if country.strip()}
    allowed = sorted(country for country in available if len(country) == 2 and country.isalpha())
    if not allowed:
        raise CheckoutInputError("The selected products cannot be shipped to an enabled country.", 409)
    return allowed


def _price_cart(rows: Any) -> tuple[list[tuple[Product, int]], str, int]:
    if not isinstance(rows, list) or not rows or len(rows) > 100:
        raise CheckoutInputError("Cart must contain between 1 and 100 items.")
    parsed: list[tuple[Product, int]] = []
    seen: set[str] = set()
    currencies: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise CheckoutInputError("A cart item is invalid.")
        slug, quantity = row.get("product_id"), row.get("quantity")
        if (
            not isinstance(slug, str)
            or not slug
            or slug in seen
            or not isinstance(quantity, int)
            or isinstance(quantity, bool)
            or quantity < 1
            or quantity > 99
        ):
            raise CheckoutInputError("A cart item is invalid.")
        seen.add(slug)
        product = Product.query.filter_by(slug=slug, is_published=True).first()
        if not product:
            raise CheckoutInputError("A selected product is unavailable.", 409)
        if product.price_cents < 0 or product.stock < 0:
            raise CheckoutInputError("A selected product has invalid catalog pricing or stock.", 409)
        if quantity > product.stock:
            raise CheckoutInputError("A cart item is unavailable or has insufficient stock.", 409)
        parsed.append((product, quantity))
        currencies.add(product.currency.upper())
    if len(currencies) != 1:
        raise CheckoutInputError("All items in an order must use the same currency.", 400)
    currency = currencies.pop()
    if len(currency) != 3 or not currency.isalpha():
        raise CheckoutInputError("The selected product currency is invalid.", 409)
    return parsed, currency, sum(product.price_cents * quantity for product, quantity in parsed)


def _discount(code: Any, subtotal: int, priced: list[tuple[Product, int]]) -> tuple[DiscountCode | None, int]:
    if code is None or code == "":
        return None, 0
    if not isinstance(code, str) or len(code.strip()) > 40:
        raise CheckoutInputError("Discount code is invalid.")
    discount = DiscountCode.query.filter(func.upper(DiscountCode.code) == code.strip().upper()).with_for_update().first()
    if not discount or not discount.active:
        raise CheckoutInputError("Discount code is invalid or inactive.", 400)
    extras = SiteSetting.query.filter_by(key=f"discount:{discount.id}").first()
    rules = extras.value if extras and isinstance(extras.value, dict) else {}
    expires_at = rules.get("expires_at")
    if expires_at:
        try:
            expires = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
        except (ValueError, AttributeError):
            raise CheckoutInputError("Discount configuration is invalid.", 409)
        if expires <= datetime.now(timezone.utc):
            raise CheckoutInputError("Discount code has expired.", 400)
    minimum = rules.get("minimum_subtotal_cents", 0)
    if not isinstance(minimum, int) or subtotal < minimum:
        raise CheckoutInputError("This cart does not meet the discount minimum.", 400)
    eligible_products = rules.get("eligible_products", [])
    if eligible_products and not any(product.slug in eligible_products for product, _quantity in priced):
        raise CheckoutInputError("This discount does not apply to the selected products.", 400)
    eligible_subtotal = sum(product.price_cents * quantity for product, quantity in priced
                            if not eligible_products or product.slug in eligible_products)
    max_uses = rules.get("max_uses")
    redemptions = SiteSetting.query.filter(SiteSetting.key.like(f"discount-redemption:{discount.id}:%")).count()
    reservations = SiteSetting.query.filter(SiteSetting.key.like(f"discount-reservation:{discount.id}:%")).count()
    if max_uses is not None and redemptions + reservations >= max_uses:
        raise CheckoutInputError("Discount code usage limit has been reached.", 400)
    percent, amount = discount.percent_off or 0, discount.amount_off_cents or 0
    if percent < 0 or percent > 100 or amount < 0 or (percent and amount):
        raise CheckoutInputError("Discount configuration is invalid.", 409)
    reduction = _minor_amount(Decimal(eligible_subtotal) * Decimal(percent) / Decimal(100)) if percent else min(amount, eligible_subtotal)
    if reduction <= 0 or reduction > eligible_subtotal:
        raise CheckoutInputError("Discount cannot be applied to this cart.", 400)
    return discount, reduction


SHIPPING_CONFIGURED_ENV = "SHIPPING_CONFIGURED"


def shipping_configured() -> bool:
    """Shipping rates exist only when the founder sets SHIPPING_CONFIGURED=true.

    Checkout refuses to start (and the storefront shows an explicit notice)
    until shipping rates are deliberately approved, so customers are never
    implicitly charged nothing and told shipping is included.
    """
    return os.getenv(SHIPPING_CONFIGURED_ENV, "").strip().lower() == "true"


def _shipping(subtotal_after_discount: int) -> int:
    if not shipping_configured():
        raise CheckoutInputError(
            "Shipping has not been configured yet, so checkout is unavailable. "
            "Please contact support.",
            503,
        )
    try:
        amount = int(os.getenv("SHIPPING_AMOUNT_CENTS", ""))
        threshold_raw = os.getenv("FREE_SHIPPING_THRESHOLD_CENTS", "")
        threshold = int(threshold_raw) if threshold_raw else None
    except ValueError as exc:
        raise CheckoutInputError("Shipping configuration is invalid.", 503) from exc
    if amount < 0 or (threshold is not None and threshold < 0):
        raise CheckoutInputError("Shipping configuration is invalid.", 503)
    return 0 if threshold is not None and subtotal_after_discount >= threshold else amount


def _create_coupon(discount_cents: int, currency: str, order_number: str) -> str | None:
    if discount_cents == 0:
        return None
    coupon = stripe.Coupon.create(
        amount_off=discount_cents,
        currency=currency.lower(),
        duration="once",
        name=f"HealthBridge order discount {order_number}",
        idempotency_key=f"hb-coupon-{order_number}-{discount_cents}",
    )
    return coupon.id


def create_checkout_session(payload: Any, user_id: int | None = None) -> dict[str, Any]:
    """Price a cart locally, persist a pending order, then create/reuse Stripe Checkout."""
    if not isinstance(payload, dict):
        raise CheckoutInputError("A JSON checkout object is required.")
    key = payload.get("idempotency_key")
    if not isinstance(key, str) or not 8 <= len(key) <= 200:
        raise CheckoutInputError("A valid checkout idempotency_key is required.")
    email = payload.get("email")
    if not isinstance(email, str) or "@" not in email or len(email) > 255:
        raise CheckoutInputError("A valid checkout email is required.")
    if user_id:
        customer = db.session.get(User, user_id)
        if not customer or customer.email.casefold() != email.strip().casefold():
            raise CheckoutInputError("Use the email address associated with your signed-in account.", 403)
    stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")
    if not stripe.api_key:
        raise CheckoutInputError("Payments are not configured.", 503)
    # Refuse to start checkout before any cart work when the founder has not
    # configured supported shipping countries; no silent US/GB/CA default.
    raw_countries = os.getenv("STRIPE_ALLOWED_COUNTRIES", "").strip()
    if not {c.strip().upper() for c in raw_countries.split(",") if c.strip()}:
        raise CheckoutInputError(
            "Shipping countries have not been configured yet, so checkout is "
            "unavailable. Please contact support.",
            503,
        )
    success_url = _success_url()
    cancel_url = os.getenv("STRIPE_CANCEL_URL", "").strip()
    if not cancel_url:
        raise CheckoutInputError("Checkout cancel URL is not configured.", 503)

    number = _order_number(key)
    order = Order.query.filter_by(number=number).with_for_update().first()
    if order and order.email.casefold() != email.strip().casefold():
        raise CheckoutInputError("This checkout idempotency key belongs to another email.", 409)
    if order and user_id and order.user_id not in {None, user_id}:
        raise CheckoutInputError("This checkout request belongs to another account.", 409)
    if order and order.stripe_session_id:
        session = stripe.checkout.Session.retrieve(order.stripe_session_id)
        if session.status != "open":
            if session.status == "expired":
                order.status = "cancelled"
                db.session.commit()
                raise CheckoutInputError("This checkout session expired. Start a new checkout.", 409)
            raise CheckoutInputError("This checkout was already submitted. Check your order status.", 409)
        return {"checkout_url": session.url, "session_id": session.id, "order_number": order.number}
    if order and order.status not in {"checkout_creating", "checkout_failed", "awaiting_payment"}:
        raise CheckoutInputError("This checkout request has already been completed.", 409)

    if order:
        # Resume from our immutable order snapshot; never reprice a retry from the client cart.
        currency = order.currency
        subtotal = order.subtotal_cents
        shipping_cents = order.shipping_cents or 0
        total_cents = order.total_cents
        discount_cents = order.discount_cents
        items = list(order.items)
        products = [Product.query.get(item.product_id) for item in items if item.product_id is not None]
        if any(product is None for product in products):
            raise CheckoutInputError("A product in this checkout is no longer available.", 409)
    else:
        priced, currency, subtotal = _price_cart(payload.get("items"))
        countries = _allowed_countries([product for product, _ in priced])
        _discount_row, discount_cents = _discount(payload.get("discount_code"), subtotal, priced)
        shipping_cents = _shipping(subtotal - discount_cents)
        total_cents = subtotal - discount_cents + shipping_cents
        products = [product for product, _ in priced]
        address_id = payload.get("shipping_address_id")
        selected_address = None
        if address_id is not None:
            if not user_id or not isinstance(address_id, int) or isinstance(address_id, bool):
                raise CheckoutInputError("Sign in to use a saved delivery address.", 401)
            selected_address = Address.query.filter_by(id=address_id, user_id=user_id).first()
            if not selected_address:
                raise CheckoutInputError("The selected delivery address is unavailable.", 404)
            if selected_address.country not in countries:
                raise CheckoutInputError("The selected delivery address is not available for these products.", 409)
        items = []
        order = Order(
            number=number,
            user_id=user_id,
            email=email.strip().lower(),
            status="checkout_creating",
            currency=currency,
            subtotal_cents=subtotal,
            discount_cents=discount_cents,
            tax_cents=0,
            shipping_cents=shipping_cents,
            total_cents=total_cents,
            shipping_address={
                "name": selected_address.name or "", "line1": selected_address.line1,
                "line2": selected_address.line2, "city": selected_address.city,
                "region": selected_address.region, "postal_code": selected_address.postal_code,
                "country": selected_address.country,
            } if selected_address else None,
        )
        db.session.add(order)
        db.session.flush()
        if _discount_row:
            db.session.add(SiteSetting(key=f"order-discount:{order.id}", value={"discount_id": _discount_row.id}))
            db.session.add(SiteSetting(key=f"discount-reservation:{_discount_row.id}:{order.id}", value={"order_id": order.id}))
        for product, quantity in priced:
            item = OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,
                quantity=quantity,
                unit_price_cents=product.price_cents,
            )
            db.session.add(item)
            items.append(item)
        db.session.commit()

    if order:
        countries = _allowed_countries([product for product in products if product])
    line_items = [
        {
            "price_data": {
                "currency": currency.lower(),
                "product_data": {"name": item.product_name},
                "unit_amount": item.unit_price_cents,
            },
            "quantity": item.quantity,
        }
        for item in items
    ]
    try:
        coupon_id = _create_coupon(discount_cents, currency, number)
        shipping_options = []
        if shipping_cents:
            shipping_options = [{
                "shipping_rate_data": {
                    "type": "fixed_amount",
                    "fixed_amount": {"amount": shipping_cents, "currency": currency.lower()},
                    "display_name": "Standard shipping",
                }
            }]
        session_args: dict[str, Any] = {
            "mode": "payment",
            "line_items": line_items,
            "success_url": success_url,
            "cancel_url": cancel_url,
            "customer_email": order.email,
            "shipping_address_collection": {"allowed_countries": countries},
            "metadata": {"order_number": number},
            "idempotency_key": f"hb-checkout-{number}",
        }
        if coupon_id:
            session_args["discounts"] = [{"coupon": coupon_id}]
        if shipping_options:
            session_args["shipping_options"] = shipping_options
        session = stripe.checkout.Session.create(**session_args)
    except stripe.error.StripeError:
        order.status = "checkout_failed"
        db.session.commit()
        raise

    # Stripe can deliver a webhook before the create request returns. Refresh and
    # lock to avoid overwriting a paid/failed state with awaiting_payment.
    order = Order.query.filter_by(id=order.id).with_for_update().populate_existing().first()
    order.stripe_session_id = session.id
    if order.status in {"checkout_creating", "checkout_failed"}:
        order.status = "awaiting_payment"
    payment = Payment.query.filter_by(order_id=order.id).with_for_update().first()
    if not payment:
        payment = Payment(
            order_id=order.id,
            provider="stripe",
            provider_ref=session.id,
            status="pending",
            amount_cents=total_cents,
        )
        db.session.add(payment)
    db.session.commit()
    return {"checkout_url": session.url, "session_id": session.id, "order_number": number}


CONFIRMATION_SAFE_STATES = {
    "paid": "successful",
    "processing": "successful",
    "shipped": "successful",
    "delivered": "successful",
    "partially_refunded": "successful",
    "refunded": "refunded",
    "awaiting_payment": "processing",
    "checkout_creating": "processing",
    "checkout_failed": "failed",
    "payment_failed": "failed",
    "inventory_review": "pending",
    "cancelled": "failed",
    "pending": "processing",
}


def verify_checkout_session(session_id: Any, user_id: int | None = None) -> dict[str, Any]:
    """Verify a Stripe Checkout Session server-side for the post-redirect page.

    The redirect back from Stripe is never treated as proof of payment. This
    asks Stripe for the live session state, matches it to the local order, and
    reports a safe confirmation status. The Stripe webhook remains the source
    of truth for final fulfillment; this endpoint only reads state.
    """
    if not isinstance(session_id, str) or not session_id.startswith("cs_") or len(session_id) > 300 or not session_id.strip().isprintable():
        raise CheckoutInputError("The checkout session reference is missing or invalid.", 400)
    session_id = session_id.strip()
    stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")
    if not stripe.api_key:
        raise CheckoutInputError("Payments are not configured.", 503)
    order = Order.query.filter_by(stripe_session_id=session_id).with_for_update().first()
    if order is None:
        # Do not reveal whether a session id exists in Stripe; treat uniformly.
        raise CheckoutInputError("We could not find an order for this checkout session.", 404)
    if user_id is not None and order.user_id is not None and order.user_id != user_id:
        raise CheckoutInputError("You do not have access to this order.", 403)
    try:
        session = stripe.checkout.Session.retrieve(session_id)
    except stripe.error.StripeError:
        # Fall back to local order state if Stripe is temporarily unreachable.
        session = None
    payment_status = _event_value(session, "payment_status") if session is not None else None
    local_status = order.status
    if session is not None and payment_status == "paid" and local_status not in FULFILLED_STATES:
        # A webhook may still be in flight; report pending, never "successful"
        # from the redirect alone. The webhook performs fulfillment.
        confirmation = "pending"
    elif session is not None and payment_status == "unpaid" and local_status in {"checkout_creating", "awaiting_payment", "pending"}:
        confirmation = "processing"
    else:
        confirmation = CONFIRMATION_SAFE_STATES.get(local_status, "pending")
    shipment = None
    if confirmation == "successful":
        from ..models import Shipment
        shipment = Shipment.query.filter_by(order_id=order.id).order_by(Shipment.created_at.desc()).first()
    payment = Payment.query.filter_by(order_id=order.id).first()
    return {
        "order": {
            "number": order.number,
            "status": customer_status(local_status),
            "confirmation": confirmation,
            "currency": order.currency,
            "subtotal_cents": order.subtotal_cents,
            "discount_cents": order.discount_cents,
            "tax_cents": order.tax_cents,
            "shipping_cents": order.shipping_cents or 0,
            "total_cents": order.total_cents,
            "email": order.email,
            "items": [
                {"name": item.product_name, "quantity": item.quantity, "unit_price_cents": item.unit_price_cents}
                for item in order.items
            ],
            "tracking_number": shipment.tracking_number if shipment and shipment.tracking_number else None,
            "carrier": shipment.carrier if shipment and shipment.carrier else None,
            "tracking_url": shipment.tracking_url if shipment and shipment.tracking_url else None,
        },
        "payment_status": payment.status if payment else "pending",
    }


def customer_status(status: str) -> str:
    return {
        "pending": "pending_payment",
        "checkout_creating": "pending_payment",
        "awaiting_payment": "pending_payment",
        "checkout_failed": "payment_failed",
        "inventory_review": "paid",
        "partially_refunded": "refunded",
    }.get(status, status)


def _event_value(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _session_order(session: Any) -> Order:
    session_id = _event_value(session, "id")
    order = Order.query.filter_by(stripe_session_id=session_id).with_for_update().first()
    metadata = _event_value(session, "metadata", {}) or {}
    order_number = _event_value(metadata, "order_number")
    if order is None and order_number:
        order = Order.query.filter_by(number=order_number).with_for_update().first()
        if order and not order.stripe_session_id:
            order.stripe_session_id = session_id
    if order is None:
        raise WebhookRetryError("No local order exists for this Stripe Checkout Session.")
    if order.stripe_session_id != session_id:
        raise WebhookRetryError("Checkout Session does not match the local order.")
    return order


def _payment_for(order: Order) -> Payment:
    payment = Payment.query.filter_by(order_id=order.id).with_for_update().first()
    if not payment:
        payment = Payment(order_id=order.id, provider="stripe", provider_ref=order.stripe_session_id,
                          status="pending", amount_cents=order.total_cents)
        db.session.add(payment)
        db.session.flush()
    return payment


def _queue_order_confirmation(order: Order) -> None:
    from .email import queue_email
    from .lifecycle import preference_token
    from urllib.parse import quote

    from ..models import User
    user = db.session.get(User, order.user_id) if order.user_id else None
    if user is None:
        user = User.query.filter_by(email=order.email).first()
    base = os.getenv("FRONTEND_BASE_URL", "http://localhost:5173").rstrip("/")
    items_text = " · ".join(f"{item.product_name} × {item.quantity}" for item in order.items)
    prefs = f"{base}/preferences?token={quote(preference_token(user_id=user.id if user else None, email=order.email, kind='user' if user else 'newsletter'))}"
    queue_email(to=order.email, template="order_confirmation", context={
        "name": user.name if user else "there", "order_number": order.number,
        "items": items_text, "total": f"{order.currency.upper()} {order.total_cents / 100:.2f}",
        "orders_url": f"{base}/account/orders", "preferences_url": prefs,
    }, idempotency_key=f"order-confirmation:{order.id}", user_id=user.id if user else None)


def _record_paid_session(session: Any) -> dict[str, Any]:
    order = _session_order(session)
    payment = _payment_for(order)
    if order.status in FULFILLED_STATES:
        _record_discount_redemption(order)
        db.session.commit()
        return {"order_number": order.number, "duplicate": True, "status": order.status}
    session_currency = (_event_value(session, "currency", "") or "").upper()
    session_total = _event_value(session, "amount_total")
    total_details = _event_value(session, "total_details", {}) or {}
    amount_subtotal = _event_value(session, "amount_subtotal")
    amount_discount = _event_value(total_details, "amount_discount")
    amount_tax = _event_value(total_details, "amount_tax") or 0
    amount_shipping = _event_value(total_details, "amount_shipping")
    expected_base = order.subtotal_cents - order.discount_cents
    if amount_subtotal is not None and amount_subtotal != order.subtotal_cents:
        order.status = "inventory_review"
    if amount_discount is not None and amount_discount != order.discount_cents:
        order.status = "inventory_review"
    if amount_shipping is not None and amount_shipping != order.shipping_cents:
        order.status = "inventory_review"
    if not isinstance(amount_tax, int) or amount_tax < 0:
        order.status = "inventory_review"
        amount_tax = 0
    calculated_total = expected_base + order.shipping_cents + amount_tax
    if order.status != "inventory_review" and session_total == calculated_total:
        order.tax_cents = amount_tax
        order.total_cents = calculated_total
    elif session_total != order.total_cents:
        order.status = "inventory_review"

    shipping_details = _event_value(session, "shipping_details")
    address = _event_value(shipping_details, "address") if shipping_details else None
    if address:
        order.shipping_address = {
            "name": _event_value(shipping_details, "name") or "",
            "line1": _event_value(address, "line1") or "",
            "line2": _event_value(address, "line2"),
            "city": _event_value(address, "city") or "",
            "region": _event_value(address, "state"),
            "postal_code": _event_value(address, "postal_code"),
            "country": (_event_value(address, "country") or "").upper(),
        }
    payment_intent = _event_value(session, "payment_intent")
    if isinstance(payment_intent, dict):
        payment_intent = payment_intent.get("id")
    if payment_intent:
        payment.provider_ref = payment_intent
    if session_currency != order.currency.upper() or session_total != order.total_cents:
        order.status = "inventory_review"
        payment.status = "succeeded"
        payment.amount_cents = session_total or 0
        _record_discount_redemption(order)
        _queue_order_confirmation(order)
        db.session.commit()
        return {"order_number": order.number, "duplicate": False, "status": order.status}

    locked_items: list[tuple[Product, OrderItem]] = []
    for item in sorted(order.items, key=lambda row: row.product_id or 0):
        product = Product.query.filter_by(id=item.product_id).with_for_update().first()
        if product is None:
            order.status = "inventory_review"
            payment.status = "succeeded"
            payment.amount_cents = session_total or 0
            _record_discount_redemption(order)
            _queue_order_confirmation(order)
            db.session.commit()
            return {"order_number": order.number, "duplicate": False, "status": order.status}
        locked_items.append((product, item))
    if any(product.stock < item.quantity for product, item in locked_items):
        order.status = "inventory_review"
        payment.status = "succeeded"
        payment.amount_cents = session_total
        _record_discount_redemption(order)
        _queue_order_confirmation(order)
        db.session.commit()
        return {"order_number": order.number, "duplicate": False, "status": order.status}

    for product, item in locked_items:
        product.stock -= item.quantity
    order.status = "paid"
    payment.status = "succeeded"
    payment.amount_cents = session_total
    if payment_intent:
        payment.provider_ref = payment_intent
    _record_discount_redemption(order)
    _queue_order_confirmation(order)
    db.session.commit()
    return {"order_number": order.number, "duplicate": False, "status": order.status}


def _record_discount_redemption(order: Order) -> None:
    mapping = SiteSetting.query.filter_by(key=f"order-discount:{order.id}").first()
    discount_id = (mapping.value or {}).get("discount_id") if mapping else None
    if not discount_id:
        return
    key = f"discount-redemption:{discount_id}:{order.id}"
    if not SiteSetting.query.filter_by(key=key).first():
        db.session.add(SiteSetting(key=key, value={"order_id": order.id, "order_number": order.number}))
    reservation = SiteSetting.query.filter_by(key=f"discount-reservation:{discount_id}:{order.id}").first()
    if reservation:
        db.session.delete(reservation)


def _release_discount_reservation(order: Order) -> None:
    mapping = SiteSetting.query.filter_by(key=f"order-discount:{order.id}").first()
    discount_id = (mapping.value or {}).get("discount_id") if mapping else None
    if discount_id:
        reservation = SiteSetting.query.filter_by(key=f"discount-reservation:{discount_id}:{order.id}").first()
        if reservation:
            db.session.delete(reservation)


def _record_failed_session(session: Any) -> dict[str, Any]:
    order = _session_order(session)
    payment = _payment_for(order)
    if order.status not in FULFILLED_STATES and order.status != "inventory_review":
        order.status = "payment_failed"
        payment.status = "failed"
        _release_discount_reservation(order)
        db.session.commit()
    else:
        db.session.rollback()
    return {"order_number": order.number, "status": order.status}


def _record_expired_session(session: Any) -> dict[str, Any]:
    order = _session_order(session)
    payment = _payment_for(order)
    if order.status in {"checkout_creating", "awaiting_payment", "checkout_failed"}:
        order.status = "cancelled"
        payment.status = "expired"
        _release_discount_reservation(order)
        db.session.commit()
    else:
        db.session.rollback()
    return {"order_number": order.number, "status": order.status}


def _record_refund(charge: Any) -> dict[str, Any]:
    payment_intent = _event_value(charge, "payment_intent")
    if isinstance(payment_intent, dict):
        payment_intent = payment_intent.get("id")
    payment = Payment.query.filter_by(provider_ref=payment_intent).with_for_update().first()
    if payment is None:
        raise WebhookRetryError("No local payment exists for this Stripe refund.")
    order = Order.query.filter_by(id=payment.order_id).with_for_update().first()
    if order is None:
        raise WebhookRetryError("No local order exists for this Stripe refund.")
    refunded = _event_value(charge, "amount_refunded", 0) or 0
    original = _event_value(charge, "amount", payment.amount_cents) or payment.amount_cents
    if refunded >= original:
        payment.status = "refunded"
        order.status = "refunded"
    elif refunded > 0:
        payment.status = "partially_refunded"
        order.status = "partially_refunded"
    db.session.commit()
    return {"order_number": order.number, "status": order.status, "refunded_cents": refunded}


def _record_refund_lifecycle(refund: Any, event_type: str) -> dict[str, Any]:
    payment_intent = _event_value(refund, "payment_intent")
    if isinstance(payment_intent, dict):
        payment_intent = payment_intent.get("id")
    payment = Payment.query.filter_by(provider_ref=payment_intent).with_for_update().first()
    if payment is None:
        raise WebhookRetryError("No local payment exists for this Stripe refund event.")
    if payment.status in {"refunded", "partially_refunded"}:
        db.session.rollback()
        return {"payment_status": payment.status}
    state = _event_value(refund, "status", "")
    if event_type == "refund.failed" or state == "failed":
        payment.status = "refund_failed"
    elif state in {"pending", "requires_action"}:
        payment.status = "refund_pending"
    elif state == "succeeded":
        # charge.refunded supplies the cumulative amount and is authoritative for
        # the final local order refund state.
        payment.status = "refund_succeeded"
    db.session.commit()
    return {"payment_status": payment.status}


def process_stripe_event(event: Any) -> dict[str, Any]:
    """Apply supported events through locked, idempotent local state transitions."""
    event_type = _event_value(event, "type", "")
    data = _event_value(event, "data", {}) or {}
    obj = _event_value(data, "object", {}) or {}
    try:
        if event_type == "checkout.session.completed":
            if _event_value(obj, "payment_status") not in {"paid", "no_payment_required"}:
                return {"status": "awaiting_async_payment"}
            return _record_paid_session(obj)
        if event_type == "checkout.session.async_payment_succeeded":
            return _record_paid_session(obj)
        if event_type == "checkout.session.async_payment_failed":
            return _record_failed_session(obj)
        if event_type == "checkout.session.expired":
            return _record_expired_session(obj)
        if event_type == "charge.refunded":
            return _record_refund(obj)
        if event_type in {"refund.created", "refund.updated", "refund.failed"}:
            return _record_refund_lifecycle(obj, event_type)
        return {"ignored": True, "event_type": event_type}
    except WebhookRetryError:
        db.session.rollback()
        raise
    except Exception:
        db.session.rollback()
        raise


def reconcile_checkout_sessions(since_hours: int = 168, limit: int = 500) -> dict[str, Any]:
    """Read-only comparison of recent Stripe Checkout Sessions with local orders."""
    if since_hours < 1 or since_hours > 24 * 365 or limit < 1 or limit > 5000:
        raise ValueError("since_hours must be 1..8760 and limit must be 1..5000")
    stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")
    if not stripe.api_key:
        raise RuntimeError("STRIPE_SECRET_KEY is not configured")
    created_after = int((datetime.now(timezone.utc) - timedelta(hours=since_hours)).timestamp())
    sessions: list[Any] = []
    cursor = None
    while len(sessions) < limit:
        page_size = min(100, limit - len(sessions))
        page = stripe.checkout.Session.list(
            limit=page_size,
            created={"gte": created_after},
            starting_after=cursor,
        )
        batch = list(page.data)
        sessions.extend(batch)
        if not page.has_more or not batch:
            break
        cursor = batch[-1].id

    discrepancies = []
    for session in sessions:
        order = Order.query.filter_by(stripe_session_id=session.id).first()
        if order is None:
            discrepancies.append({"type": "stripe_session_without_local_order", "session_id": session.id})
            continue
        if (session.currency or "").upper() != order.currency.upper() or session.amount_total != order.total_cents:
            discrepancies.append({"type": "amount_or_currency_mismatch", "session_id": session.id,
                                  "order_number": order.number, "stripe_total": session.amount_total,
                                  "local_total": order.total_cents})
        if session.payment_status == "paid" and order.status not in FULFILLED_STATES:
            discrepancies.append({"type": "paid_session_not_fulfilled", "session_id": session.id,
                                  "order_number": order.number, "local_status": order.status})
        if session.payment_status != "paid" and order.status in FULFILLED_STATES:
            discrepancies.append({"type": "local_order_paid_but_session_unpaid", "session_id": session.id,
                                  "order_number": order.number, "stripe_payment_status": session.payment_status})
    unlinked_orders = Order.query.filter(
        Order.created_at >= datetime.fromtimestamp(created_after, tz=timezone.utc),
        Order.stripe_session_id.is_(None),
        Order.status.in_(["checkout_creating", "checkout_failed"]),
    ).all()
    for order in unlinked_orders:
        discrepancies.append({"type": "local_order_without_stripe_session", "order_number": order.number,
                              "local_status": order.status})
    return {"checked_sessions": len(sessions), "since_hours": since_hours, "discrepancies": discrepancies}
