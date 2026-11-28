"""Peejay costing engine: pure calculation logic, no web or database code.

Table 1 rows -> single weights -> Table 2 (each item's own value).
Table 3/4 helpers for wastage, rate and totals.
"""
from decimal import Decimal as D

TOL = D("0.0005")


def _name(s: str) -> str:
    return " ".join(s.strip().lower().split())


def solve_items(rows):
    """rows: [{"items": ["bobbin", "pri"], "weight": "2.3", "nos": "2"}, ...]
    Rows can be in any order. Returns:
      values     {item: Decimal}      items we could separate
      explain    {item: [str, ...]}   the steps that gave each value, so a person can check it
      unresolved [{"items": [...], "value": Decimal, "hint": str}]
      warnings   [str]
    """
    eqs, trace, warnings = {}, {}, []
    disp, order = {}, []  # lower-case name -> name as typed; order of first appearance

    def label(key):
        return " + ".join(disp[n] for n in sorted(key, key=order.index))

    def group(key):  # brackets round several items, so "(Bobbin + Pri) − Bobbin" reads clearly
        return f"({label(key)})" if len(key) > 1 else label(key)

    def steps(*lists, last):
        out = []
        for lst in lists:
            for t in lst:
                if t not in out:
                    out.append(t)
        return out + [last]

    for r in rows:
        names = [i.strip() for i in r.get("items", []) if _name(i)]
        key = frozenset(_name(i) for i in names)
        if not key or r.get("weight") in (None, ""):
            continue  # half-typed row: ignore for now
        for n in names:
            if _name(n) not in disp:
                disp[_name(n)] = n
                order.append(_name(n))
        nos = D(str(r.get("nos") or 1))
        if nos == 0:
            warnings.append("Nos cannot be 0")
            continue
        w = D(str(r["weight"]))
        val = w / nos
        if key in eqs and abs(eqs[key] - val) > TOL:
            warnings.append(f"{label(key)} entered twice with different values")
            continue
        eqs[key] = val
        if r.get("manual"):
            trace[key] = [f"{label(key)} = {_fmt(w)} (typed by you)"]
        elif nos == 1:
            trace[key] = [f"{label(key)} = {_fmt(w)}"]
        else:
            trace[key] = [f"{label(key)} = {_fmt(w)} ÷ {_fmt(nos)} = {_fmt(val)}"]

    known, changed = {}, True
    while changed:
        changed = False
        # a smaller set inside a bigger one: their difference is a new fact
        for a, va in list(eqs.items()):
            for b, vb in list(eqs.items()):
                if a < b and (b - a) not in eqs:
                    d = b - a
                    eqs[d] = vb - va
                    trace[d] = steps(trace[a], trace[b], last=(
                        f"{label(d)} = {group(b)} {_fmt(vb)} − {group(a)} {_fmt(va)} = {_fmt(eqs[d])}"))
                    changed = True
        for k, v in list(eqs.items()):
            if len(k) == 1:
                known.setdefault(next(iter(k)), v)
        # remove items we already know from the other sets
        for k, v in list(eqs.items()):
            unk = frozenset(x for x in k if x not in known)
            if unk and unk != k and unk not in eqs:
                kn = frozenset(x for x in k if x in known)
                eqs[unk] = v - sum(known[x] for x in kn)
                trace[unk] = steps(trace[k], *[trace[frozenset({x})] for x in kn], last=(
                    f"{label(unk)} = {group(k)} {_fmt(v)} − {group(kn)} {_fmt(sum(known[x] for x in kn))} = {_fmt(eqs[unk])}"))
                changed = True

    for name, v in known.items():
        if v < 0:
            warnings.append(f"{name} came out negative; please check the weights")

    groups = [k for k in eqs if len(k) > 1 and not any(x in known for x in k)]
    unresolved = []
    for g in groups:
        if any(h < g for h in groups):
            continue  # keep only the smallest groups
        unresolved.append({
            "items": sorted(g),
            "value": eqs[g],
            "hint": f"Can't separate {' and '.join(sorted(g))} yet. Add a row with only some of them, or type one value yourself.",
        })
    explain = {name: trace[frozenset({name})] for name in known}
    return {"values": known, "explain": explain, "unresolved": unresolved, "warnings": warnings}


def weight_line(actual, wastage, rate):
    """Table 3: calculating = actual x wastage; total = calculating x rate."""
    calc = D(str(actual)) * D(str(wastage))
    return {"calculating": calc, "total": calc * D(str(rate))}


def amount_line(nos, rate):
    """Table 4: amount = nos x rate."""
    return D(str(nos)) * D(str(rate))


# ---------------------------------------------------------------------------
# Whole-sheet calculation (what the API calls every time the user types)
# ---------------------------------------------------------------------------
def _num(x):
    if x is None or str(x).strip() == "":
        return None
    try:
        return D(str(x).strip())
    except Exception:
        return None


def _fmt(d):
    if d is None:
        return None
    s = format(d.quantize(D("0.00001")).normalize(), "f")
    return s


def compute_sheet(data):
    """data = {
      "weights":  [{"items": [...], "weight": "", "nos": ""}],   Table 1
      "manual":   {"scy": "0.8"},   typed values that help split an item
      "rates":    [{"item": "pri", "actual": "", "nos": "1", "wastage": "1.03", "rate": "800"}],  Table 3
      "costs":    [{"item": "clamb", "nos": "1", "rate": "30"}],  Table 4
    }
    "actual" in a Table 3 row is an optional local override: it changes only that row.
    """
    weights = list(data.get("weights", []))
    for name, v in (data.get("manual") or {}).items():
        if _num(v) is not None:
            weights.append({"items": [name], "weight": str(v), "nos": "1", "manual": True})
    solved = solve_items(weights)
    values = solved["values"]

    single = []
    for r in data.get("weights", []):
        w, n = _num(r.get("weight")), _num(r.get("nos") or 1)
        single.append(_fmt(w / n) if w is not None and n else None)

    lines, rate_rows = [], []
    for i, r in enumerate(data.get("rates", [])):
        key = _name(r.get("item", ""))
        base = _num(r.get("actual"))
        if base is None and key in values:
            base = values[key] * (_num(r.get("nos")) or 1)
        wastage = _num(r.get("wastage")) or D(1)
        rate = _num(r.get("rate"))
        calc = base * wastage if base is not None else None
        total = calc * rate if calc is not None and rate is not None else None
        rate_rows.append({"item": r.get("item", ""), "actual": _fmt(base),
                          "calculating": _fmt(calc), "total": _fmt(total)})
        amt = _num(r.get("total_override"))
        amt = total if amt is None else amt
        if amt is not None:
            lines.append({"name": r.get("item", ""), "amount": _fmt(amt), "computed": _fmt(total), "from": "rate", "index": i})

    cost_rows = []
    for i, r in enumerate(data.get("costs", [])):
        n, rt = _num(r.get("nos") or 1), _num(r.get("rate"))
        computed = n * rt if n is not None and rt is not None else None
        cost_rows.append({"item": r.get("item", ""), "amount": _fmt(computed)})
        amt = _num(r.get("amount_override"))
        amt = computed if amt is None else amt
        if amt is not None:
            lines.append({"name": r.get("item", ""), "amount": _fmt(amt), "computed": _fmt(computed), "from": "cost", "index": i})

    for i, e in enumerate(data.get("extra_lines", [])):
        lines.append({"name": e.get("name", ""), "amount": _fmt(_num(e.get("amount"))), "computed": None, "from": "extra", "index": i})

    grand = sum((D(l["amount"]) for l in lines if l["amount"] is not None), D(0))
    return {
        "single_weights": single,
        "items": {k: _fmt(v) for k, v in values.items()},
        "explain": solved["explain"],
        "unresolved": [{**u, "value": _fmt(u["value"])} for u in solved["unresolved"]],
        "warnings": solved["warnings"],
        "rate_rows": rate_rows,
        "cost_rows": cost_rows,
        "total_lines": lines,
        "grand_total": _fmt(grand),
    }
