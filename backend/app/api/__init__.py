from datetime import datetime, timezone
import os
import re
import secrets
from pathlib import Path
from flask import Blueprint,jsonify,request,send_file,current_app
from flask_jwt_extended import create_access_token,create_refresh_token,jwt_required,get_jwt_identity,get_jwt,verify_jwt_in_request
from ..extensions import limiter
from sqlalchemy import or_
from ..extensions import db
from ..models import User,Product,Category,Condition,Order,OrderItem,Payment,QuizSubmission,Article,PolicyContent,Referral,SiteSetting,Review
api=Blueprint('api',__name__,url_prefix='/api/v1')
def ok(data=None,meta=None,status=200): return jsonify({'data':data,'meta':meta or {},'error':None}),status
def error(message,status): return jsonify({'data':None,'meta':{},'error':{'message':message}}),status
@api.get('/health')
def health(): return ok({'status':'healthy'})
@api.post('/auth/register')
@limiter.limit('5 per minute')
def register():
    d=request.get_json(silent=True) or {}; email=(d.get('email') or '').strip().lower(); password=d.get('password',''); name=(d.get('name') or '').strip()
    from ..services.lifecycle import is_strong_password, queue_welcome
    if not email or '@' not in email or not is_strong_password(password) or not name: return error('Provide a name, valid email, and password of at least 12 characters using at least three character types.',400)
    if User.query.filter_by(email=email).first(): return error('An account with that email already exists.',409)
    user=User(email=email,name=name,marketing_opt_in=False); user.set_password(password); db.session.add(user); db.session.flush()
    queue_welcome(user)
    referral_code=(d.get('referral_code') or '').strip()
    referral=Referral.query.filter_by(code=referral_code).first() if referral_code else None
    if referral and referral.referrer_id != user.id:
        key=f"referral-use:{referral.code}:{__import__('hashlib').sha256(email.encode()).hexdigest()[:24]}"
        if not SiteSetting.query.filter_by(key=key).first(): db.session.add(SiteSetting(key=key,value={'email':email,'joined_at':datetime.now(timezone.utc).isoformat()}))
    db.session.commit(); return ok({'id':user.id,'email':user.email,'name':user.name},status=201)
@api.post('/auth/login')
@limiter.limit('10 per minute')
def login():
    d=request.get_json(silent=True) or {}; user=User.query.filter_by(email=(d.get('email') or '').lower()).first()
    if not user or not user.is_active or not user.check_password(d.get('password','')): return error('Email or password is incorrect.',401)
    from ..services.lifecycle import token_version
    ident=str(user.id); version=token_version(user.id)
    return ok({'access_token':create_access_token(identity=ident),'refresh_token':create_refresh_token(identity=ident,additional_claims={'auth_version':version}),'user':{'id':user.id,'email':user.email,'name':user.name,'role':user.role}})
@api.post('/auth/refresh')
@jwt_required(refresh=True)
def refresh_token():
    user_id=int(get_jwt_identity()); user=User.query.get_or_404(user_id)
    from ..services.lifecycle import token_version
    version=token_version(user.id)
    if get_jwt().get('auth_version') != version: return error('This refresh token is no longer valid. Sign in again.',401)
    return ok({'access_token':create_access_token(identity=str(user.id))})

@api.get('/auth/me')
@jwt_required()
def me():
    ident=int(get_jwt_identity()); user=User.query.get_or_404(ident); return ok({'id':user.id,'email':user.email,'name':user.name,'role':user.role})
@api.get('/products')
def products():
    q=Product.query.filter_by(is_published=True); term=request.args.get('q','').strip(); category=request.args.get('category'); condition=request.args.get('condition')
    if term: q=q.filter(or_(Product.name.ilike(f'%{term}%'),Product.description.ilike(f'%{term}%')))
    if category: q=q.join(Category).filter(Category.slug==category)
    if condition: q=q.join(Product.conditions).filter(Condition.slug==condition)
    page=max(1,request.args.get('page',1,type=int)); per=min(50,max(1,request.args.get('per_page',12,type=int))); total=q.count()
    sort=request.args.get('sort','name')
    ordering={'name':Product.name,'price_asc':Product.price_cents,'price_desc':Product.price_cents.desc()}.get(sort)
    if ordering is None: return error('Unsupported product sort order.',400)
    items=q.order_by(ordering,Product.name).offset((page-1)*per).limit(per).all()
    return ok([p.public() for p in items],{'page':page,'per_page':per,'total':total,'pages':(total+per-1)//per})
@api.get('/products/<slug>')
def product(slug):
    p=Product.query.filter_by(slug=slug,is_published=True).first_or_404(); return ok(p.public())
@api.get('/categories')
def categories(): return ok([{'id':c.slug,'name':c.name,'description':c.description} for c in Category.query.order_by(Category.name).all()])
@api.get('/conditions')
def conditions(): return ok([{'id':c.slug,'name':c.name,'description':c.description} for c in Condition.query.order_by(Condition.name).all()])
@api.post('/quiz')
def quiz():
    d=request.get_json(silent=True) or {}; answers=d.get('answers');
    if not isinstance(answers,dict) or not answers: return error('Quiz answers are required.',400)
    row=QuizSubmission(answers=answers,email=d.get('email')); db.session.add(row); db.session.commit(); return ok({'id':row.id,'message':'Your preferences are saved.'},status=201)
@api.get('/content/articles')
def articles(): return ok([{'title':a.title,'slug':a.slug,'summary':a.summary,'author':a.author,'reviewed_by':a.reviewed_by,'reading_minutes':a.reading_minutes} for a in Article.query.filter_by(published=True).order_by(Article.created_at.desc()).all()])
@api.get('/content/articles/<slug>')
def article(slug):
    a=Article.query.filter_by(slug=slug,published=True).first_or_404(); return ok({'title':a.title,'slug':a.slug,'summary':a.summary,'body':a.body,'author':a.author,'reviewed_by':a.reviewed_by,'reading_minutes':a.reading_minutes})
@api.get('/content/policies')
def policies(): return ok([{'title':p.title,'slug':p.slug,'body':p.body,'published':p.published,'reviewed_by':p.reviewed_by,'updated_at':p.updated_at.isoformat()} for p in PolicyContent.query.order_by(PolicyContent.title).all()])
@api.get('/content/policies/<slug>')
def policy(slug):
    page=PolicyContent.query.filter_by(slug=slug).first_or_404()
    return ok({'title':page.title,'slug':page.slug,'body':page.body,'published':page.published,'reviewed_by':page.reviewed_by,'updated_at':page.updated_at.isoformat()})
from flask import current_app
import stripe
from ..services.stripe_payments import (
    CheckoutInputError,
    WebhookRetryError,
    create_checkout_session,
    process_stripe_event,
    shipping_configured,
    verify_checkout_session,
)


@api.get('/store-config')
def store_config():
    """Public, non-secret checkout configuration flags for storefront copy."""
    return ok({
        'shipping_configured': shipping_configured(),
        # Tax is never calculated automatically in the current implementation.
        'tax_calculated': False,
        'tax_note': 'Taxes are not calculated automatically. Applicable taxes are confirmed by the store team before any charge.',
    })


@api.post('/checkout/session')
@limiter.limit('10 per minute')
def checkout_session():
    try:
        verify_jwt_in_request(optional=True)
        identity = get_jwt_identity()
        result = create_checkout_session(request.get_json(silent=True), user_id=int(identity) if identity else None)
        return ok(result, status=201)
    except CheckoutInputError as exc:
        return error(str(exc), exc.status_code)
    except Exception:
        current_app.logger.exception('Checkout session creation failed')
        return error('Secure checkout is temporarily unavailable. Please try again.', 502)


@api.get('/checkout/verify')
@limiter.limit('30 per minute')
def checkout_verify():
    """Server-verified post-checkout state. The redirect alone proves nothing."""
    try:
        verify_jwt_in_request(optional=True)
        identity = get_jwt_identity()
        result = verify_checkout_session(
            request.args.get('session_id'),
            user_id=int(identity) if identity else None,
        )
        return ok(result)
    except CheckoutInputError as exc:
        return error(str(exc), exc.status_code)
    except Exception:
        current_app.logger.exception('Checkout verification failed')
        return error('Order verification is temporarily unavailable. Please try again.', 502)


@api.post('/webhooks/stripe')
@limiter.exempt
def stripe_webhook():
    secret = os.getenv('STRIPE_WEBHOOK_SECRET', '').strip()
    signature = request.headers.get('Stripe-Signature', '')
    if not secret:
        current_app.logger.error('Stripe webhook signing secret is not configured')
        return error('Webhook processing is not configured.', 503)
    try:
        event = stripe.Webhook.construct_event(request.get_data(cache=False), signature, secret)
    except (ValueError, stripe.error.SignatureVerificationError):
        return error('Invalid Stripe webhook signature or payload.', 400)
    try:
        result = process_stripe_event(event)
        return ok(result)
    except WebhookRetryError:
        current_app.logger.exception('Stripe event requires retryable reconciliation')
        return error('Stripe event could not be matched to local payment state.', 503)
    except Exception:
        current_app.logger.exception('Stripe webhook processing failed')
        return error('Stripe webhook processing failed.', 500)


from functools import wraps
from ..models import Review,WishlistItem,Address,AuditLog,Shipment

def admin_required(fn):
    @wraps(fn)
    @jwt_required()
    def wrapped(*args,**kwargs):
        identity=get_jwt_identity()
        user=User.query.get(int(identity)) if identity else None
        if not user or user.role!='admin': return error('Administrator access is required.',403)
        return fn(*args,**kwargs)
    return wrapped
@api.get('/users/profile')
@jwt_required()
def profile():
    ident=int(get_jwt_identity()); u=User.query.get_or_404(ident); return ok({'id':u.id,'name':u.name,'email':u.email,'marketing_opt_in':u.marketing_opt_in})
@api.patch('/users/profile')
@jwt_required()
def update_profile():
    ident=int(get_jwt_identity()); u=User.query.get_or_404(ident); d=request.get_json(silent=True) or {}
    if 'name' in d and isinstance(d['name'],str) and d['name'].strip(): u.name=d['name'].strip()
    if 'marketing_opt_in' in d:
        if not isinstance(d['marketing_opt_in'],bool): return error('marketing_opt_in must be a boolean.',400)
        if d['marketing_opt_in']:
            from ..services.lifecycle import newsletter_signup
            status,_=newsletter_signup(u.email)
            if status == 'confirmation_required': return ok({'marketing_opt_in':False,'message':'Check your inbox to confirm your subscription.'},202)
            u.marketing_opt_in=True
        else:
            from ..services.lifecycle import preference_token,update_email_preferences
            update_email_preferences(preference_token(user_id=u.id,email=u.email,kind='user'),{'marketing_opt_in':False})
            return ok({'name':u.name,'email':u.email,'marketing_opt_in':False})
    db.session.commit(); return ok({'name':u.name,'email':u.email,'marketing_opt_in':u.marketing_opt_in})
@api.get('/users/addresses')
@jwt_required()
def addresses():
    ident=int(get_jwt_identity()); return ok([address_data(a) for a in Address.query.filter_by(user_id=ident).order_by(Address.is_default.desc(),Address.id).all()])

def address_data(address):
    return {'id':address.id,'name':address.name,'line1':address.line1,'line2':address.line2,'city':address.city,'region':address.region,'postal_code':address.postal_code,'country':address.country,'is_default':address.is_default}

def validate_address_data(data):
    fields={'name':100,'line1':200,'line2':200,'city':100,'region':100,'postal_code':32}
    for key in ('line1','city','country'):
        if not isinstance(data.get(key),str) or not data[key].strip(): return None
    if any(key in data and data[key] is not None and (not isinstance(data[key],str) or len(data[key].strip())>limit) for key,limit in fields.items()): return None
    country=data['country'].strip().upper()
    if len(country)!=2 or not country.isalpha(): return None
    if 'is_default' in data and not isinstance(data['is_default'],bool): return None
    return {key:(data.get(key) or '').strip() for key in fields} | {'country':country,'is_default':data.get('is_default',False)}

def make_default_address(user_id, address_id=None):
    Address.query.filter_by(user_id=user_id).update({'is_default':False})
    if address_id:
        Address.query.filter_by(id=address_id,user_id=user_id).update({'is_default':True})
@api.post('/users/addresses')
@jwt_required()
def add_address():
    d=validate_address_data(request.get_json(silent=True) or {})
    if d is None: return error('Enter a valid recipient, street address, city, and two-letter country code.',400)
    ident=int(get_jwt_identity()); a=Address(user_id=ident,**d); db.session.add(a); db.session.flush()
    if a.is_default: make_default_address(ident,a.id)
    elif not Address.query.filter_by(user_id=ident,is_default=True).first(): a.is_default=True
    db.session.commit(); return ok(address_data(a),status=201)

@api.patch('/users/addresses/<int:address_id>')
@jwt_required()
def update_address(address_id):
    ident=int(get_jwt_identity()); a=Address.query.filter_by(id=address_id,user_id=ident).first()
    if not a: return error('Address not found.',404)
    data=request.get_json(silent=True) or {}; validated=validate_address_data({**address_data(a),**data})
    if validated is None: return error('Enter a valid recipient, street address, city, and two-letter country code.',400)
    for key,value in validated.items(): setattr(a,key,value)
    if a.is_default: make_default_address(ident,a.id)
    db.session.commit(); return ok(address_data(a))

@api.delete('/users/addresses/<int:address_id>')
@jwt_required()
def delete_address(address_id):
    ident=int(get_jwt_identity()); a=Address.query.filter_by(id=address_id,user_id=ident).first()
    if not a: return error('Address not found.',404)
    was_default=a.is_default; db.session.delete(a); db.session.flush()
    if was_default:
        replacement=Address.query.filter_by(user_id=ident).order_by(Address.id).first()
        if replacement: replacement.is_default=True
    db.session.commit(); return ok({'deleted':True})
@api.post('/orders/track')
@limiter.limit('5 per minute')
def track_order():
    d=request.get_json(silent=True) or {}; number=(d.get('number') or '').strip(); email=(d.get('email') or '').strip().lower()
    if not number or not email: return error('Order number and checkout email are required.',400)
    order=Order.query.filter_by(number=number).first()
    if not order or order.email.lower()!=email: return error('No order matches those details.',404)
    shipment=Shipment.query.filter_by(order_id=order.id).order_by(Shipment.created_at.desc()).first()
    return ok({'number':order.number,'status':customer_order_status(order.status),'tracking_number':shipment.tracking_number if shipment and shipment.tracking_number else None,'carrier':shipment.carrier if shipment and shipment.carrier else None,'tracking_url':shipment.tracking_url if shipment and shipment.tracking_url else None})

def customer_order_status(status):
    return {'pending':'pending_payment','checkout_creating':'pending_payment','awaiting_payment':'pending_payment','checkout_failed':'payment_failed','inventory_review':'paid','partially_refunded':'refunded'}.get(status,status)

def customer_order_data(order):
    shipment=Shipment.query.filter_by(order_id=order.id).order_by(Shipment.created_at.desc()).first()
    payment=Payment.query.filter_by(order_id=order.id).first()
    return {
        'id':order.id,'number':order.number,'status':customer_order_status(order.status),
        'payment_status':payment.status if payment else 'pending',
        'fulfillment_status':customer_order_status(order.status),
        'currency':order.currency,'created_at':order.created_at.isoformat(),
        'subtotal_cents':order.subtotal_cents,'discount_cents':order.discount_cents,
        'tax_cents':order.tax_cents,'shipping_cents':order.shipping_cents,
        'total_cents':order.total_cents,'shipping_address':order.shipping_address,
        'tracking_number':shipment.tracking_number if shipment and shipment.tracking_number else None,
        'carrier':shipment.carrier if shipment and shipment.carrier else None,
        'tracking_url':shipment.tracking_url if shipment and shipment.tracking_url else None,
        'support_email':os.getenv('SUPPORT_EMAIL','').strip() or None,
        'items':[{'product_id':item.product_id,'name':item.product_name,'quantity':item.quantity,'unit_price_cents':item.unit_price_cents} for item in order.items],
    }

@api.get('/orders/<string:number>')
@jwt_required()
def order_detail(number):
    ident=int(get_jwt_identity()); user=User.query.get_or_404(ident)
    order=Order.query.filter_by(number=number).filter(or_(Order.user_id==ident,Order.email==user.email)).first()
    if not order: return error('Order not found.',404)
    return ok(customer_order_data(order))

@api.post('/orders/lookup')
@limiter.limit('5 per minute')
def guest_order_lookup():
    data=request.get_json(silent=True) or {}; number=(data.get('number') or '').strip(); email=(data.get('email') or '').strip().lower()
    if not number or not email: return error('Enter the order number and checkout email.',400)
    order=Order.query.filter_by(number=number).first()
    if not order or order.email.casefold()!=email.casefold(): return error('No order matches those details.',404)
    return ok(customer_order_data(order))
@api.get('/orders')
@jwt_required()
def user_orders():
    ident=int(get_jwt_identity()); user=User.query.get_or_404(ident)
    rows=Order.query.filter(or_(Order.user_id==ident,Order.email==user.email)).order_by(Order.created_at.desc()).all()
    return ok([{'id':o.id,'number':o.number,'status':customer_order_status(o.status),'total':o.total_cents/100,'currency':o.currency,'created_at':o.created_at.isoformat(),
                'items':[{'name':i.product_name,'product_id':i.product_id,'quantity':i.quantity,'unit_price_cents':i.unit_price_cents} for i in o.items]} for o in rows])
@api.get('/wishlist')
@jwt_required()
def wishlist():
    ident=int(get_jwt_identity()); return ok([r.product.public() for r in WishlistItem.query.filter_by(user_id=ident).all() if r.product])
@api.post('/wishlist/<slug>')
@jwt_required()
def wishlist_add(slug):
    ident=int(get_jwt_identity()); p=Product.query.filter_by(slug=slug).first_or_404()
    if not WishlistItem.query.filter_by(user_id=ident,product_id=p.id).first(): db.session.add(WishlistItem(user_id=ident,product_id=p.id)); db.session.commit()
    return ok({'saved':True},status=201)
@api.delete('/wishlist/<slug>')
@jwt_required()
def wishlist_remove(slug):
    ident=int(get_jwt_identity()); p=Product.query.filter_by(slug=slug).first_or_404(); WishlistItem.query.filter_by(user_id=ident,product_id=p.id).delete(); db.session.commit(); return ok({'saved':False})
@api.post('/reviews')
@jwt_required()
def submit_review():
    ident=int(get_jwt_identity())
    is_upload=request.mimetype == 'multipart/form-data'
    d=request.form if is_upload else (request.get_json(silent=True) or {})
    product_value=d.get('product_id')
    try:
        product_id=int(product_value)
    except (TypeError,ValueError):
        product_id=None
    p=db.session.get(Product,product_id) if product_id is not None else Product.query.filter_by(slug=product_value).first()
    body=d.get('body'); title=d.get('title','')
    try:
        rating=int(d.get('rating')) if is_upload else d.get('rating')
        order_id=int(d.get('order_id')) if is_upload else d.get('order_id')
    except (TypeError,ValueError):
        return error('A valid product, completed order, rating, and review are required.',400)
    if not p or not isinstance(rating,int) or isinstance(rating,bool) or rating<1 or rating>5 or not isinstance(order_id,int) or isinstance(order_id,bool) or not isinstance(body,str) or not body.strip() or len(body)>5000 or not isinstance(title,str) or len(title)>180: return error('A valid product, completed order, rating, and review are required.',400)
    photo=request.files.get('photo') if is_upload else None
    photo_bytes=None; photo_extension=None
    if photo and photo.filename:
        photo_bytes=photo.stream.read(2*1024*1024+1)
        if len(photo_bytes)>2*1024*1024: return error('Review photos must be 2 MB or smaller.',413)
        signatures=((b'\x89PNG\r\n\x1a\n','.png'),(b'\xff\xd8\xff','.jpg'))
        photo_extension=next((extension for signature,extension in signatures if photo_bytes.startswith(signature)),None)
        if photo_extension is None and len(photo_bytes)>=12 and photo_bytes[:4]==b'RIFF' and photo_bytes[8:12]==b'WEBP':
            photo_extension='.webp'
        if photo_extension is None: return error('Review photos must be a JPEG, PNG, or WebP image.',400)
    if re.search(r'\b(fuck|shit|bitch|cunt|asshole)\b',f'{title} {body}',re.I): return error('Please remove profanity before submitting your review.',400)
    medical_claim=bool(re.search(r'\b(cure[sd]?|treats?|prevents?|reverses?|heals?)\b.{0,100}\b(diabetes|hypertension|high blood pressure|arthritis|hemorrhoids?|disease|condition)\b|\b(diabetes|hypertension|high blood pressure|arthritis|hemorrhoids?)\b.{0,100}\b(cure[sd]?|treats?|prevents?|reverses?|heals?)\b',f'{title} {body}',re.I|re.S))
    user=db.session.get(User,ident)
    order=Order.query.filter(Order.id==order_id,Order.status.in_(['paid','processing','shipped','delivered']),or_(Order.user_id==ident,Order.email==user.email if user else '')).first()
    if not order or not any(i.product_id==p.id for i in order.items): return error('Reviews require a completed purchase of this product.',403)
    if Review.query.filter_by(user_id=ident,product_id=p.id,order_id=order.id).first(): return error('A review has already been submitted for this product and order.',409)
    r=Review(user_id=ident,product_id=p.id,order_id=order.id,rating=rating,title=title.strip(),body=body.strip(),status='pending',medical_claim_flag=medical_claim)
    photo_path=None
    if photo_bytes is not None:
        photo_dir=Path(os.getenv('REVIEW_UPLOAD_DIR') or (Path(current_app.instance_path)/'review-uploads'))
        photo_dir.mkdir(parents=True,exist_ok=True)
        r.photo_filename=f'{secrets.token_hex(24)}{photo_extension}'
        photo_path=photo_dir/r.photo_filename
        photo_path.write_bytes(photo_bytes)
    db.session.add(r)
    try: db.session.commit()
    except Exception:
        db.session.rollback()
        if photo_path:
            photo_path.unlink(missing_ok=True)
        return error('A review has already been submitted for this product and order.',409)
    return ok({'id':r.id,'status':'pending','medical_claim_flag':medical_claim,'photo_url':f'/reviews/photos/{r.id}' if r.photo_filename else None},status=201)
@api.get('/reviews/<slug>')
def product_reviews(slug):
    p=Product.query.filter_by(slug=slug).first_or_404(); rows=Review.query.filter_by(product_id=p.id,status='approved').order_by(Review.created_at.desc()).all(); return ok([{'rating':r.rating,'title':r.title,'body':r.body,'verified_purchase':True,'photo_url':f'/reviews/photos/{r.id}' if r.photo_filename else None} for r in rows],{'count':len(rows),'average':round(sum(r.rating for r in rows)/len(rows),1) if rows else None})

@api.get('/reviews/photos/<int:review_id>')
def review_photo(review_id):
    review=Review.query.filter_by(id=review_id,status='approved').first_or_404()
    if not review.photo_filename: return error('Review photo not found.',404)
    photo_dir=Path(os.getenv('REVIEW_UPLOAD_DIR') or (Path(current_app.instance_path)/'review-uploads')).resolve()
    photo_path=(photo_dir/review.photo_filename).resolve()
    if photo_path.parent != photo_dir or not photo_path.is_file(): return error('Review photo not found.',404)
    mime={'.jpg':'image/jpeg','.png':'image/png','.webp':'image/webp'}.get(photo_path.suffix)
    if not mime: return error('Review photo not found.',404)
    return send_file(photo_path,mimetype=mime,conditional=True,max_age=3600)
