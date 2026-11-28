import time
import jwt
import pytest
from fastapi.testclient import TestClient
import main
import security
from security import hash_password, verify_hash, check_password, validate_config, LoginLimiter, load_dotenv, save_local_credentials

c = TestClient(main.app)


def login(pw):
    return c.post("/login", json={"password": pw})


def test_hash_roundtrip_and_salt():
    h = hash_password("correct horse battery")
    assert verify_hash("correct horse battery", h) and not verify_hash("wrong", h)
    assert "correct horse" not in h and h.startswith("pbkdf2_sha256$")       # never stored as plain text
    assert hash_password("correct horse battery") != h                        # a new random salt each time
    assert not verify_hash("x", "not a hash") and not verify_hash("x", "md5$1$ab$cd")


def test_login_uses_the_hash_when_one_is_set(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", hash_password("a-long-admin-password"))
    monkeypatch.setenv("ADMIN_PASSWORD", "admin")                             # the plain one is ignored once a hash exists
    assert login("a-long-admin-password").status_code == 200
    assert login("admin").status_code == 401


def test_local_default_still_works_but_not_in_production(monkeypatch):
    assert check_password("admin")                                            # your own computer
    monkeypatch.setenv("PEEJAY_ENV", "production")
    assert not check_password("admin")                                        # online: no plain or default password


def test_production_refuses_weak_settings(monkeypatch):
    monkeypatch.setenv("PEEJAY_ENV", "production")
    with pytest.raises(RuntimeError, match="ADMIN_PASSWORD_HASH"):
        validate_config()
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", hash_password("a-long-admin-password"))
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_config()
    monkeypatch.setenv("SECRET_KEY", "short")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_config()
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    validate_config()                                                         # a safe setup starts fine


def test_five_wrong_passwords_lock_the_address_out():
    for _ in range(5):
        assert login("nope").status_code == 401
    r = login("admin")                                                        # even the right password is refused now
    assert r.status_code == 429 and "minute" in r.json()["detail"]


def test_lock_ends_after_five_minutes_and_success_clears_the_count():
    now = [1000.0]
    main.LIMITER = LoginLimiter(clock=lambda: now[0])
    for _ in range(5):
        login("nope")
    assert login("admin").status_code == 429
    now[0] += 301
    assert login("admin").status_code == 200
    for _ in range(4):
        login("nope")
    assert login("admin").status_code == 200                                  # 4 wrong then right: counter cleared
    for _ in range(4):
        login("nope")
    assert login("nope").status_code == 401                                   # a fresh count of 5 is needed to lock


def test_tokens_expire_and_forged_tokens_are_rejected():
    ok = login("admin").json()["token"]
    assert c.get("/clients", headers={"Authorization": f"Bearer {ok}"}).status_code == 200
    old = jwt.encode({"exp": time.time() - 10}, security.secret_key(), algorithm="HS256")
    assert c.get("/clients", headers={"Authorization": f"Bearer {old}"}).status_code == 401
    forged = jwt.encode({"exp": time.time() + 999}, "some other key that is long enough ok", algorithm="HS256")
    assert c.get("/clients", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    assert c.get("/clients").status_code == 401


def test_the_limit_is_per_address_behind_a_proxy(monkeypatch):
    monkeypatch.setenv("PEEJAY_ENV", "production")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", hash_password("a-long-admin-password"))
    for _ in range(5):
        c.post("/login", json={"password": "bad"}, headers={"X-Forwarded-For": "1.2.3.4"})
    locked = c.post("/login", json={"password": "a-long-admin-password"}, headers={"X-Forwarded-For": "1.2.3.4"})
    other = c.post("/login", json={"password": "a-long-admin-password"}, headers={"X-Forwarded-For": "5.6.7.8"})
    assert locked.status_code == 429 and other.status_code == 200


def test_settings_file_is_read_but_never_overrides_the_system(tmp_path, monkeypatch):
    monkeypatch.delenv("PEEJAY_NO_DOTENV", raising=False)
    f = tmp_path / ".env"
    f.write_text("# a comment\n\nA_TEST_KEY=plain\nB_TEST_KEY='quoted value'\nC_TEST_HASH=pbkdf2_sha256$200000$ab$cd\nD_TEST_KEY=from-file\nnot a setting\n")
    monkeypatch.setenv("D_TEST_KEY", "from-system")
    for k in ("A_TEST_KEY", "B_TEST_KEY", "C_TEST_HASH"):
        monkeypatch.delenv(k, raising=False)
    loaded = load_dotenv(f)
    import os
    assert os.environ["A_TEST_KEY"] == "plain" and os.environ["B_TEST_KEY"] == "quoted value"
    assert os.environ["C_TEST_HASH"] == "pbkdf2_sha256$200000$ab$cd"           # the $ signs survive untouched
    assert os.environ["D_TEST_KEY"] == "from-system" and "D_TEST_KEY" not in loaded
    for k in ("A_TEST_KEY", "B_TEST_KEY", "C_TEST_HASH"):
        monkeypatch.delenv(k, raising=False)


def test_settings_file_is_switched_off_for_tests(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("E_TEST_KEY=1\n")
    monkeypatch.setenv("PEEJAY_NO_DOTENV", "1")
    assert load_dotenv(f) == {} and "E_TEST_KEY" not in __import__("os").environ
    assert load_dotenv(tmp_path / "missing.env") == {}


def test_saving_a_local_password_stores_only_the_hash(tmp_path):
    f = tmp_path / ".env"
    f.write_text("SOMETHING_ELSE=keep-me\nADMIN_PASSWORD_HASH=old\n")
    save_local_credentials("my-own-long-password", f)
    text = f.read_text()
    assert "my-own-long-password" not in text                                    # the password itself is never written
    lines = dict(ln.split("=", 1) for ln in text.splitlines())
    assert lines["SOMETHING_ELSE"] == "keep-me" and verify_hash("my-own-long-password", lines["ADMIN_PASSWORD_HASH"])
    assert len(lines["SECRET_KEY"]) == 64 and text.count("ADMIN_PASSWORD_HASH=") == 1
    save_local_credentials("another-long-password", f)                           # changing it keeps the same secret key
    again = dict(ln.split("=", 1) for ln in f.read_text().splitlines())
    assert again["SECRET_KEY"] == lines["SECRET_KEY"] and verify_hash("another-long-password", again["ADMIN_PASSWORD_HASH"])
    assert not verify_hash("my-own-long-password", again["ADMIN_PASSWORD_HASH"])
    import pytest
    with pytest.raises(ValueError):
        save_local_credentials("short", f)
