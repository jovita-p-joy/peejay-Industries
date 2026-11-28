"""Password hashing, safe settings for going online, and a limit on wrong passwords.

Locally nothing is needed: the password is "admin". When PEEJAY_ENV=production the app refuses to start unless
ADMIN_PASSWORD_HASH (made with make_password_hash.py) and a long SECRET_KEY are set.
"""
import hashlib, hmac, os, secrets, time
from pathlib import Path

ITERATIONS = 200_000
DEV_SECRET = "dev-secret-change-me-dev-secret-change-me"


def hash_password(password, iterations=ITERATIONS):
    """A salted PBKDF2 hash: pbkdf2_sha256$iterations$salt$hash. The password itself is never stored."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def verify_hash(password, stored):
    try:
        scheme, iterations, salt, digest = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        new = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(new.hex(), digest)
    except Exception:
        return False


def is_production():
    return os.getenv("PEEJAY_ENV", "dev").lower() == "production"


def secret_key():
    return os.getenv("SECRET_KEY") or DEV_SECRET


def check_password(password):
    stored = os.getenv("ADMIN_PASSWORD_HASH")
    if stored:
        return verify_hash(password, stored)
    if is_production():
        return False  # online, a plain or default password is never accepted
    return hmac.compare_digest(password.encode(), os.getenv("ADMIN_PASSWORD", "admin").encode())


def validate_config():
    """Called when the app starts: online, weak settings stop it from starting at all."""
    if not is_production():
        return
    problems = []
    if not os.getenv("ADMIN_PASSWORD_HASH"):
        problems.append("ADMIN_PASSWORD_HASH is not set (make one with: python make_password_hash.py)")
    if len(os.getenv("SECRET_KEY", "")) < 32:
        problems.append("SECRET_KEY must be set to a random text of at least 32 characters")
    if problems:
        raise RuntimeError("Unsafe settings for production: " + "; ".join(problems))


class LoginLimiter:
    """After 5 wrong passwords from one address, logins from it are refused for 5 minutes."""

    def __init__(self, max_fails=5, window=300, clock=time.monotonic):
        self.max_fails, self.window, self.clock, self.fails = max_fails, window, clock, {}

    def _recent(self, who):
        now = self.clock()
        self.fails[who] = [t for t in self.fails.get(who, []) if now - t < self.window]
        return self.fails[who]

    def locked_for(self, who):
        """Seconds left before this address may try again (0 = may try)."""
        recent = self._recent(who)
        return int(self.window - (self.clock() - recent[0])) + 1 if len(recent) >= self.max_fails else 0

    def fail(self, who):
        self._recent(who).append(self.clock())

    def reset(self, who):
        self.fails.pop(who, None)

    def reset_all(self):
        self.fails.clear()


# ---------------------------------------------------------------- a private settings file for your own computer
ENV_FILE = Path(__file__).resolve().parent / ".env"


def load_dotenv(path=ENV_FILE):
    """Reads KEY=VALUE lines from backend/.env into the environment (settings already set by the system win).
    The file is ignored by git. Tests switch it off with PEEJAY_NO_DOTENV=1 so a local password never changes them."""
    path = Path(path)
    if os.getenv("PEEJAY_NO_DOTENV") == "1" or not path.exists():
        return {}
    loaded = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (x.strip() for x in line.split("=", 1))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded


def save_local_credentials(password, path=ENV_FILE):
    """Writes the password HASH (never the password) and a secret key into the settings file, keeping its other lines."""
    if len(password) < 10:
        raise ValueError("Please use at least 10 characters.")
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    kept = [ln for ln in lines if not ln.strip().startswith("ADMIN_PASSWORD_HASH=")]
    if not any(ln.strip().startswith("SECRET_KEY=") for ln in kept):
        kept.append("SECRET_KEY=" + secrets.token_hex(32))   # so logins also survive a restart
    kept.append("ADMIN_PASSWORD_HASH=" + hash_password(password))
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")


load_dotenv()
