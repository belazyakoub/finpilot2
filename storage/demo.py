"""Clearly labelled demonstration data (a fictional company). Never mixed with real analysis."""
from financial_engine.models import FinancialDataset


def demo_dataset() -> FinancialDataset:
    return FinancialDataset(
        periods={
            "2023": {"cash": 300000, "receivables": 700000, "inventory": 500000, "current_assets": 1700000,
                     "total_assets": 3600000, "payables": 600000, "current_liabilities": 950000,
                     "total_liabilities": 1800000, "equity": 1800000, "revenue": 4600000, "cogs": 2700000,
                     "operating_expenses": 1200000, "interest_expense": 60000, "net_income": 450000,
                     "operating_cash_flow": 520000, "investing_cash_flow": -300000, "financing_cash_flow": -100000,
                     "net_change_in_cash": 120000, "capex": 280000},
            "2024": {"cash": 400000, "receivables": 800000, "inventory": 600000, "current_assets": 1800000,
                     "total_assets": 4000000, "payables": 650000, "current_liabilities": 1000000,
                     "total_liabilities": 2000000, "equity": 2000000, "revenue": 5000000, "cogs": 3000000,
                     "operating_expenses": 1300000, "interest_expense": 70000, "net_income": 500000,
                     "operating_cash_flow": 560000, "investing_cash_flow": -350000, "financing_cash_flow": -110000,
                     "net_change_in_cash": 100000, "capex": 330000},
            "2025": {"cash": 250000, "receivables": 900000, "inventory": 950000, "current_assets": 2100000,
                     "total_assets": 4600000, "payables": 700000, "current_liabilities": 1500000,
                     "total_liabilities": 2500000, "equity": 2100000, "revenue": 5500000, "cogs": 3600000,
                     "operating_expenses": 1600000, "interest_expense": 90000, "net_income": 200000,
                     "operating_cash_flow": -80000, "investing_cash_flow": -250000, "financing_cash_flow": 180000,
                     "net_change_in_cash": -150000, "capex": 240000}},
        currency="DZD", unit="units", source="Demonstration data (fictional company)", origin="demo",
        company="Demo Company (fictional)",
        warnings=["These figures are invented for demonstration. Do not use them for any real decision."])
