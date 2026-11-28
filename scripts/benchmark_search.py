"""Times the search on a pile of made-up data.   python benchmark_search.py [products]   (default 10000)

Uses its own temporary database, never peejay.db. Nothing here is real company data.
"""
import os, random, statistics, sys, tempfile, time

os.environ["PEEJAY_NO_DOTENV"] = "1"   # always the default test login, whatever is in backend/.env
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10_000
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "bench_test.db").replace("\\", "/")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))

from fastapi.testclient import TestClient
from db import SessionLocal, Client, Product, Version
from main import app

random.seed(1)
ITEMS = ["Bobbin", "Pri", "Scy", "Sen", "Core", "Clamp", "Wire", "Ferrule", "Varnish"]
COLOURS, KINDS = ["red", "blue", "green", "grey"], ["Transformer", "Coil", "Choke", "Stabiliser"]


def sheet(i):
    weights = [{"items": ITEMS[: k + 1], "weight": str(round(random.uniform(0.2, 9), 3)), "nos": "1"} for k in range(3)]
    return {"headings": {}, "weights": weights, "manual": {}, "custom": [], "hidden": [], "extra_lines": [], "selling_price": str(1000 + i),
            "note": f"Pry 0-{random.randint(100, 400)}T / {random.randint(10, 30)}# cp\nScy: {random.randint(5, 40)}T",
            "rates": [{"item": it, "actual": str(round(random.uniform(0.2, 9), 3)), "nos": "1", "wastage": "1.03", "rate": str(random.randint(80, 1800))} for it in ITEMS[:6]],
            "costs": [{"item": it, "nos": "1", "rate": str(random.randint(0, 400))} for it in ["Bobbin", "clamb", "nut bolt", "Varnish, papper, sleev,", "Wire", "Ferrule", "p&f", "Labour", "Margin"]]}


db = SessionLocal()
clients = [Client(name=f"Client {chr(65 + i % 26)}{i}", extra={"region": random.choice(["south", "north", "east"])}) for i in range(200)]
db.add_all(clients); db.commit()
t0 = time.time()
for i in range(N):
    p = Product(client_id=clients[i % 200].id, name=f"{random.choice(KINDS)} {random.randint(10, 99)}-{random.choice([2.5, 3.5, 4])} {random.choice([12, 24, 48])}v",
                extra={"colour": random.choice(COLOURS)}, source="imported")
    db.add(p); db.flush()
    for v in range(random.randint(1, 3)):
        db.add(Version(product_id=p.id, label=f"file {v}", data=sheet(i)))
    if i % 1000 == 0:
        db.commit()
db.commit()
n_versions = db.query(Version).count()
print(f"made {N} products with {n_versions} saved sheets in {time.time() - t0:.1f}s; database {os.path.getsize(os.environ['DATABASE_URL'][10:]) / 1e6:.0f} MB")
db.close()

c = TestClient(app)
h = {"Authorization": "Bearer " + c.post("/login", json={"password": "admin"}).json()["token"]}
one_client = c.get("/clients", headers=h).json()[7]["id"]
CASES = {
    "clients: name or detail 'south'": {"q": "south"},
    "products: name 'transformer 48v'": {"name": "transformer 48v"},
    "inside sheets: 'bobbin scy' (many hits)": {"q": "bobbin scy", "inside": True},
    "inside sheets: a word nobody has": {"q": "zzqqxx", "inside": True},
    "products: attribute colour = red": {"attrs": [{"name": "colour", "value": "red", "scope": "product"}]},
    "inside ONE client: 'bobbin scy'": {"q": "bobbin scy", "inside": True, "products_only": True, "clients": [one_client]},
}
print(f"\n{'search':45s} {'median':>9s} {'slowest':>9s}   results")
for name, body in CASES.items():
    times = []
    for _ in range(5):
        t = time.perf_counter(); r = c.post("/search", json={**body, "limit": 60}, headers=h).json(); times.append((time.perf_counter() - t) * 1000)
    print(f"{name:45s} {statistics.median(times):7.0f} ms {max(times):7.0f} ms   {r['total']}")
