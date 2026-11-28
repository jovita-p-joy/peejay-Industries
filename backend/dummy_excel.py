"""Made-up Excel files that copy the LAYOUT of real costing sheets. Every name and number here is invented.

Used by the tests, and by make_dummy_excel.py to give you a folder to practise the importer on.
"""
from pathlib import Path

import openpyxl


def put(ws, r, c, v):
    ws.cell(row=r, column=c, value=v)


def coil(path, lab, day, title, specs, weights, rates, costs, selling, ref_cell=False, tail="note: sample sheet"):
    """The main layout. lab = column of the labels (4 = D in the older files, 3 = C in the newer ones)."""
    wb = openpyxl.Workbook(); ws = wb.active
    a = lab + 1
    put(ws, 2, lab - 1, day); put(ws, 2, lab, title)
    for i, s in enumerate(specs):
        put(ws, 4 + i, lab, s)
    put(ws, 8, a + 3, "bobbin"); put(ws, 8, a + 4, 0.3)  # the little summary on the right: must be ignored
    r = 9
    for label, w, n in weights:
        put(ws, r, lab, label); put(ws, r, a, w); put(ws, r, a + 1, n); put(ws, r, a + 2, w / n); r += 1
    put(ws, r + 1, lab, "Only Pry"); put(ws, r + 1, a, 1.3); put(ws, r + 1, a + 1, 0.3); put(ws, r + 1, a + 2, 1.0)  # ignored too
    r += 3
    for k, h in enumerate(["Actual", "Wastage %", "calculating", "Rate", "Total"]):
        put(ws, r, a + k, h)
    r += 1
    total = 0.0
    for label, act, wast, rate, *more in rates:
        calc = act * wast
        put(ws, r, a, act); put(ws, r, a + 1, wast); put(ws, r, a + 2, calc); put(ws, r, a + 3, rate); put(ws, r, a + 4, calc * rate)
        if label:
            put(ws, r, lab, label)
        else:  # the row without a name: weight each in the column before the label, nos in the label column
            put(ws, r, lab - 1, more[1]); put(ws, r, lab, more[0])
        total += calc * rate; r += 1
    for label, nos, rate in costs:
        put(ws, r, lab, label); put(ws, r, a + 2, nos); put(ws, r, a + 3, rate); put(ws, r, a + 4, nos * rate)
        total += nos * rate; r += 1
    put(ws, r, a + 4, round(total, 4)); r += 1
    put(ws, r, lab, "Selling price"); put(ws, r, a + 4, f"{selling}/-"); put(ws, r, a + 5, tail)
    if ref_cell:
        put(ws, 12, a + 4, "#REF!")
    wb.save(path)
    return round(total, 4)


def sheet_main_old(path, day="d12-03-2022", title="Model A-100 24v", pri_rate=1100):
    """Older layout (labels in column D). Pry and Scy cannot be told apart from the weights alone, so Table 3 keeps typed values."""
    return coil(path, 4, day, title, ["Pry 0-300T / 18# cp", "Scy: 12T/10# x 2 cp"],
                [("Bobbin", 2.4, 8), ("Bobbin + pry + sen", 5.2, 4), ("Bobbin + pry + Scy", 3.8, 2)],
                [("Pry", 1.0, 1.03, pri_rate), ("Scy", 0.6, 1.03, 700), (None, 5.2, 1.03, 90, 4, 1.3)],
                [("Bobbin", 1, 35), ("clamb", 1, 12)], 2100, tail="note: rate revised")


def sheet_main_new(path, day="d20-08-2024", title="Model B-250 48v split"):
    """Newer layout (labels in column C), with a #REF! error cell, a 'Bobbin, epoxy' name and zero-rate rows."""
    return coil(path, 3, day, title, ["Pry 0-200 T / 14# cp"],
                [("Bobbin, epoxy", 0.4, 1), ("Bobbin + pry + sen", 2.5, 1), ("Bobbin + pry + sen + Scy", 4.9, 1)],
                [("Pry", 2.1, 1.03, 800), ("Scy", 2.4, 1.03, 810), (None, 12.0, 1.03, 0, 3, 4.0)],
                [("Bobbin", 1, 120), ("clamb", 1, 0), ("nut bolt", 4, 0), ("Margin", 1, 200)], 4100, ref_cell=True)


def sheet_simple(path):
    """The simple item | weight | rate | amount layout, two products side by side. Returns the two totals."""
    wb = openpyxl.Workbook(); ws = wb.active
    put(ws, 9, 4, "Model C-12 18v"); put(ws, 9, 9, "Model C-12 12v")
    for c0 in (4, 9):
        for k, h in enumerate(["item", "weight", "rate", "amount"]):
            put(ws, 10, c0 + k, h)
    left = [("copper wire A", 0.09, 520), ("copper wire B", 0.11, 500), ("core", 0.6, 80), ("bobbin", 1, 3), ("clamp", 1, 5),
            ("varnish", 1, 2), ("wire", 1.1, 3), ("nut bolt", None, None), ("paper", 1, 2), ("lead", 1, 2)]
    right = [("copper wire A", 0.02, 450), ("copper wire B", 0.03, 400), ("core", 0.55, 80), ("bobbin", 1, 3), ("clamp", 1, 5),
             ("varnish", 1, 2), ("wire", 1.0, 3), ("nut bolt", None, None), ("paper", 1, 2), ("lead", 1, 2)]
    sums = []
    for c0, items in ((4, left), (9, right)):
        s = 0
        for i, (label, w, rt) in enumerate(items):
            r = 11 + i
            put(ws, r, c0, label)
            if w is not None:
                put(ws, r, c0 + 1, w); put(ws, r, c0 + 2, rt); put(ws, r, c0 + 3, w * rt); s += w * rt
            else:
                put(ws, r, c0 + 3, 0)
        put(ws, 21, c0 + 3, s)  # the line with no name: subtotal
        sums.append(s)
    totals = []
    for c0, s, lab, mar, pack, rnd in ((4, sums[0], 20, 20, 0, -1.5), (9, sums[1], 12, 8, 4, -0.5)):
        wast = round(s * 0.03, 5)
        put(ws, 22, c0, "wastage 3%"); put(ws, 22, c0 + 3, wast)
        put(ws, 23, c0, "labour"); put(ws, 23, c0 + 3, lab)
        put(ws, 24, c0, "margin"); put(ws, 24, c0 + 3, mar)
        put(ws, 25, c0, "packing charge"); put(ws, 25, c0 + 3, pack)
        put(ws, 26, c0, "Round off"); put(ws, 26, c0 + 3, rnd)
        t = round(s + wast + lab + mar + pack + rnd, 4)
        put(ws, 27, c0, "Total"); put(ws, 27, c0 + 3, t)
        totals.append(t)
    put(ws, 29, 4, "കൊടുക്കുന്നവില"); put(ws, 29, 9, "ഇപ്പോൾ കൊടുക്കുന്ന വില"); put(ws, 29, 12, 100)  # 'price given' in another script
    wb.save(path)
    return tuple(totals)


def to_xls(src, dst):
    """The same sheet saved in the old .xls format."""
    import xlwt
    ws = openpyxl.load_workbook(src).active
    wb = xlwt.Workbook(); out = wb.add_sheet("Sheet1")
    for row in ws.iter_rows():
        for c in row:
            if c.value is not None:
                out.write(c.row - 1, c.column - 1, c.value)
    wb.save(dst)


def make_folder(root):
    """A practice folder like the real one: client folders, two layouts, an old .xls, a revised sheet, and two bad files."""
    root = Path(root)
    for sub in ("Northwind Transformers", "Orion Power", "Sunrise Electricals", "M"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    sheet_main_old(root / "Northwind Transformers" / "A-100 24v.xlsx")
    sheet_main_old(root / "Northwind Transformers" / "A-100 24v new rates.xlsx", day="d02-02-2025", pri_rate=1200)  # becomes a 2nd version
    sheet_main_new(root / "Northwind Transformers" / "B-250 48v split.xlsx")
    sheet_simple(root / "Orion Power" / "C-12 sheets.xlsx")
    tmp = root / "Orion Power" / "_tmp.xlsx"
    sheet_main_old(tmp, title="Model A-100 12v", day="d09-11-2023")
    to_xls(tmp, root / "Orion Power" / "A-100 12v old format.xls"); tmp.unlink()
    wb = openpyxl.Workbook(); put(wb.active, 1, 1, "just a note, no costing table"); wb.save(root / "Sunrise Electricals" / "notes.xlsx")
    (root / "Sunrise Electricals" / "damaged.xlsx").write_text("this is not really an Excel file")
    sheet_main_new(root / "M" / "Meridian Controls B-250.xlsx", day="d15-01-2024")  # one-letter folder: the client is in the file name
    return sorted(str(p.relative_to(root)).replace("\\", "/") for p in root.rglob("*") if p.is_file())
