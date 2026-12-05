import json
from flask import Flask,jsonify
import click
from flask_cors import CORS
from flask_limiter.errors import RateLimitExceeded
from .config import Config
from .extensions import db,migrate,jwt,limiter
from .api import api
from .api.admin import admin_bp
from .api.lifecycle import lifecycle_bp

def create_app(config_class=Config):
    app=Flask(__name__)
    app.config.from_object(config_class)
    Config.validate(app)
    db.init_app(app)
    migrate.init_app(app,db)
    jwt.init_app(app)
    limiter.init_app(app)
    CORS(app,origins=app.config['CORS_ORIGINS'])
    app.register_blueprint(api)
    app.register_blueprint(admin_bp)
    app.register_blueprint(lifecycle_bp)
    @app.errorhandler(404)
    def not_found(_): return jsonify({'data':None,'meta':{},'error':{'message':'Resource not found.'}}),404
    @app.errorhandler(500)
    def server_error(_): db.session.rollback(); return jsonify({'data':None,'meta':{},'error':{'message':'An unexpected error occurred.'}}),500
    @app.errorhandler(RateLimitExceeded)
    def rate_limited(_): return jsonify({'data':None,'meta':{},'error':{'message':'Too many requests. Please try again later.'}}),429
    @jwt.unauthorized_loader
    def missing_token(_): return jsonify({'data':None,'meta':{},'error':{'message':'Authentication is required.'}}),401
    @jwt.invalid_token_loader
    def invalid_token(_): return jsonify({'data':None,'meta':{},'error':{'message':'The authentication token is invalid.'}}),401
    @jwt.expired_token_loader
    def expired_token(_header,_payload): return jsonify({'data':None,'meta':{},'error':{'message':'The authentication token has expired.'}}),401
    @app.after_request
    def security_headers(response):
        response.headers.setdefault('X-Content-Type-Options','nosniff')
        response.headers.setdefault('Referrer-Policy','strict-origin-when-cross-origin')
        response.headers.setdefault('X-Frame-Options','DENY')
        return response
    @app.cli.command('create-admin')
    @click.option('--email', prompt=True)
    @click.option('--name', prompt='Full name')
    @click.password_option(confirmation_prompt=True)
    def create_admin_command(email, name, password):
        """Provision the first administrator without a public signup route."""
        from .models import User
        normalized_email = email.strip().lower()
        if not normalized_email or '@' not in normalized_email or not name.strip() or len(password) < 12:
            raise click.ClickException('Enter a valid email and a password with at least 12 characters.')
        if User.query.filter_by(email=normalized_email).first():
            raise click.ClickException('That email address already has an account.')
        user = User(email=normalized_email, name=name.strip(), role='admin')
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f'Administrator account created for {normalized_email}.')

    @app.cli.command('seed')
    def seed_command():
        from .seed import seed
        seed(); print('HealthBridge seed data loaded.')
    @app.cli.command('deliver-email-outbox')
    @click.option('--limit', default=100, type=click.IntRange(1, 1000), show_default=True)
    def deliver_email_outbox_command(limit):
        """Deliver due customer lifecycle email jobs and retry transient failures."""
        from .services.email import deliver_outbox
        click.echo(json.dumps(deliver_outbox(limit), sort_keys=True))

    @app.cli.command('schedule-lifecycle-emails')
    def schedule_lifecycle_emails_command():
        """Queue due consented cart and eligible reorder reminders."""
        from .services.lifecycle import schedule_lifecycle_emails
        click.echo(json.dumps(schedule_lifecycle_emails(), sort_keys=True))

    @app.cli.command('reconcile-stripe')
    @click.option('--since-hours', default=168, type=click.IntRange(1, 8760), show_default=True)
    @click.option('--limit', 'session_limit', default=500, type=click.IntRange(1, 5000), show_default=True)
    def reconcile_stripe_command(since_hours, session_limit):
        """Compare recent Stripe Checkout Sessions with local orders (read-only)."""
        from .services.stripe_payments import reconcile_checkout_sessions
        try:
            result = reconcile_checkout_sessions(since_hours=since_hours, limit=session_limit)
        except Exception as exc:
            raise click.ClickException(str(exc)) from exc
        click.echo(json.dumps(result, indent=2, sort_keys=True))
    return app
