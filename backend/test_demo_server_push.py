import importlib, importlib.util, sys
from pathlib import Path
from fastapi.testclient import TestClient
from costing import compute_sheet
from db import SessionLocal, Client, Product, Attribute
from demo_data import seed_if_empty


def test_demo_data_is_complete_and_consistent():
    assert seed_if_empty() is True
    db = SessionLocal()
    assert db.query(Client).count() == 4 and db.query(Product).count() == 8
    assert {(a.scope, a.name) for a in db.query(Attribute).all()} >= {("client", "Region"), ("product", "Colour")}
    for p in db.query(Product).all():
        out = compute_sheet(p.versions[-1].data)
        assert set(out["items"]) == {"bobbin", "pri", "scy"} and not out["unresolved"] and not out["warnings"], p.name
        assert float(out["grand_total"]) > 0 and float(p.versions[-1].data["selling_price"]) >= float(out["grand_total"]), p.name
        assert all(r["total"] for r in out["rate_rows"]), p.name
    assert any(len(p.versions) == 2 for p in db.query(Product).all())      # one product shows a revised rate
    assert any(p.versions[-1].data["custom"] for p in db.query(Product).all())  # and one has an extra table
    db.close()
    assert seed_if_empty() is False and SessionLocal().query(Client).count() == 4   # never seeds twice


def test_one_server_serves_the_screens_and_the_api(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<html>screens</html>")
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path))
    monkeypatch.setenv("DEMO_SEED", "1")
    sys.modules.pop("server", None)
    server = importlib.import_module("server")
    c = TestClient(server.site)
    assert "screens" in c.get("/").text                                       # the built screens
    assert c.get("/api/version").json() == {"version": 1}                      # the API, under /api
    assert c.get("/api/clients").status_code == 401
    token = c.post("/api/login", json={"password": "admin"}).json()["token"]
    assert len(c.get("/api/clients", headers={"Authorization": f"Bearer {token}"}).json()) == 4   # demo data was seeded
    sys.modules.pop("server", None)


def _check_script():
    path = Path(__file__).resolve().parent.parent / "scripts" / "check_before_push.py"
    spec = importlib.util.spec_from_file_location("check_before_push", path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def test_push_check_finds_real_data_and_secrets(tmp_path):
    check = _check_script()
    (tmp_path / "ok.py").write_text("print('hi')")
    (tmp_path / "README.md").write_text("hello")
    assert check.scan(tmp_path) == []
    (tmp_path / "peejay.db").write_text("x")
    (tmp_path / "sub").mkdir(); (tmp_path / "sub" / "Some Client.xlsx").write_text("x")
    (tmp_path / ".env").write_text("SECRET_KEY=abc")
    (tmp_path / "import_report.csv").write_text("x")
    (tmp_path / "notes.txt").write_text("ADMIN_PASSWORD_HASH=pbkdf2_sha256$200000$aa$bb")
    (tmp_path / "node_modules").mkdir(); (tmp_path / "node_modules" / "x.db").write_text("ignored")
    found = " | ".join(check.scan(tmp_path))
    for expected in ("peejay.db", "Some Client.xlsx", ".env", "import_report.csv", "notes.txt"):
        assert expected in found
    assert "node_modules" not in found


def test_push_check_uses_your_own_list_of_private_words(tmp_path):
    check = _check_script()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "notes.md").write_text("We built this for Acme Steel in 2024.")
    assert check.scan(tmp_path) == []                                          # without a list there is nothing to look for
    (tmp_path / "scripts" / "private_words.txt").write_text("# real names\nacme steel\n")
    found = check.scan(tmp_path)
    assert len(found) == 1 and "notes.md" in found[0] and "acme steel" in found[0]   # any capitalisation
    (tmp_path / "notes.md").write_text("A clean file.")
    assert check.scan(tmp_path) == []


def test_push_check_finds_your_private_words(tmp_path):
    check = _check_script()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "README.md").write_text("A demo for Acme Steel Works")
    assert check.scan(tmp_path) == []                                              # no word list yet, nothing to look for
    (tmp_path / "scripts" / "private_words.txt").write_text("# real clients\nacme steel\n")
    found = " | ".join(check.scan(tmp_path))
    assert "README.md" in found and "acme steel" in found                          # found whatever the capital letters
    assert "private_words.txt" not in found.replace("private word", "")           # the word list itself is not flagged
    (tmp_path / "README.md").write_text("A demo for a made-up client")
    assert check.scan(tmp_path) == []
