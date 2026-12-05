import pytest
import re

from app import create_app
from app.extensions import db
from app.seed import seed
from app.models import User


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret-key-longer-than-thirty-two-bytes"
    JWT_SECRET_KEY = "test-jwt-secret-key-longer-than-thirty-two-bytes"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    CORS_ORIGINS = ["http://localhost:5173"]
    RATELIMIT_ENABLED = False


@pytest.fixture

def app():
    test_app = create_app(TestConfig)
    with test_app.app_context():
        db.create_all()
        yield test_app
        db.session.remove()
        db.drop_all()


@pytest.fixture

def client(app):
    return app.test_client()


def test_health_returns_consistent_envelope(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json == {
        "data": {"status": "healthy"},
        "meta": {},
        "error": None,
    }


def test_registration_rejects_short_password(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"name": "Sam", "email": "sam@example.com", "password": "short"},
    )
    assert response.status_code == 400
    assert response.json["error"]["message"]


def test_registration_login_and_authenticated_profile(client):
    registered = client.post(
        "/api/v1/auth/register",
        json={"name": "Sam", "email": "sam@example.com", "password": "Long-enough-Password7!"},
    )
    assert registered.status_code == 201

    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": "sam@example.com", "password": "Long-enough-Password7!"},
    )
    assert logged_in.status_code == 200
    token = logged_in.json["data"]["access_token"]

    profile = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    assert profile.json["data"]["email"] == "sam@example.com"


def _customer_token(client, app, email, name="Customer"):
    with app.app_context():
        user = User.query.filter_by(email=email).first()
        if not user:
            user = User(email=email, name=name)
            user.set_password("Long-enough-Password7!")
            db.session.add(user)
            db.session.commit()
    result = client.post("/api/v1/auth/login", json={"email": email, "password": "Long-enough-Password7!"})
    return result.json["data"]["access_token"]


def test_customer_addresses_are_owned_validated_and_mutable(client, app):
    owner = _customer_token(client, app, "address-owner@example.com")
    other = _customer_token(client, app, "address-other@example.com")
    owner_headers = {"Authorization": f"Bearer {owner}"}
    other_headers = {"Authorization": f"Bearer {other}"}
    created = client.post("/api/v1/users/addresses", headers=owner_headers, json={"name": "Sam", "line1": "1 Main Street", "city": "Nairobi", "country": "ke", "is_default": True})
    assert created.status_code == 201
    address_id = created.json["data"]["id"]
    assert created.json["data"]["country"] == "KE"
    assert client.patch(f"/api/v1/users/addresses/{address_id}", headers=other_headers, json={"city": "Mombasa"}).status_code == 404
    updated = client.patch(f"/api/v1/users/addresses/{address_id}", headers=owner_headers, json={"city": "Kisumu"})
    assert updated.status_code == 200 and updated.json["data"]["city"] == "Kisumu"
    assert client.post("/api/v1/users/addresses", headers=owner_headers, json={"line1": "x", "city": "y", "country": "KEN"}).status_code == 400
    assert client.delete(f"/api/v1/users/addresses/{address_id}", headers=other_headers).status_code == 404
    assert client.delete(f"/api/v1/users/addresses/{address_id}", headers=owner_headers).status_code == 200


def test_customer_order_details_and_guest_lookup(client, app):
    from app.models import Category, Order, OrderItem, Payment, Product, Shipment
    token = _customer_token(client, app, "orders@example.com")
    with app.app_context():
        product = Product.query.filter_by(slug="daily-fiber-blend").first()
        if not product:
            category = Category(name="Order details", slug="order-details")
            db.session.add(category); db.session.flush()
            product = Product(sku="DETAIL-1", name="Order item", slug="order-item", description="test", price_cents=1250, stock=2, category_id=category.id)
            db.session.add(product); db.session.flush()
        user = User.query.filter_by(email="orders@example.com").one()
        order = Order(number="HB-DETAILS", user_id=user.id, email=user.email, status="shipped", currency="USD", subtotal_cents=2500, discount_cents=200, tax_cents=100, shipping_cents=500, total_cents=2900, shipping_address={"name":"Sam","line1":"1 Main Street","city":"Nairobi","country":"KE"})
        db.session.add(order); db.session.flush()
        db.session.add(OrderItem(order_id=order.id, product_id=product.id, product_name=product.name, quantity=2, unit_price_cents=1250))
        db.session.add(Payment(order_id=order.id, provider="stripe", provider_ref="pi_details", status="succeeded", amount_cents=2900))
        db.session.add(Shipment(order_id=order.id, carrier="Courier", tracking_number="TRACK-123", tracking_url="https://tracking.example/123", status="shipped"))
        db.session.commit()
    headers = {"Authorization": f"Bearer {token}"}
    details = client.get("/api/v1/orders/HB-DETAILS", headers=headers)
    assert details.status_code == 200
    assert details.json["data"]["discount_cents"] == 200
    assert details.json["data"]["tax_cents"] == 100
    assert details.json["data"]["carrier"] == "Courier"
    assert details.json["data"]["shipping_address"]["city"] == "Nairobi"
    intruder = _customer_token(client, app, "intruder@example.com")
    assert client.get("/api/v1/orders/HB-DETAILS", headers={"Authorization": f"Bearer {intruder}"}).status_code == 404
    assert client.post("/api/v1/orders/lookup", json={"number": "HB-DETAILS", "email": "wrong@example.com"}).status_code == 404
    guest = client.post("/api/v1/orders/lookup", json={"number": "HB-DETAILS", "email": "orders@example.com"})
    assert guest.status_code == 200 and guest.json["data"]["tracking_number"] == "TRACK-123"


def test_seed_is_idempotent_and_catalog_contract(client, app):
    from app.models import Article, Category, Condition, PolicyContent, Product
    from app.seed.policies import POLICIES

    with app.app_context():
        seed()
        seed()
        assert Category.query.count() == 4
        assert Condition.query.count() == 7
        assert Product.query.count() == 4
        assert Article.query.count() == 8
        assert PolicyContent.query.count() == len(POLICIES)
        assert PolicyContent.query.filter_by(published=True).count() == 0
        assert User.query.count() == 0

    response = client.get("/api/v1/products")
    assert response.status_code == 200
    assert response.json["meta"]["total"] == 4
    assert {"id", "name", "price", "currency", "category", "image", "description"}.issubset(
        response.json["data"][0]
    )
    seeded = next(item for item in response.json["data"] if item["sku"] == "HB-FIBER-01")
    assert seeded["id"] == "daily-fiber-blend"
    detail = client.get(f"/api/v1/products/{seeded['id']}")
    assert detail.status_code == 200
    assert detail.json["data"]["id"] == seeded["id"]
    assert client.get("/api/v1/products?category=digestive-wellness").json["meta"]["total"] == 1
    assert client.get("/api/v1/products?q=fiber").json["meta"]["total"] == 1
    sorted_response = client.get("/api/v1/products?sort=price_desc&page=1&per_page=2")
    assert sorted_response.status_code == 200
    prices = [item["price"] for item in sorted_response.json["data"]]
    assert prices == sorted(prices, reverse=True)
    assert sorted_response.json["meta"] == {"page": 1, "per_page": 2, "total": 4, "pages": 2}
    assert client.get("/api/v1/products?sort=unknown").status_code == 400


def test_policy_drafts_are_editable_and_cannot_publish_unresolved_placeholders(client, app):
    token = _staff_token(client, app)
    headers = {"Authorization": f"Bearer {token}"}
    with app.app_context():
        seed()
    rows = client.get("/api/v1/admin/policies", headers=headers)
    assert rows.status_code == 200
    assert rows.json["data"]
    privacy = next(row for row in rows.json["data"] if row["slug"] == "privacy")
    assert privacy["published"] is False
    blocked = client.patch(f"/api/v1/admin/policies/{privacy['slug']}", headers=headers,
                           json={"published": True, "reviewed_by": "Merchant reviewer"})
    assert blocked.status_code == 409
    ready = client.patch(f"/api/v1/admin/policies/{privacy['slug']}", headers=headers,
                         json={"body": "Merchant approved privacy copy.", "published": True,
                               "reviewed_by": "Merchant reviewer"})
    assert ready.status_code == 200
    public = client.get("/api/v1/content/policies/privacy")
    assert public.status_code == 200
    assert public.json["data"]["published"] is True
    assert public.json["data"]["body"] == "Merchant approved privacy copy."


def test_database_rejects_negative_product_inventory(app):
    from sqlalchemy.exc import IntegrityError
    from app.models import Product

    with app.app_context():
        db.session.add(Product(
            sku="NEGATIVE-STOCK", name="Invalid stock", slug="invalid-stock",
            description="Constraint test", price_cents=100, stock=-1,
        ))
        with pytest.raises(IntegrityError):
            db.session.flush()
        db.session.rollback()


def test_admin_endpoint_denies_customer(client, app):
    with app.app_context():
        customer = User(email="customer@example.com", name="Customer", role="customer")
        customer.set_password("Long-enough-Password7!")
        db.session.add(customer)
        db.session.commit()

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "customer@example.com", "password": "Long-enough-Password7!"},
    )
    token = login.json["data"]["access_token"]
    response = client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def _create_checkout_order(app, stock=5, quantity=2):
    from app.models import Category, Order, OrderItem, Payment, Product

    with app.app_context():
        category = Category(name="Test", slug="test")
        db.session.add(category)
        db.session.flush()
        product = Product(
            sku="TEST-1",
            name="Test product",
            slug="test-product",
            description="Test description",
            price_cents=1000,
            currency="USD",
            category_id=category.id,
            stock=stock,
            countries="US,GB,CA",
        )
        order = Order(
            number="HB-TEST-ORDER",
            email="buyer@example.com",
            status="awaiting_payment",
            currency="USD",
            subtotal_cents=quantity * 1000,
            shipping_cents=0,
            total_cents=quantity * 1000,
            stripe_session_id="cs_test_order",
        )
        db.session.add_all([product, order])
        db.session.flush()
        db.session.add(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,
                quantity=quantity,
                unit_price_cents=product.price_cents,
            )
        )
        db.session.add(
            Payment(
                order_id=order.id,
                provider="stripe",
                provider_ref=order.stripe_session_id,
                status="pending",
                amount_cents=order.total_cents,
            )
        )
        db.session.commit()
        return product.id, order.id


def _stripe_event(event_type, **session_fields):
    session = {
        "id": "cs_test_order",
        "metadata": {"order_number": "HB-TEST-ORDER"},
        "payment_status": "paid",
        "currency": "usd",
        "amount_total": 2000,
        "payment_intent": "pi_test_order",
        **session_fields,
    }
    if event_type == "charge.refunded":
        session = {
            "payment_intent": "pi_test_order",
            "amount": 2000,
            "amount_refunded": 2000,
        }
    return {"id": "evt_test", "type": event_type, "data": {"object": session}}


def _post_stripe_event(client, monkeypatch, event):
    import stripe

    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    monkeypatch.setattr(stripe.Webhook, "construct_event", lambda raw, sig, secret: event)
    return client.post(
        "/api/v1/webhooks/stripe",
        data=b'{"type":"mocked"}',
        headers={"Stripe-Signature": "t=123,v1=mock-signature"},
        content_type="application/json",
    )


def test_webhook_duplicate_completed_deducts_inventory_once(client, app, monkeypatch):
    from app.models import Order, Product

    product_id, order_id = _create_checkout_order(app)
    event = _stripe_event("checkout.session.completed", shipping_details={
        "name": "Sam Buyer", "address": {"line1": "1 Main Street", "line2": None, "city": "Nairobi", "state": "Nairobi", "postal_code": "00100", "country": "KE"},
    })
    assert _post_stripe_event(client, monkeypatch, event).status_code == 200
    assert _post_stripe_event(client, monkeypatch, event).status_code == 200

    with app.app_context():
        assert db.session.get(Product, product_id).stock == 3
        assert db.session.get(Order, order_id).status == "paid"
        assert db.session.get(Order, order_id).shipping_address["line1"] == "1 Main Street"
        assert Order.query.filter_by(stripe_session_id="cs_test_order").count() == 1


def test_async_payment_failure_does_not_fulfill_or_deduct_stock(client, app, monkeypatch):
    from app.models import Order, Product

    product_id, order_id = _create_checkout_order(app)
    event = _stripe_event("checkout.session.async_payment_failed", payment_status="unpaid")
    assert _post_stripe_event(client, monkeypatch, event).status_code == 200
    assert _post_stripe_event(client, monkeypatch, event).status_code == 200

    with app.app_context():
        assert db.session.get(Product, product_id).stock == 5
        assert db.session.get(Order, order_id).status == "payment_failed"


def test_paid_webhook_total_mismatch_is_held_for_review_without_stock_deduction(client, app, monkeypatch):
    from app.models import Order, Payment, Product

    product_id, order_id = _create_checkout_order(app)
    event = _stripe_event("checkout.session.completed", amount_total=2500)
    assert _post_stripe_event(client, monkeypatch, event).status_code == 200
    assert _post_stripe_event(client, monkeypatch, event).status_code == 200

    with app.app_context():
        assert db.session.get(Product, product_id).stock == 5
        assert db.session.get(Order, order_id).status == "inventory_review"
        payment = Payment.query.filter_by(order_id=order_id).one()
        assert payment.status == "succeeded"
        assert payment.amount_cents == 2500


def test_async_payment_success_fulfills_once(client, app, monkeypatch):
    from app.models import Order, Product

    product_id, order_id = _create_checkout_order(app)
    event = _stripe_event("checkout.session.async_payment_succeeded")
    assert _post_stripe_event(client, monkeypatch, event).status_code == 200
    assert _post_stripe_event(client, monkeypatch, event).status_code == 200

    with app.app_context():
        assert db.session.get(Product, product_id).stock == 3
        assert db.session.get(Order, order_id).status == "paid"


def test_inventory_conflict_records_paid_order_for_manual_review(client, app, monkeypatch):
    from app.models import Order, Payment, Product

    product_id, order_id = _create_checkout_order(app, stock=1, quantity=2)
    event = _stripe_event("checkout.session.completed")
    assert _post_stripe_event(client, monkeypatch, event).status_code == 200
    assert _post_stripe_event(client, monkeypatch, event).status_code == 200

    with app.app_context():
        assert db.session.get(Product, product_id).stock == 1
        assert db.session.get(Order, order_id).status == "inventory_review"
        payment = Payment.query.filter_by(order_id=order_id).one()
        assert payment.status == "succeeded"


def test_webhook_rejects_invalid_signature(client, monkeypatch):
    import stripe

    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")

    def reject_signature(*_args):
        raise ValueError("invalid signature")

    monkeypatch.setattr(stripe.Webhook, "construct_event", reject_signature)
    response = client.post(
        "/api/v1/webhooks/stripe",
        data=b"{}",
        headers={"Stripe-Signature": "bad"},
        content_type="application/json",
    )
    assert response.status_code == 400


def test_charge_refund_updates_payment_and_order_idempotently(client, app, monkeypatch):
    from app.models import Order, Payment, Product

    product_id, order_id = _create_checkout_order(app)
    assert _post_stripe_event(
        client, monkeypatch, _stripe_event("checkout.session.completed")
    ).status_code == 200
    refund = _stripe_event("charge.refunded")
    assert _post_stripe_event(client, monkeypatch, refund).status_code == 200
    assert _post_stripe_event(client, monkeypatch, refund).status_code == 200

    with app.app_context():
        assert db.session.get(Order, order_id).status == "refunded"
        assert Payment.query.filter_by(order_id=order_id).one().status == "refunded"
        # A refund is not an inventory return; stock is not silently restored.
        assert db.session.get(Product, product_id).stock == 3


def test_checkout_uses_server_prices_shipping_and_discount_once(client, app, monkeypatch):
    from types import SimpleNamespace

    import stripe
    from app.models import Category, DiscountCode, Order, Payment, Product

    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    monkeypatch.setenv("STRIPE_SUCCESS_URL", "https://store.example/order-confirmation")
    monkeypatch.setenv("STRIPE_CANCEL_URL", "https://store.example/cart")
    monkeypatch.setenv("STRIPE_ALLOWED_COUNTRIES", "US,GB,CA")
    monkeypatch.setenv("SHIPPING_CONFIGURED", "true")
    monkeypatch.setenv("SHIPPING_AMOUNT_CENTS", "500")
    captured = {}
    fake_session = SimpleNamespace(
        id="cs_created", url="https://stripe.example/session", status="open"
    )

    def create_session(**kwargs):
        captured.update(kwargs)
        return fake_session

    monkeypatch.setattr(stripe.checkout.Session, "create", create_session)
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", lambda _session_id: fake_session)
    monkeypatch.setattr(
        stripe.Coupon,
        "create",
        lambda **_kwargs: SimpleNamespace(id="coupon_mock"),
    )

    with app.app_context():
        category = Category(name="Checkout", slug="checkout")
        db.session.add(category)
        db.session.flush()
        db.session.add(
            Product(
                sku="CHECKOUT-1",
                name="Server priced item",
                slug="server-priced-item",
                description="Example item",
                price_cents=1000,
                currency="USD",
                category_id=category.id,
                stock=8,
                countries="US,GB,CA",
            )
        )
        db.session.add(DiscountCode(code="SAVE10", percent_off=10, amount_off_cents=0))
        db.session.commit()

    request_payload = {
        "idempotency_key": "checkout-request-key-001",
        "email": "buyer@example.com",
        "discount_code": "save10",
        "items": [{"product_id": "server-priced-item", "quantity": 2, "price": 1}],
    }
    response = client.post("/api/v1/checkout/session", json=request_payload)
    assert response.status_code == 201
    assert captured["line_items"][0]["price_data"]["unit_amount"] == 1000
    assert captured["line_items"][0]["quantity"] == 2
    assert captured["discounts"] == [{"coupon": "coupon_mock"}]
    assert captured["shipping_options"][0]["shipping_rate_data"]["fixed_amount"]["amount"] == 500
    assert captured["success_url"] == "https://store.example/order-confirmation?session_id={CHECKOUT_SESSION_ID}"

    replay = client.post("/api/v1/checkout/session", json=request_payload)
    assert replay.status_code == 201
    assert response.json["data"]["session_id"] == replay.json["data"]["session_id"]

    with app.app_context():
        order = Order.query.filter_by(number="HB-" + __import__("hashlib").sha256(
            request_payload["idempotency_key"].encode()
        ).hexdigest()[:20].upper()).one()
        assert order.stripe_session_id == "cs_created"
        assert order.subtotal_cents == 2000
        assert order.shipping_cents == 500
        assert order.total_cents == 2300
        payment = Payment.query.filter_by(order_id=order.id).one()
        assert payment.provider_ref == "cs_created"
        assert Product.query.filter_by(slug="server-priced-item").one().stock == 8


def test_seeded_product_checkout_and_webhook_fulfillment_are_idempotent(client, app, monkeypatch):
    from types import SimpleNamespace
    import stripe
    from app.models import Order, Product
    from app.services.stripe_payments import process_stripe_event

    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    monkeypatch.setenv("STRIPE_SUCCESS_URL", "https://store.example/order-confirmation")
    monkeypatch.setenv("STRIPE_CANCEL_URL", "https://store.example/cart")
    monkeypatch.setenv("STRIPE_ALLOWED_COUNTRIES", "US,GB,CA")
    monkeypatch.setenv("SHIPPING_CONFIGURED", "true")
    monkeypatch.setenv("SHIPPING_AMOUNT_CENTS", "0")
    captured = {}
    fake_session = SimpleNamespace(id="cs_seeded_product", url="https://stripe.example/seeded", status="open")
    monkeypatch.setattr(stripe.checkout.Session, "create", lambda **kwargs: (captured.update(kwargs) or fake_session))
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", lambda _session_id: fake_session)

    with app.app_context():
        seed()
        product = Product.query.filter_by(slug="daily-fiber-blend").one()
        original_stock, server_price, product_id = product.stock, product.price_cents, product.id
        slug = product.slug

    response = client.post("/api/v1/checkout/session", json={
        "idempotency_key": "seeded-product-checkout-001", "email": "seeded@example.com",
        "items": [{"product_id": slug, "quantity": 2, "price": 0.01}],
    })
    assert response.status_code == 201
    assert captured["line_items"][0]["price_data"]["unit_amount"] == server_price
    assert captured["line_items"][0]["quantity"] == 2
    with app.app_context():
        order = Order.query.filter_by(number=response.json["data"]["order_number"]).one()
        assert order.stripe_session_id == "cs_seeded_product"
        assert order.status == "awaiting_payment"
        event = {"id": "evt_seeded_paid", "type": "checkout.session.completed", "data": {"object": {
            "id": "cs_seeded_product", "metadata": {"order_number": order.number},
            "payment_status": "paid", "currency": "usd", "amount_total": order.total_cents,
            "payment_intent": "pi_seeded_product",
        }}}
        process_stripe_event(event)
        process_stripe_event(event)
        assert order.status == "paid"
        assert db.session.get(Product, product_id).stock == original_stock - 2


def test_store_config_reports_shipping_and_tax_truthfully(client, app, monkeypatch):
    monkeypatch.delenv("SHIPPING_CONFIGURED", raising=False)
    response = client.get("/api/v1/store-config")
    assert response.status_code == 200
    assert response.json["data"] == {
        "shipping_configured": False,
        "tax_calculated": False,
        "tax_note": "Taxes are not calculated automatically. Applicable taxes are confirmed by the store team before any charge.",
    }
    monkeypatch.setenv("SHIPPING_CONFIGURED", "true")
    configured = client.get("/api/v1/store-config")
    assert configured.json["data"]["shipping_configured"] is True
    assert configured.json["data"]["tax_calculated"] is False


def test_checkout_requires_explicit_shipping_configuration(client, app, monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    monkeypatch.setenv("STRIPE_SUCCESS_URL", "https://store.example/order-confirmation")
    monkeypatch.setenv("STRIPE_CANCEL_URL", "https://store.example/cart")
    monkeypatch.setenv("STRIPE_ALLOWED_COUNTRIES", "US")
    monkeypatch.delenv("SHIPPING_CONFIGURED", raising=False)
    with app.app_context():
        from app.models import Category, Product
        category = Category.query.filter_by(slug="shipping-config-test").first()
        if category is None:
            category = Category(name="Shipping config test", slug="shipping-config-test")
            db.session.add(category)
            db.session.flush()
        if Product.query.filter_by(slug="shipping-config-product").first() is None:
            db.session.add(Product(sku="SHIP-1", name="Ship test", slug="shipping-config-product",
                                   description="Test", price_cents=500, stock=5,
                                   category_id=category.id, countries="US"))
            db.session.commit()
    blocked = client.post("/api/v1/checkout/session", json={
        "idempotency_key": "shipping-unconfigured-key", "email": "buyer@example.com",
        "items": [{"product_id": "shipping-config-product", "quantity": 1}],
    })
    assert blocked.status_code == 503
    assert "Shipping has not been configured" in blocked.json["error"]["message"]


def test_checkout_requires_explicit_country_configuration(client, app, monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    monkeypatch.setenv("STRIPE_SUCCESS_URL", "https://store.example/order-confirmation")
    monkeypatch.setenv("STRIPE_CANCEL_URL", "https://store.example/cart")
    monkeypatch.setenv("SHIPPING_CONFIGURED", "true")
    monkeypatch.delenv("STRIPE_ALLOWED_COUNTRIES", raising=False)
    blocked = client.post("/api/v1/checkout/session", json={
        "idempotency_key": "countries-unconfigured-key", "email": "buyer@example.com",
        "items": [{"product_id": "anything", "quantity": 1}],
    })
    assert blocked.status_code == 503
    assert "Shipping countries have not been configured" in blocked.json["error"]["message"]


def test_verify_completed_session_reports_success(client, app, monkeypatch):
    from types import SimpleNamespace
    import stripe

    _create_checkout_order(app)
    with app.app_context():
        from app.models import Order
        db.session.get(Order, Order.query.filter_by(number="HB-TEST-ORDER").one().id).status = "paid"
        db.session.commit()
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", lambda _sid: SimpleNamespace(id="cs_test_order", payment_status="paid"))
    response = client.get("/api/v1/checkout/verify", query_string={"session_id": "cs_test_order"})
    assert response.status_code == 200
    assert response.json["data"]["order"]["confirmation"] == "successful"
    assert response.json["data"]["order"]["number"] == "HB-TEST-ORDER"
    assert response.json["data"]["order"]["items"][0]["quantity"] == 2


def test_verify_pending_and_processing_sessions(client, app, monkeypatch):
    from types import SimpleNamespace
    import stripe
    from app.models import Order

    product_id, order_id = _create_checkout_order(app)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    # Stripe says unpaid while local order is still awaiting payment.
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", lambda _sid: SimpleNamespace(id="cs_test_order", payment_status="unpaid"))
    response = client.get("/api/v1/checkout/verify", query_string={"session_id": "cs_test_order"})
    assert response.status_code == 200
    assert response.json["data"]["order"]["confirmation"] == "processing"

    # Stripe says paid but the webhook has not fulfilled the order yet:
    # the redirect must never be treated as proof of payment.
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", lambda _sid: SimpleNamespace(id="cs_test_order", payment_status="paid"))
    paid_but_unfulfilled = client.get("/api/v1/checkout/verify", query_string={"session_id": "cs_test_order"})
    assert paid_but_unfulfilled.json["data"]["order"]["confirmation"] == "pending"
    with app.app_context():
        assert db.session.get(Order, order_id).status == "awaiting_payment"


def test_verify_failed_session(client, app, monkeypatch):
    from types import SimpleNamespace
    import stripe
    from app.models import Order

    _product_id, order_id = _create_checkout_order(app)
    with app.app_context():
        order = db.session.get(Order, order_id)
        order.status = "payment_failed"
        db.session.commit()
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", lambda _sid: SimpleNamespace(id="cs_test_order", payment_status="unpaid"))
    response = client.get("/api/v1/checkout/verify", query_string={"session_id": "cs_test_order"})
    assert response.json["data"]["order"]["confirmation"] == "failed"


def test_verify_rejects_invalid_and_missing_sessions(client, app, monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    missing = client.get("/api/v1/checkout/verify")
    assert missing.status_code == 400
    malformed = client.get("/api/v1/checkout/verify", query_string={"session_id": "not-a-session"})
    assert malformed.status_code == 400
    unknown = client.get("/api/v1/checkout/verify", query_string={"session_id": "cs_unknown_session"})
    assert unknown.status_code == 404
    assert "could not find an order" in unknown.json["error"]["message"]


def test_verify_enforces_ownership_and_duplicates_are_safe(client, app, monkeypatch):
    from types import SimpleNamespace
    import stripe
    from app.models import Order, User

    _product_id, order_id = _create_checkout_order(app)
    with app.app_context():
        customer = User(email="buyer@example.com", name="Buyer", role="customer")
        customer.set_password("Long-enough-Password7!")
        db.session.add(customer)
        order = db.session.get(Order, order_id)
        order.user_id = customer.id
        order.status = "paid"
        db.session.commit()
        token = client.post("/api/v1/auth/login", json={"email": "buyer@example.com", "password": "Long-enough-Password7!"}).json["data"]["access_token"]
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", lambda _sid: SimpleNamespace(id="cs_test_order", payment_status="paid"))
    first = client.get("/api/v1/checkout/verify", query_string={"session_id": "cs_test_order"},
                       headers={"Authorization": f"Bearer {token}"})
    assert first.status_code == 200
    assert first.json["data"]["order"]["confirmation"] == "successful"
    # Repeated confirmation requests stay safe and identical.
    second = client.get("/api/v1/checkout/verify", query_string={"session_id": "cs_test_order"},
                        headers={"Authorization": f"Bearer {token}"})
    assert second.status_code == 200
    assert second.json["data"] == first.json["data"]
    # Another account cannot view someone else's order.
    other = _customer_token(client, app, "intruder@example.com")
    forbidden = client.get("/api/v1/checkout/verify", query_string={"session_id": "cs_test_order"},
                           headers={"Authorization": f"Bearer {other}"})
    assert forbidden.status_code == 403


def test_checkout_rejects_invalid_product_and_out_of_stock(client, app, monkeypatch):
    from app.models import Category, Product

    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    monkeypatch.setenv("STRIPE_SUCCESS_URL", "https://store.example/order-confirmation")
    monkeypatch.setenv("STRIPE_CANCEL_URL", "https://store.example/cart")
    monkeypatch.setenv("STRIPE_ALLOWED_COUNTRIES", "US")
    missing = client.post("/api/v1/checkout/session", json={
        "idempotency_key": "missing-product-key", "email": "buyer@example.com",
        "items": [{"product_id": "not-in-catalog", "quantity": 1}],
    })
    assert missing.status_code == 409

    with app.app_context():
        product = Product.query.filter_by(slug="server-priced-item").first()
        if product is None:
            category = Category.query.filter_by(slug="out-of-stock-test").first()
            if category is None:
                category = Category(name="Out of stock test", slug="out-of-stock-test")
                db.session.add(category)
                db.session.flush()
            product = Product(sku="OUT-1", name="Out of stock", slug="out-of-stock", description="Test", price_cents=500, stock=0, category_id=category.id)
            db.session.add(product)
            db.session.commit()
        else:
            product.stock = 0
            db.session.commit()
        out_of_stock_slug = product.slug
    unavailable = client.post("/api/v1/checkout/session", json={
        "idempotency_key": "out-of-stock-key", "email": "buyer@example.com",
        "items": [{"product_id": out_of_stock_slug, "quantity": 1}],
    })
    assert unavailable.status_code == 409


def test_reconciliation_reports_paid_stripe_session_without_fulfilled_order(app, monkeypatch):
    from types import SimpleNamespace

    import stripe
    from app.models import Order
    from app.services.stripe_payments import reconcile_checkout_sessions

    _product_id, order_id = _create_checkout_order(app)
    stripe_session = SimpleNamespace(
        id="cs_test_order",
        currency="usd",
        amount_total=2000,
        payment_status="paid",
    )
    page = SimpleNamespace(data=[stripe_session], has_more=False)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    monkeypatch.setattr(stripe.checkout.Session, "list", lambda **_kwargs: page)

    with app.app_context():
        report = reconcile_checkout_sessions(since_hours=24, limit=10)
        assert report["checked_sessions"] == 1
        assert report["discrepancies"] == [
            {
                "type": "paid_session_not_fulfilled",
                "session_id": "cs_test_order",
                "order_number": db.session.get(Order, order_id).number,
                "local_status": "awaiting_payment",
            }
        ]


def _staff_token(client, app, role="admin"):
    with app.app_context():
        user = User.query.filter_by(email=f"{role}@example.com").first()
        if not user:
            user = User(email=f"{role}@example.com", name=role.title(), role=role)
            user.set_password("Long-enough-Password7!")
            db.session.add(user)
            db.session.commit()
    result = client.post("/api/v1/auth/login", json={"email": f"{role}@example.com", "password": "Long-enough-Password7!"})
    return result.json["data"]["access_token"]


def test_admin_dashboard_role_access_and_audit(client, app):
    assert client.get("/api/v1/admin/dashboard").status_code == 401
    manager = _staff_token(client, app, "manager")
    assert client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {manager}"}).status_code == 200
    assert client.get("/api/v1/admin/staff", headers={"Authorization": f"Bearer {manager}"}).status_code == 403

    admin = _staff_token(client, app)
    response = client.post("/api/v1/admin/categories", headers={"Authorization": f"Bearer {admin}"},
                           json={"name": "Care", "slug": "care"})
    assert response.status_code == 201
    audit = client.get("/api/v1/admin/audit", headers={"Authorization": f"Bearer {admin}"})
    assert audit.status_code == 200
    assert any(row["action"] == "category.create" for row in audit.json["data"])


def test_admin_product_validation_and_csv_export(client, app):
    token = _staff_token(client, app)
    headers = {"Authorization": f"Bearer {token}"}
    invalid = client.post("/api/v1/admin/products", headers=headers, json={"name": "Missing data"})
    assert invalid.status_code == 400
    with app.app_context():
        seed()
    response = client.get("/api/v1/admin/products?status=published", headers=headers)
    assert response.status_code == 200
    assert response.json["meta"]["total"] == 4
    csv_response = client.get("/api/v1/admin/orders/export.csv", headers=headers)
    assert csv_response.status_code == 200
    assert csv_response.mimetype == "text/csv"


def test_admin_discount_validation_and_review_moderation(client, app):
    from app.models import Review
    token = _staff_token(client, app)
    headers = {"Authorization": f"Bearer {token}"}
    response = client.post("/api/v1/admin/discounts", headers=headers,
                          json={"code": "SAVE", "percent_off": 10, "amount_off_cents": 200})
    assert response.status_code == 400
    product_id, order_id = _create_checkout_order(app)
    with app.app_context():
        customer = User(email="reviewer@example.com", name="Reviewer", role="customer")
        customer.set_password("Long-enough-Password7!")
        db.session.add(customer)
        db.session.flush()
        review = Review(user_id=customer.id, product_id=product_id, order_id=order_id,
                        rating=5, title="Helpful", body="A useful product")
        db.session.add(review)
        db.session.commit()
        review_id = review.id
    moderated = client.patch(f"/api/v1/admin/reviews/{review_id}", headers=headers,
                             json={"status": "approved", "medical_claim_flag": True})
    assert moderated.status_code == 200
    rows = client.get("/api/v1/admin/reviews", headers=headers).json["data"]
    assert any(row["id"] == review_id and row["medical_claim_flag"] for row in rows)


def test_verified_review_photo_stays_private_until_moderation(client, app, monkeypatch, tmp_path):
    import base64
    from io import BytesIO
    from app.models import Order

    monkeypatch.setenv("REVIEW_UPLOAD_DIR", str(tmp_path))
    product_id, order_id = _create_checkout_order(app)
    with app.app_context():
        order = db.session.get(Order, order_id)
        order.status = "paid"
        reviewer = User(email="buyer@example.com", name="Buyer")
        reviewer.set_password("Long-enough-Password7!")
        db.session.add(reviewer)
        db.session.commit()
        order_id_value = order.id
    customer_token = client.post("/api/v1/auth/login", json={
        "email": "buyer@example.com", "password": "Long-enough-Password7!",
    }).json["data"]["access_token"]
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p7sAAAAASUVORK5CYII=")
    created = client.post("/api/v1/reviews", headers={"Authorization": f"Bearer {customer_token}"}, data={
        "product_id": str(product_id), "order_id": str(order_id_value), "rating": "5",
        "title": "Package photo", "body": "The package arrived as expected.",
        "photo": (BytesIO(png), "package.png"),
    }, content_type="multipart/form-data")
    assert created.status_code == 201
    review_id = created.json["data"]["id"]
    assert client.get(f"/api/v1/reviews/photos/{review_id}").status_code == 404
    admin_token = _staff_token(client, app)
    moderated = client.patch(f"/api/v1/admin/reviews/{review_id}",
                             headers={"Authorization": f"Bearer {admin_token}"}, json={"status": "approved"})
    assert moderated.status_code == 200
    photo = client.get(f"/api/v1/reviews/photos/{review_id}")
    assert photo.status_code == 200
    assert photo.mimetype == "image/png"
    assert photo.data == png


def test_reviews_require_paid_order_and_hold_claims_and_profanity(client, app):
    from app.models import Order

    product_id, order_id = _create_checkout_order(app)
    with app.app_context():
        reviewer = User(email="buyer@example.com", name="Buyer")
        reviewer.set_password("Long-enough-Password7!")
        db.session.add(reviewer)
        db.session.commit()
    token = client.post("/api/v1/auth/login", json={
        "email": "buyer@example.com", "password": "Long-enough-Password7!",
    }).json["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    payload = {"product_id": product_id, "order_id": order_id, "rating": 5,
               "title": "My experience", "body": "A personal note about the package."}
    assert client.post("/api/v1/reviews", headers=headers, json=payload).status_code == 403
    assert client.post("/api/v1/reviews", headers=headers, json={**payload, "body": "This cured diabetes."}).status_code == 403
    with app.app_context():
        db.session.get(Order, order_id).status = "paid"
        db.session.commit()
    profane = client.post("/api/v1/reviews", headers=headers, json={**payload, "body": "This is shit."})
    assert profane.status_code == 400
    claim = client.post("/api/v1/reviews", headers=headers, json={**payload, "body": "This cured diabetes."})
    assert claim.status_code == 201
    assert claim.json["data"]["medical_claim_flag"] is True
    assert client.post("/api/v1/reviews", headers=headers, json=payload).status_code == 409
    admin_token = _staff_token(client, app)
    approve = client.patch(f"/api/v1/admin/reviews/{claim.json['data']['id']}",
                           headers={"Authorization": f"Bearer {admin_token}"}, json={"status": "approved"})
    assert approve.status_code == 409


def test_password_reset_is_generic_single_use_and_revokes_refresh(client, app, monkeypatch):
    from urllib.parse import parse_qs, unquote, urlparse
    from app.models import SiteSetting

    password = "Long-enough-Password7!"
    registered = client.post("/api/v1/auth/register", json={"name": "Reset User", "email": "reset@example.com", "password": password})
    assert registered.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": "reset@example.com", "password": password})
    old_refresh = login.json["data"]["refresh_token"]

    existing = client.post("/api/v1/auth/password-reset", json={"email": "reset@example.com"})
    missing = client.post("/api/v1/auth/password-reset", json={"email": "nobody@example.com"})
    assert existing.status_code == missing.status_code == 200
    assert existing.json == missing.json

    delivered = []
    monkeypatch.setattr("app.services.email.send_via_provider", lambda to, subject, body, key: delivered.append((subject, body)))
    with app.app_context():
        from app.services.email import deliver_outbox
        deliver_outbox()
        user = User.query.filter_by(email="reset@example.com").first()
        assert SiteSetting.query.filter_by(key=f"password-reset:{user.id}").first()
    reset_message = next(body for subject, body in delivered if subject.startswith("Reset your HealthBridge password"))
    token_url = re.search(r'href="([^"]*reset-password\?token=[^"]+)"', reset_message).group(1)
    reset_token = parse_qs(urlparse(unquote(token_url)).query)["token"][0]
    updated = client.post("/api/v1/auth/password-reset/confirm", json={"token": reset_token, "password": "New-strong-Password9!"})
    assert updated.status_code == 200
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": reset_token, "password": "Again-strong-Password8!"}).status_code == 400
    assert client.post("/api/v1/auth/refresh", headers={"Authorization": f"Bearer {old_refresh}"}).status_code == 401


def test_newsletter_requires_double_opt_in_and_supports_unsubscribe(client, app, monkeypatch):
    from urllib.parse import parse_qs, unquote, urlparse
    from app.models import SiteSetting
    monkeypatch.setenv("NEWSLETTER_DOUBLE_OPT_IN", "true")
    response = client.post("/api/v1/marketing/newsletter", json={"email": "news@example.com", "consent": True})
    assert response.status_code == 202
    with app.app_context():
        setting = SiteSetting.query.filter(SiteSetting.key.like("newsletter:%")).first()
        assert setting.value["status"] == "pending"
        queued = SiteSetting.query.filter(SiteSetting.key.like("email-outbox:%")).all()
        confirm_job = next(row for row in queued if (row.value or {}).get("template") == "newsletter_confirm")
        confirm_url = confirm_job.value["context"]["confirm_url"]
    confirm_token = parse_qs(urlparse(unquote(confirm_url)).query)["token"][0]
    assert client.post("/api/v1/marketing/newsletter/confirm", json={"token": confirm_token}).status_code == 200
    assert client.post("/api/v1/marketing/newsletter/confirm", json={"token": confirm_token}).status_code == 400
    with app.app_context():
        queued = SiteSetting.query.filter(SiteSetting.key.like("email-outbox:%")).all()
        welcome = next(row for row in queued if (row.value or {}).get("template") == "newsletter_welcome")
        preference_url = welcome.value["context"]["preferences_url"]
    preference_token = parse_qs(urlparse(unquote(preference_url)).query)["token"][0]
    unsub = client.post("/api/v1/marketing/unsubscribe", json={"token": preference_token})
    assert unsub.status_code == 200
    with app.app_context():
        setting = SiteSetting.query.filter(SiteSetting.key.like("newsletter:%")).first()
        assert setting.value["status"] == "unsubscribed"


def test_email_outbox_is_idempotent(client, app):
    from app.models import SiteSetting
    from app.services.email import queue_email
    with app.app_context():
        assert queue_email(to="once@example.com", template="welcome", context={}, idempotency_key="welcome-once")
        assert not queue_email(to="once@example.com", template="welcome", context={}, idempotency_key="welcome-once")
        assert SiteSetting.query.filter(SiteSetting.key.like("email-outbox:%")).count() == 1


def test_reorder_only_returns_owned_order_items(client, app):
    from app.models import Order
    product_id, order_id = _create_checkout_order(app, stock=3, quantity=2)
    with app.app_context():
        customer = User(email="buyer@example.com", name="Buyer", role="customer")
        customer.set_password("Long-enough-Password7!")
        db.session.add(customer)
        db.session.flush()
        order = db.session.get(Order, order_id)
        order.user_id = customer.id
        order.status = "paid"
        db.session.commit()
    login = client.post("/api/v1/auth/login", json={"email": "buyer@example.com", "password": "Long-enough-Password7!"})
    token = login.json["data"]["access_token"]
    own = client.post("/api/v1/orders/HB-TEST-ORDER/reorder", headers={"Authorization": f"Bearer {token}"})
    assert own.status_code == 200
    assert own.json["data"]["items"][0]["quantity"] == 2
    other = client.post("/api/v1/orders/not-owned/reorder", headers={"Authorization": f"Bearer {token}"})
    assert other.status_code == 404


def test_abandoned_cart_restore_is_single_use_and_uses_current_catalog(client, app):
    from app.models import Product, SiteSetting
    from app.services.lifecycle import digest
    with app.app_context():
        seed()
        product = Product.query.filter_by(is_published=True).first()
        slug = product.slug
    cart_token = "a-random-cart-recovery-token-value"
    captured = client.post("/api/v1/marketing/abandoned-cart", json={
        "email": "cart@example.com", "cart_token": cart_token, "consent": True,
        "items": [{"product_id": slug, "quantity": 2}],
    })
    assert captured.status_code == 202
    with app.app_context():
        setting = SiteSetting.query.filter_by(key=f"abandoned-cart:{digest(cart_token)}").first()
        value = dict(setting.value); value["status"] = "reminder_queued"; setting.value = value
        db.session.commit()
    restored = client.post("/api/v1/marketing/abandoned-cart/restore", json={"token": cart_token})
    assert restored.status_code == 200
    assert restored.json["data"]["items"][0]["quantity"] == 2
    assert client.post("/api/v1/marketing/abandoned-cart/restore", json={"token": cart_token}).status_code == 404
