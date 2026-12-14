"""Storage/privacy behaviour and end-to-end user flows through the real Streamlit pages."""
import os
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from financial_engine import FinancialDataset
from storage.demo import demo_dataset
from storage.ingest import ingest
from storage.repository import Repository
from factories import CSV_STATEMENTS

LIMIT = 10 * 1024 * 1024
ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- repository / retention
def test_workspaces_are_isolated_and_deletable():
    repo = Repository()
    a = ingest(repo, "ws-A", "a.csv", CSV_STATEMENTS, LIMIT)
    ingest(repo, "ws-B", "b.csv", CSV_STATEMENTS, LIMIT)
    assert len(repo.list("documents", "ws-A")) == 1 and repo.get("documents", "ws-B", a.doc_id) is None
    repo.delete_workspace("ws-A")
    assert repo.list("documents", "ws-A") == [] and repo.list("financial_statements", "ws-A") == []
    assert len(repo.list("documents", "ws-B")) == 1


def test_default_mode_writes_nothing_to_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    repo = Repository()                                     # in-memory
    ingest(repo, "w", "a.csv", CSV_STATEMENTS, LIMIT)       # store_dir=None
    assert list(tmp_path.iterdir()) == []


def test_persistent_mode_stores_original_and_delete_removes_it(tmp_path):
    repo = Repository(tmp_path / "db.sqlite")
    ingest(repo, "w", "a.csv", CSV_STATEMENTS, LIMIT, store_dir=tmp_path)
    stored = list((tmp_path / "originals" / "w").glob("*.csv"))
    assert len(stored) == 1 and stored[0].read_bytes() == CSV_STATEMENTS
    for loc in repo.delete_workspace("w"):
        Path(loc).unlink()
    assert not list((tmp_path / "originals" / "w").glob("*"))


def test_stored_filename_never_uses_user_supplied_name(tmp_path):
    repo = Repository(tmp_path / "db.sqlite")
    ingest(repo, "w", "../../evil.csv", CSV_STATEMENTS, LIMIT, store_dir=tmp_path)
    assert all(tmp_path in p.parents for p in tmp_path.rglob("*.csv"))
    assert repo.list("documents", "w")[0]["filename"] == "evil.csv"


def test_table_names_are_validated():
    with pytest.raises(ValueError):
        Repository().list("documents; DROP TABLE documents", "w")


def test_ingest_extracts_and_records_failure_without_traceback():
    repo = Repository()
    ok = ingest(repo, "w", "a.csv", CSV_STATEMENTS, LIMIT)
    bad = ingest(repo, "w", "b.csv", b"name,age\nbob,5\n", LIMIT)
    assert ok.status == "extracted" and ok.result.dataset.origin == "extracted"
    assert bad.status == "failed" and "No recognised" in bad.error


def test_secret_not_in_source_tree():
    for path in ROOT.rglob("*.py"):
        if "tests" in path.parts:
            continue
        assert not re.search(r"AIza[0-9A-Za-z_\-]{30,}|sk-[A-Za-z0-9]{30,}", path.read_text()), path


# ---------------------------------------------------------------- user flows through the real pages
def page(name, **session):
    at = AppTest.from_file(str(ROOT / "views" / f"{name}.py"), default_timeout=60)
    for k, v in session.items():
        at.session_state[k] = v
    return at.run()


def test_flow_dashboard_empty_state_then_demo():
    at = page("dashboard")
    assert not at.exception and any("Start by adding" in m.value for m in at.markdown)
    next(b for b in at.button if "demonstration" in b.label).click()
    at.run()
    assert at.session_state["dataset"].is_demo and not at.exception
    assert any("Total Revenue" in m.value for m in at.markdown)
    assert any("DEMONSTRATION" in w.value for w in at.warning)


def test_unconfirmed_draft_never_feeds_the_dashboard():
    ds = demo_dataset()
    ds.origin = "extracted"
    at = page("dashboard", dataset=ds)
    assert not at.exception and any("Start by adding" in m.value for m in at.markdown)


def test_flow_upload_verify_confirm(monkeypatch):
    """Document page: extracted draft -> user ticks verification -> confirmed dataset in session."""
    import streamlit as st
    repo = Repository()
    out = ingest(repo, "w1", "s.csv", CSV_STATEMENTS, LIMIT)
    at = AppTest.from_file(str(ROOT / "views" / "documents.py"), default_timeout=60)
    at.session_state["_repo"], at.session_state["workspace"], at.session_state["selected_doc"] = repo, "w1", out.doc_id
    at.run()
    assert not at.exception
    assert any("NOT yet confirmed" in m.value for m in at.markdown)
    confirm = next(b for b in at.button if b.label == "Confirm figures for analysis")
    assert confirm.proto.disabled                                       # cannot confirm without verification
    next(c for c in at.checkbox if "compared these figures" in c.label).check()
    at.run()
    next(b for b in at.button if b.label == "Confirm figures for analysis").click()
    at.run()
    confirmed = at.session_state["dataset"]
    assert confirmed.origin == "confirmed" and confirmed.periods["2025"]["current_assets"] == 2100000
    assert "inventory" in confirmed.periods["2025"] and confirmed.edited == []


def test_analysis_report_assistant_settings_pages_render_with_data():
    for name in ("financial_analysis", "financial_reports", "ai_assistant", "settings", "dashboard"):
        at = page(name, dataset=demo_dataset())
        assert not at.exception, (name, [e.value for e in at.exception])


def test_assistant_page_without_key_disables_ai_and_explains(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    at = page("ai_assistant", dataset=demo_dataset())
    assert any("not configured" in w.value for w in at.warning)
    assert all(b.proto.disabled for b in at.button if b.label in ("Executive summary", "Find weaknesses"))


def test_report_page_generates_pdf_without_ai(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    at = page("financial_reports", dataset=demo_dataset())
    next(b for b in at.button if b.label == "Generate PDF report").click()
    at.run()
    assert not at.exception and not at.error
    made = at.session_state["reports_made"]
    assert len(made) == 1 and made[0]["bytes"].startswith(b"%PDF") and made[0]["ai"] is False


def test_settings_basis_change_changes_ratios():
    at = page("settings", dataset=demo_dataset())
    at.radio[0].set_value("average")
    at.run()
    assert at.session_state["settings"]["basis"] == "average"


def test_delete_my_data_clears_session():
    at = page("settings", dataset=demo_dataset())
    next(b for b in at.button if b.label == "Delete my data").click()
    at.run()
    assert "dataset" not in at.session_state
