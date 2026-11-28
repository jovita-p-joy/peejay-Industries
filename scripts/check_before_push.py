"""Looks for things that must never go on GitHub:   python scripts/check_before_push.py

Real data (database files, Excel files, import reports), secrets (.env files, password hashes), and big files.
"""
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "dist", "__pycache__", ".pytest_cache", ".venv", "venv"}
BAD_SUFFIX = {".db": "database file", ".sqlite": "database file", ".sqlite3": "database file",
              ".xlsx": "Excel file", ".xls": "Excel file", ".xlsm": "Excel file"}


def private_words(root):
    f = Path(root) / "scripts" / "private_words.txt"
    if not f.exists():
        return []
    return [w.strip() for w in f.read_text(encoding="utf-8").splitlines() if w.strip() and not w.startswith("#")]


def scan(root):
    root, problems, words = Path(root), [], None
    words = private_words(root)
    for p in sorted(root.rglob("*")):
        if not p.is_file() or SKIP_DIRS & set(p.relative_to(root).parts):
            continue
        rel = p.relative_to(root)
        if p.suffix.lower() in BAD_SUFFIX:
            problems.append(f"{rel}: {BAD_SUFFIX[p.suffix.lower()]} (may hold real company data)")
        elif p.name.startswith(".env"):
            problems.append(f"{rel}: environment file (passwords and keys)")
        elif p.name.lower().startswith("import_report"):
            problems.append(f"{rel}: import report (lists real client and product names)")
        elif p.stat().st_size > 5_000_000:
            problems.append(f"{rel}: bigger than 5 MB")
        elif p.suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".zip"}:
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if p.suffix.lower() != ".py" and "pbkdf2_sha256$" in text:
                problems.append(f"{rel}: contains a password hash")
            if p.name != "private_words.txt" and p.name != "private_words.example.txt":
                for w in words:
                    if w.lower() in text.lower():
                        problems.append(f"{rel}: contains the private word '{w}'")
    return problems


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    found = scan(root)
    if found:
        print("DO NOT PUSH YET. Found:")
        for f in found:
            print("  -", f)
        sys.exit(1)
    print("OK: no database, Excel, report, secret or oversized files found in", root)
