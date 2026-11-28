import os
os.environ["DATABASE_URL"] = "sqlite:///./test_run.db"
from fastapi.testclient import TestClient
from main import app


c = TestClient(app)


def test_flow():
    assert c.get("/clients").status_code == 401
    tok = c.post("/login", json={"password": "admin"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    cid = c.post("/clients", json={"name": "Gamma", "extra": {"size": "big"}}, headers=h).json()["id"]
    assert c.post("/clients", json={"name": " "}, headers=h).status_code == 422
    assert len(c.get("/clients?search=gamma", headers=h).json()) == 1
    pid = c.post(f"/clients/{cid}/products", json={"name": "16-4 transformer"}, headers=h).json()["id"]
    data = {"weights": [{"items": ["bobbin"], "weight": "1.5", "nos": "12"}]}
    c.post(f"/products/{pid}/versions", json={"label": "first", "data": data}, headers=h)
    got = c.get(f"/products/{pid}", headers=h).json()
    assert got["computed"]["items"]["bobbin"] == "0.125"
    assert c.post("/calculate", json=data, headers=h).json()["single_weights"] == ["0.125"]
    assert len(c.get(f"/clients/{cid}/products?search=16", headers=h).json()) == 1


def test_search_everything_and_delete_product():
    tok = c.post("/login", json={"password": "admin"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    cid = c.post("/clients", json={"name": "Beta", "extra": {"size": "3kva"}}, headers=h).json()["id"]
    assert [x["id"] for x in c.get("/clients?search=3kva", headers=h).json()] == [cid]   # found by size
    pid = c.post(f"/clients/{cid}/products", json={"name": "8x4 48v", "extra": {"size": "big"}}, headers=h).json()["id"]
    assert len(c.get("/clients?search=8x4", headers=h).json()) == 1                       # found by product name
    c.post(f"/products/{pid}/versions", json={"data": {"weights": [{"items": ["Varnish"], "weight": "1", "nos": "1"}]}}, headers=h)
    assert len(c.get(f"/clients/{cid}/products?search=varnish", headers=h).json()) == 1   # found inside the sheet
    assert len(c.get(f"/clients/{cid}/products?search=big", headers=h).json()) == 1
    assert c.delete(f"/products/{pid}", headers=h).json()["ok"]
    assert c.get(f"/clients/{cid}/products", headers=h).json() == []


def test_search_everything_and_delete():
    tok = c.post("/login", json={"password": "admin"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    cid = c.post("/clients", json={"name": "Beta", "extra": {"size": "8x4", "date": "2023-10-16"}}, headers=h).json()["id"]
    assert [x["name"] for x in c.get("/clients?search=8x4", headers=h).json()] == ["Beta"]
    assert c.get("/clients?search=2023-10", headers=h).json()[0]["name"] == "Beta"
    pid = c.post(f"/clients/{cid}/products", json={"name": "Plain"}, headers=h).json()["id"]
    data = {"weights": [{"items": ["Eppoxi bobbin"], "weight": "1", "nos": "1"}]}
    c.post(f"/products/{pid}/versions", json={"data": data}, headers=h)
    assert len(c.get(f"/clients/{cid}/products?search=eppoxi", headers=h).json()) == 1
    assert c.get(f"/clients/{cid}/products?search=zzz", headers=h).json() == []
    assert c.delete(f"/products/{pid}", headers=h).status_code == 200
    assert c.get(f"/products/{pid}", headers=h).status_code == 404
    assert c.delete(f"/clients/{cid}", headers=h).status_code == 200


def test_recycle_bin_and_rename():
    tok = c.post("/login", json={"password": "admin"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    cid = c.post("/clients", json={"name": "Alpha", "extra": {"size": "16"}}, headers=h).json()["id"]
    pid = c.post(f"/clients/{cid}/products", json={"name": "45 len", "extra": {"k": "v"}}, headers=h).json()["id"]
    # rename keeps the details unless new ones are sent
    got = c.put(f"/products/{pid}", json={"name": "45 length"}, headers=h).json()
    assert got["name"] == "45 length" and got["extra"] == {"k": "v"}
    assert c.put(f"/products/{pid}", json={"name": " "}, headers=h).status_code == 422
    assert c.put(f"/clients/{cid}", json={"name": "Alpha Ltd", "extra": {"size": "18"}}, headers=h).json()["extra"] == {"size": "18"}
    # product: bin -> restore
    c.delete(f"/products/{pid}", headers=h)
    assert c.get(f"/clients/{cid}/products", headers=h).json() == []
    assert [p["id"] for p in c.get(f"/clients/{cid}/products?deleted=true", headers=h).json()] == [pid]
    assert c.get(f"/products/{pid}", headers=h).status_code == 404
    assert c.post(f"/products/{pid}/restore", headers=h).status_code == 200
    assert len(c.get(f"/clients/{cid}/products", headers=h).json()) == 1
    # can't erase something that isn't in the bin; can once it is
    assert c.delete(f"/products/{pid}/permanent", headers=h).status_code == 409
    c.delete(f"/products/{pid}", headers=h)
    assert c.delete(f"/products/{pid}/permanent", headers=h).status_code == 200
    assert c.get(f"/clients/{cid}/products?deleted=true", headers=h).json() == []
    # client: bin -> restore -> bin -> erase
    c.delete(f"/clients/{cid}", headers=h)
    assert c.get("/clients", headers=h).json() == []
    assert [x["id"] for x in c.get("/clients?deleted=true", headers=h).json()] == [cid]
    c.post(f"/clients/{cid}/restore", headers=h)
    assert len(c.get("/clients", headers=h).json()) == 1
    assert c.delete(f"/clients/{cid}/permanent", headers=h).status_code == 409
    c.delete(f"/clients/{cid}", headers=h)
    assert c.delete(f"/clients/{cid}/permanent", headers=h).status_code == 200


def test_old_database_keeps_its_data():
    """A database made before the recycle bin existed gets the new column and keeps its rows."""
    from sqlalchemy import create_engine, text
    from db import _migrate
    if os.path.exists("old_test.db"):
        os.remove("old_test.db")
    old = create_engine("sqlite:///./old_test.db")
    with old.begin() as con:
        con.execute(text("CREATE TABLE clients (id INTEGER PRIMARY KEY, name VARCHAR NOT NULL, extra JSON, created_at DATETIME)"))
        con.execute(text("CREATE TABLE products (id INTEGER PRIMARY KEY, client_id INTEGER, name VARCHAR NOT NULL, template VARCHAR, extra JSON, source VARCHAR, original_file VARCHAR, created_at DATETIME)"))
        con.execute(text("INSERT INTO clients (id, name) VALUES (1, 'Old client')"))
        con.execute(text("CREATE TABLE attributes (id INTEGER PRIMARY KEY, name VARCHAR NOT NULL, created_at DATETIME)"))
        con.execute(text("INSERT INTO attributes (id, name) VALUES (1, 'Colour')"))
    _migrate(old)
    with old.begin() as con:
        assert con.execute(text("SELECT name, deleted_at FROM clients")).fetchall() == [("Old client", None)]
        con.execute(text("SELECT deleted_at FROM products"))
        assert con.execute(text("SELECT name, scope FROM attributes")).fetchall() == [("Colour", "product")]
    old.dispose()
    os.remove("old_test.db")


def _login():
    tok = c.post("/login", json={"password": "admin"}).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def test_saved_attributes():
    h = _login()
    a = c.post("/attributes", json={"name": "Colour"}, headers=h).json()
    assert c.post("/attributes", json={"name": " colour "}, headers=h).json()["id"] == a["id"]  # no duplicates
    assert c.post("/attributes", json={"name": " "}, headers=h).status_code == 422
    b = c.post("/attributes", json={"name": "Grade"}, headers=h).json()
    assert [x["name"] for x in c.get("/attributes", headers=h).json()] == ["Colour", "Grade"]
    cid = c.post("/clients", json={"name": "X"}, headers=h).json()["id"]
    pid = c.post(f"/clients/{cid}/products", json={"name": "P", "extra": {"Colour": "red", "Other": "1"}}, headers=h).json()["id"]
    # renaming changes it on every product that uses it
    assert c.put(f"/attributes/{a['id']}", json={"name": "Color"}, headers=h).json()["name"] == "Color"
    assert c.get(f"/clients/{cid}/products", headers=h).json()[0]["extra"] == {"Color": "red", "Other": "1"}
    assert c.put(f"/attributes/{a['id']}", json={"name": "grade"}, headers=h).status_code == 409
    # deleting only removes it from the dropdown; the saved value stays
    assert c.delete(f"/attributes/{a['id']}", headers=h).status_code == 200
    assert [x["name"] for x in c.get("/attributes", headers=h).json()] == ["Grade"]
    assert c.get(f"/clients/{cid}/products", headers=h).json()[0]["extra"]["Color"] == "red"


def test_client_field_names():
    h = _login()
    c.post("/clients", json={"name": "A", "extra": {"date": "2026-10-23", "Colour": "red"}}, headers=h)
    c.post("/clients", json={"name": "B", "extra": {"colour": "blue", "Region": "south"}}, headers=h)
    assert c.get("/client-fields", headers=h).json() == ["Colour", "Region"]


def _seed(h):
    """Alpha (date 2026-10-23, region south) has 'Transformer 45' (colour red) and 'Coil 12';
    Beta (region north) has 'Transformer 16' (colour blue)."""
    e = c.post("/clients", json={"name": "Alpha", "extra": {"date": "2026-10-23", "region": "south"}}, headers=h).json()["id"]
    g = c.post("/clients", json={"name": "Beta", "extra": {"region": "north"}}, headers=h).json()["id"]
    t45 = c.post(f"/clients/{e}/products", json={"name": "Transformer 45", "extra": {"colour": "red"}}, headers=h).json()["id"]
    c.post(f"/clients/{e}/products", json={"name": "Coil 12"}, headers=h)
    t16 = c.post(f"/clients/{g}/products", json={"name": "Transformer 16", "extra": {"colour": "blue"}}, headers=h).json()["id"]
    sheet = {"weights": [{"items": ["Bobbin", "Pri", "Scy"], "weight": "1", "nos": "1"}]}
    c.post(f"/products/{t45}/versions", json={"data": sheet}, headers=h)
    return e, g, t45, t16


def _s(h, **kw):
    return c.post("/search", json=kw, headers=h).json()


def test_search_clients_mode():
    h = _login(); e, g, _, _ = _seed(h)
    assert [x["name"] for x in _s(h)["clients"]] == ["Alpha", "Beta"]
    assert [x["name"] for x in _s(h, sort="desc")["clients"]] == ["Beta", "Alpha"]
    assert [x["name"] for x in _s(h, q="2026-10")["clients"]] == ["Alpha"]          # by date
    assert [x["name"] for x in _s(h, q="alpha south")["clients"]] == ["Alpha"]      # every word must match
    assert _s(h, q="alpha north")["clients"] == []
    assert [x["name"] for x in _s(h, clients=[g])["clients"]] == ["Beta"]         # picked clients only
    r = _s(h, attrs=[{"name": "Region", "value": "nor", "scope": "client"}])         # client attribute
    assert r["mode"] == "clients" and [x["name"] for x in r["clients"]] == ["Beta"]


def test_search_products_mode():
    h = _login(); e, g, t45, t16 = _seed(h)
    r = _s(h, name="transformer")
    assert r["mode"] == "products" and [(p["name"], p["client"]["name"]) for p in r["products"]] == [
        ("Transformer 16", "Beta"), ("Transformer 45", "Alpha")]
    assert [p["name"] for p in _s(h, name="transformer", clients=[e])["products"]] == ["Transformer 45"]
    assert [p["name"] for p in _s(h, name="transformer", sort="desc")["products"]] == ["Transformer 45", "Transformer 16"]
    # product attribute filter, with a client attribute filter on top
    assert [p["name"] for p in _s(h, attrs=[{"name": "colour", "value": "blue", "scope": "product"}])["products"]] == ["Transformer 16"]
    both = _s(h, attrs=[{"name": "colour", "value": "red", "scope": "product"}, {"name": "region", "value": "south", "scope": "client"}])
    assert [p["name"] for p in both["products"]] == ["Transformer 45"]
    assert _s(h, attrs=[{"name": "colour", "value": "red", "scope": "product"}, {"name": "region", "value": "north", "scope": "client"}])["products"] == []
    # "any" scope finds an attribute on the product or its client
    assert {p["name"] for p in _s(h, attrs=[{"name": "region", "value": "south", "scope": "any"}])["products"]} == {"Transformer 45", "Coil 12"}


def test_search_inside_sheets():
    h = _login(); e, g, t45, t16 = _seed(h)
    assert _s(h, q="scy")["clients"] == []                                           # not inside: clients only
    r = _s(h, q="scy", inside=True)
    assert r["mode"] == "products" and [p["name"] for p in r["products"]] == ["Transformer 45"]
    assert [p["name"] for p in _s(h, q="bobbin pri scy", inside=True)["products"]] == ["Transformer 45"]  # all words
    assert _s(h, q="bobbin zzz", inside=True)["products"] == []
    assert {p["name"] for p in _s(h, q="alpha", inside=True)["products"]} == {"Transformer 45", "Coil 12"}  # client name
    c.delete(f"/products/{t45}", headers=h)                                           # bin is never searched
    assert _s(h, q="scy", inside=True)["products"] == []


def test_search_paging_and_options():
    h = _login(); _seed(h)
    r = _s(h, name="transformer", limit=1)
    assert r["total"] == 2 and len(r["products"]) == 1
    assert len(_s(h, name="transformer", limit=1, offset=1)["products"]) == 1
    o = c.get("/search-options", headers=h).json()
    assert [x["name"] for x in o["clients"]] == ["Alpha", "Beta"]
    assert o["product_names"] == ["Coil 12", "Transformer 16", "Transformer 45"]
    assert o["client_fields"] == ["date", "region"] and o["product_fields"] == ["colour"]
    assert c.get("/field-values?name=Colour&scope=product", headers=h).json() == ["blue", "red"]
    assert c.get("/field-values?name=region&scope=client", headers=h).json() == ["north", "south"]


def test_client_and_product_attributes_are_separate():
    h = _login()
    pa = c.post("/attributes", json={"name": "Region", "scope": "product"}, headers=h).json()
    ca = c.post("/attributes", json={"name": "Region", "scope": "client"}, headers=h).json()
    assert pa["id"] != ca["id"] and ca["scope"] == "client"                    # same name allowed in each section
    assert [a["scope"] for a in c.get("/attributes", headers=h).json()] == ["client", "product"]
    assert [a["id"] for a in c.get("/attributes?scope=client", headers=h).json()] == [ca["id"]]
    assert c.post("/attributes", json={"name": "date", "scope": "client"}, headers=h).status_code == 422
    assert c.post("/attributes", json={"name": "X", "scope": "nope"}, headers=h).status_code == 422
    cid = c.post("/clients", json={"name": "K", "extra": {"Region": "south"}}, headers=h).json()["id"]
    pid = c.post(f"/clients/{cid}/products", json={"name": "P", "extra": {"Region": "hot"}}, headers=h).json()["id"]
    c.put(f"/attributes/{ca['id']}", json={"name": "Zone"}, headers=h)          # renames on clients only
    assert c.get("/clients", headers=h).json()[0]["extra"] == {"Zone": "south"}
    assert c.get(f"/clients/{cid}/products", headers=h).json()[0]["extra"] == {"Region": "hot"}
    o = c.get("/search-options", headers=h).json()
    assert "Zone" in o["client_fields"] and "Region" in o["product_fields"] and "Zone" not in o["product_fields"]


def test_search_inside_one_client():
    h = _login(); e, g, t45, t16 = _seed(h)
    # inside a client: always products, and the client's own name/details are not part of the text match
    r = _s(h, clients=[e], inside=True, products_only=True)
    assert r["mode"] == "products" and [p["name"] for p in r["products"]] == ["Coil 12", "Transformer 45"]
    assert _s(h, q="alpha", clients=[e], inside=True, products_only=True)["products"] == []
    assert [p["name"] for p in _s(h, q="scy", clients=[e], inside=True, products_only=True)["products"]] == ["Transformer 45"]
    assert [p["name"] for p in _s(h, q="coil", clients=[e], inside=True, products_only=True, sort="desc")["products"]] == ["Coil 12"]
    assert _s(h, q="blue", clients=[e], inside=True, products_only=True)["products"] == []        # Beta's product
    o = c.get(f"/search-options?client_id={e}", headers=h).json()
    assert o["product_names"] == ["Coil 12", "Transformer 45"] and o["product_fields"] == ["colour"]
    assert c.get(f"/field-values?name=colour&scope=product&client_id={e}", headers=h).json() == ["red"]
    assert c.get("/field-values?name=colour&scope=product", headers=h).json() == ["blue", "red"]


def test_version_needs_no_login():
    assert c.get("/version").json() == {"version": 1}
