import csv, hashlib, subprocess, sys
from pathlib import Path

import openpyxl

from dummy_excel import sheet_main_old, sheet_main_new, sheet_simple, to_xls, make_folder, put
from importer import run, parse_workbook, read_grid
from db import SessionLocal, Client, Product

OK = "imported OK (total matches Excel)"


def by_status(rows, word):
    return [r for r in rows if word in r["status"]]


def test_older_layout(tmp_path):
    (tmp_path / "Northwind").mkdir()
    total = sheet_main_old(tmp_path / "Northwind" / "A-100.xlsx")
    rows = run(tmp_path, report=str(tmp_path / "r.csv"))
    assert len(rows) == 1 and rows[0]["status"] == OK
    assert rows[0]["client"] == "Northwind" and float(rows[0]["excel_total"]) == total
    p = parse_workbook(read_grid(tmp_path / "Northwind" / "A-100.xlsx"), "x")[0]
    assert p["name"] == "Model A-100 24v" and str(p["date"]) == "2022-03-12" and p["template"] == "coil"
    d = p["data"]
    assert [w["items"] for w in d["weights"]] == [["Bobbin"], ["Bobbin", "pry", "sen"], ["Bobbin", "pry", "Scy"]]
    assert [(w["weight"], w["nos"]) for w in d["weights"]] == [("2.4", "8"), ("5.2", "4"), ("3.8", "2")]
    # Pry and Scy cannot be separated from these weights, so Table 3 keeps the values typed in the sheet
    assert [(r["item"], r["actual"], r["wastage"], r["rate"]) for r in d["rates"]] == [
        ("Pry", "1", "1.03", "1100"), ("Scy", "0.6", "1.03", "700"), ("Unnamed row", "5.2", "1.03", "90")]
    assert [(c["item"], c["nos"], c["rate"]) for c in d["costs"]] == [("Bobbin", "1", "35"), ("clamb", "1", "12")]
    assert d["selling_price"] == "2100" and "Pry 0-300T / 18# cp" in d["note"] and "note: rate revised" in d["note"]
    assert any("Unnamed row" in w for w in p["warnings"])


def test_newer_layout_with_errors_and_combined_items(tmp_path):
    (tmp_path / "Orion").mkdir()
    sheet_main_new(tmp_path / "Orion" / "B-250.xlsx")
    rows = run(tmp_path, report=str(tmp_path / "r.csv"))
    assert rows[0]["status"] == OK                                              # the #REF! cell did no harm
    d = parse_workbook(read_grid(tmp_path / "Orion" / "B-250.xlsx"), "x")[0]["data"]
    assert d["weights"][0]["items"] == ["Bobbin"]                               # "Bobbin, epoxy" -> Bobbin
    rates = {r["item"]: r for r in d["rates"]}
    assert rates["Scy"]["actual"] == "" and rates["Pry"]["actual"] == "2.1"     # Scy follows Table 2; Pry could not be split, so typed
    assert [c["rate"] for c in d["costs"]] == ["120", "", "", "200"]            # zero rates left blank
    assert d["hidden"] == ["bobbin"]                                            # solved items without a Table 3 row are not re-added by the screen


def test_old_xls_format(tmp_path):
    (tmp_path / "Sunrise").mkdir()
    sheet_main_new(tmp_path / "x.xlsx")
    to_xls(tmp_path / "x.xlsx", tmp_path / "Sunrise" / "old.xls")
    rows = run(tmp_path, report=str(tmp_path / "r.csv"))
    assert rows[0]["status"] == OK and rows[0]["file"] == "Sunrise/old.xls"


def test_simple_sheet_with_two_products_side_by_side(tmp_path):
    (tmp_path / "Orion").mkdir()
    totals = sheet_simple(tmp_path / "Orion" / "C-12.xlsx")
    rows = run(tmp_path, report=str(tmp_path / "r.csv"))
    assert [r["product"] for r in rows] == ["Model C-12 12v", "Model C-12 18v"]
    assert all(r["status"] == OK for r in rows)
    assert sorted(float(r["excel_total"]) for r in rows) == sorted(totals)
    ps = {p["name"]: p for p in parse_workbook(read_grid(tmp_path / "Orion" / "C-12.xlsx"), "x")}
    assert ps["Model C-12 12v"]["data"]["selling_price"] == "100" and ps["Model C-12 18v"]["data"]["selling_price"] == ""
    assert {e["name"] for e in ps["Model C-12 12v"]["data"]["extra_lines"]} == {"wastage 3%", "labour", "margin", "Round off", "packing charge"}
    assert {e["name"] for e in ps["Model C-12 18v"]["data"]["extra_lines"]} == {"wastage 3%", "labour", "margin", "Round off"}  # packing charge was 0


def test_broken_files_do_not_stop_the_import(tmp_path):
    (tmp_path / "Q").mkdir()
    sheet_main_old(tmp_path / "Q" / "Quantum Electric 24v.xlsx")
    wb = openpyxl.Workbook(); put(wb.active, 1, 1, "just a note"); wb.save(tmp_path / "Q" / "notes.xlsx")
    (tmp_path / "Q" / "corrupt.xlsx").write_text("this is not an excel file")
    (tmp_path / "Q" / "~$Quantum Electric 24v.xlsx").write_text("lock file")
    rows = run(tmp_path, report=str(tmp_path / "r.csv"))
    assert len(rows) == 3                                                        # the lock file is ignored
    assert len(by_status(rows, "imported OK")) == 1 and len(by_status(rows, "attached only")) == 1 and len(by_status(rows, "error")) == 1
    good = [r for r in rows if r["status"].startswith("imported OK")][0]
    assert good["client"] == "Quantum Electric 24v"                              # one-letter folder: client from the file name
    assert "please check" in good["note"]


def test_dry_run_writes_nothing_and_commit_is_repeatable(tmp_path):
    (tmp_path / "Northwind").mkdir()
    sheet_main_old(tmp_path / "Northwind" / "a.xlsx")
    before = hashlib.md5((tmp_path / "Northwind" / "a.xlsx").read_bytes()).hexdigest()
    s = SessionLocal()
    run(tmp_path, commit=False, report=str(tmp_path / "r.csv"), session=s)
    assert s.query(Client).count() == 0 and s.query(Product).count() == 0       # dry run changed nothing
    run(tmp_path, commit=True, report=str(tmp_path / "r.csv"), session=s)
    assert s.query(Client).count() == 1 and s.query(Product).count() == 1
    pr = s.query(Product).one()
    assert pr.source == "imported" and pr.original_file == "Northwind/Northwind/a.xlsx" and len(pr.versions) == 1 and pr.extra["date"] == "2022-03-12"
    again = run(tmp_path, commit=True, report=str(tmp_path / "r.csv"), session=s)
    assert again[0]["status"] == "skipped (already imported)" and s.query(Product).count() == 1 and s.query(Client).count() == 1
    assert hashlib.md5((tmp_path / "Northwind" / "a.xlsx").read_bytes()).hexdigest() == before   # the Excel file was never changed
    s.close()


def test_same_product_at_different_dates_become_versions(tmp_path):
    (tmp_path / "Northwind").mkdir()
    sheet_main_new(tmp_path / "Northwind" / "a new.xlsx", day="d13-06-2024")     # newer, but sorts first by name
    sheet_main_new(tmp_path / "Northwind" / "b old.xlsx", day="d27-05-2022")
    s = SessionLocal()
    run(tmp_path, commit=True, report=str(tmp_path / "r.csv"), session=s)
    pr = s.query(Product).one()
    assert [v.label for v in pr.versions] == ["b old.xlsx", "a new.xlsx"]       # oldest first, so the newest is the latest
    s.close()


def test_forced_client_and_report_file(tmp_path):
    sheet_main_old(tmp_path / "loose.xlsx")
    rows = run(tmp_path, report=str(tmp_path / "r.csv"))
    assert rows[0]["client"] == tmp_path.name                                    # a loose file belongs to the folder itself
    rows = run(tmp_path, report=str(tmp_path / "r.csv"), forced_client="Some Client")
    assert rows[0]["client"] == "Some Client"
    with open(tmp_path / "r.csv", encoding="utf-8-sig") as f:
        lines = list(csv.DictReader(f))
    assert list(lines[0].keys()) == ["status", "client", "product", "file", "excel_total", "app_total", "note"]


# ---------------------------------------------------------------- the practice folder and the shareable report
def test_practice_folder_gives_a_realistic_report(tmp_path):
    files = make_folder(tmp_path / "practice")
    assert len(files) == 8 and "Sunrise Electricals/damaged.xlsx" in files   # 8 files; the side-by-side sheet holds 2 products, so 9 report lines
    rows = run(tmp_path / "practice", report=str(tmp_path / "r.csv"))
    assert len(rows) == 9
    assert len(by_status(rows, "imported OK")) == 7 and len(by_status(rows, "attached only")) == 1 and len(by_status(rows, "error")) == 1
    assert not by_status(rows, "CHECK")                                         # every importable sheet matches its Excel total
    assert {r["client"] for r in rows} == {"Northwind Transformers", "Orion Power", "Sunrise Electricals", "Meridian Controls B-250"}


def test_report_can_be_made_safe_to_share(tmp_path):
    make_folder(tmp_path / "practice")
    plain = run(tmp_path / "practice", report=str(tmp_path / "plain.csv"))
    safe = run(tmp_path / "practice", report=str(tmp_path / "safe.csv"), anonymize=True)
    text = (tmp_path / "safe.csv").read_text(encoding="utf-8-sig")
    for secret in ("Northwind", "Orion", "Sunrise", "Meridian", "A-100", "B-250", "C-12", ".xlsx", ".xls", "damaged", "notes"):
        assert secret not in text, secret                                       # no names of clients, products or files
    assert [r["status"] for r in safe] == [r["status"] for r in plain]          # but every status is kept, for diagnosing
    assert all(r["excel_total"] == "" and r["app_total"] == "" for r in safe)   # and no prices
    assert {r["client"] for r in safe} == {"Client 1", "Client 2", "Client 3", "Client 4"}
    assert [r["note"] for r in safe if r["status"].startswith("error")] == ["BadZipFile"]   # only the kind of error, not its text


def test_practice_folder_script_refuses_a_folder_that_already_has_files(tmp_path):
    (tmp_path / "real_looking").mkdir(); (tmp_path / "real_looking" / "mine.xlsx").write_text("x")
    script = Path(__file__).resolve().parent / "make_dummy_excel.py"
    r = subprocess.run([sys.executable, str(script), str(tmp_path / "real_looking")], capture_output=True, text=True)
    assert r.returncode != 0 and "not empty" in (r.stderr + r.stdout)
    assert [p.name for p in (tmp_path / "real_looking").iterdir()] == ["mine.xlsx"]    # nothing was added to it
    ok = subprocess.run([sys.executable, str(script), str(tmp_path / "fresh")], capture_output=True, text=True, cwd=str(script.parent))
    assert ok.returncode == 0 and (tmp_path / "fresh" / "Orion Power").is_dir()
