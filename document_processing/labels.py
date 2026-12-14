"""Mapping of statement line labels (English and French / Algerian SCF) to FinPilot fields.

Matching is exact on a normalised label (accents, case, punctuation and notes removed), so a
label is never mapped to the wrong field by a loose partial match. Lines that do not match are
reported to the user as 'unrecognised' instead of being guessed.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional

SYNONYMS: Dict[str, List[str]] = {
    "cash": ["cash", "cash and cash equivalents", "cash and equivalents", "cash and bank", "cash at bank",
             "cash and bank balances", "cash and cash equivalent", "tresorerie", "disponibilites",
             "tresorerie et equivalents de tresorerie", "banque", "banques"],
    "receivables": ["receivables", "accounts receivable", "trade receivables", "trade and other receivables",
                    "debtors", "trade debtors", "net receivables", "accounts receivable net",
                    "clients", "creances clients", "clients et comptes rattaches",
                    "creances clients et comptes rattaches", "creances"],
    "inventory": ["inventory", "inventories", "stock", "stocks", "merchandise inventory", "inventories net",
                  "stocks et encours", "stocks et en cours", "marchandises"],
    "current_assets": ["current assets", "total current assets", "actifs courants", "total actifs courants",
                       "actif courant", "total actif courant", "actif circulant", "total actif circulant"],
    "total_assets": ["total assets", "assets total", "total actif", "total de l actif", "total actifs",
                     "total general actif", "total general de l actif", "total general des actifs"],
    "payables": ["payables", "accounts payable", "trade payables", "trade and other payables", "creditors",
                 "trade creditors", "fournisseurs", "fournisseurs et comptes rattaches", "dettes fournisseurs"],
    "current_liabilities": ["current liabilities", "total current liabilities", "passifs courants",
                            "total passifs courants", "passif courant", "total passif courant",
                            "dettes a court terme"],
    "total_liabilities": ["total liabilities", "liabilities total", "total dettes"],
    "equity": ["equity", "total equity", "shareholders equity", "total shareholders equity",
               "stockholders equity", "total stockholders equity", "owners equity", "capitaux propres",
               "total capitaux propres", "total des capitaux propres", "fonds propres", "total fonds propres"],
    "total_liabilities_and_equity": ["total liabilities and equity", "total equity and liabilities",
                                     "total liabilities and shareholders equity", "total passif",
                                     "total general passif", "total general du passif", "total passifs"],
    "interest_bearing_debt": ["interest bearing debt", "interest bearing borrowings", "borrowings",
                              "total borrowings", "total debt", "financial debt", "loans and borrowings",
                              "emprunts et dettes financieres", "dettes financieres", "emprunts"],
    "revenue": ["revenue", "revenues", "sales", "net sales", "total revenue", "total revenues", "turnover",
                "net revenue", "sales revenue", "chiffre d affaires", "ventes et produits annexes",
                "chiffre d affaires net"],
    "cogs": ["cost of sales", "cost of goods sold", "cogs", "cost of revenue", "cost of goods", "cost of sale",
             "cout des ventes", "cout d achat des marchandises vendues"],
    "gross_profit": ["gross profit", "gross income", "marge brute"],
    "operating_expenses": ["operating expenses", "opex", "total operating expenses", "operating costs",
                           "selling general and administrative expenses", "sg and a", "sga",
                           "selling and administrative expenses", "charges d exploitation",
                           "total charges d exploitation"],
    "operating_income": ["operating income", "operating profit", "ebit", "income from operations",
                         "operating result", "profit from operations", "resultat operationnel",
                         "resultat d exploitation"],
    "interest_expense": ["interest expense", "interest expenses", "finance costs", "finance cost",
                         "financial expenses", "interest and finance charges", "charges financieres",
                         "charges d interets"],
    "total_expenses": ["total expenses", "total costs", "total costs and expenses", "total charges"],
    "net_income": ["net income", "net profit", "net profit for the year", "profit for the year",
                   "net earnings", "net result", "profit after tax", "profit for the period",
                   "net income loss", "net profit loss", "resultat net", "resultat net de l exercice",
                   "resultat de l exercice", "benefice net"],
    "operating_cash_flow": ["operating cash flow", "net cash from operating activities",
                            "cash flow from operating activities", "net cash provided by operating activities",
                            "net cash flows from operating activities", "cash flows from operating activities",
                            "flux de tresorerie provenant des activites operationnelles",
                            "flux de tresorerie lies a l activite",
                            "flux de tresorerie net provenant des activites operationnelles"],
    "investing_cash_flow": ["investing cash flow", "net cash from investing activities",
                            "cash flow from investing activities", "net cash used in investing activities",
                            "net cash flows from investing activities",
                            "flux de tresorerie lies aux activites d investissement",
                            "flux de tresorerie net provenant des activites d investissement"],
    "financing_cash_flow": ["financing cash flow", "net cash from financing activities",
                            "cash flow from financing activities", "net cash used in financing activities",
                            "net cash flows from financing activities",
                            "flux de tresorerie lies aux activites de financement",
                            "flux de tresorerie net provenant des activites de financement"],
    "net_change_in_cash": ["net change in cash", "net increase in cash", "net increase in cash and cash equivalents",
                           "net change in cash and cash equivalents", "net cash flow", "change in cash",
                           "net increase decrease in cash and cash equivalents",
                           "net decrease increase in cash and cash equivalents",
                           "net increase decrease in cash", "increase decrease in cash",
                           "variation de tresorerie de la periode", "variation de la tresorerie nette de la periode"],
    "capex": ["capital expenditure", "capital expenditures", "capex", "purchase of property plant and equipment",
              "purchase of fixed assets", "acquisition of fixed assets", "acquisitions d immobilisations",
              "decaissements sur acquisition d immobilisations"],
}


def normalize_label(raw) -> str:
    s = unicodedata.normalize("NFKD", str(raw).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("&", " and ").replace("’", " ").replace("'", " ")
    s = re.sub(r"\(\s*notes?\b[^)]*\)", " ", s)             # "(Note 5)"
    s = re.sub(r"\bnotes?\s*\d+\b", " ", s)
    s = re.sub(r"^\s*(?:\d+|[a-z]|[ivx]+)[.)]\s+", " ", s)  # "1. ", "a) ", "ii. "
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


_LOOKUP: Dict[str, str] = {}
for _field, _phrases in SYNONYMS.items():
    for _p in _phrases:
        _key = normalize_label(_p)
        if _key in _LOOKUP and _LOOKUP[_key] != _field:
            raise RuntimeError(f"Label '{_p}' maps to two fields: {_LOOKUP[_key]} and {_field}")
        _LOOKUP[_key] = _field


def match_label(raw) -> Optional[str]:
    """Return the FinPilot field for a statement line label, or None."""
    return _LOOKUP.get(normalize_label(raw))


HEADER_WORDS = {"item", "items", "description", "designation", "rubrique", "rubriques", "libelle", "intitule",
                "poste", "postes", "line item", "line items", "notes", "note", "account", "accounts",
                "particulars", "in thousands", "in millions", "balance sheet", "income statement",
                "cash flow statement", "bilan", "compte de resultat", "actif", "passif"}


def is_header_word(raw) -> bool:
    return normalize_label(raw) in HEADER_WORDS
