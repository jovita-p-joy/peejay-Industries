"""Made-up clients, products and sheets for the public demo. Every name and number here is invented."""
import math
from decimal import Decimal as D

from costing import compute_sheet
from db import SessionLocal, Client, Product, Version, Attribute


def _f(x):
    return format(D(str(round(x, 3))).normalize(), "f")


def make_sheet(bobbin, pri, scy, pri_rate, scy_rate, costs, note="", extra=None, nos=(12, 4, 2), custom=None):
    """A sheet like the real ones: three weight rows from which Pri and Scy are worked out, rates, other costs."""
    n1, n2, n3 = nos
    data = {
        "headings": {}, "manual": {}, "hidden": ["bobbin"], "note": note, "custom": custom or [],
        "weights": [
            {"items": ["Bobbin"], "weight": _f(bobbin * n1), "nos": str(n1)},
            {"items": ["Bobbin", "Pri"], "weight": _f((bobbin + pri) * n2), "nos": str(n2)},
            {"items": ["Bobbin", "Pri", "Scy"], "weight": _f((bobbin + pri + scy) * n3), "nos": str(n3)},
        ],
        "rates": [
            {"item": "Pri", "actual": "", "nos": "1", "wastage": "1.03", "rate": str(pri_rate)},
            {"item": "Scy", "actual": "", "nos": "1", "wastage": "1.03", "rate": str(scy_rate)},
        ],
        "costs": [{"item": n, "nos": str(q), "rate": str(r)} for n, q, r in costs],
        "extra_lines": extra or [],
    }
    total = float(compute_sheet(data)["grand_total"])
    data["selling_price"] = str(int(math.ceil(total / 10.0) * 10))
    return data


STD = [("Bobbin", 1, 30), ("Clamp", 1, 10), ("Varnish, paper, sleeve", 1, 12), ("Labour", 1, 120), ("Margin", 1, 200)]

DEMO = [
    ("Demo Client A", {"date": "2025-02-10", "Region": "South"}, [
        ("Model D-10 24v", {"Colour": "Grey", "Voltage": "24v"}, [dict(bobbin=0.3, pri=1.0, scy=0.6, pri_rate=1100, scy_rate=700, costs=STD, note="Pry 0-300T / 18# cp\nScy: 12T/10# x 2 cp")]),
        ("Model D-20 48v", {"Colour": "Blue", "Voltage": "48v"}, [
            dict(bobbin=0.4, pri=2.1, scy=2.4, pri_rate=800, scy_rate=810, costs=STD, note="Pry 0-200T / 14# alu"),
            dict(bobbin=0.4, pri=2.1, scy=2.4, pri_rate=860, scy_rate=870, costs=STD, note="Pry 0-200T / 14# alu\nRates revised")]),
        ("Model D-30 36v", {"Colour": "Grey", "Voltage": "36v"}, [dict(bobbin=0.2, pri=0.9, scy=0.7, pri_rate=650, scy_rate=660, costs=STD, extra=[{"name": "Packing", "amount": "30"}])]),
    ]),
    ("Demo Client B", {"date": "2025-03-04", "Region": "North"}, [
        ("Model E-10 24v split", {"Colour": "Red", "Voltage": "24v"}, [dict(bobbin=0.25, pri=1.2, scy=0.8, pri_rate=900, scy_rate=910, costs=STD, nos=(1, 2, 2))]),
        ("Model E-20 12v", {"Colour": "Red", "Voltage": "12v"}, [dict(bobbin=0.35, pri=3.1, scy=2.9, pri_rate=640, scy_rate=650, costs=STD,
            custom=[{"id": 1, "title": "Test results", "cols": ["Test", "Result", "Pass"], "rows": [["No-load current", "0.4 A", "Yes"], ["Insulation", "> 100 MOhm", "Yes"]]}])]),
    ]),
    ("Demo Client C", {"date": "2025-04-21", "Region": "East"}, [
        ("Model F-10 24v 1kva", {"Colour": "Blue", "Voltage": "24v"}, [dict(bobbin=0.15, pri=1.1, scy=0.9, pri_rate=1300, scy_rate=800, costs=STD)]),
        ("Model F-20 36v 3kva", {"Colour": "Grey", "Voltage": "36v"}, [dict(bobbin=0.28, pri=2.2, scy=1.8, pri_rate=520, scy_rate=530, costs=STD, extra=[{"name": "Round off", "amount": "-2"}])]),
    ]),
    ("Demo Client D", {"date": "2025-05-30", "Region": "South"}, [
        ("Model G-10 24v", {"Colour": "Red", "Voltage": "24v"}, [dict(bobbin=0.22, pri=1.5, scy=1.1, pri_rate=880, scy_rate=890, costs=STD)]),
    ]),
]


def seed(db):
    for name, scope in [("Region", "client"), ("Colour", "product"), ("Voltage", "product"), ("Rating", "product")]:
        db.add(Attribute(name=name, scope=scope))
    for cname, extra, products in DEMO:
        c = Client(name=cname, extra=extra)
        db.add(c); db.flush()
        for pname, pextra, versions in products:
            p = Product(client_id=c.id, name=pname, extra=pextra, source="app")
            db.add(p); db.flush()
            for i, params in enumerate(versions, 1):
                db.add(Version(product_id=p.id, label=f"version {i}", data=make_sheet(**params)))
    db.commit()


def seed_if_empty():
    """Adds the demo data only when the database has no clients yet. Returns True if it added anything."""
    db = SessionLocal()
    try:
        if db.query(Client).count():
            return False
        seed(db)
        return True
    finally:
        db.close()
