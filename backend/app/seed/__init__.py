from .data import CONDITIONS,PRODUCTS,ARTICLES
from ..extensions import db
from ..models import Category,Condition,Product,Article

def seed():
    for name,slug,desc in CONDITIONS:
        if not Condition.query.filter_by(slug=slug).first(): db.session.add(Condition(name=name,slug=slug,description=desc))
    categories={}
    for _,_,_,_,_,cat,_ in PRODUCTS:
        if cat not in categories:
            obj=Category.query.filter_by(name=cat).first() or Category(name=cat,slug=cat.lower().replace(' ','-'),description='Thoughtfully selected everyday wellness products.')
            db.session.add(obj); categories[cat]=obj
    db.session.flush()
    for sku,name,slug,desc,price,cat,img in PRODUCTS:
        if not Product.query.filter_by(sku=sku).first(): db.session.add(Product(sku=sku,name=name,slug=slug,description=desc,price_cents=price,category_id=categories[cat].id,image_url=img,stock=100))
    for title in ARTICLES:
        slug=title.lower().replace('&','and').replace(' ','-').replace(',','')
        if not Article.query.filter_by(slug=slug).first(): db.session.add(Article(title=title,slug=slug,summary='A practical, plain-language guide to everyday wellness.',body='This educational article offers general information to help you have more informed conversations about your everyday wellness. Individual needs vary. Talk to a qualified healthcare professional for advice about your situation.'))
    db.session.commit()
