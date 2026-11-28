from decimal import Decimal as D
from costing import solve_items, weight_line, amount_line, compute_sheet


def near(a, b):
    return abs(a - D(str(b))) < D("0.0001")


def test_rows_in_any_order():
    r = solve_items([
        {"items": ["Bobbin"], "weight": "2.4", "nos": "8"},
        {"items": ["Bobbin", "Pri", "Scy"], "weight": "3.8", "nos": "2"},
        {"items": ["Bobbin", "Pri"], "weight": "5.2", "nos": "4"},
    ])  # given out of order on purpose
    assert near(r["values"]["bobbin"], 0.3)
    assert near(r["values"]["pri"], 1.0)
    assert near(r["values"]["scy"], 0.6)


def test_one_piece_per_row():
    r = solve_items([
        {"items": ["Bobbin"], "weight": "0.4", "nos": "1"},
        {"items": ["Bobbin", "Pri"], "weight": "2.5", "nos": "1"},
        {"items": ["Bobbin", "Pri", "Scy"], "weight": "4.9", "nos": "1"},
    ])
    assert near(r["values"]["pri"], 2.1) and near(r["values"]["scy"], 2.4)


def test_half_data_leaves_blank():
    # only Bobbin and Bobbin+Pri+Scy: Pri and Scy cannot be told apart
    r = solve_items([
        {"items": ["Bobbin"], "weight": "0.6", "nos": "2"},
        {"items": ["Bobbin", "Pri", "Scy"], "weight": "3.2", "nos": "2"},
    ])
    assert list(r["values"]) == ["bobbin"]
    assert r["unresolved"][0]["items"] == ["pri", "scy"]
    assert near(r["unresolved"][0]["value"], 1.3)


def test_typing_in_progress():
    r = solve_items([{"items": ["Bobbin"], "weight": "", "nos": ""}])
    assert r["values"] == {} and r["unresolved"] == []


def test_table3_and_4():
    t = weight_line("2.1", "1.03", 800)
    assert near(t["calculating"], 2.163) and near(t["total"], 1730.4)
    assert near(weight_line("0.6", "1.03", 700)["total"], 432.6)
    assert amount_line(4, 6) == 24


def test_full_sheet():
    out = compute_sheet({
        "weights": [
            {"items": ["Bobbin"], "weight": "2.4", "nos": "8"},
            {"items": ["Bobbin", "Pri"], "weight": "5.2", "nos": "4"},
            {"items": ["Bobbin", "Pri", "Scy"], "weight": "3.8", "nos": "2"},
        ],
        "rates": [
            {"item": "Pri", "nos": "1", "wastage": "1.03", "rate": "1100"},
            {"item": "Scy", "nos": "1", "wastage": "1.03", "rate": "700"},
        ],
        "costs": [{"item": "Labour", "nos": "1", "rate": "40"}],
    })
    assert out["single_weights"][0] == "0.3"
    assert out["items"]["pri"] == "1"
    assert out["rate_rows"][0]["total"] == "1133"
    assert out["rate_rows"][1]["total"] == "432.6"
    assert out["grand_total"] == "1605.6"


def test_manual_value_splits_group():
    out = compute_sheet({
        "weights": [{"items": ["Bobbin"], "weight": "0.6", "nos": "2"},
                    {"items": ["Bobbin", "Pri", "Scy"], "weight": "3.2", "nos": "2"}],
        "manual": {"pri": "0.5"},
    })
    assert out["items"]["scy"] == "0.8" and out["unresolved"] == []


def test_explanations_let_you_check_the_value():
    out = solve_items([
        {"items": ["Bobbin"], "weight": "2.4", "nos": "8"},
        {"items": ["Bobbin", "Pri"], "weight": "5.2", "nos": "4"},
    ])
    assert out["explain"]["bobbin"] == ["Bobbin = 2.4 ÷ 8 = 0.3"]
    assert out["explain"]["pri"][-1] == "Pri = (Bobbin + Pri) 1.3 − Bobbin 0.3 = 1"
    assert "Bobbin + Pri = 5.2 ÷ 4 = 1.3" in out["explain"]["pri"]


def test_total_lines_overrides_and_extra_lines():
    out = compute_sheet({
        "weights": [{"items": ["Bobbin"], "weight": "2.4", "nos": "8"}],
        "rates": [{"item": "Bobbin", "nos": "1", "wastage": "1.03", "rate": "100"}],
        "costs": [{"item": "Labour", "nos": "1", "rate": "40"}, {"item": "Margin", "nos": "1", "rate": ""}],
        "extra_lines": [{"name": "Packing", "amount": "10"}, {"name": "Round off", "amount": "-0.5"}],
    })
    assert [(l["name"], l["amount"]) for l in out["total_lines"]] == [
        ("Bobbin", "30.9"), ("Labour", "40"), ("Packing", "10"), ("Round off", "-0.5")]  # blank Margin is left out
    assert out["grand_total"] == "80.4"
    # typing a different amount on a line changes only the total, not Table 3
    out = compute_sheet({
        "weights": [{"items": ["Bobbin"], "weight": "2.4", "nos": "8"}],
        "rates": [{"item": "Bobbin", "wastage": "1.03", "rate": "100", "total_override": "20"}],
    })
    assert out["rate_rows"][0]["total"] == "30.9" and out["grand_total"] == "20"
