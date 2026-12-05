"""Authentication and consent-driven customer lifecycle endpoints."""
from __future__ import annotations

import re
import secrets
import uuid
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt, get_jwt_identity, jwt_required
from sqlalchemy import or_

from ..extensions import db, limiter
from ..models import Order, Product, Referral, SiteSetting, User
from ..services.email import queue_email
from ..services.lifecycle import (
    GENERIC_RESET_RESPONSE, capture_abandoned_cart, confirm_newsletter,
    is_strong_password, newsletter_signup, parse_preference_token,
    preference_token, request_password_reset, reset_password,
    token_version, update_email_preferences,
)

lifecycle_bp = Blueprint("lifecycle_api", __name__, url_prefix="/api/v1")


def ok(data=None, status=200):
    return jsonify({"data": data, "meta": {}, "error": None}), status


def error(message: str, status=400):
    return jsonify({"data": None, "meta": {}, "error": {"message": message}}), status


def valid_email(value) -> bool:
    return isinstance(value, str) and len(value) <= 255 and re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value.strip()) is not None


@lifecycle_bp.post("/auth/password-reset")
@limiter.limit("5 per hour")
def password_reset_request():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "") if isinstance(data, dict) else ""
    if valid_email(email):
        request_password_reset(email)
        db.session.commit()
    # Same body and status regardless of account existence or activity.
    return ok({"message": GENERIC_RESET_RESPONSE})


@lifecycle_bp.post("/auth/password-reset/confirm")
@limiter.limit("10 per hour")
def password_reset_confirm():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict) or not is_strong_password(data.get("password")):
        return error("Choose a password of at least 12 characters using at least three character types.")
    if not reset_password(data.get("token", ""), data["password"]):
        return error("This reset link is invalid or expired. Request a new one.", 400)
    return ok({"message": "Your password has been updated. Sign in with your new password."})


@lifecycle_bp.post("/marketing/newsletter")
@limiter.limit("5 per minute")
def newsletter():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict) or not valid_email(data.get("email")):
        return error("Enter a valid email address.")
    if data.get("consent") is not True:
        return error("Please confirm that you want to receive email updates.")
    status, _ = newsletter_signup(data["email"])
    message = "If you asked to subscribe, follow the confirmation email. If you are already subscribed, no further action is needed."
    return ok({"message": message}, status=202)


@lifecycle_bp.post("/marketing/newsletter/confirm")
@limiter.limit("20 per minute")
def newsletter_confirm():
    data = request.get_json(silent=True) or {}
    token = data.get("token", "") if isinstance(data, dict) else ""
    if not token or not confirm_newsletter(token):
        return error("This confirmation link is invalid or expired. Please subscribe again.", 400)
    return ok({"message": "Your email subscription is confirmed."})


@lifecycle_bp.get("/marketing/preferences")
def email_preferences():
    token = request.args.get("token", "")
    payload = parse_preference_token(token) if token else None
    if not payload:
        return error("This preferences link is invalid.", 400)
    values = update_email_preferences(token, {})
    return ok(values) if values and "error" not in values else error("This preferences link is invalid.", 400)


@lifecycle_bp.post("/marketing/preferences")
@limiter.limit("20 per minute")
def save_email_preferences():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict) or not isinstance(data.get("token"), str):
        return error("A valid preferences token is required.")
    result = update_email_preferences(data["token"], {key: data[key] for key in ("newsletter", "marketing_opt_in") if key in data})
    if not result:
        return error("This preferences link is invalid or expired.", 400)
    if "error" in result:
        return error(result["error"])
    return ok({"message": "Your email preferences have been updated.", **result})


@lifecycle_bp.post("/marketing/unsubscribe")
@limiter.limit("20 per minute")
def one_click_unsubscribe():
    data = request.get_json(silent=True) or {}
    token = data.get("token") if isinstance(data, dict) else None
    if not isinstance(token, str):
        # Supports RFC 8058 List-Unsubscribe-Post form bodies as well as JSON.
        token = request.form.get("token", "")
    if not token or not update_email_preferences(token, {"newsletter": False}):
        return error("The unsubscribe link is invalid.", 400)
    return ok({"message": "You have been unsubscribed from HealthBridge marketing email."})


@lifecycle_bp.post("/marketing/abandoned-cart")
@limiter.limit("10 per hour")
def abandoned_cart_capture():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict) or not valid_email(data.get("email")):
        return error("Enter a valid email address.")
    token = data.get("cart_token") or secrets.token_urlsafe(24)
    if not capture_abandoned_cart(data["email"], data.get("items"), data.get("consent") is True, token):
        return error("Cart reminder details or consent are invalid.")
    return ok({"cart_token": token, "message": "Your cart reminder preference has been saved."}, 202)


@lifecycle_bp.post("/marketing/abandoned-cart/restore")
@limiter.limit("10 per hour")
def abandoned_cart_restore():
    data = request.get_json(silent=True) or {}
    token = data.get("token", "") if isinstance(data, dict) else ""
    if not isinstance(token, str) or not 16 <= len(token) <= 120:
        return error("This cart link is invalid or has expired.", 400)
    from ..services.lifecycle import digest
    setting = SiteSetting.query.filter_by(key=f"abandoned-cart:{digest(token)}").with_for_update().first()
    value = dict(setting.value or {}) if setting else {}
    if not setting or not value.get("consent") or value.get("status") != "reminder_queued":
        return error("This cart link is invalid or has expired.", 404)
    items = []
    for row in value.get("items", []):
        product = Product.query.filter_by(slug=row.get("product_id"), is_published=True).first()
        if product and product.stock > 0:
            product_data = product.public()
            product_data["quantity"] = min(int(row.get("quantity", 1)), product.stock)
            items.append(product_data)
    value["status"] = "restored"
    setting.value = value
    db.session.commit()
    return ok({"items": items})


@lifecycle_bp.get("/referrals")
@jwt_required()
def referral_dashboard():
    user_id = int(get_jwt_identity())
    user = db.session.get(User, user_id)
    if not user or user.role != "customer":
        return error("A customer account is required.", 403)
    referral = Referral.query.filter_by(referrer_id=user.id).order_by(Referral.created_at.asc()).first()
    if not referral:
        referral = Referral(referrer_id=user.id, code=secrets.token_urlsafe(12).replace("-", "").replace("_", "")[:24])
        db.session.add(referral)
        db.session.commit()
    uses = SiteSetting.query.filter(SiteSetting.key.like(f"referral-use:{referral.code}:%")).all()
    return ok({"code": referral.code, "link": f"{current_app.config.get('FRONTEND_BASE_URL', 'http://localhost:5173')}/account?ref={referral.code}",
               "referrals": [{"joined_at": (row.value or {}).get("joined_at")} for row in uses],
               "count": len(uses)})


@lifecycle_bp.post("/orders/<order_number>/reorder")
@jwt_required()
def reorder(order_number: str):
    user_id = int(get_jwt_identity())
    user = db.session.get(User, user_id)
    if not user or user.role != "customer":
        return error("A customer account is required.", 403)
    order = Order.query.filter(Order.number == order_number, or_(Order.user_id == user.id, Order.email == user.email)).first()
    if not order or order.status not in {"paid", "processing", "shipped", "delivered", "partially_refunded"}:
        return error("This order cannot be reordered.", 404)
    items = []
    unavailable = []
    for item in order.items:
        product = db.session.get(Product, item.product_id) if item.product_id else None
        if not product or not product.is_published or product.stock < 1:
            unavailable.append(item.product_name)
            continue
        items.append({"product_id": product.slug, "name": product.name, "quantity": min(item.quantity, product.stock), "price": product.price_cents / 100, "image": product.image_url, "category": product.category.name if product.category else "Wellness", "description": product.description})
    return ok({"order_number": order.number, "items": items, "unavailable": unavailable})
