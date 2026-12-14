"""Session state access. Everything user-specific lives in st.session_state (memory), never in module globals."""
from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Optional

import streamlit as st

import config
from ai_engine.assistant import Assistant
from ai_engine.tools import AIContext
from financial_engine import analyze
from financial_engine.engine import Analysis
from financial_engine.models import FinancialDataset
from storage.repository import Repository

ss = st.session_state


@st.cache_resource
def _file_repository() -> Repository:
    return Repository(config.STORAGE / "finpilot.db")


def repo() -> Repository:
    """In-memory repository per browser session (default) or a file DB for private installs."""
    if config.PERSISTENT:
        return _file_repository()
    if "_repo" not in ss:
        ss["_repo"] = Repository()
    return ss["_repo"]


def workspace_id() -> str:
    return config.WORKSPACE or ss.setdefault("workspace", uuid.uuid4().hex)


def settings() -> dict:
    return ss.setdefault("settings", {"basis": "closing"})


def dataset() -> Optional[FinancialDataset]:
    """The CONFIRMED (or demo) dataset used for all analysis. Unconfirmed drafts are never returned."""
    ds = ss.get("dataset")
    return ds if ds is not None and ds.is_confirmed else None


def set_dataset(ds: FinancialDataset) -> None:
    ss["dataset"] = ds
    for key in ("_analysis", "report_ai", "chat_greeted"):
        ss.pop(key, None)


def analysis() -> Optional[Analysis]:
    ds = dataset()
    if ds is None:
        return None
    key = (id(ds), settings()["basis"])
    cached = ss.get("_analysis")
    if cached is None or cached[0] != key:
        ss["_analysis"] = (key, analyze(ds, settings()["basis"]))
    return ss["_analysis"][1]


def ai_context() -> AIContext:
    return AIContext(dataset=dataset(), basis=settings()["basis"], transactions=ss.get("transactions"))


def assistant() -> Assistant:
    return Assistant()


def load_demo() -> None:
    from storage.demo import demo_dataset
    set_dataset(demo_dataset())


def delete_all_user_data() -> None:
    """Remove this session's data from memory and, in persistent mode, from the database and disk."""
    ws = workspace_id()
    for location in repo().delete_workspace(ws):
        try:
            Path(location).unlink(missing_ok=True)
        except OSError:
            pass
    for key in list(ss.keys()):
        if key not in ("workspace", "_repo"):
            del ss[key]
