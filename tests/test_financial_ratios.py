"""Calculation engine tests against hand-computed examples."""
import math

import pandas as pd
import pytest

from financial_engine import FinancialDataset, analyze, kpis
from financial_engine.accounting_tools import calculate_depreciation, generate_journal_entry
from financial_engine.audit import detect_anomalies
from financial_engine.statements import (balance_identity, check_period_compatibility, horizontal_analysis,
                                         year_over_year)

Y2024 = {"cash": 400000, "receivables": 800000, "inventory": 600000, "current_assets": 1800000,
         "total_assets": 4000000, "payables": 650000, "current_liabilities": 1000000,
         "total_liabilities": 2000000, "equity": 2000000, "revenue": 5000000, "cogs": 3000000,
         "operating_expenses": 1300000, "interest_expense": 70000, "net_income": 500000}
Y2025 = {"cash": 250000, "receivables": 900000, "inventory": 950000, "current_assets": 2100000,
         "total_assets": 4600000, "payables": 700000, "current_liabilities": 1500000,
         "total_liabilities": 2500000, "equity": 2100000, "revenue": 5500000, "cogs": 3600000,
         "operating_expenses": 1600000, "interest_expense": 90000, "net_income": 200000}


@pytest.fixture
def ds():
    return FinancialDataset(periods={"2024": dict(Y2024), "2025": dict(Y2025)}, origin="confirmed", source="t.csv")


@pytest.fixture
def a(ds):
    return analyze(ds)


# values worked out by hand from Y2025 (closing balances)
EXPECTED_2025 = {
    "gross_margin": 1_900_000 / 5_500_000, "operating_margin": 300_000 / 5_500_000, "net_margin": 200_000 / 5_500_000,
    "roa": 200_000 / 4_600_000, "roe": 200_000 / 2_100_000,
    "current_ratio": 1.4, "quick_ratio": 1_150_000 / 1_500_000, "cash_ratio": 250_000 / 1_500_000,
    "working_capital": 600_000,
    "debt_ratio": 2_500_000 / 4_600_000, "debt_to_equity": 2_500_000 / 2_100_000,
    "equity_ratio": 2_100_000 / 4_600_000, "interest_coverage": 300_000 / 90_000,
    "asset_turnover": 5_500_000 / 4_600_000, "inventory_turnover": 3_600_000 / 950_000,
    "receivables_turnover": 5_500_000 / 900_000, "payables_turnover": 3_600_000 / 700_000,
}


@pytest.mark.parametrize("key,expected", EXPECTED_2025.items())
def test_known_values(a, key, expected):
    assert a.value("2025", key) == pytest.approx(expected, rel=1e-12)


def test_simple_hand_checked_numbers(a):
    assert a.value("2025", "current_ratio") == 1.4
    assert a.value("2024", "current_ratio") == 1.8
    assert a.value("2025", "working_capital") == 600_000
    assert round(a.value("2025", "debt_to_equity"), 4) == 1.1905


def test_every_metric_explains_itself(a):
    for m in a.metrics["2025"]:
        assert m.formula and m.meaning and m.calculation
        if m.available:
            assert m.inputs and m.interpretation or m.category == "cash_flow"


def test_calculation_text_shows_inputs_and_result(a):
    m = a.metric("2025", "current_ratio")
    assert "2,100,000.00 / 1,500,000.00 = 1.40" == m.calculation


def test_average_basis_uses_opening_and_closing(ds):
    a = analyze(ds, basis="average")
    assert a.value("2025", "roa") == pytest.approx(200_000 / 4_300_000)
    assert a.value("2025", "roe") == pytest.approx(200_000 / 2_050_000)
    assert a.value("2025", "asset_turnover") == pytest.approx(5_500_000 / 4_300_000)


def test_average_basis_without_previous_falls_back_and_says_so(ds):
    a = analyze(ds, basis="average")
    m = a.metric("2024", "roa")                       # first period: no opening balance
    assert m.value == pytest.approx(500_000 / 4_000_000)
    assert any("closing balance used" in n for n in m.notes)


# ---------------------------------------------------------------- missing data / zero / negatives
def test_missing_inputs_are_unavailable_not_zero():
    ds = FinancialDataset(periods={"2025": {"revenue": 1000}}, origin="confirmed")
    a = analyze(ds)
    m = a.metric("2025", "net_margin")
    assert m.value is None and m.status == "unavailable" and "Net income" in m.missing
    assert a.value("2025", "current_ratio") is None
    assert "net_income" not in ds.values("2025")       # never silently added as 0


def test_kpis_only_when_data_available():
    ds = FinancialDataset(periods={"2025": {"revenue": 1000, "net_income": 100}}, origin="confirmed")
    keys = {k["key"] for k in kpis(analyze(ds))}
    assert {"revenue", "net_income", "net_margin"} <= keys
    assert not keys & {"current_ratio", "working_capital", "debt_ratio", "operating_cash_flow", "current_assets"}


def test_division_by_zero_is_undefined_not_an_error():
    ds = FinancialDataset(periods={"2025": {"current_assets": 100, "current_liabilities": 0, "revenue": 0,
                                            "net_income": 5}}, origin="confirmed")
    a = analyze(ds)
    assert a.metric("2025", "current_ratio").status == "undefined"
    assert a.metric("2025", "net_margin").status == "undefined"
    assert a.value("2025", "current_ratio") is None


def test_negative_equity_makes_ratios_not_meaningful():
    ds = FinancialDataset(periods={"2025": {"equity": -500, "total_liabilities": 2000, "net_income": 100,
                                            "total_assets": 1500}}, origin="confirmed")
    a = analyze(ds)
    assert a.metric("2025", "debt_to_equity").status == "not_meaningful"
    assert a.metric("2025", "roe").status == "not_meaningful"
    assert a.value("2025", "debt_ratio") == pytest.approx(2000 / 1500)     # positive denominator still fine


def test_net_loss_gives_negative_margin_with_note():
    ds = FinancialDataset(periods={"2025": {"revenue": 1000, "net_income": -150}}, origin="confirmed")
    m = analyze(ds).metric("2025", "net_margin")
    assert m.value == pytest.approx(-0.15) and any("loss" in n for n in m.notes)


def test_no_metric_text_labels_a_company_healthy_or_unhealthy(a):
    text = " ".join((m.interpretation + m.meaning).lower() for p in a.metrics for m in a.metrics[p])
    assert "unhealthy" not in text and "healthy" not in text and "bankrupt" not in text


def test_derived_figures_are_labelled():
    ds = FinancialDataset(periods={"2025": {"revenue": 1000, "cogs": 600, "operating_expenses": 200}}, origin="confirmed")
    a = analyze(ds)
    assert a.value("2025", "gross_margin") == pytest.approx(0.4)
    assert a.value("2025", "operating_margin") == pytest.approx(0.2)
    assert any("Derived" in n for n in a.metric("2025", "gross_margin").notes)


# ---------------------------------------------------------------- cash flow
def test_cash_flow_metrics_and_fallback_to_cash_balance(ds):
    ds.periods["2025"].update({"operating_cash_flow": 300000, "capex": 120000})
    a = analyze(ds)
    assert a.value("2025", "free_cash_flow") == 180000
    assert a.value("2025", "cash_conversion") == pytest.approx(1.5)
    assert a.value("2025", "net_change_in_cash") == -150000            # 250,000 - 400,000
    assert any("Derived" in n for n in a.metric("2025", "net_change_in_cash").notes)
    assert a.value("2024", "net_change_in_cash") is None                # no opening balance: not 0


# ---------------------------------------------------------------- statements
def test_balance_identity_states():
    assert balance_identity(Y2025)["status"] == "balanced"
    bad = dict(Y2025, equity=2000000)
    r = balance_identity(bad)
    assert r["status"] == "unbalanced" and r["difference"] == 100000
    assert balance_identity({"total_assets": 10})["status"] == "unavailable"
    assert balance_identity({"total_assets": 10, "total_liabilities_and_equity": 10})["status"] == "balanced"


def test_year_over_year_handles_zero_negative_and_missing():
    rows = {r["field"]: r for r in year_over_year({"revenue": 0, "net_income": -100, "cash": 5},
                                                  {"revenue": 50, "net_income": -50})}
    assert rows["revenue"]["change_pct"] is None and "zero" in rows["revenue"]["notes"]
    assert rows["net_income"]["change_pct"] == pytest.approx(0.5) and "negative" in rows["net_income"]["notes"]
    assert rows["cash"]["change"] is None and "Not reported" in rows["cash"]["notes"]


def test_year_over_year_flags_unusual():
    rows = {r["field"]: r for r in year_over_year(Y2024, Y2025)}
    assert rows["net_income"]["unusual"] and not rows["revenue"]["unusual"]
    assert rows["revenue"]["change_pct"] == pytest.approx(0.1)


def test_horizontal_analysis(ds):
    row = next(r for r in horizontal_analysis(ds.periods) if r["field"] == "revenue")
    assert row["vs_base_pct"]["2025"] == pytest.approx(0.1)


def test_period_compatibility_warnings():
    assert not check_period_compatibility("2024", "2025")
    assert "not consecutive" in check_period_compatibility("2022", "2025")[0]
    assert "earlier" in check_period_compatibility("2025", "2024")[0]
    assert check_period_compatibility("a", "b")


def test_risk_rules_trigger_and_stay_quiet(a):
    titles = [r.title for r in a.risks["2025"]]
    assert "Sharp fall in profit" in titles and "Inventory growing faster than revenue" in titles
    assert "Net loss" not in titles
    assert a.risks["2024"] == []


# ---------------------------------------------------------------- preserved accounting / audit tools
def test_depreciation_and_journal():
    sl = calculate_depreciation(1000, 100, 3)["schedule"]
    assert sl[-1]["book_value"] == 100 and sl[0]["depreciation"] == 300
    db = calculate_depreciation(1000, 100, 5, "declining_balance")["schedule"]
    assert db[-1]["book_value"] == pytest.approx(100, abs=0.01)
    assert "error" in calculate_depreciation(1000, 2000, 3)
    assert "error" in generate_journal_entry("x", [{"debit": 5}])
    assert "error" in generate_journal_entry("x", [{"debit": float("nan")}, {"credit": 1}])
    assert generate_journal_entry("x", [{"debit": 5}, {"credit": 5}])["total"] == 5


def test_anomaly_detection():
    df = pd.DataFrame({"date": ["2025-03-02", "2025-03-04", "2025-03-13", "bad"],
                       "description": list("abcd"), "amount": [12000, 12000, 480000, 5], "party": ["A", "A", "C", "D"],
                       "approved_by": ["M", "M", None, "M"]})
    r = detect_anomalies(df)
    kinds = {f["indicator"] for f in r["flags"]}
    assert "Possible duplicate" in kinds and any("approver" in k for k in kinds)
    assert r["unreadable_rows"] == 1
    assert "error" in detect_anomalies(pd.DataFrame({"x": [1]}))
