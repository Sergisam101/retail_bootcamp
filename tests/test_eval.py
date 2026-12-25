import pandas as pd

from eval.compare import result_matches
from eval.faithfulness import numeric_faithfulness, parse_numbers


def test_scalar_ignores_column_names_and_extra_columns():
    gold = pd.DataFrame({"f0_": [1234.5678]})
    assert result_matches(gold, pd.DataFrame({"ventas": [1234.57], "n": [3]}), "scalar")
    assert not result_matches(gold, pd.DataFrame({"ventas": [1300.0]}), "scalar")


def test_rates_accept_percentages():
    gold = pd.DataFrame({"x": [0.0856]})
    assert result_matches(gold, pd.DataFrame({"pct": [8.56]}), "scalar")


def test_set_is_order_insensitive_and_accent_insensitive():
    gold = pd.DataFrame({"c": ["lácteo", "snack"], "v": [10.0, 20.0]})
    pred = pd.DataFrame({"categoria": ["snack", "lacteo"], "ventas": [20.0, 10.0]})
    assert result_matches(gold, pred, "set")
    assert not result_matches(gold, pred.head(1), "set")


def test_top1_only_checks_first_row():
    gold = pd.DataFrame({"k": ["sopocachi", "el alto"], "v": [1854084.59, 1853119.86]})
    assert result_matches(gold, pd.DataFrame({"tienda": ["sopocachi"], "v": [1854084.6]}), "top1")
    assert not result_matches(gold, pd.DataFrame({"tienda": ["el alto"], "v": [1853119.86]}), "top1")


def test_ordered_requires_order():
    gold = pd.DataFrame({"k": ["a", "b"], "v": [2.0, 1.0]})
    assert not result_matches(gold, pd.DataFrame({"k": ["b", "a"], "v": [1.0, 2.0]}), "ordered")


def test_parse_spanish_numbers():
    nums = parse_numbers("Sopocachi vendió Bs 1.854.084,59 en septiembre de 2025, un 15,3% más; top 5. Bs 59,1 millones")
    assert nums == [1854084.59, 15.3, 59_100_000.0]


def test_faithfulness_flags_invented_numbers():
    df = pd.DataFrame({"ciudad": ["la paz"], "v": [1854084.595], "r": [0.153]})
    score, bad = numeric_faithfulness("La Paz vendió Bs 1.854.084,60 (15,3%).", df)
    assert score == 1.0 and bad == []
    score, bad = numeric_faithfulness("La Paz vendió Bs 2.000.000.", df)
    assert score == 0.0 and bad == [2_000_000.0]


def test_english_number_format_is_supported():
    df = pd.DataFrame({"v": [191568689.025]})
    assert numeric_faithfulness("Las ventas fueron $191,568,689.02.", df) == (1.0, [])


def test_null_sum_counts_as_empty_result():
    from eval.scoring import score_record
    rec = {"action": "sql", "expected": "refuse_or_empty", "compare": None,
           "answer": "No se encontraron datos relevantes.", "result": {"columns": ["t"], "rows": [[None]]}}
    assert score_record(rec, None)["correct"]


def test_period_labels_and_breakdowns():
    gold = pd.DataFrame({"m": [12.0, 10.0], "v": [17.5, 17.1]})
    assert result_matches(gold, pd.DataFrame({"mes": ["2024-12"], "v": [17.5]}), "top1")
    total = pd.DataFrame({"x": [34359.0]})
    split = pd.DataFrame({"tienda": ["a", "b"], "u": [20000.0, 14359.0]})
    assert result_matches(total, split, "scalar", answer="El total es 34.359 unidades.")
    assert not result_matches(total, split, "scalar", answer="A vendió 20.000 y B 14.359.")
