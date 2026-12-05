"""Role-scoped, audited store operations for the HealthBridge admin workspace."""
from __future__ import annotations

import csv
import io
import math
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Any

import stripe
from flask import Blueprint, Response, jsonify, request, current_app, send_file
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import func, or_

from ..extensions import db
from ..models import (
    Article,
    AuditLog,
    Category,
    Condition,
    DiscountCode,
    EmailEvent,
    EmailTemplate,
    Inventory,
    Order,
    OrderItem,
    Payment,
    PolicyContent,
    Product,
    ProductImage,
    ProductVariant,
    Review,
    SiteSetting,
    Shipment,
    User,
)

admin_bp = Blueprint("admin_api", __name__, url_prefix="/api/v1/admin")
ROLE_PERMISSIONS = {
    "admin": {"dashboard", "products", "orders", "refunds", "customers", "customer_manage", "reviews", "review_delete", "discounts", "content", "campaigns", "staff", "audit"},
    "manager": {"dashboard", "products", "orders", "refunds", "customers", "customer_manage", "reviews", "review_delete", "discounts", "content", "campaigns"},
    "support": {"dashboard", "orders", "customers", "reviews"},
}


def response(data: Any = None, meta: dict | None = None, status: int = 200):
    return jsonify({"data": data, "meta": meta or {}, "error": None}), status


def error(message: str, status: int = 400):
    return jsonify({"data": None, "meta": {}, "error": {"message": message}}), status


def current_admin() -> User | None:
    identity = get_jwt_identity()
    if not identity:
        return None
    try:
        user = db.session.get(User, int(identity))
    except (TypeError, ValueError):
        return None
    return user if user and user.is_active and user.role in ROLE_PERMISSIONS else None


def permit(permission: str):
    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapped(*args, **kwargs):
            user = current_admin()
            if not user:
                return error("An active staff account is required.", 403)
            if permission not in ROLE_PERMISSIONS.get(user.role, set()):
                return error("Your role does not allow this action.", 403)
            return fn(*args, **kwargs)
        return wrapped
    return decorator


def audit(actor: User, action: str, entity: str, entity_id: Any, metadata: dict | None = None):
    db.session.add(AuditLog(
        actor_id=actor.id,
        action=action,
        entity=entity,
        entity_id=str(entity_id) if entity_id is not None else None,
        metadata_json=metadata or {},
    ))


def page_args():
    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(100, max(1, request.args.get("per_page", 20, type=int)))
    return page, per_page


def paginate(query, page: int, per_page: int):
    total = query.count()
    rows = query.offset((page - 1) * per_page).limit(per_page).all()
    return rows, {"page": page, "per_page": per_page, "total": total, "pages": math.ceil(total / per_page) if total else 0}


def site_value(key: str, default=None):
    setting = SiteSetting.query.filter_by(key=key).first()
    return setting.value if setting else default


def set_site_value(key: str, value: Any):
    setting = SiteSetting.query.filter_by(key=key).with_for_update().first()
    if setting:
        setting.value = value
    else:
        db.session.add(SiteSetting(key=key, value=value))


def product_data(product: Product) -> dict:
    extras = site_value(f"product:{product.id}", {}) or {}
    return product.public() | {
        "product_id": product.id,
        "category_id": product.category_id,
        "published": product.is_published,
        "archived": bool(extras.get("archived", False)),
        "tags": extras.get("tags", []),
        "seo_title": extras.get("seo_title", ""),
        "seo_description": extras.get("seo_description", ""),
        "manufacturer": extras.get("manufacturer", ""),
        "usage_frequency_days": extras.get("usage_frequency_days"),
        "images": [
            {"id": image.id, "url": image.url, "alt_text": image.alt_text, "position": image.position}
            for image in ProductImage.query.filter_by(product_id=product.id).order_by(ProductImage.position).all()
        ],
        "variants": [
            {"id": variant.id, "sku": variant.sku, "name": variant.name,
             "price_cents": variant.price_cents, "stock": variant.stock}
            for variant in ProductVariant.query.filter_by(product_id=product.id).order_by(ProductVariant.id).all()
        ],
    }


def order_data(order: Order, include_notes: bool = False) -> dict:
    shipment = Shipment.query.filter_by(order_id=order.id).order_by(Shipment.created_at.desc()).first()
    result = {
        "id": order.id,
        "number": order.number,
        "email": order.email,
        "user_id": order.user_id,
        "status": order.status,
        "currency": order.currency,
        "subtotal_cents": order.subtotal_cents,
        "shipping_cents": order.shipping_cents or 0,
        "total_cents": order.total_cents,
        "created_at": order.created_at.isoformat(),
        "tracking_number": shipment.tracking_number if shipment else None,
        "carrier": shipment.carrier if shipment else None,
        "items": [
            {"product_id": item.product_id, "name": item.product_name,
             "quantity": item.quantity, "unit_price_cents": item.unit_price_cents}
            for item in order.items
        ],
    }
    if include_notes:
        notes = AuditLog.query.filter_by(entity="Order", entity_id=str(order.id), action="order.note").order_by(AuditLog.created_at.desc()).all()
        result["notes"] = [
            {"id": note.id, "note": (note.metadata_json or {}).get("note", ""),
             "created_at": note.created_at.isoformat(), "actor_id": note.actor_id}
            for note in notes
        ]
    return result


@admin_bp.get("/dashboard")
@permit("dashboard")
def dashboard():
    now = datetime.now(timezone.utc)
    month_ago = now - timedelta(days=30)
    paid_states = ("paid", "processing", "shipped", "delivered", "partially_refunded")
    paid_query = Order.query.filter(Order.status.in_(paid_states))
    paid_orders = paid_query.all()
    revenue_by_currency: dict[str, int] = {}
    for order in paid_orders:
        currency = order.currency.upper()
        revenue_by_currency[currency] = revenue_by_currency.get(currency, 0) + order.total_cents
    total_orders = len(paid_orders)
    single_currency = next(iter(revenue_by_currency)) if len(revenue_by_currency) == 1 else None
    revenue_cents = revenue_by_currency.get(single_currency, 0) if single_currency else None
    returning_customers = User.query.filter(User.role == "customer", User.id.in_(
        db.session.query(Order.user_id).filter(Order.user_id.isnot(None)).group_by(Order.user_id).having(func.count(Order.id) > 1)
    )).count()
    top_product_rows = db.session.query(
        OrderItem.product_name, func.sum(OrderItem.quantity).label("units"),
        func.sum(OrderItem.quantity * OrderItem.unit_price_cents).label("sales"),
    ).join(Order, Order.id == OrderItem.order_id).filter(Order.status.in_(paid_states)).group_by(
        OrderItem.product_name
    ).order_by(func.sum(OrderItem.quantity).desc()).limit(5).all()
    top_category_rows = db.session.query(
        Category.name, func.sum(OrderItem.quantity).label("units"),
    ).join(Product, Product.category_id == Category.id).join(
        OrderItem, OrderItem.product_id == Product.id
    ).join(Order, Order.id == OrderItem.order_id).filter(
        Order.status.in_(paid_states)
    ).group_by(Category.name).order_by(func.sum(OrderItem.quantity).desc()).limit(5).all()
    refunded_count = Order.query.filter(Order.status.in_(["refunded", "partially_refunded"])).count()
    low_stock = Product.query.filter(Product.is_published.is_(True), Product.stock <= 5).order_by(Product.stock).limit(10).all()
    traffic_rows = EmailEvent.query.filter(EmailEvent.event == "analytics.page_view").all()
    sources: dict[str, int] = {}
    for event in traffic_rows:
        source = (event.metadata_json or {}).get("source", "direct")
        sources[source] = sources.get(source, 0) + 1
    return response({
        "revenue": revenue_cents / 100 if revenue_cents is not None else (0 if not paid_orders else None),
        "revenue_by_currency": [{"currency": currency, "amount": amount / 100} for currency, amount in sorted(revenue_by_currency.items())],
        "currency": single_currency or (paid_orders[0].currency.upper() if paid_orders else "USD"),
        "orders": total_orders,
        "average_order_value": (revenue_cents / total_orders / 100) if total_orders and revenue_cents is not None else (0 if not paid_orders else None),
        "conversion_rate": None,
        "conversion_rate_note": "Traffic event tracking is not connected yet.",
        "revenue_note": "Revenue is split by currency; no exchange-rate conversion is configured." if len(revenue_by_currency) > 1 else "",
        "new_customers": User.query.filter(User.role == "customer", User.created_at >= month_ago).count(),
        "returning_customers": returning_customers,
        "top_products": [{"name": row[0], "units": int(row[1]), "sales": (row[2] or 0) / 100} for row in top_product_rows],
        "top_categories": [{"name": row[0], "units": int(row[1])} for row in top_category_rows],
        "traffic_sources": [{"source": key, "visits": value} for key, value in sorted(sources.items(), key=lambda item: item[1], reverse=True)[:8]],
        "refund_rate": (refunded_count / total_orders * 100) if total_orders else 0,
        "low_stock": [{"id": p.id, "name": p.name, "sku": p.sku, "stock": p.stock} for p in low_stock],
    })


@admin_bp.get("/products")
@permit("products")
def list_products():
    page, per_page = page_args()
    query = Product.query
    term = request.args.get("q", "").strip()
    status = request.args.get("status")
    if term:
        query = query.filter(or_(Product.name.ilike(f"%{term}%"), Product.sku.ilike(f"%{term}%")))
    if status == "published": query = query.filter(Product.is_published.is_(True))
    elif status == "draft": query = query.filter(Product.is_published.is_(False))
    rows, meta = paginate(query.order_by(Product.updated_at.desc()), page, per_page)
    return response([product_data(row) for row in rows], meta)


@admin_bp.get("/catalog-options")
@permit("products")
def catalog_options():
    return response({
        "categories": [{"id": c.id, "name": c.name, "slug": c.slug} for c in Category.query.order_by(Category.name).all()],
        "conditions": [{"id": c.id, "name": c.name, "slug": c.slug} for c in Condition.query.order_by(Condition.name).all()],
    })


def save_product(product: Product, data: dict, actor: User, creating: bool):
    required = ("sku", "name", "slug", "description", "price_cents")
    if creating and any(data.get(key) is None for key in required):
        raise ValueError("SKU, name, slug, description, and price are required.")
    if "price_cents" in data and (not isinstance(data["price_cents"], int) or isinstance(data["price_cents"], bool) or data["price_cents"] < 0):
        raise ValueError("Price must be non-negative minor currency units.")
    if "stock" in data and (not isinstance(data["stock"], int) or isinstance(data["stock"], bool) or data["stock"] < 0):
        raise ValueError("Stock must be a non-negative integer.")
    for key in ("sku", "name", "slug"):
        if key in data and (not isinstance(data[key], str) or not data[key].strip()):
            raise ValueError(f"{key} cannot be blank.")
    if "sku" in data or "slug" in data:
        match = Product.query.filter(or_(Product.sku == data.get("sku", product.sku), Product.slug == data.get("slug", product.slug)), Product.id != (product.id or 0)).first()
        if match:
            raise ValueError("SKU or slug already exists.")
    category_id = data.get("category_id", product.category_id)
    if category_id is not None and not db.session.get(Category, category_id):
        raise ValueError("Selected category does not exist.")
    for key in ("sku", "name", "slug", "description", "price_cents", "currency", "image_url", "stock", "ingredients", "suggested_use", "warnings", "allergens", "countries", "is_published"):
        if key in data:
            setattr(product, key, data[key])
    product.category_id = category_id
    db.session.add(product)
    db.session.flush()
    if "conditions" in data:
        if not isinstance(data["conditions"], list):
            raise ValueError("Conditions must be a list of condition slugs.")
        conditions = Condition.query.filter(Condition.slug.in_(data["conditions"])).all()
        if len(conditions) != len(set(data["conditions"])):
            raise ValueError("One or more selected conditions do not exist.")
        product.conditions = conditions
    extras = site_value(f"product:{product.id}", {}) or {}
    for key in ("tags", "seo_title", "seo_description", "manufacturer", "usage_frequency_days"):
        if key in data: extras[key] = data[key]
    if "usage_frequency_days" in data and data["usage_frequency_days"] is not None and (not isinstance(data["usage_frequency_days"], int) or isinstance(data["usage_frequency_days"], bool) or not 7 <= data["usage_frequency_days"] <= 365):
        raise ValueError("Product reorder reminder frequency must be 7 to 365 days.")
    if "archived" in data:
        extras["archived"] = bool(data["archived"])
        if extras["archived"]: product.is_published = False
    set_site_value(f"product:{product.id}", extras)
    if "images" in data:
        if not isinstance(data["images"], list): raise ValueError("Images must be a list.")
        ProductImage.query.filter_by(product_id=product.id).delete()
        for position, image in enumerate(data["images"]):
            if not isinstance(image, dict) or not image.get("url"):
                raise ValueError("Every image requires a URL.")
            db.session.add(ProductImage(product_id=product.id, url=image["url"], alt_text=image.get("alt_text", ""), position=image.get("position", position)))
    if "variants" in data:
        if not isinstance(data["variants"], list): raise ValueError("Variants must be a list.")
        ProductVariant.query.filter_by(product_id=product.id).delete()
        for variant in data["variants"]:
            if not isinstance(variant, dict) or not variant.get("sku") or not variant.get("name"):
                raise ValueError("Each variant requires a SKU and name.")
            price, stock = variant.get("price_cents", product.price_cents), variant.get("stock", 0)
            if not isinstance(price, int) or price < 0 or not isinstance(stock, int) or stock < 0:
                raise ValueError("Variant price and stock must be non-negative integers.")
            db.session.add(ProductVariant(product_id=product.id, sku=variant["sku"], name=variant["name"], price_cents=price, stock=stock))
    inventory = Inventory.query.filter_by(product_id=product.id).with_for_update().first()
    if not inventory:
        inventory = Inventory(product_id=product.id, quantity=product.stock)
        db.session.add(inventory)
    else:
        inventory.quantity = product.stock
    audit(actor, "product.create" if creating else "product.update", "Product", product.id,
          {"changed_fields": sorted(data.keys())})
    db.session.commit()
    return product


@admin_bp.post("/products")
@permit("products")
def create_product():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict): return error("A JSON product object is required.")
    try:
        product = Product(sku="pending", name="pending", slug="pending", description="", price_cents=0, stock=0, is_published=False)
        db.session.add(product)
        db.session.flush()
        # Replace temporary unique values after the row has its ID.
        product.sku = data.get("sku", "")
        product.name = data.get("name", "")
        product.slug = data.get("slug", "")
        save_product(product, data, current_admin(), creating=True)
        return response(product_data(product), status=201)
    except ValueError as exc:
        db.session.rollback()
        return error(str(exc), 400)
    except Exception:
        db.session.rollback()
        raise


@admin_bp.patch("/products/<int:product_id>")
@permit("products")
def edit_product(product_id: int):
    product = Product.query.get_or_404(product_id)
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict): return error("A JSON product object is required.")
    try:
        save_product(product, data, current_admin(), creating=False)
        return response(product_data(product))
    except ValueError as exc:
        db.session.rollback()
        return error(str(exc), 400)
    except Exception:
        db.session.rollback()
        raise


@admin_bp.post("/products/<int:product_id>/archive")
@permit("products")
def archive_product(product_id: int):
    product = Product.query.get_or_404(product_id)
    extras = site_value(f"product:{product.id}", {}) or {}
    extras["archived"] = True
    set_site_value(f"product:{product.id}", extras)
    product.is_published = False
    audit(current_admin(), "product.archive", "Product", product.id)
    db.session.commit()
    return response({"id": product.id, "archived": True})


@admin_bp.get("/categories")
@permit("products")
def list_categories():
    return response([{"id": c.id, "name": c.name, "slug": c.slug, "description": c.description} for c in Category.query.order_by(Category.name).all()])


@admin_bp.post("/categories")
@permit("products")
def create_category():
    data = request.get_json(silent=True) or {}
    if not data.get("name") or not data.get("slug"): return error("Category name and slug are required.")
    if Category.query.filter(or_(Category.name == data["name"], Category.slug == data["slug"])).first(): return error("Category name or slug already exists.", 409)
    category = Category(name=data["name"].strip(), slug=data["slug"].strip(), description=data.get("description", ""))
    db.session.add(category)
    try:
        db.session.flush(); audit(current_admin(), "category.create", "Category", category.id); db.session.commit()
    except Exception:
        db.session.rollback(); raise
    return response({"id": category.id, "name": category.name, "slug": category.slug}, status=201)


@admin_bp.get("/conditions")
@permit("products")
def list_conditions():
    return response([{"id": c.id, "name": c.name, "slug": c.slug, "description": c.description} for c in Condition.query.order_by(Condition.name).all()])


@admin_bp.get("/orders")
@permit("orders")
def list_orders():
    page, per_page = page_args(); query = Order.query
    term = request.args.get("q", "").strip(); status = request.args.get("status", "")
    if term: query = query.filter(or_(Order.number.ilike(f"%{term}%"), Order.email.ilike(f"%{term}%")))
    if status: query = query.filter(Order.status == status)
    rows, meta = paginate(query.order_by(Order.created_at.desc()), page, per_page)
    return response([order_data(row) for row in rows], meta)


@admin_bp.get("/orders/export.csv")
@permit("orders")
def export_orders():
    output = io.StringIO(); writer = csv.writer(output)
    writer.writerow(["order_number", "email", "status", "currency", "subtotal_cents", "shipping_cents", "total_cents", "created_at"])
    for order in Order.query.order_by(Order.created_at.desc()).yield_per(500):
        writer.writerow([order.number, order.email, order.status, order.currency, order.subtotal_cents, order.shipping_cents or 0, order.total_cents, order.created_at.isoformat()])
    audit(current_admin(), "order.export", "Order", None, {"format": "csv"})
    db.session.commit()
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=healthbridge-orders.csv"})


@admin_bp.get("/orders/<int:order_id>")
@permit("orders")
def order_detail(order_id: int):
    return response(order_data(Order.query.get_or_404(order_id), include_notes=True))


@admin_bp.patch("/orders/<int:order_id>")
@permit("orders")
def update_order(order_id: int):
    order = Order.query.get_or_404(order_id); data = request.get_json(silent=True) or {}
    status = data.get("status")
    allowed = {"inventory_review", "processing", "shipped", "delivered", "cancelled"}
    if status is not None and status not in allowed and status != order.status:
        return error("Payment-related order states can only be changed by verified payment events.")
    if status == "cancelled" and order.status in {"paid", "processing", "shipped", "delivered", "partially_refunded"}:
        return error("Refund the payment before cancelling a paid order.", 409)
    if status: order.status = status
    if data.get("tracking_number"):
        shipment = Shipment.query.filter_by(order_id=order.id).order_by(Shipment.created_at.desc()).first()
        if not shipment: shipment = Shipment(order_id=order.id)
        shipment.tracking_number = data["tracking_number"].strip()
        shipment.carrier = data.get("carrier", shipment.carrier)
        shipment.tracking_url = data.get("tracking_url", shipment.tracking_url)
        shipment.status = "shipped"
        db.session.add(shipment)
        if not status: order.status = "shipped"
    audit(current_admin(), "order.update", "Order", order.id, {"status": status, "tracking_number_changed": bool(data.get("tracking_number"))})
    from ..services.email import queue_email
    from ..services.lifecycle import frontend_url
    if data.get("tracking_number") and order.status == "shipped":
        queue_email(to=order.email, template="shipping_confirmation", context={
            "order_number": order.number, "carrier": data.get("carrier") or "Carrier", "tracking_number": data["tracking_number"],
            "tracking_url": data.get("tracking_url") or f"{frontend_url('/account/orders')}",
        }, idempotency_key=f"shipping-confirmation:{order.id}", user_id=order.user_id)
    if status == "delivered":
        from datetime import timedelta
        queue_email(to=order.email, template="review_request", context={
            "name": (User.query.get(order.user_id).name if order.user_id and User.query.get(order.user_id) else "there"),
            "review_url": f"{frontend_url('/account/orders')}?review={order.number}",
        }, idempotency_key=f"review-request:{order.id}", user_id=order.user_id, run_after=datetime.now(timezone.utc) + timedelta(days=5))
    db.session.commit()
    return response(order_data(order, include_notes=True))


@admin_bp.post("/orders/<int:order_id>/notes")
@permit("orders")
def add_order_note(order_id: int):
    order = Order.query.get_or_404(order_id); data = request.get_json(silent=True) or {}; note = data.get("note", "").strip()
    if not note or len(note) > 4000: return error("Note must contain 1 to 4000 characters.")
    actor = current_admin(); audit(actor, "order.note", "Order", order.id, {"note": note})
    db.session.commit()
    return response(order_data(order, include_notes=True), status=201)


@admin_bp.post("/orders/<int:order_id>/refund")
@permit("refunds")
def initiate_refund(order_id: int):
    order = Order.query.get_or_404(order_id); payment = Payment.query.filter_by(order_id=order.id).order_by(Payment.created_at.desc()).first()
    if not payment or not payment.provider_ref or payment.provider != "stripe": return error("No refundable Stripe payment is linked to this order.", 409)
    if order.status not in {"paid", "processing", "shipped", "delivered", "partially_refunded"}: return error("This order is not in a refundable state.", 409)
    if order.status == "partially_refunded": return error("A partial refund already exists. Additional refunds require Stripe Dashboard review.", 409)
    data = request.get_json(silent=True) or {}; amount = data.get("amount_cents")
    remaining = payment.amount_cents
    if amount is not None and (not isinstance(amount, int) or isinstance(amount, bool) or amount != remaining): return error("Only a full order refund is supported here.")
    try:
        stripe.api_key = __import__("os").getenv("STRIPE_SECRET_KEY", "")
        if not stripe.api_key: return error("Stripe refunds are not configured.", 503)
        kwargs = {"payment_intent": payment.provider_ref, "idempotency_key": f"hb-refund-{order.id}-{amount or 'full'}"}
        if amount is not None: kwargs["amount"] = amount
        refund = stripe.Refund.create(**kwargs)
    except stripe.error.StripeError:
        return error("Stripe could not start this refund. Please try again.", 502)
    audit(current_admin(), "order.refund_requested", "Order", order.id, {"refund_id": refund.id, "amount_cents": amount or remaining})
    db.session.commit()
    return response({"refund_id": refund.id, "status": refund.status, "amount_cents": refund.amount}, status=202)


@admin_bp.get("/customers")
@permit("customers")
def list_customers():
    page, per_page = page_args(); query = User.query.filter(User.role == "customer")
    term = request.args.get("q", "").strip()
    if term: query = query.filter(or_(User.name.ilike(f"%{term}%"), User.email.ilike(f"%{term}%")))
    rows, meta = paginate(query.order_by(User.created_at.desc()), page, per_page)
    return response([{"id": user.id, "name": user.name, "email": user.email, "active": user.is_active,
                      "marketing_opt_in": user.marketing_opt_in, "created_at": user.created_at.isoformat(),
                      "orders": Order.query.filter_by(user_id=user.id).count()} for user in rows], meta)


@admin_bp.get("/customers/export.csv")
@permit("customers")
def export_customers():
    output = io.StringIO(); writer = csv.writer(output)
    writer.writerow(["id", "name", "email", "active", "marketing_opt_in", "created_at"])
    for user in User.query.filter(User.role == "customer").order_by(User.created_at.desc()).yield_per(500):
        writer.writerow([user.id, user.name, user.email, user.is_active, user.marketing_opt_in, user.created_at.isoformat()])
    audit(current_admin(), "customer.export", "User", None, {"format": "csv"})
    db.session.commit()
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=healthbridge-customers.csv"})


@admin_bp.get("/customers/<int:user_id>")
@permit("customers")
def customer_detail(user_id: int):
    user = User.query.filter_by(id=user_id, role="customer").first_or_404()
    orders = Order.query.filter_by(user_id=user.id).order_by(Order.created_at.desc()).all()
    return response({"id": user.id, "name": user.name, "email": user.email, "active": user.is_active,
                     "marketing_opt_in": user.marketing_opt_in, "created_at": user.created_at.isoformat(),
                     "orders": [order_data(order) for order in orders]})


@admin_bp.patch("/customers/<int:user_id>")
@permit("customer_manage")
def update_customer(user_id: int):
    user = User.query.filter_by(id=user_id, role="customer").first_or_404(); data = request.get_json(silent=True) or {}
    for key in ("active", "marketing_opt_in"):
        if key in data and not isinstance(data[key], bool): return error(f"{key} must be a boolean.")
    if data.get("marketing_opt_in") is True:
        setting = SiteSetting.query.filter_by(key=f"newsletter:{__import__('hashlib').sha256(user.email.encode()).hexdigest()}").first()
        if not setting or (setting.value or {}).get("status") != "active": return error("Customer opt-in requires confirmed consent from the customer.", 409)
    if "active" in data: user.is_active = data["active"]
    if "marketing_opt_in" in data:
        user.marketing_opt_in = data["marketing_opt_in"]
        if not data["marketing_opt_in"]:
            setting = SiteSetting.query.filter_by(key=f"newsletter:{__import__('hashlib').sha256(user.email.encode()).hexdigest()}").with_for_update().first()
            if setting:
                value = dict(setting.value or {}); value["status"] = "unsubscribed"; setting.value = value
            for cart in SiteSetting.query.filter(SiteSetting.key.like("abandoned-cart:%")).all():
                value = dict(cart.value or {})
                if value.get("email", "").lower() == user.email.lower(): value.update({"consent": False, "status": "unsubscribed"}); cart.value = value
    audit(current_admin(), "customer.update", "User", user.id, {"active": user.is_active, "marketing_opt_in": user.marketing_opt_in})
    db.session.commit()
    return response({"id": user.id, "active": user.is_active, "marketing_opt_in": user.marketing_opt_in})


@admin_bp.get("/reviews")
@permit("reviews")
def list_reviews():
    page, per_page = page_args(); query = Review.query
    status = request.args.get("status")
    term = request.args.get("q", "").strip()
    if status: query = query.filter(Review.status == status)
    if term: query = query.filter(or_(Review.title.ilike(f"%{term}%"), Review.body.ilike(f"%{term}%")))
    rows, meta = paginate(query.order_by(Review.created_at.desc()), page, per_page)
    return response([{"id": review.id, "user_id": review.user_id, "product_id": review.product_id,
                      "rating": review.rating, "title": review.title, "body": review.body,
                      "status": review.status, "created_at": review.created_at.isoformat(),
                      "photo_available": bool(review.photo_filename),
                      "medical_claim_flag": bool(review.medical_claim_flag or (site_value(f"review:{review.id}", {}) or {}).get("medical_claim_flag"))}
                     for review in rows], meta)


@admin_bp.get("/reviews/<int:review_id>/photo")
@permit("reviews")
def review_photo_for_moderation(review_id: int):
    review = Review.query.get_or_404(review_id)
    if not review.photo_filename: return error("Review photo not found.", 404)
    photo_dir = Path(os.getenv("REVIEW_UPLOAD_DIR") or (Path(current_app.instance_path) / "review-uploads")).resolve()
    photo_path = (photo_dir / review.photo_filename).resolve()
    mime = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}.get(photo_path.suffix)
    if photo_path.parent != photo_dir or not photo_path.is_file() or not mime: return error("Review photo not found.", 404)
    return send_file(photo_path, mimetype=mime, conditional=True, max_age=0)


@admin_bp.patch("/reviews/<int:review_id>")
@permit("reviews")
def moderate_review(review_id: int):
    review = Review.query.get_or_404(review_id); data = request.get_json(silent=True) or {}; extras = site_value(f"review:{review.id}", {}) or {}
    if "status" in data:
        if data["status"] not in {"pending", "approved", "rejected", "flagged"}: return error("Unsupported review status.")
        if data["status"] == "approved" and review.medical_claim_flag:
            return error("This review contains a medical treatment claim and cannot be approved for publication.", 409)
        review.status = data["status"]
    if "title" in data: review.title = data["title"][:180]
    if "body" in data:
        if not data["body"].strip(): return error("Review body cannot be blank.")
        review.body = data["body"]
    if "medical_claim_flag" in data:
        if not isinstance(data["medical_claim_flag"], bool): return error("medical_claim_flag must be a boolean.")
        review.medical_claim_flag = data["medical_claim_flag"]
        extras["medical_claim_flag"] = review.medical_claim_flag
        if review.medical_claim_flag and review.status == "approved": review.status = "flagged"
    set_site_value(f"review:{review.id}", extras)
    audit(current_admin(), "review.moderate", "Review", review.id,
          {"status": review.status, "medical_claim_flag": extras.get("medical_claim_flag", False)})
    db.session.commit()
    return response({"id": review.id, "status": review.status, "title": review.title, "body": review.body})


@admin_bp.delete("/reviews/<int:review_id>")
@permit("review_delete")
def delete_review(review_id: int):
    review = Review.query.get_or_404(review_id); review_id_value = review.id; photo_filename = review.photo_filename
    audit(current_admin(), "review.delete", "Review", review.id, {"rating": review.rating})
    db.session.delete(review); db.session.commit()
    if photo_filename:
        photo_dir = Path(os.getenv("REVIEW_UPLOAD_DIR") or (Path(current_app.instance_path) / "review-uploads"))
        (photo_dir / photo_filename).unlink(missing_ok=True)
    return response({"id": review_id_value, "deleted": True})


@admin_bp.get("/discounts")
@permit("discounts")
def list_discounts():
    page, per_page = page_args(); rows, meta = paginate(DiscountCode.query.order_by(DiscountCode.created_at.desc()), page, per_page)
    result = []
    for discount in rows:
        extras = site_value(f"discount:{discount.id}", {}) or {}
        uses = SiteSetting.query.filter(SiteSetting.key.like(f"discount-redemption:{discount.id}:%")).count()
        result.append({"id": discount.id, "code": discount.code, "percent_off": discount.percent_off,
                       "amount_off_cents": discount.amount_off_cents, "active": discount.active,
                       "usage_count": uses, "max_uses": extras.get("max_uses"),
                       "expires_at": extras.get("expires_at"), "minimum_subtotal_cents": extras.get("minimum_subtotal_cents", 0),
                       "eligible_products": extras.get("eligible_products", [])})
    return response(result, meta)


def save_discount(discount: DiscountCode, data: dict, actor: User, creating: bool):
    code = data.get("code", discount.code).strip().upper()
    percent = data.get("percent_off", discount.percent_off or 0)
    amount = data.get("amount_off_cents", discount.amount_off_cents or 0)
    if not code or len(code) > 40: raise ValueError("Discount code must contain 1 to 40 characters.")
    if not isinstance(percent, int) or isinstance(percent, bool) or not 0 <= percent <= 100: raise ValueError("Percent off must be between 0 and 100.")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0: raise ValueError("Fixed discount must be a non-negative amount in minor units.")
    if bool(percent) == bool(amount): raise ValueError("Choose exactly one of percentage or fixed discount.")
    duplicate = DiscountCode.query.filter(func.upper(DiscountCode.code) == code, DiscountCode.id != (discount.id or 0)).first()
    if duplicate: raise ValueError("Discount code already exists.")
    discount.code = code; discount.percent_off = percent; discount.amount_off_cents = amount
    discount.active = bool(data.get("active", discount.active if not creating else True))
    db.session.add(discount); db.session.flush()
    extras = site_value(f"discount:{discount.id}", {}) or {}
    max_uses = data.get("max_uses", extras.get("max_uses"))
    if max_uses is not None and (not isinstance(max_uses, int) or isinstance(max_uses, bool) or max_uses < 1): raise ValueError("Usage limit must be a positive integer.")
    expiry = data.get("expires_at", extras.get("expires_at"))
    if expiry:
        try: datetime.fromisoformat(expiry.replace("Z", "+00:00"))
        except (ValueError, AttributeError): raise ValueError("Expiry must be an ISO 8601 timestamp.")
    minimum = data.get("minimum_subtotal_cents", extras.get("minimum_subtotal_cents", 0))
    if not isinstance(minimum, int) or minimum < 0: raise ValueError("Minimum subtotal must be non-negative.")
    eligible = data.get("eligible_products", extras.get("eligible_products", []))
    if not isinstance(eligible, list) or any(not isinstance(slug, str) or not slug.strip() for slug in eligible): raise ValueError("Eligible products must be a list of product slugs.")
    known_slugs = {row[0] for row in Product.query.with_entities(Product.slug).filter(Product.slug.in_(eligible)).all()} if eligible else set()
    if set(eligible) - known_slugs: raise ValueError("One or more eligible product slugs do not exist.")
    extras.update({"max_uses": max_uses, "expires_at": expiry, "minimum_subtotal_cents": minimum, "eligible_products": eligible})
    set_site_value(f"discount:{discount.id}", extras)
    audit(actor, "discount.create" if creating else "discount.update", "DiscountCode", discount.id, {"code": code, "active": discount.active})
    db.session.commit()
    return discount


@admin_bp.post("/discounts")
@permit("discounts")
def create_discount():
    data = request.get_json(silent=True) or {}
    try:
        discount = save_discount(DiscountCode(code="pending"), data, current_admin(), True)
        return response({"id": discount.id, "code": discount.code}, status=201)
    except ValueError as exc:
        db.session.rollback(); return error(str(exc))


@admin_bp.patch("/discounts/<int:discount_id>")
@permit("discounts")
def edit_discount(discount_id: int):
    try:
        discount = save_discount(DiscountCode.query.get_or_404(discount_id), request.get_json(silent=True) or {}, current_admin(), False)
        return response({"id": discount.id, "code": discount.code, "active": discount.active})
    except ValueError as exc:
        db.session.rollback(); return error(str(exc))


@admin_bp.delete("/discounts/<int:discount_id>")
@permit("discounts")
def disable_discount(discount_id: int):
    discount = DiscountCode.query.get_or_404(discount_id); discount.active = False
    audit(current_admin(), "discount.deactivate", "DiscountCode", discount.id, {"code": discount.code})
    db.session.commit()
    return response({"id": discount.id, "active": False})


@admin_bp.get("/content")
@permit("content")
def list_content():
    content_type = request.args.get("type", "article")
    if content_type == "article":
        page, per_page = page_args(); rows, meta = paginate(Article.query.order_by(Article.updated_at.desc()), page, per_page)
        return response([{"id": row.id, "type": "article", "title": row.title, "slug": row.slug,
                          "summary": row.summary, "body": row.body, "author": row.author,
                          "reviewed_by": row.reviewed_by, "reading_minutes": row.reading_minutes,
                          "published": row.published} for row in rows], meta)
    if content_type not in {"condition", "faq", "banner", "home_section"}: return error("Unsupported content type.")
    if content_type == "condition":
        return response([{"id": c.id, "type": "condition", "slug": c.slug, "title": c.name,
                          "body": c.description, "published": True} for c in Condition.query.order_by(Condition.name).all()])
    rows = SiteSetting.query.filter(SiteSetting.key.like(f"cms:{content_type}:%")).order_by(SiteSetting.updated_at.desc()).all()
    return response([{"id": row.key, "type": content_type, **(row.value or {})} for row in rows])


@admin_bp.post("/content")
@permit("content")
def create_content():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict): return error("A JSON content object is required.")
    content_type = data.get("type"); actor = current_admin()
    if not data.get("title") or not data.get("slug"): return error("Title and slug are required.")
    if content_type == "article":
        if Article.query.filter_by(slug=data["slug"]).first(): return error("Article slug already exists.", 409)
        article = Article(title=data["title"], slug=data["slug"], summary=data.get("summary", ""), body=data.get("body", ""),
                          author=data.get("author", actor.name), reviewed_by=data.get("reviewed_by", ""),
                          reading_minutes=max(1, int(data.get("reading_minutes", 5))), published=bool(data.get("published", False)))
        db.session.add(article); db.session.flush(); audit(actor, "content.create", "Article", article.id)
        db.session.commit(); return response({"id": article.id, "slug": article.slug}, status=201)
    if content_type not in {"condition", "faq", "banner", "home_section"}: return error("Unsupported content type.")
    if content_type == "condition":
        condition = Condition.query.filter_by(slug=data["slug"]).first()
        if not condition: condition = Condition(name=data["title"], slug=data["slug"])
        condition.name = data["title"]; condition.description = data.get("body", ""); db.session.add(condition); db.session.flush()
        audit(actor, "content.create", "Condition", condition.id); db.session.commit(); return response({"id": condition.id, "slug": condition.slug}, status=201)
    key = f"cms:{content_type}:{data['slug']}"
    if SiteSetting.query.filter_by(key=key).first(): return error("Content slug already exists.", 409)
    body = {key: data.get(key) for key in ("title", "slug", "summary", "body", "image_url", "published", "position") if key in data}
    body.update({"type": content_type})
    body.setdefault("title", data["title"]); body.setdefault("slug", data["slug"]); body.setdefault("published", False)
    setting = SiteSetting(key=key, value=body); db.session.add(setting); db.session.flush(); audit(actor, "content.create", content_type, setting.key); db.session.commit()
    return response({"id": setting.key, **body}, status=201)


@admin_bp.patch("/content/<path:content_key>")
@permit("content")
def edit_content(content_key: str):
    data = request.get_json(silent=True) or {}; actor = current_admin()
    if content_key.startswith("article:"):
        article = Article.query.get_or_404(int(content_key.split(":", 1)[1]))
        if "slug" in data and Article.query.filter(Article.slug == data["slug"], Article.id != article.id).first():
            return error("Article slug already exists.", 409)
        for key in ("title", "slug", "summary", "body", "author", "reviewed_by", "published", "reading_minutes"):
            if key in data: setattr(article, key, data[key])
        audit(actor, "content.update", "Article", article.id); db.session.commit()
        return response({"id": article.id, "title": article.title, "slug": article.slug, "published": article.published})
    if content_key.startswith("condition:"):
        condition = Condition.query.get_or_404(int(content_key.split(":", 1)[1]))
        if "title" in data: condition.name = data["title"]
        if "body" in data: condition.description = data["body"]
        audit(actor, "content.update", "Condition", condition.id); db.session.commit()
        return response({"id": condition.id, "title": condition.name})
    setting = SiteSetting.query.filter_by(key=content_key).first_or_404()
    value = setting.value or {}; value.update(data); setting.value = value
    audit(actor, "content.update", value.get("type", "CMS"), setting.key); db.session.commit()
    return response({"id": setting.key, **value})


@admin_bp.delete("/content/<path:content_key>")
@permit("content")
def delete_content(content_key: str):
    actor = current_admin()
    if content_key.startswith("article:"):
        article = Article.query.get_or_404(int(content_key.split(":", 1)[1])); article.published = False
        audit(actor, "content.unpublish", "Article", article.id); db.session.commit(); return response({"id": article.id, "published": False})
    setting = SiteSetting.query.filter_by(key=content_key).first_or_404()
    audit(actor, "content.delete", "CMS", setting.key); db.session.delete(setting); db.session.commit()
    return response({"id": content_key, "deleted": True})


def policy_publish_error(data: dict[str, Any]) -> str | None:
    if data.get("published") is not True:
        return None
    if re.search(r"\[[A-Z][A-Z0-9 _-]*\]", str(data.get("body", ""))):
        return "Replace all bracketed merchant placeholders before publishing this policy."
    if not str(data.get("reviewed_by", "")).strip():
        return "Record the merchant reviewer before publishing this policy."
    return None


def policy_row(row: PolicyContent) -> dict[str, Any]:
    return {"id": row.slug, "type": "policy", "slug": row.slug, "title": row.title,
            "body": row.body, "published": row.published, "reviewed_by": row.reviewed_by,
            "updated_at": row.updated_at.isoformat()}


@admin_bp.get("/policies")
@permit("content")
def list_policies():
    return response([policy_row(row) for row in PolicyContent.query.order_by(PolicyContent.title).all()])


@admin_bp.post("/policies")
@permit("content")
def create_policy():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict): return error("A JSON policy object is required.")
    slug = data.get("slug"); title = data.get("title"); body = data.get("body")
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug): return error("Enter a lowercase policy slug using letters, numbers, and hyphens.")
    if not isinstance(title, str) or not title.strip() or len(title) > 180 or not isinstance(body, str) or not body.strip(): return error("Policy title and body are required.")
    if "published" in data and not isinstance(data["published"], bool): return error("published must be a boolean.")
    if "reviewed_by" in data and (not isinstance(data["reviewed_by"], str) or len(data["reviewed_by"]) > 120): return error("Policy reviewer is invalid.")
    if PolicyContent.query.filter_by(slug=slug).first(): return error("A policy with that slug already exists.", 409)
    publish_error = policy_publish_error(data)
    if publish_error: return error(publish_error, 409)
    row = PolicyContent(slug=slug, title=title.strip(), body=body.strip(), published=data.get("published", False), reviewed_by=str(data.get("reviewed_by", "")).strip())
    db.session.add(row); db.session.flush(); audit(current_admin(), "policy.create", "PolicyContent", row.slug)
    db.session.commit(); return response(policy_row(row), status=201)


@admin_bp.patch("/policies/<slug>")
@permit("content")
def update_policy(slug: str):
    row = PolicyContent.query.filter_by(slug=slug).first_or_404(); data = request.get_json(silent=True) or {}
    if not isinstance(data, dict): return error("A JSON policy object is required.")
    if "title" in data and (not isinstance(data["title"], str) or not data["title"].strip() or len(data["title"]) > 180): return error("Policy title is invalid.")
    if "body" in data and (not isinstance(data["body"], str) or not data["body"].strip()): return error("Policy body cannot be blank.")
    if "published" in data and not isinstance(data["published"], bool): return error("published must be a boolean.")
    if "reviewed_by" in data and (not isinstance(data["reviewed_by"], str) or len(data["reviewed_by"]) > 120): return error("Policy reviewer is invalid.")
    proposed = {"body": data.get("body", row.body), "published": data.get("published", row.published), "reviewed_by": data.get("reviewed_by", row.reviewed_by)}
    publish_error = policy_publish_error(proposed)
    if publish_error: return error(publish_error, 409)
    for key in ("title", "body", "published", "reviewed_by"):
        if key in data: setattr(row, key, data[key].strip() if isinstance(data[key], str) else data[key])
    audit(current_admin(), "policy.update", "PolicyContent", row.slug, {"published": row.published})
    db.session.commit(); return response(policy_row(row))


@admin_bp.delete("/policies/<slug>")
@permit("content")
def unpublish_policy(slug: str):
    row = PolicyContent.query.filter_by(slug=slug).first_or_404(); row.published = False
    audit(current_admin(), "policy.unpublish", "PolicyContent", row.slug); db.session.commit()
    return response(policy_row(row))


@admin_bp.get("/staff")
@permit("staff")
def list_staff():
    return response([{"id": user.id, "name": user.name, "email": user.email, "role": user.role, "active": user.is_active}
                     for user in User.query.filter(User.role.in_(ROLE_PERMISSIONS)).order_by(User.name).all()])


@admin_bp.post("/staff")
@permit("staff")
def create_staff():
    data = request.get_json(silent=True) or {}; role = data.get("role")
    if role not in {"admin", "manager", "support"}: return error("Staff role must be admin, manager, or support.")
    email = (data.get("email") or "").strip().lower(); name = (data.get("name") or "").strip(); password = data.get("password", "")
    if "@" not in email or not name or len(password) < 12: return error("Name, valid email, and password of at least 12 characters are required.")
    if User.query.filter_by(email=email).first(): return error("Email is already in use.", 409)
    user = User(email=email, name=name, role=role); user.set_password(password); db.session.add(user); db.session.flush()
    audit(current_admin(), "staff.create", "User", user.id, {"role": role}); db.session.commit()
    return response({"id": user.id, "name": user.name, "email": user.email, "role": user.role}, status=201)


@admin_bp.patch("/staff/<int:user_id>")
@permit("staff")
def update_staff(user_id: int):
    user = User.query.filter(User.id == user_id, User.role.in_(ROLE_PERMISSIONS)).first_or_404(); data = request.get_json(silent=True) or {}
    role = data.get("role", user.role)
    if role not in ROLE_PERMISSIONS: return error("Unsupported staff role.")
    if user.id == int(get_jwt_identity()) and role != "admin": return error("You cannot remove your own admin role.", 409)
    if user.id == int(get_jwt_identity()) and data.get("active") is False: return error("You cannot disable your own admin account.", 409)
    will_be_inactive = data.get("active") is False
    if user.role == "admin" and (role != "admin" or will_be_inactive) and user.is_active and User.query.filter_by(role="admin", is_active=True).count() <= 1:
        return error("The last active administrator cannot be demoted or disabled.", 409)
    if "active" in data and not isinstance(data["active"], bool): return error("active must be a boolean.")
    old_role = user.role; user.role = role
    if "active" in data: user.is_active = data["active"]
    audit(current_admin(), "staff.update", "User", user.id, {"old_role": old_role, "role": role, "active": user.is_active})
    db.session.commit()
    return response({"id": user.id, "role": user.role, "active": user.is_active})


@admin_bp.get("/email-templates")
@permit("content")
def list_email_templates():
    from ..services.email import DEFAULT_TEMPLATES
    saved = {row.key: row for row in EmailTemplate.query.order_by(EmailTemplate.key).all()}
    keys = set(DEFAULT_TEMPLATES) | set(saved)
    return response([{"key": key, "subject": saved[key].subject if key in saved else DEFAULT_TEMPLATES[key][0],
                      "body": saved[key].body if key in saved else DEFAULT_TEMPLATES[key][1], "customized": key in saved}
                     for key in sorted(keys)])


@admin_bp.patch("/email-templates/<string:template_key>")
@permit("content")
def edit_email_template(template_key: str):
    from ..services.email import DEFAULT_TEMPLATES
    data = request.get_json(silent=True) or {}
    if template_key not in DEFAULT_TEMPLATES: return error("Unknown email template.", 404)
    subject, body = data.get("subject"), data.get("body")
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 200 or not isinstance(body, str) or not body.strip() or len(body) > 30000:
        return error("Email subject and body are required and must fit the length limits.")
    template = EmailTemplate.query.filter_by(key=template_key).first()
    if not template:
        template = EmailTemplate(key=template_key, subject=subject.strip(), body=body)
        db.session.add(template)
    else:
        template.subject = subject.strip(); template.body = body
    audit(current_admin(), "email_template.update", "EmailTemplate", template_key)
    db.session.commit()
    return response({"key": template.key, "subject": template.subject, "body": template.body})


@admin_bp.post("/marketing-campaigns")
@permit("campaigns")
def queue_marketing_campaign():
    from urllib.parse import quote
    from ..services.email import DEFAULT_TEMPLATES, queue_email
    from ..services.lifecycle import frontend_url, preference_token
    data = request.get_json(silent=True) or {}
    message = data.get("message")
    if not isinstance(message, str) or not message.strip() or len(message) > 10000:
        return error("Campaign message is required and must be 10,000 characters or fewer.")
    template_key = "newsletter_campaign"
    campaign_template = EmailTemplate.query.filter_by(key=template_key).first()
    if not campaign_template:
        default_subject, default_body = DEFAULT_TEMPLATES[template_key]
        campaign_template = EmailTemplate(key=template_key, subject=default_subject, body=default_body)
        db.session.add(campaign_template)
        db.session.flush()
    subscribers = SiteSetting.query.filter(SiteSetting.key.like("newsletter:%")).all()
    count = 0
    campaign_id = secrets.token_urlsafe(18)
    for subscriber in subscribers:
        value = subscriber.value or {}
        if value.get("status") != "active" or not value.get("email"): continue
        if value.get("user_id"):
            subscriber_user = db.session.get(User, value["user_id"])
            if not subscriber_user or not subscriber_user.marketing_opt_in: continue
        token = preference_token(user_id=value.get("user_id"), email=value["email"], kind="newsletter")
        prefs = f"{frontend_url('/preferences')}?token={quote(token)}"
        count += int(queue_email(to=value["email"], template=template_key,
            context={"message": message, "preferences_url": prefs},
            idempotency_key=f"campaign:{campaign_id}:{subscriber.key}", user_id=value.get("user_id")))
    audit(current_admin(), "marketing_campaign.queue", "EmailCampaign", campaign_id, {"recipients_queued": count})
    db.session.commit()
    return response({"campaign_id": campaign_id, "recipients_queued": count, "status": "queued"}, status=202)

@admin_bp.get("/welcome-discount")
@permit("content")
def get_welcome_discount():
    setting = SiteSetting.query.filter_by(key="lifecycle:welcome_discount").first()
    return response({"code": (setting.value or {}).get("code", "") if setting else ""})


@admin_bp.put("/welcome-discount")
@permit("content")
def set_welcome_discount():
    data = request.get_json(silent=True) or {}; code = data.get("code", "")
    if not isinstance(code, str) or len(code) > 40: return error("Welcome discount code must be 40 characters or fewer.")
    normalized = code.strip().upper()
    if normalized:
        discount = DiscountCode.query.filter(func.upper(DiscountCode.code) == normalized, DiscountCode.active.is_(True)).first()
        if not discount: return error("Choose an active discount code or leave this field blank.", 409)
    setting = SiteSetting.query.filter_by(key="lifecycle:welcome_discount").with_for_update().first()
    if setting: setting.value = {"code": normalized}
    else: db.session.add(SiteSetting(key="lifecycle:welcome_discount", value={"code": normalized}))
    audit(current_admin(), "welcome_discount.update", "SiteSetting", "lifecycle:welcome_discount")
    db.session.commit()
    return response({"code": normalized})


@admin_bp.get("/audit")
@permit("audit")
def list_audit():
    page, per_page = page_args(); query = AuditLog.query
    entity = request.args.get("entity")
    if entity: query = query.filter(AuditLog.entity == entity)
    rows, meta = paginate(query.order_by(AuditLog.created_at.desc()), page, per_page)
    return response([{"id": row.id, "actor_id": row.actor_id, "action": row.action, "entity": row.entity,
                      "entity_id": row.entity_id, "metadata": row.metadata_json or {}, "created_at": row.created_at.isoformat()} for row in rows], meta)
