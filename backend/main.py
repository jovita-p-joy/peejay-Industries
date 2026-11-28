import math, os, time
import jwt
from typing import Optional, List
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import cast, String, or_, and_, func
from sqlalchemy.orm import Session
from db import SessionLocal, Client, Product, Version, Attribute, now
from costing import compute_sheet
from security import check_password, validate_config, secret_key, is_production, LoginLimiter

validate_config()          # online (PEEJAY_ENV=production) this refuses to start with weak settings
LIMITER = LoginLimiter()   # 5 wrong passwords from one address = locked out for 5 minutes
API_VERSION = 1  # raised whenever the screens need something new from the backend
app = FastAPI(title="Peejay costing")


@app.get("/version")
def version():
    """No login needed. The screens use it to warn when the backend is older than they expect."""
    return {"version": API_VERSION}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


bearer = HTTPBearer(auto_error=False)  # gives the docs page its Authorize button


def admin(cred: Optional[HTTPAuthorizationCredentials] = Depends(bearer)):
    try:
        jwt.decode(cred.credentials if cred else "", secret_key(), algorithms=["HS256"])
    except Exception:
        raise HTTPException(401, "Please log in")


class Login(BaseModel):
    password: str


class ClientIn(BaseModel):
    name: str
    extra: dict = {}


class ProductIn(BaseModel):
    name: str
    template: str = "coil"
    extra: dict = {}


class ProductEdit(BaseModel):
    name: str
    extra: Optional[dict] = None   # left out = keep the existing details


class AttributeIn(BaseModel):
    name: str
    scope: str = "product"   # "product" or "client"


class AttrFilter(BaseModel):
    name: str            # attribute name, e.g. "colour"
    value: str = ""      # text that must appear in its value
    scope: str = "any"   # "client", "product" or "any"


class SearchIn(BaseModel):
    q: str = ""                          # "search anything"
    inside: bool = False                 # also look inside products and saved sheets
    clients: List[int] = []              # empty = all clients
    name: str = ""                       # product name
    attrs: List[AttrFilter] = []
    products_only: bool = False          # inside one client: always products, text matched on products only
    sort: str = "asc"                    # "asc" = A to Z, "desc" = Z to A
    limit: int = 60
    offset: int = 0


class VersionIn(BaseModel):
    label: str = ""
    data: dict


def _404():
    raise HTTPException(404, "Not found")


def _client(c):
    return {"id": c.id, "name": c.name, "extra": c.extra,
            "deleted_at": c.deleted_at.isoformat() if c.deleted_at else None}


def _product(p):
    return {"id": p.id, "client_id": p.client_id, "name": p.name, "template": p.template, "extra": p.extra,
            "source": p.source, "deleted_at": p.deleted_at.isoformat() if p.deleted_at else None}


def _who(request: Request):
    """The caller's address; behind the hosting platform's proxy it is in X-Forwarded-For."""
    fwd = request.headers.get("x-forwarded-for", "")
    if is_production() and fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.post("/login")
def login(body: Login, request: Request):
    who = _who(request)
    wait = LIMITER.locked_for(who)
    if wait:
        raise HTTPException(429, f"Too many wrong passwords. Try again in {math.ceil(wait / 60)} minute(s).")
    if not check_password(body.password):
        LIMITER.fail(who)
        raise HTTPException(401, "Wrong password")
    LIMITER.reset(who)
    return {"token": jwt.encode({"exp": time.time() + 12 * 3600}, secret_key(), algorithm="HS256")}


@app.post("/calculate", dependencies=[Depends(admin)])
def calculate(data: dict):
    """Live calculation while typing; nothing is saved."""
    return compute_sheet(data)


# ---------------------------------------------------------------- saved attributes (products)
def _attr_by_name(db, name, scope, skip_id=None):
    q = db.query(Attribute).filter(func.lower(Attribute.name) == name.strip().lower(), Attribute.scope == scope)
    if skip_id:
        q = q.filter(Attribute.id != skip_id)
    return q.first()


def _attr(a):
    return {"id": a.id, "name": a.name, "scope": a.scope}


def _check_attr(name, scope):
    if scope not in ("product", "client"):
        raise HTTPException(422, "Scope must be product or client")
    if not name.strip():
        raise HTTPException(422, "Attribute name is required")
    if scope == "client" and name.strip().lower() == "date":
        raise HTTPException(422, "Date is already part of every client")


@app.get("/attributes", dependencies=[Depends(admin)])
def list_attributes(scope: str = "", db: Session = Depends(get_db)):
    """scope=client or scope=product; leave out for both."""
    q = db.query(Attribute)
    if scope:
        q = q.filter(Attribute.scope == scope)
    return [_attr(a) for a in sorted(q.all(), key=lambda a: (a.scope, a.name.lower()))]


@app.post("/attributes", dependencies=[Depends(admin)])
def add_attribute(body: AttributeIn, db: Session = Depends(get_db)):
    """Saving a name that already exists (in that scope) just returns the existing one."""
    _check_attr(body.name, body.scope)
    a = _attr_by_name(db, body.name, body.scope)
    if not a:
        a = Attribute(name=body.name.strip(), scope=body.scope)
        db.add(a); db.commit()
    return _attr(a)


@app.put("/attributes/{aid}", dependencies=[Depends(admin)])
def rename_attribute(aid: int, body: AttributeIn, db: Session = Depends(get_db)):
    """Renames the attribute and every client or product detail that uses it."""
    a = db.get(Attribute, aid) or _404()
    _check_attr(body.name, a.scope)
    new = body.name.strip()
    if _attr_by_name(db, new, a.scope, skip_id=aid):
        raise HTTPException(409, "An attribute with that name already exists")
    old = a.name.lower()
    for row in db.query(Client if a.scope == "client" else Product).all():
        if any(k.lower() == old for k in (row.extra or {})):
            row.extra = {(new if k.lower() == old else k): v for k, v in row.extra.items()}
    a.name = new
    db.commit()
    return _attr(a)


@app.delete("/attributes/{aid}", dependencies=[Depends(admin)])
def delete_attribute(aid: int, db: Session = Depends(get_db)):
    """Removes it from the dropdown only; values already saved stay."""
    db.delete(db.get(Attribute, aid) or _404()); db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- clients
@app.get("/clients", dependencies=[Depends(admin)])
def list_clients(search: str = "", deleted: bool = False, db: Session = Depends(get_db)):
    """deleted=true lists the recycle bin."""
    q = db.query(Client).filter(Client.deleted_at.isnot(None) if deleted else Client.deleted_at.is_(None))
    if search:  # name, any detail (size, date, custom fields) or any live product of the client
        like = f"%{search}%"
        q = q.filter(or_(Client.name.ilike(like), cast(Client.extra, String).ilike(like),
                         Client.products.any(and_(Product.deleted_at.is_(None),
                                                  or_(Product.name.ilike(like), cast(Product.extra, String).ilike(like))))))
    return [_client(c) for c in q.order_by(Client.name).all()]


@app.get("/client-fields", dependencies=[Depends(admin)])
def client_fields(db: Session = Depends(get_db)):
    """Field names already used on clients, to suggest in the client form's Add field."""
    names = {}
    for (extra,) in db.query(Client.extra).all():
        for k in (extra or {}):
            if k.lower() != "date":
                names.setdefault(k.lower(), k)
    return sorted(names.values(), key=str.lower)


@app.post("/clients", dependencies=[Depends(admin)])
def add_client(body: ClientIn, db: Session = Depends(get_db)):
    if not body.name.strip():
        raise HTTPException(422, "Client name is required")
    c = Client(name=body.name.strip(), extra=body.extra)
    db.add(c); db.commit()
    return _client(c)


@app.put("/clients/{cid}", dependencies=[Depends(admin)])
def edit_client(cid: int, body: ClientIn, db: Session = Depends(get_db)):
    c = db.get(Client, cid) or _404()
    if not body.name.strip():
        raise HTTPException(422, "Client name is required")
    c.name, c.extra = body.name.strip(), body.extra
    db.commit()
    return _client(c)


@app.delete("/clients/{cid}", dependencies=[Depends(admin)])
def delete_client(cid: int, db: Session = Depends(get_db)):
    """Moves the client (and, with it, its products) to the recycle bin."""
    (db.get(Client, cid) or _404()).deleted_at = now(); db.commit()
    return {"ok": True}


@app.post("/clients/{cid}/restore", dependencies=[Depends(admin)])
def restore_client(cid: int, db: Session = Depends(get_db)):
    c = db.get(Client, cid) or _404()
    c.deleted_at = None; db.commit()
    return _client(c)


@app.delete("/clients/{cid}/permanent", dependencies=[Depends(admin)])
def erase_client(cid: int, db: Session = Depends(get_db)):
    c = db.get(Client, cid) or _404()
    if c.deleted_at is None:
        raise HTTPException(409, "Move it to the recycle bin first")
    db.delete(c); db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- products
@app.get("/clients/{cid}/products", dependencies=[Depends(admin)])
def list_products(cid: int, search: str = "", deleted: bool = False, db: Session = Depends(get_db)):
    q = db.query(Product).filter(Product.client_id == cid,
                                 Product.deleted_at.isnot(None) if deleted else Product.deleted_at.is_(None))
    if search:  # name, details, or anything written inside the saved sheet (items, tables)
        like = f"%{search}%"
        q = q.filter(or_(Product.name.ilike(like), cast(Product.extra, String).ilike(like),
                         Product.versions.any(cast(Version.data, String).ilike(like))))
    return [_product(p) for p in q.order_by(Product.name).all()]


@app.post("/clients/{cid}/products", dependencies=[Depends(admin)])
def add_product(cid: int, body: ProductIn, db: Session = Depends(get_db)):
    c = db.get(Client, cid) or _404()
    if c.deleted_at is not None:
        _404()
    p = Product(client_id=cid, name=body.name.strip(), template=body.template, extra=body.extra)
    db.add(p); db.commit()
    return _product(p)


@app.put("/products/{pid}", dependencies=[Depends(admin)])
def edit_product(pid: int, body: ProductEdit, db: Session = Depends(get_db)):
    p = db.get(Product, pid) or _404()
    if not body.name.strip():
        raise HTTPException(422, "Product name is required")
    p.name = body.name.strip()
    if body.extra is not None:
        p.extra = body.extra
    db.commit()
    return _product(p)


@app.delete("/products/{pid}", dependencies=[Depends(admin)])
def delete_product(pid: int, db: Session = Depends(get_db)):
    """Moves the product to the recycle bin."""
    (db.get(Product, pid) or _404()).deleted_at = now(); db.commit()
    return {"ok": True}


@app.post("/products/{pid}/restore", dependencies=[Depends(admin)])
def restore_product(pid: int, db: Session = Depends(get_db)):
    p = db.get(Product, pid) or _404()
    p.deleted_at = None; db.commit()
    return _product(p)


@app.delete("/products/{pid}/permanent", dependencies=[Depends(admin)])
def erase_product(pid: int, db: Session = Depends(get_db)):
    p = db.get(Product, pid) or _404()
    if p.deleted_at is None:
        raise HTTPException(409, "Move it to the recycle bin first")
    db.delete(p); db.commit()
    return {"ok": True}


@app.get("/products/{pid}", dependencies=[Depends(admin)])
def get_product(pid: int, db: Session = Depends(get_db)):
    p = db.get(Product, pid) or _404()
    if p.deleted_at is not None:
        _404()
    latest = p.versions[-1] if p.versions else None
    return {**_product(p),
            "versions": [{"id": v.id, "label": v.label, "created_at": v.created_at} for v in p.versions],
            "data": latest.data if latest else {},
            "computed": compute_sheet(latest.data) if latest else None}


@app.post("/products/{pid}/versions", dependencies=[Depends(admin)])
def save_version(pid: int, body: VersionIn, db: Session = Depends(get_db)):
    db.get(Product, pid) or _404()
    v = Version(product_id=pid, label=body.label, data=body.data)
    db.add(v); db.commit()
    return {"id": v.id, "computed": compute_sheet(v.data)}


@app.get("/versions/{vid}", dependencies=[Depends(admin)])
def get_version(vid: int, db: Session = Depends(get_db)):
    v = db.get(Version, vid) or _404()
    return {"id": v.id, "label": v.label, "data": v.data, "computed": compute_sheet(v.data)}


# ---------------------------------------------------------------- search (front page)
def _words(text):
    return [w for w in text.lower().split() if w]


def _has(extra, name, value, ):
    """True if the details contain the attribute (any capitalisation) with the value text inside it."""
    for k, v in (extra or {}).items():
        if k.lower() == name.strip().lower() and value.strip().lower() in str(v).lower():
            return True
    return False


@app.post("/search", dependencies=[Depends(admin)])
def search(body: SearchIn, db: Session = Depends(get_db)):
    """Clients mode (nothing asked about products): returns clients.
    Products mode ("inside" ticked, a product name, or a product attribute): returns products with their client.
    Every word typed must match."""
    cattrs = [a for a in body.attrs if a.name.strip() and a.scope == "client"]
    pattrs = [a for a in body.attrs if a.name.strip() and a.scope == "product"]
    anyattrs = [a for a in body.attrs if a.name.strip() and a.scope == "any"]
    products_mode = body.products_only or body.inside or bool(body.name.strip()) or bool(pattrs) or bool(anyattrs)

    cq = db.query(Client).filter(Client.deleted_at.is_(None))
    if body.clients:
        cq = cq.filter(Client.id.in_(body.clients))
    clients = [c for c in cq.all() if all(_has(c.extra, a.name, a.value) for a in cattrs)]
    rev = body.sort == "desc"

    if not products_mode:
        for w in _words(body.q):  # tiles on the page: name or details
            clients = [c for c in clients if w in (c.name + " " + " ".join(f"{k} {v}" for k, v in (c.extra or {}).items())).lower()]
        clients.sort(key=lambda c: c.name.lower(), reverse=rev)
        page = clients[body.offset: body.offset + body.limit]
        return {"mode": "clients", "total": len(clients), "clients": [_client(c) for c in page], "products": []}

    by_id = {c.id: c for c in clients}
    pq = (db.query(Product).join(Client, Client.id == Product.client_id)
          .filter(Product.deleted_at.is_(None), Product.client_id.in_(list(by_id) or [0])))
    if body.name.strip():
        for w in _words(body.name):
            pq = pq.filter(Product.name.ilike(f"%{w}%"))
    for w in _words(body.q):
        like = f"%{w}%"
        conds = [Product.name.ilike(like), cast(Product.extra, String).ilike(like)]
        if not body.products_only:  # on the front page the client's own name and details count too
            conds += [Client.name.ilike(like), cast(Client.extra, String).ilike(like)]
        if body.inside:
            conds.append(Product.versions.any(cast(Version.data, String).ilike(like)))
        pq = pq.filter(or_(*conds))
    for a in pattrs:  # a quick text pre-check in the database; the exact check follows below
        pq = pq.filter(*_precheck(Product.extra, a))
    for a in anyattrs:
        on_product, on_client = _precheck(Product.extra, a), _precheck(Client.extra, a)
        if on_product and on_client:
            pq = pq.filter(or_(and_(*on_product), and_(*on_client)))
    order = (func.lower(Product.name), func.lower(Client.name))
    if body.sort == "desc":
        order = tuple(o.desc() for o in order)
    if not (pattrs or anyattrs):
        # nothing left to check in Python: the database counts, sorts and returns just this page
        page = pq.order_by(*order).offset(body.offset).limit(body.limit).all()
        # a first page that is not full is everything there is, so no second pass is needed just to count
        total = len(page) if body.offset == 0 and len(page) < body.limit else pq.count()
    else:
        found = pq.order_by(*order).all()
        for a in pattrs:
            found = [p for p in found if _has(p.extra, a.name, a.value)]
        for a in anyattrs:  # attribute on the product or on its client
            found = [p for p in found if _has(p.extra, a.name, a.value) or _has(by_id[p.client_id].extra, a.name, a.value)]
        total, page = len(found), found[body.offset: body.offset + body.limit]
    return {"mode": "products", "total": total, "clients": [],
            "products": [{**_product(p), "client": _client(by_id[p.client_id])} for p in page]}


def _precheck(col, a):
    """Necessary conditions for 'has attribute with this value', as database text matches (skipped for unusual characters)."""
    name, value = a.name.strip(), a.value.strip()
    if not (name.isascii() and value.isascii()) or '"' in name or "\\" in name:
        return []
    conds = [cast(col, String).ilike(f'%"{name}"%')]
    if value:
        conds.append(cast(col, String).ilike(f"%{value}%"))
    return conds


@app.get("/search-options", dependencies=[Depends(admin)])
def search_options(client_id: int = 0, db: Session = Depends(get_db)):
    """Everything the search dropdowns offer; client_id limits the product names and fields to that client."""
    clients = db.query(Client).filter(Client.deleted_at.is_(None)).all()
    products = db.query(Product).filter(Product.deleted_at.is_(None))
    if client_id:
        products = products.filter(Product.client_id == client_id)
    products = products.all()
    cfields, pfields = {"date": "date"}, {}
    for c in clients:
        for k in (c.extra or {}):
            cfields.setdefault(k.lower(), k)
    for a in db.query(Attribute).all():
        (cfields if a.scope == "client" else pfields).setdefault(a.name.lower(), a.name)
    for p in products:
        for k in (p.extra or {}):
            pfields.setdefault(k.lower(), k)
    return {
        "clients": [{"id": c.id, "name": c.name} for c in sorted(clients, key=lambda c: c.name.lower())],
        "product_names": sorted({p.name for p in products}, key=str.lower),
        "client_fields": sorted(cfields.values(), key=str.lower),
        "product_fields": sorted(pfields.values(), key=str.lower),
    }


@app.get("/field-values", dependencies=[Depends(admin)])
def field_values(name: str, scope: str = "any", client_id: int = 0, db: Session = Depends(get_db)):
    """Values already used for an attribute, to suggest in the search value box."""
    vals = {}
    if scope in ("client", "any"):
        for c in db.query(Client).filter(Client.deleted_at.is_(None)).all():
            for k, v in (c.extra or {}).items():
                if k.lower() == name.strip().lower() and str(v).strip():
                    vals.setdefault(str(v).lower(), str(v))
    if scope in ("product", "any"):
        pq = db.query(Product).filter(Product.deleted_at.is_(None))
        if client_id:
            pq = pq.filter(Product.client_id == client_id)
        for p in pq.all():
            for k, v in (p.extra or {}).items():
                if k.lower() == name.strip().lower() and str(v).strip():
                    vals.setdefault(str(v).lower(), str(v))
    return sorted(vals.values(), key=str.lower)[:100]
