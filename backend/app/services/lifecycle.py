"""Customer lifecycle token, consent, referral, cart, and reminder workflows."""
from __future__ import annotations

import hashlib
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import and_

from ..extensions import db
from ..models import Order, OrderItem, Product, Referral, SiteSetting, User
from .email import queue_email

GENERIC_RESET_RESPONSE = "If an account matches that email, password reset instructions will be sent shortly."


def now() -> datetime:
    return datetime.now(timezone.utc)


def aware_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def frontend_url(path: str) -> str:
    base = os.getenv("FRONTEND_BASE_URL", "http://localhost:5173").rstrip("/")
    return f"{base}/{path.lstrip('/')}"


def signer(salt: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=salt)


def is_strong_password(password: Any) -> bool:
    if not isinstance(password, str) or len(password) < 12 or len(password) > 256 or password != password.strip():
        return False
    classes = sum(bool(re.search(pattern, password)) for pattern in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    return classes >= 3 and len(set(password)) >= 8


def token_version(user_id: int) -> int:
    setting = SiteSetting.query.filter_by(key=f"auth-version:{user_id}").first()
    try:
        return int((setting.value or {}).get("version", 0)) if setting else 0
    except (ValueError, TypeError):
        return 0


def bump_token_version(user_id: int) -> int:
    version = token_version(user_id) + 1
    key = f"auth-version:{user_id}"
    setting = SiteSetting.query.filter_by(key=key).with_for_update().first()
    if setting:
        setting.value = {"version": version}
    else:
        db.session.add(SiteSetting(key=key, value={"version": version}))
    return version


def request_password_reset(email: str) -> None:
    normalized = email.strip().lower()
    user = User.query.filter_by(email=normalized, is_active=True).first()
    if user is None:
        return
    raw = secrets.token_urlsafe(32)
    setting_key = f"password-reset:{user.id}"
    setting = SiteSetting.query.filter_by(key=setting_key).with_for_update().first()
    value = {"digest": digest(raw), "expires_at": (now() + timedelta(minutes=30)).isoformat()}
    if setting:
        setting.value = value
    else:
        db.session.add(SiteSetting(key=setting_key, value=value))
    reset_url = f"{frontend_url('/reset-password')}?token={quote(f'{user.id}.{raw}') }"
    from .email import queue_email
    queue_email(to=user.email, template="password_reset", context={"reset_url": reset_url, "expires_minutes": 30},
                idempotency_key=f"password-reset:{user.id}:{digest(raw)}", user_id=user.id)


def reset_password(token: str, password: str) -> bool:
    if not isinstance(token, str) or "." not in token or not is_strong_password(password):
        return False
    user_part, raw = token.split(".", 1)
    if not user_part.isdigit() or len(raw) < 32:
        return False
    user_id = int(user_part)
    setting = SiteSetting.query.filter_by(key=f"password-reset:{user_id}").with_for_update().first()
    user = db.session.get(User, user_id)
    if not setting or not user or not user.is_active:
        return False
    value = setting.value or {}
    try:
        expires = datetime.fromisoformat(value.get("expires_at", ""))
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return False
    if expires <= now() or not secrets.compare_digest(value.get("digest", ""), digest(raw)):
        return False
    user.set_password(password)
    db.session.delete(setting)
    bump_token_version(user.id)
    db.session.commit()
    return True


def preference_token(user_id: int | None = None, email: str | None = None, kind: str = "user") -> str:
    return signer("healthbridge-email-preferences-v1").dumps({"kind": kind, "user_id": user_id, "email": email})


def parse_preference_token(token: str) -> dict[str, Any] | None:
    try:
        payload = signer("healthbridge-email-preferences-v1").loads(token)
        if not isinstance(payload, dict):
            return None
        return payload
    except (BadSignature, SignatureExpired, TypeError):
        return None


def preference_url(user: User) -> str:
    token = preference_token(user_id=user.id, email=user.email)
    return f"{frontend_url('/preferences')}?token={quote(token)}"


def welcome_discount_text() -> str:
    setting = SiteSetting.query.filter_by(key="lifecycle:welcome_discount").first()
    code = (setting.value or {}).get("code") if setting else os.getenv("WELCOME_DISCOUNT_CODE", "")
    return f"Your welcome discount code is {code}." if code else ""


def queue_welcome(user: User) -> None:
    queue_email(to=user.email, template="welcome", context={
        "name": user.name, "welcome_discount": welcome_discount_text(), "preferences_url": preference_url(user),
    }, idempotency_key=f"welcome:{user.id}", user_id=user.id)


def newsletter_signup(email: str) -> tuple[str, str | None]:
    normalized = email.strip().lower()
    key = f"newsletter:{digest(normalized)}"
    setting = SiteSetting.query.filter_by(key=key).with_for_update().first()
    current = setting.value if setting and isinstance(setting.value, dict) else {}
    if current.get("status") == "active":
        return "already_active", None
    double_opt_in = os.getenv("NEWSLETTER_DOUBLE_OPT_IN", "true").lower() not in {"0", "false", "no"}
    user = User.query.filter_by(email=normalized).first()
    if double_opt_in:
        raw = secrets.token_urlsafe(32)
        confirm_token = signer("healthbridge-newsletter-confirm-v1").dumps({"email": normalized, "nonce": raw})
        payload = {"email": normalized, "status": "pending", "confirmation_digest": digest(confirm_token),
                   "consented_at": now().isoformat(), "user_id": user.id if user else None}
        if setting:
            setting.value = payload
        else:
            db.session.add(SiteSetting(key=key, value=payload))
        queue_email(to=normalized, template="newsletter_confirm", context={
            "confirm_url": f"{frontend_url('/newsletter/confirm')}?token={quote(confirm_token)}",
        }, idempotency_key=f"newsletter-confirm:{digest(confirm_token)}", user_id=user.id if user else None)
        db.session.commit()
        return "confirmation_required", None
    payload = {"email": normalized, "status": "active", "consented_at": now().isoformat(), "user_id": user.id if user else None}
    if setting:
        setting.value = payload
    else:
        db.session.add(SiteSetting(key=key, value=payload))
    if user:
        user.marketing_opt_in = True
    token = preference_token(user_id=user.id if user else None, email=normalized, kind="newsletter")
    queue_email(to=normalized, template="newsletter_welcome", context={"preferences_url": f"{frontend_url('/preferences')}?token={quote(token)}"},
                idempotency_key=f"newsletter-welcome:{digest(normalized)}:{now().date().isoformat()}", user_id=user.id if user else None)
    db.session.commit()
    return "subscribed", None


def confirm_newsletter(token: str) -> bool:
    try:
        payload = signer("healthbridge-newsletter-confirm-v1").loads(token, max_age=48 * 60 * 60)
    except (BadSignature, SignatureExpired, TypeError):
        return False
    email = payload.get("email", "").strip().lower()
    setting = SiteSetting.query.filter_by(key=f"newsletter:{digest(email)}").with_for_update().first()
    if not setting or not secrets.compare_digest((setting.value or {}).get("confirmation_digest", ""), digest(token)):
        return False
    value = dict(setting.value or {})
    value.update({"status": "active", "confirmed_at": now().isoformat()})
    value.pop("confirmation_digest", None)
    setting.value = value
    user = db.session.get(User, value.get("user_id")) if value.get("user_id") else None
    if user:
        user.marketing_opt_in = True
    prefs = preference_token(user_id=user.id if user else None, email=email, kind="newsletter")
    queue_email(to=email, template="newsletter_welcome", context={"preferences_url": f"{frontend_url('/preferences')}?token={quote(prefs)}"},
                idempotency_key=f"newsletter-welcome:{digest(token)}", user_id=user.id if user else None)
    db.session.commit()
    return True


def update_email_preferences(token: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    payload = parse_preference_token(token)
    if not payload:
        return None
    email = str(payload.get("email") or "").strip().lower()
    if payload.get("kind") == "user" and payload.get("user_id"):
        user = db.session.get(User, int(payload["user_id"]))
        if not user or user.email != email:
            return None
        preference_key = "marketing_opt_in" if "marketing_opt_in" in updates else "newsletter"
        if preference_key in updates:
            if not isinstance(updates[preference_key], bool):
                return {"error": f"{preference_key} must be a boolean."}
            if updates[preference_key]:
                return {"error": "Use newsletter signup to opt in so your consent can be confirmed."}
            user.marketing_opt_in = False
            subscription = SiteSetting.query.filter_by(key=f"newsletter:{digest(user.email)}").with_for_update().first()
            if subscription:
                sub_value = dict(subscription.value or {}); sub_value["status"] = "unsubscribed"; sub_value["unsubscribed_at"] = now().isoformat(); subscription.value = sub_value
            for cart in SiteSetting.query.filter(SiteSetting.key.like("abandoned-cart:%")).all():
                cart_value = dict(cart.value or {})
                if cart_value.get("email", "").lower() == user.email.lower():
                    cart_value["consent"] = False; cart_value["status"] = "unsubscribed"; cart.value = cart_value
        db.session.commit()
        return {"email": user.email, "newsletter": user.marketing_opt_in}
    setting = SiteSetting.query.filter_by(key=f"newsletter:{digest(email)}").with_for_update().first()
    status = (setting.value or {}).get("status", "unsubscribed") if setting else "unsubscribed"
    if "newsletter" in updates:
        if not isinstance(updates["newsletter"], bool):
            return {"error": "newsletter must be a boolean."}
        if updates["newsletter"]:
            return {"error": "Use newsletter signup to re-subscribe."}
        if setting:
            value = dict(setting.value or {}); value["status"] = "unsubscribed"; value["unsubscribed_at"] = now().isoformat(); setting.value = value
        user_id = (setting.value or {}).get("user_id") if setting else payload.get("user_id")
        user = db.session.get(User, user_id) if user_id else None
        if user:
            user.marketing_opt_in = False
        for cart in SiteSetting.query.filter(SiteSetting.key.like("abandoned-cart:%")).all():
            cart_value = dict(cart.value or {})
            if cart_value.get("email", "").lower() == email:
                cart_value["consent"] = False
                cart_value["status"] = "unsubscribed"
                cart.value = cart_value
    db.session.commit()
    return {"email": email, "newsletter": status == "active" and "newsletter" not in updates}


def capture_abandoned_cart(email: str, items: list[dict[str, Any]], consent: bool, token: str) -> bool:
    if not consent or not isinstance(token, str) or not 16 <= len(token) <= 120:
        return False
    normalized = email.strip().lower()
    clean_items = []
    if not isinstance(items, list) or not items or len(items) > 30:
        return False
    for row in items:
        if not isinstance(row, dict) or not isinstance(row.get("product_id"), str):
            return False
        quantity = row.get("quantity")
        product = Product.query.filter_by(slug=row["product_id"], is_published=True).first()
        if not product or not isinstance(quantity, int) or isinstance(quantity, bool) or not 1 <= quantity <= 20:
            return False
        clean_items.append({"name": product.name, "product_id": product.slug, "quantity": quantity})
    key = f"abandoned-cart:{digest(token)}"
    setting = SiteSetting.query.filter_by(key=key).with_for_update().first()
    cart_user = User.query.filter_by(email=normalized).first()
    from .email import _sensitive_fernet
    value = {"email": normalized, "items": clean_items, "consent": True, "status": "captured", "user_id": cart_user.id if cart_user else None,
             "captured_at": now().isoformat(), "recovery_token_encrypted": _sensitive_fernet().encrypt(token.encode()).decode()}
    if setting:
        setting.value = value
    else:
        db.session.add(SiteSetting(key=key, value=value))
    db.session.commit()
    return True


def schedule_lifecycle_emails() -> dict[str, int]:
    from .email import queue_email
    from .email import utcnow

    scheduled = {"abandoned_cart": 0, "reorder": 0}
    base = os.getenv("FRONTEND_BASE_URL", "http://localhost:5173").rstrip("/")
    delay_hours = max(1, int(os.getenv("ABANDONED_CART_DELAY_HOURS", "24")))
    carts = SiteSetting.query.filter(SiteSetting.key.like("abandoned-cart:%")).all()
    for cart in carts:
        value = dict(cart.value or {})
        if value.get("status") not in {"captured", "checkout_started"} or not value.get("consent"):
            continue
        try:
            cart_created = aware_utc(datetime.fromisoformat(value.get("captured_at", "")))
        except (TypeError, ValueError):
            cart_created = aware_utc(cart.created_at)
        if cart_created > utcnow() - timedelta(hours=delay_hours):
            continue
        if Order.query.filter(Order.email == value.get("email"), Order.status.in_(["paid", "processing", "shipped", "delivered"]), Order.created_at >= cart_created).first():
            value["status"] = "recovered"; cart.value = value; continue
        pref = preference_token(email=value["email"], user_id=value.get("user_id"), kind="newsletter")
        unsub_url = f"{base}/preferences?token={quote(pref)}"
        queue_email(to=value["email"], template="abandoned_cart", context={
            "items": " · ".join(f"{item['name']} × {item['quantity']}" for item in value.get("items", [])),
            "cart_url": f"{base}/cart?restore={quote(_sensitive_fernet().decrypt(value['recovery_token_encrypted'].encode()).decode())}", "unsubscribe_url": unsub_url,
        }, idempotency_key=f"abandoned-cart:{cart.id}", user_id=value.get("user_id"))
        value["status"] = "reminder_queued"; cart.value = value; scheduled["abandoned_cart"] += 1

    default_days = max(7, int(os.getenv("REORDER_REMINDER_DAYS", "30")))
    eligible_statuses = ["paid", "processing", "shipped", "delivered"]
    orders = Order.query.filter(Order.user_id.isnot(None), Order.status.in_(eligible_statuses)).all()
    for order in orders:
        user = db.session.get(User, order.user_id)
        if not user or not user.marketing_opt_in:
            continue
        due_items = []
        for item in order.items:
            product = db.session.get(Product, item.product_id) if item.product_id else None
            if not product:
                continue
            metadata = SiteSetting.query.filter_by(key=f"product:{product.id}").first()
            usage_days = (metadata.value or {}).get("usage_frequency_days") if metadata else None
            days = usage_days if isinstance(usage_days, int) and usage_days >= 7 else default_days
            order_created = aware_utc(order.created_at)
            if order_created > utcnow() - timedelta(days=days):
                continue
            later_purchase = db.session.query(OrderItem.id).join(Order, Order.id == OrderItem.order_id).filter(
                Order.user_id == user.id, Order.created_at > order_created,
                OrderItem.product_id == item.product_id, Order.status.in_(eligible_statuses),
            ).first()
            if not later_purchase:
                due_items.append({"name": item.product_name, "quantity": item.quantity})
        if due_items:
            pref = preference_token(user_id=user.id, email=user.email, kind="user")
            queue_email(to=user.email, template="reorder_reminder", context={
                "name": user.name, "items": " · ".join(f"{item['name']} × {item['quantity']}" for item in due_items),
                "reorder_url": f"{base}/account/orders?reorder={quote(order.number)}",
                "unsubscribe_url": f"{base}/preferences?token={quote(pref)}",
            }, idempotency_key=f"reorder-reminder:{order.id}", user_id=user.id)
            scheduled["reorder"] += 1
    db.session.commit()
    return scheduled
