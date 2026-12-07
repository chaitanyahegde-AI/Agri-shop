from datetime import date, timedelta
from flask import Blueprint, render_template, request, abort

from extensions import db
from models import Product, Category, Farmer, User, Review, ProductView, Order, OrderItem
from utils.auth import current_user
from utils.helpers import STATES

bp = Blueprint("public", __name__)


@bp.route("/")
def landing():
    from services import market_service, ai_service
    featured = Product.query.filter_by(status="ACTIVE").order_by(Product.created_at.desc()).limit(4).all()
    counts = dict(db.session.query(Category.name, db.func.count(Product.product_id)).join(Product)
                  .filter(Product.status == "ACTIVE").group_by(Category.name).all())
    from utils.helpers import crop_image, site_photo
    tiles = [(name, site_photo("cat_" + key) or crop_image(crop), counts.get(name, 0)) for name, key, crop in
             (("Vegetables", "vegetables", "Tomato"), ("Fruits", "fruits", "Mango"),
              ("Plantation Crops", "plantation", "Arecanut"), ("Flowers", "flowers", "Marigold"))]
    u = current_user()
    state = (u.farmer.state if u and u.role == "farmer" and u.farmer else None) or "Karnataka"
    return render_template("public/landing.html", featured=featured, facts=market_service.site_facts(),
                           models=ai_service.model_facts(), state=state, tiles=tiles,
                           overview=market_service.top_overview(state, limit=12))


@bp.route("/about")
def about():
    from services import market_service, ai_service
    return render_template("public/about.html", facts=market_service.site_facts(), models=ai_service.model_facts())


def filtered_products(args):
    q = Product.query.join(Farmer).join(User).filter(Product.status == "ACTIVE", Product.quantity > 0,
                                                     User.status == "active")
    if args.get("q"):
        like = f"%{args['q'].strip()}%"
        q = q.filter(db.or_(Product.name.ilike(like), Product.crop.ilike(like), Product.description.ilike(like)))
    if args.get("category"):
        q = q.join(Category).filter(Category.name == args["category"])
    if args.get("location"):
        q = q.filter(Product.state == args["location"])
    if args.get("quality"):
        q = q.filter(Product.quality == args["quality"])
    if args.get("farmer"):
        q = q.filter(Product.farmer_id == int(args["farmer"]))
    if args.get("max_price"):
        try:
            q = q.filter(Product.expected_price <= float(args["max_price"]) * 100)
        except ValueError:
            pass
    if args.get("fresh"):
        q = q.filter(Product.harvest_date >= date.today() - timedelta(days=int(args["fresh"])))
    sort = args.get("sort", "newest")
    q = q.order_by({"price_asc": Product.expected_price.asc(), "price_desc": Product.expected_price.desc(),
                    "fresh": Product.harvest_date.desc()}.get(sort, Product.created_at.desc()))
    return q


class _Page:
    """Minimal stand-in for a SQLAlchemy pagination object (used when sorting by distance in Python)."""
    def __init__(self, rows, page, per_page):
        self.total, self.page = len(rows), page
        self.pages = max(1, -(-len(rows) // per_page))
        self.items = rows[(page - 1) * per_page: page * per_page]


@bp.route("/marketplace")
def marketplace():
    from services.geo_service import person_point, road_km
    page = request.args.get("page", 1, type=int)
    u = current_user()
    me = person_point(u.customer) if u and u.role == "customer" else None
    q = filtered_products(request.args)
    if request.args.get("sort") == "near" and me:
        rows = [(road_km(me, person_point(p.farmer)), p) for p in q.all()]
        rows.sort(key=lambda kp: (kp[0] is None, kp[0] or 0))
        pag = _Page([p for _, p in rows], page, 12)
    else:
        pag = q.paginate(page=page, per_page=12, error_out=False)
    dist = {p.product_id: road_km(me, person_point(p.farmer)) for p in pag.items} if me else {}
    farmers = Farmer.query.join(User).filter(User.status == "active").all()
    return render_template("public/marketplace.html", products=pag.items, pag=pag, dist=dist, can_near=bool(me),
                           categories=Category.query.order_by(Category.name).all(), states=STATES,
                           farmers=farmers, args=request.args,
                           base_args={k: v for k, v in request.args.items() if k != "page" and v})


@bp.route("/product/<int:pid>")
def product_detail(pid):
    p = db.session.get(Product, pid) or abort(404)
    if p.status not in ("ACTIVE", "SOLD_OUT"):
        u = current_user()
        if not u or (u.role == "farmer" and u.farmer.farmer_id != p.farmer_id) or u.role == "customer":
            abort(404)
    u = current_user()
    can_review = False
    if u and u.role == "customer":
        db.session.add(ProductView(customer_id=u.customer.customer_id, product_id=pid))
        db.session.commit()
        can_review = db.session.query(OrderItem).join(Order).filter(
            Order.customer_id == u.customer.customer_id, OrderItem.product_id == pid,
            Order.status == "DELIVERED").first() is not None and not Review.query.filter_by(
            product_id=pid, customer_id=u.customer.customer_id).first()
    similar = Product.query.filter(Product.status == "ACTIVE", Product.category_id == p.category_id,
                                   Product.product_id != pid).limit(4).all()
    reviews = p.reviews.order_by(Review.created_at.desc()).all()
    km = None
    if u and u.role == "customer":
        from services.geo_service import person_point, road_km
        km = road_km(person_point(u.customer), person_point(p.farmer))
    return render_template("public/product_detail.html", p=p, similar=similar, reviews=reviews,
                           can_review=can_review, km=km)


@bp.route("/notifications")
def notifications():
    from flask import redirect, url_for
    from models import Notification
    u = current_user()
    if not u:
        return redirect(url_for("auth.login"))
    items = Notification.query.filter_by(user_id=u.user_id).order_by(Notification.created_at.desc()).limit(100).all()
    unread_ids = [n.notification_id for n in items if not n.is_read]
    Notification.query.filter(Notification.notification_id.in_(unread_ids)).update({"is_read": True},
                                                                                     synchronize_session=False)
    db.session.commit()
    return render_template("public/notifications.html", items=items, unread_ids=set(unread_ids))
