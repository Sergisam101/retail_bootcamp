import pytest

from agent.semantic import SemanticLayer

S = SemanticLayer()


@pytest.mark.parametrize("question,expected", [
    ("¿Qué tienda vendió más en septiembre?", "net_revenue"),          # v1 router missed "vendió"
    ("¿Cuántas unidades de té helado se vendieron en Santa Cruz?", "units_sold"),
    ("¿Cuál fue el ticket promedio en La Paz?", "avg_ticket"),
    ("¿Cuántas transacciones hubo ayer?", "tickets"),
    ("¿Cuál es el pronóstico de agua embotellada para la próxima semana?", "forecast_units"),
    ("¿Qué tan preciso es el pronóstico?", "forecast_wmape"),
    ("¿Cómo afectan los feriados a las ventas?", "holiday_lift"),
    ("¿Cuánto crecieron las ventas vs el año pasado?", "growth_pct"),
    ("¿Qué porcentaje de las ventas fue en promoción?", "promo_revenue_share"),
])
def test_retrieves_expected_metric(question, expected):
    assert expected in [m.name for m in S.retrieve(question)]


def test_default_metrics_when_nothing_matches():
    assert [m.name for m in S.retrieve("¿Cómo nos fue en marzo?")] == ["net_revenue", "units_sold"]


@pytest.mark.parametrize("question", [
    "¿Cuál es el margen de las galletas?",
    "¿Qué tienda tiene más utilidad?",
    "¿Cuántos clientes compraron leche?",
    "¿Cuánto stock queda de pan de molde?",
])
def test_flags_unsupported_concepts(question):
    assert S.unsupported_hits(question)


def test_does_not_flag_normal_questions():
    assert not S.unsupported_hits("¿Cuáles fueron las ventas de Cochabamba en agosto?")
