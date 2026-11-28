"""Imports the old Excel costing files into the app.

    python importer.py "D:\\old files\\one client"             dry run: reads everything, writes a report, changes nothing
    python importer.py "D:\\old files\\one client" --commit    really imports into the database
    python importer.py "D:\\old files" --client "Some Client"    every file in the folder belongs to this client
    python importer.py "D:\\old files\\one client" --anonymize report with numbered names and no prices, safe to share

Safe by design: the Excel files are only read, never changed. A dry run writes nothing to the database.
Running it again skips files that were already imported. Every product gets the original file name,
and a report (import_report.csv) says what was read, what needs a look, and what was not understood.
"""
import argparse, csv, datetime as dt, os, re
from decimal import Decimal as D
from pathlib import Path

from costing import compute_sheet, solve_items

EXTS = {".xlsx", ".xlsm", ".xls"}
DATE_RE = re.compile(r"d?\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})")


# ------------------------------------------------------------------ reading a workbook into a plain grid
def read_grid(path):
    """Rows of cell values (stored results, never formulas). Row 0 / column 0 of the grid are Excel's row 1 / column A."""
    ext = Path(path).suffix.lower()
    if ext == ".xls":
        import xlrd
        sh = xlrd.open_workbook(str(path)).sheet_by_index(0)
        return [[(sh.cell_value(r, c) if sh.cell_type(r, c) not in (0, 5, 6) else None) for c in range(sh.ncols)] for r in range(sh.nrows)]
    import openpyxl
    wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    try:
        return [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    finally:
        wb.close()


def num(v):
    """A number, or None for blanks, text and Excel errors such as #REF!."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip().replace(",", ""))
        except ValueError:
            return None
    return None


def text(v):
    if isinstance(v, str) and v.strip() and not v.strip().startswith("#"):
        return " ".join(v.split())
    return None


def clean(v):
    """A number as tidy text: 0.3, 1100, -1.5."""
    s = format(D(str(round(v, 6))).normalize(), "f")
    return "0" if s in ("-0", "") else s


def cell(row, c):
    return row[c] if 0 <= c < len(row) else None


# ------------------------------------------------------------------ understanding a sheet
def find_row(grid, words, start=0):
    """First row where every word appears in some cell (case-insensitive). Returns (row index, {word: column})."""
    for r in range(start, len(grid)):
        found = {}
        for c, v in enumerate(grid[r]):
            t = text(v)
            if t:
                for w in words:
                    if w not in found and w in t.lower():
                        found[w] = c
        if len(found) == len(words):
            return r, found
    return None, None


def parse_date(grid, limit=12):
    for r in range(min(limit, len(grid))):
        for c, v in enumerate(grid[r]):
            t = text(v)
            m = DATE_RE.fullmatch(t.lower()) if t else None
            if m:
                d, mo, y = int(m[1]), int(m[2]), int(m[3])
                y += 2000 if y < 100 else 0
                try:
                    return dt.date(y, mo, d), r, c
                except ValueError:
                    pass
    return None, None, None


def split_items(label):
    return [p.strip() for p in label.split("+") if p.strip()]


def parse_coil(grid, head, cols, stem):
    """The main layout: weights block, then Actual | Wastage % | calculating | Rate | Total, then other costs.
    Column positions are read from the header row, so files with shifted columns work too."""
    c_act, c_wast, c_rate, c_tot = cols["actual"], cols["wastage"], cols["rate"], cols["total"]
    c_calc = c_wast + 1
    lab = c_act - 1
    notes, warnings = [], []
    day, drow, dcol = parse_date(grid)
    title = None
    if drow is not None:
        for c in range(dcol + 1, len(grid[drow])):
            if text(grid[drow][c]):
                title = text(grid[drow][c]); break
    # weights rows: label | weight | nos | single item weight, where weight / nos = single
    weights, first_weight_row = [], None
    for r in range(0, head):
        row = grid[r]
        label, w, n, s_ = text(cell(row, lab)), num(cell(row, c_act)), num(cell(row, c_wast)), num(cell(row, c_calc))
        if label and None not in (w, n, s_) and n and abs(w / n - s_) < 0.0006 and not label.lower().startswith("only"):
            weights.append({"items": split_items(label), "weight": clean(w), "nos": clean(n)})
            first_weight_row = r if first_weight_row is None else first_weight_row
    # "Bobbin, eppoxi" style names: use the plain item name the other rows use
    known = {i.lower() for w in weights for i in w["items"] if "," not in i}
    for w in weights:
        w["items"] = [i.split(",")[0].strip() if "," in i and i.split(",")[0].strip().lower() in known else i for i in w["items"]]
    # spec lines above the weights, e.g. "Pry 0-312T / 20# cp"
    for r in range(0, first_weight_row if first_weight_row is not None else head):
        if r != drow:
            t = text(cell(grid[r], lab))
            if t:
                notes.append(t)
    rates, costs, expected_total, selling, tail = [], [], None, "", []
    for r in range(head + 1, len(grid)):
        row = grid[r]
        label = text(cell(row, lab))
        act, wast, calc, rate, total = (num(cell(row, c)) for c in (c_act, c_wast, c_calc, c_rate, c_tot))
        tail += [text(row[c]) for c in range(c_tot + 1, len(row)) if text(row[c])]
        if label and "selling" in label.lower():
            raw = cell(row, c_tot)
            m = re.search(r"\d[\d,]*\.?\d*", str(raw)) if raw is not None else None
            selling = clean(float(m.group().replace(",", ""))) if m else ""
            break
        if act is not None and wast is not None:  # a rate row; with no label it is the weight-each x nos row
            if label is None:
                warnings.append("A row without a name (weight x nos) was imported as 'Unnamed row'; please check its name.")
            rates.append({"item": label or "Unnamed row", "actual": clean(act), "nos": "1", "wastage": clean(wast),
                          "rate": clean(rate) if rate else "", "_expected": total})
        elif label and (rate is not None or total is not None or calc is not None):  # other costs: nos | rate | amount
            costs.append({"item": label, "nos": clean(calc) if calc is not None else "1", "rate": clean(rate) if rate else ""})
        elif label is None and total is not None:
            expected_total = total  # the line with the grand total and no name
    return title, day, notes + list(dict.fromkeys(tail)), weights, rates, costs, expected_total, selling, warnings


def parse_items(grid, head, c0, title_row):
    """The simple layout: item | weight | rate | amount (one or two products side by side)."""
    title = text(cell(grid[title_row], c0)) if title_row is not None and title_row >= 0 else None
    rates, extras, expected_total, selling, boundary = [], [], None, "", False
    for r in range(head + 1, len(grid)):
        row = grid[r]
        label, w, rt, amt = text(cell(row, c0)), num(cell(row, c0 + 1)), num(cell(row, c0 + 2)), num(cell(row, c0 + 3))
        if expected_total is not None:  # after "Total": the next line with an amount is the price given
            if amt is not None:
                selling = clean(amt); break
            continue
        if label is None:
            if amt is not None and not boundary:
                boundary = True  # the subtotal line: the materials end here
            continue
        if label.lower() == "total":
            expected_total = amt
        elif not boundary:
            if w is not None and rt is not None and rt > 0:
                rates.append({"item": label, "actual": clean(w), "nos": "1", "wastage": "", "rate": clean(rt), "_expected": amt})
        elif amt:  # wastage, labour, margin, round off...
            extras.append({"name": label, "amount": clean(amt)})
    return title, rates, extras, expected_total, selling


def build_data(weights, rates, costs, extras, note, selling):
    solved = solve_items(weights)["values"]
    rows = []
    for r in rates:
        r = dict(r); r.pop("_expected", None)
        key = r["item"].lower()
        if key in solved and r["actual"] != "" and abs(float(solved[key]) - float(r["actual"])) < 0.0006:
            r["actual"] = ""  # follows Table 2, like a sheet typed in the app
        rows.append(r)
    names = {r["item"].lower() for r in rows}
    return {"headings": {}, "weights": weights, "manual": {}, "rates": rows, "costs": costs, "custom": [],
            "hidden": [k for k in solved if k not in names], "extra_lines": extras, "note": note, "selling_price": selling}


def parse_workbook(grid, stem):
    """-> list of parsed products ({name, date, template, data, expected_total, warnings}), or [] if the layout is not understood."""
    out = []
    head, cols = find_row(grid, ["actual", "wastage", "rate", "total"])
    if head is not None:
        title, day, notes, weights, rates, costs, exp, selling, warns = parse_coil(grid, head, cols, stem)
        if rates or costs:
            data = build_data(weights, rates, costs, [], "\n".join(dict.fromkeys(notes)), selling)
            out.append({"name": title or stem, "date": day, "template": "coil", "data": data, "expected_total": exp, "warnings": warns})
        return out
    r = 0
    while True:  # one or two blocks side by side, each starting with an "item | weight | rate | amount" header
        head, _ = find_row(grid, ["item", "weight", "rate", "amount"], r)
        if head is None:
            break
        starts = [c for c, v in enumerate(grid[head]) if (text(v) or "").lower() == "item"]
        for c0 in starts:
            title, rates, extras, exp, selling = parse_items(grid, head, c0, head - 1)
            if rates:
                out.append({"name": title or stem, "date": None, "template": "simple",
                            "data": build_data([], rates, [], extras, "", selling), "expected_total": exp, "warnings": []})
        r = head + 1
        break
    return out


# ------------------------------------------------------------------ folders, clients, database
def client_for(path, root, forced=None):
    """-> (client name, note). The folder name, unless the file is in a one-letter folder (then the file name)."""
    if forced:
        return forced, ""
    parent = path.parent
    if parent == root:
        return root.name, ""
    if len(parent.name) == 1 and parent.name.isalpha():
        return path.stem, "client taken from the file name (one-letter folder): please check"
    return parent.name, ""


def find_files(root):
    for p in sorted(Path(root).rglob("*")):
        if p.is_file() and p.suffix.lower() in EXTS and not p.name.startswith("~$"):
            yield p


def run(root, commit=False, report="import_report.csv", forced_client=None, limit=None, session=None, anonymize=False):
    from db import Client, Product, Version, SessionLocal
    root = Path(root).resolve()
    db = session or SessionLocal()
    rows, parsed = [], []
    done = {p.original_file for p in db.query(Product).filter(Product.original_file.isnot(None)).all()}
    files = list(find_files(root))[: limit or None]
    for path in files:
        rel = path.relative_to(root).as_posix()  # always forward slashes, so Windows and Linux store the same path
        client, cnote = client_for(path, root, forced_client)
        base = {"file": rel, "client": client, "note": cnote}
        if f"{client}/{rel}" in done or rel in done:
            rows.append({**base, "status": "skipped (already imported)"}); continue
        try:
            products = parse_workbook(read_grid(path), path.stem)
        except Exception as e:  # unreadable file: report it, carry on with the others
            rows.append({**base, "status": "error: cannot open", "note": f"{cnote} {type(e).__name__}: {e}".strip(), "_err": type(e).__name__}); continue
        mtime = dt.datetime.fromtimestamp(path.stat().st_mtime).date()
        if not products:
            parsed.append({"client": client, "rel": rel, "name": path.stem, "template": "coil", "data": None, "date": mtime,
                           "expected": None, "computed": None, "status": "attached only (layout not recognised)", "note": cnote})
            continue
        for p in products:
            result = compute_sheet(p["data"])
            computed = float(result["grand_total"])
            exp = p["expected_total"]
            if exp is None:
                status = "imported (total not checked: no total found)"
            elif abs(computed - exp) <= 0.05:
                status = "imported OK (total matches Excel)"
            else:
                status = "imported, CHECK (total differs from Excel)"
            warns = " ".join(p["warnings"] + result["warnings"] + ([cnote] if cnote else []))
            parsed.append({"client": client, "rel": rel, "name": p["name"], "template": p["template"], "data": p["data"],
                           "date": p["date"] or mtime, "expected": exp, "computed": computed, "status": status, "note": warns})
    # oldest first, so the newest sheet of a product becomes its latest version
    parsed.sort(key=lambda x: (x["client"].lower(), x["name"].lower(), x["date"]))
    cache = {}
    for x in parsed:
        if commit:
            cl = cache.get(x["client"].lower()) or db.query(Client).filter(Client.deleted_at.is_(None), Client.name.ilike(x["client"])).first()
            if not cl:
                cl = Client(name=x["client"], extra={}); db.add(cl); db.flush()
            cache[x["client"].lower()] = cl
            pr = db.query(Product).filter(Product.client_id == cl.id, Product.name.ilike(x["name"]), Product.deleted_at.is_(None)).first()
            if not pr:
                pr = Product(client_id=cl.id, name=x["name"], template=x["template"], source="imported",
                             original_file=f"{x['client']}/{x['rel']}", extra={"date": x["date"].isoformat()})
                db.add(pr); db.flush()
            if x["data"] is not None:
                db.add(Version(product_id=pr.id, label=Path(x["rel"]).name, data=x["data"]))
        rows.append({"file": x["rel"], "client": x["client"], "product": x["name"], "status": x["status"],
                     "excel_total": x["expected"] if x["expected"] is not None else "", "app_total": "" if x["computed"] is None else f"{x['computed']:.4f}",
                     "note": x["note"]})
    if commit:
        db.commit()
    if session is None:
        db.close()
    if anonymize:
        rows = anonymize_rows(rows)
    cols = ["status", "client", "product", "file", "excel_total", "app_total", "note"]
    with open(report, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    return rows


def anonymize_rows(rows):
    """Replaces client, product and file names by numbers and drops all prices, keeping what is needed to diagnose problems:
    the status of each sheet and the generic notes. Error details are cut down to the kind of error."""
    maps = {"client": {}, "product": {}, "file": {}}

    def label(kind, value, word):
        return maps[kind].setdefault(value, f"{word} {len(maps[kind]) + 1}") if value else ""

    return [{"status": r["status"], "client": label("client", r.get("client"), "Client"),
             "product": label("product", r.get("product"), "Product"), "file": label("file", r.get("file"), "File"),
             "excel_total": "", "app_total": "",
             "note": r.get("_err", "") if r["status"].startswith("error") else r.get("note", "")} for r in rows]


def main():
    ap = argparse.ArgumentParser(description="Import old Excel costing files (dry run unless --commit).")
    ap.add_argument("root", help="folder to read (clients are its sub-folders)")
    ap.add_argument("--commit", action="store_true", help="really write to the database")
    ap.add_argument("--report", default="import_report.csv")
    ap.add_argument("--client", help="treat every file as belonging to this client")
    ap.add_argument("--limit", type=int, help="only the first N files, to try it out")
    ap.add_argument("--anonymize", action="store_true", help="in the report: numbered names, no prices (safe to share)")
    a = ap.parse_args()
    rows = run(a.root, a.commit, a.report, a.client, a.limit, anonymize=a.anonymize)
    counts = {}
    for r in rows:
        k = r["status"].split(" (")[0].split(",")[0]
        counts[k] = counts.get(k, 0) + 1
    print(("IMPORTED" if a.commit else "DRY RUN (nothing was written)") + f": {len(rows)} lines")
    for k, v in sorted(counts.items()):
        print(f"  {v:5d}  {k}")
    print(f"Report: {os.path.abspath(a.report)}" + ("  (names replaced by numbers, prices removed)" if a.anonymize else ""))


if __name__ == "__main__":
    main()
