"""Sets the admin password.

    python make_password_hash.py --save     for your own computer: stores the hash in backend/.env (private, ignored by git)
    python make_password_hash.py            prints the hash, for ADMIN_PASSWORD_HASH on a hosting dashboard
"""
import getpass, sys
from security import ENV_FILE, hash_password, save_local_credentials

pw = getpass.getpass("Choose the admin password (at least 10 characters): ")
if len(pw) < 10:
    raise SystemExit("Please use at least 10 characters.")
if pw != getpass.getpass("Type it again: "):
    raise SystemExit("The two passwords are different.")
if "--save" in sys.argv:
    save_local_credentials(pw)
    print(f"\nSaved the password hash to {ENV_FILE}\nRestart the backend. The old password 'admin' no longer works.")
else:
    print("\nSet this as ADMIN_PASSWORD_HASH (keep it out of GitHub):\n")
    print(hash_password(pw))
