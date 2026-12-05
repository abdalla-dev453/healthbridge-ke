"""Provider-swappable, database-backed email outbox with CLI/worker processing."""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import logging
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from string import Template
from typing import Any

from flask import current_app
from cryptography.fernet import Fernet, InvalidToken

from ..extensions import db
from ..models import EmailEvent, EmailTemplate, SiteSetting, User

logger = logging.getLogger(__name__)

DEFAULT_TEMPLATES: dict[str, tuple[str, str]] = {
    "welcome": ("Welcome to HealthBridge", "<p>Hello $name,</p><p>Thank you for creating a HealthBridge account. You can review your account and orders any time.</p><p>$welcome_discount</p><p>HealthBridge shares general educational information and does not provide medical advice. For questions about your health, speak with a qualified healthcare professional.</p><p><a href=\"$preferences_url\">Email preferences</a></p>"),
    "order_confirmation": ("Order $order_number confirmed", "<p>Thank you for your order, $name.</p><p>Order <strong>$order_number</strong> has been confirmed.</p><p>$items</p><p>Order total: $total</p><p>View your orders: <a href=\"$orders_url\">$orders_url</a></p><p><a href=\"$preferences_url\">Email preferences</a></p>"),
    "shipping_confirmation": ("Your HealthBridge order has shipped", "<p>Your order <strong>$order_number</strong> has shipped.</p><p>Carrier: $carrier<br>Tracking number: $tracking_number</p><p><a href=\"$tracking_url\">View tracking</a></p><p><a href=\"$preferences_url\">Email preferences</a></p>"),
    "password_reset": ("Reset your HealthBridge password", "<p>We received a request to reset your password.</p><p><a href=\"$reset_url\">Choose a new password</a>. This link expires in $expires_minutes minutes and can be used once.</p><p>If you did not request this, you can ignore this email.</p>"),
    "abandoned_cart": ("Your HealthBridge cart is saved", "<p>Hello,</p><p>You recently chose to receive a reminder about items in your cart.</p><p>$items</p><p><a href=\"$cart_url\">Return to your cart</a></p><p><a href=\"$unsubscribe_url\">Unsubscribe from these reminders</a></p>"),
    "reorder_reminder": ("Your previous HealthBridge order", "<p>Hello $name,</p><p>You can review the items in your previous order whenever it is convenient.</p><p>$items</p><p><a href=\"$reorder_url\">Review and reorder</a></p><p><a href=\"$unsubscribe_url\">Unsubscribe from reminders</a></p>"),
    "review_request": ("Share feedback about your order", "<p>Hello $name,</p><p>We hope your order arrived safely. If you would like, you can share feedback about your purchase.</p><p><a href=\"$review_url\">Review your order</a></p><p>This is a request for feedback, not medical advice. Please do not include sensitive health details in a public review.</p>"),
    "newsletter_confirm": ("Confirm your HealthBridge email subscription", "<p>Please confirm that you would like to receive HealthBridge news and store updates.</p><p><a href=\"$confirm_url\">Confirm subscription</a></p><p>If you did not request this, ignore this email.</p>"),
    "newsletter_welcome": ("You’re subscribed to HealthBridge updates", "<p>Your email subscription is confirmed.</p><p>You can <a href=\"$preferences_url\">manage your preferences</a> or unsubscribe at any time.</p>"),
    "newsletter_campaign": ("HealthBridge store updates", "<p>$message</p><p><a href=\"$preferences_url\">Manage email preferences or unsubscribe</a></p>"),
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def outbox_key(idempotency_key: str) -> str:
    digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
    return f"email-outbox:{digest}"


def _sensitive_fernet() -> Fernet:
    # Derive a stable encryption key from the per-environment Flask secret. Tokens
    # remain encrypted in the outbox while retaining normal queue retry behavior.
    import base64
    material = hashlib.sha256((current_app.config["SECRET_KEY"] + "|healthbridge-email-outbox").encode()).digest()
    return Fernet(base64.urlsafe_b64encode(material))


def queue_email(
    *, to: str, template: str, context: dict[str, Any], idempotency_key: str,
    user_id: int | None = None, run_after: datetime | None = None,
) -> bool:
    """Enqueue once; caller commits this with its related business transaction."""
    key = outbox_key(idempotency_key)
    if SiteSetting.query.filter_by(key=key).first():
        return False
    encrypted_context = _sensitive_fernet().encrypt(json.dumps(context).encode()).decode() if template == "password_reset" else None
    db.session.add(SiteSetting(key=key, value={
        "to": to.strip().lower(), "template": template,
        "context": {} if encrypted_context else context, "encrypted_context": encrypted_context,
        "status": "queued", "attempts": 0, "run_after": (run_after or utcnow()).isoformat(),
        "lease_until": None, "user_id": user_id,
    }))
    db.session.add(EmailEvent(user_id=user_id, email=to.strip().lower(), event="email.queued", metadata_json={"template": template, "job_key": key}))
    return True


def _template(key: str, context: dict[str, Any]) -> tuple[str, str]:
    row = EmailTemplate.query.filter_by(key=key).first()
    if row:
        subject_template, body_template = row.subject, row.body
    else:
        subject_template, body_template = DEFAULT_TEMPLATES.get(key, ("HealthBridge update", "<p>Hello,</p>"))
    safe_context = {name: html.escape(str(value), quote=True) for name, value in context.items()}
    safe_context.setdefault("name", "there")
    try:
        subject = Template(subject_template).safe_substitute(safe_context).replace("\r", " ").replace("\n", " ")
        return subject, Template(body_template).safe_substitute(safe_context)
    except (KeyError, ValueError):
        logger.exception("Email template rendering failed for %s", key)
        return "HealthBridge update", "<p>Hello,</p><p>Please sign in to your HealthBridge account for details.</p>"


def _json_request(url: str, headers: dict[str, str], payload: dict[str, Any]) -> None:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={**headers, "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as response:
        if response.status < 200 or response.status >= 300:
            raise RuntimeError(f"Email provider returned HTTP {response.status}")


def send_via_provider(to: str, subject: str, body_html: str, idempotency_key: str) -> None:
    provider = os.getenv("EMAIL_PROVIDER", "console").strip().lower()
    api_key = os.getenv("EMAIL_API_KEY", "").strip()
    from_email = os.getenv("EMAIL_FROM", "care@healthbridge.example").strip()
    if provider == "console":
        current_app.logger.info("Email outbox delivery to=%s subject=%s key=%s", to, subject, idempotency_key)
        current_app.logger.info("Local email body: %s", body_html)
        return
    if not api_key:
        raise RuntimeError("EMAIL_API_KEY is required for the selected provider")
    if provider == "resend":
        _json_request("https://api.resend.com/emails", {
            "Authorization": f"Bearer {api_key}", "Idempotency-Key": idempotency_key,
        }, {"from": from_email, "to": [to], "subject": subject, "html": body_html})
        return
    if provider == "sendgrid":
        _json_request("https://api.sendgrid.com/v3/mail/send", {
            "Authorization": f"Bearer {api_key}", "X-Message-Id": idempotency_key,
        }, {"personalizations": [{"to": [{"email": to}]}], "from": {"email": from_email},
            "subject": subject, "content": [{"type": "text/html", "value": body_html}]})
        return
    if provider == "mailgun":
        domain = os.getenv("MAILGUN_DOMAIN", "").strip()
        if not domain:
            raise RuntimeError("MAILGUN_DOMAIN is required for Mailgun")
        boundary = "----healthbridge" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:24]
        fields = {"from": from_email, "to": to, "subject": subject, "html": body_html, "h:Message-Id": f"<{idempotency_key}@{domain}>"}
        chunks = []
        for name, value in fields.items():
            chunks.extend([f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()])
        chunks.append(f"--{boundary}--\r\n".encode())
        credentials = base64.b64encode(f"api:{api_key}".encode()).decode()
        req = urllib.request.Request(f"https://api.mailgun.net/v3/{urllib.parse.quote(domain)}/messages", data=b"".join(chunks),
                                     headers={"Authorization": f"Basic {credentials}", "Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST")
        with urllib.request.urlopen(req, timeout=15) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Mailgun returned HTTP {response.status}")
        return
    raise RuntimeError("EMAIL_PROVIDER must be resend, sendgrid, mailgun, or console")


def _still_valid_for_delivery(template: str, context: dict[str, Any], user_id: int | None, to: str) -> bool:
    if template == "newsletter_confirm":
        from urllib.parse import parse_qs, urlparse
        from ..models import SiteSetting
        token = parse_qs(urlparse(context.get("confirm_url", "")).query).get("token", [""])[0]
        try:
            payload = _newsletter_signer().loads(token, max_age=48 * 60 * 60)
            key = f"newsletter:{hashlib.sha256(payload.get('email', '').lower().encode()).hexdigest()}"
            setting = SiteSetting.query.filter_by(key=key).first()
            expected = (setting.value or {}).get("confirmation_digest", "") if setting else ""
            return bool(expected and hmac.compare_digest(expected, hashlib.sha256(token.encode()).hexdigest()))
        except Exception:
            return False
    if template == "password_reset":
        from urllib.parse import parse_qs, urlparse
        from ..models import SiteSetting
        token = parse_qs(urlparse(context.get("reset_url", "")).query).get("token", [""])[0]
        try:
            user_part, raw = token.split(".", 1)
            setting = SiteSetting.query.filter_by(key=f"password-reset:{int(user_part)}").first()
            value = setting.value if setting else {}
            return bool(value and hmac.compare_digest(hashlib.sha256(raw.encode()).hexdigest(), value.get("digest", "")))
        except (ValueError, TypeError):
            return False
    if template in {"newsletter_campaign", "reorder_reminder"}:
        from ..models import SiteSetting, User
        user = db.session.get(User, user_id) if user_id else None
        if user_id and (not user or not user.is_active or not user.marketing_opt_in):
            return False
        subscription = SiteSetting.query.filter_by(key=f"newsletter:{hashlib.sha256(to.lower().encode()).hexdigest()}").first()
        return bool(subscription and (subscription.value or {}).get("status") == "active")
    if template == "abandoned_cart":
        from ..models import SiteSetting
        return any((row.value or {}).get("email", "").lower() == to.lower()
                   and (row.value or {}).get("consent") is True
                   and (row.value or {}).get("status") == "reminder_queued"
                   for row in SiteSetting.query.filter(SiteSetting.key.like("abandoned-cart:%")).all())
    return True


def _newsletter_signer():
    from itsdangerous import URLSafeTimedSerializer
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="healthbridge-newsletter-confirm-v1")


def deliver_outbox(limit: int = 100) -> dict[str, int]:
    now = utcnow()
    rows = SiteSetting.query.filter(SiteSetting.key.like("email-outbox:%")).order_by(SiteSetting.created_at).limit(min(max(limit, 1), 1000)).all()
    result = {"sent": 0, "retried": 0, "skipped": 0}
    for row in rows:
        value = dict(row.value or {})
        status = value.get("status")
        if status == "sent":
            result["skipped"] += 1
            continue
        due = datetime.fromisoformat(value.get("run_after", now.isoformat()))
        if due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        lease = value.get("lease_until")
        if status == "sending" and lease:
            lease_at = datetime.fromisoformat(lease)
            if lease_at.tzinfo is None: lease_at = lease_at.replace(tzinfo=timezone.utc)
            if lease_at > now:
                result["skipped"] += 1
                continue
        if due > now:
            result["skipped"] += 1
            continue
        row = SiteSetting.query.filter_by(id=row.id).with_for_update().first()
        value = dict(row.value or {})
        if value.get("status") == "sent":
            db.session.rollback(); result["skipped"] += 1; continue
        locked_due = datetime.fromisoformat(value.get("run_after", now.isoformat()))
        if locked_due.tzinfo is None: locked_due = locked_due.replace(tzinfo=timezone.utc)
        locked_lease = value.get("lease_until")
        if value.get("status") == "sending" and locked_lease:
            locked_lease_at = datetime.fromisoformat(locked_lease)
            if locked_lease_at.tzinfo is None: locked_lease_at = locked_lease_at.replace(tzinfo=timezone.utc)
            if locked_lease_at > now:
                db.session.rollback(); result["skipped"] += 1; continue
        if locked_due > now:
            db.session.rollback(); result["skipped"] += 1; continue
        value.update({"status": "sending", "lease_until": (now + timedelta(minutes=5)).isoformat()})
        row.value = value
        db.session.commit()
        try:
            context = value.get("context", {})
            if value.get("encrypted_context"):
                context = json.loads(_sensitive_fernet().decrypt(value["encrypted_context"].encode()))
            if not _still_valid_for_delivery(value["template"], context, value.get("user_id"), value["to"]):
                value.update({"status": "cancelled", "lease_until": None})
                result["skipped"] += 1
                row.value = value
                db.session.commit()
                continue
            subject, body = _template(value["template"], context)
            send_via_provider(value["to"], subject, body, row.key.removeprefix("email-outbox:"))
            value.update({"status": "sent", "sent_at": utcnow().isoformat(), "lease_until": None})
            result["sent"] += 1
            if value.get("user_id"):
                db.session.add(EmailEvent(user_id=value["user_id"], email=value["to"], event="email.sent", metadata_json={"template": value["template"]}))
        except Exception:
            attempts = int(value.get("attempts", 0)) + 1
            delay = min(60 * (2 ** min(attempts, 10)), 86400)
            value.update({"status": "queued", "attempts": attempts,
                          "run_after": (utcnow() + timedelta(seconds=delay)).isoformat(), "lease_until": None,
                          "last_error": "Provider delivery failed"})
            result["retried"] += 1
            logger.exception("Email delivery failed for outbox job %s", row.key)
        row.value = value
        db.session.commit()
    return result
