"""Makes a practice folder of made-up Excel files, so you can try the importer without any company data.

    python make_dummy_excel.py "C:\\path\\to\\a_NEW_folder"
    python importer.py "C:\\path\\to\\a_NEW_folder"
"""
import sys
from pathlib import Path

from dummy_excel import make_folder

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("dummy_excel")
if root.exists() and any(root.iterdir()):
    sys.exit(f"{root} is not empty. Choose a new folder, so made-up files never mix with real ones.")
files = make_folder(root)
print(f"Made {len(files)} made-up files in {root.resolve()}:")
for f in files:
    print("  ", f)
print("\nNow try:  python importer.py", f'"{root}"')
