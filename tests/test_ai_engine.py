"""AI layer: tool use against the real engine, grounding, failure handling. A scripted fake client replaces the model."""
import json
from types import SimpleNamespace

import httpx
import openai
import pytest

from ai_engine.analysis import report_commentary
from ai_engine.assistant import Assistant, map_error
from ai_engine.grounding import find_ungrounded
from ai_engine.prompts import GROUNDING_RULES, build_system_prompt
from ai_engine.tools import AIContext, run_tool
from financial_engine import FinancialDataset
from storage.demo import demo_dataset
from utils.error_handler import AIServiceError


class Msg:
    def __init__(self, content=None, calls=None):
        self.content, self.tool_calls = content, calls or None

    def model_dump(self, exclude_none=True):
        d = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            d["tool_calls"] = [{"id": c.id, "type": "function", "function": {"name": c.function.name,
                                                                            "arguments": c.function.arguments}} for c in self.tool_calls]
        return d


def call(name, args, cid="c1"):
    return SimpleNamespace(id=cid, function=SimpleNamespace(name=name, arguments=json.dumps(args) if not isinstance(args, str) else args))


class FakeClient:
    def __init__(self, script):
        self.script, self.requests = list(script), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.requests.append(json.loads(json.dumps(kw, default=str)))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return SimpleNamespace(choices=[SimpleNamespace(message=step)])


def make(script, dataset=None, **kw):
    client = FakeClient(script)
    return Assistant(settings={"api_key": "k", "model": "m", "base_url": "u", "timeout": 5}, client=client), client, \
        AIContext(dataset=dataset if dataset is not None else demo_dataset(), **kw)


Q = [{"role": "user", "content": "What is the current ratio?"}]


# ---------------------------------------------------------------- grounded answer through the real engine
def test_tool_result_comes_from_the_engine_and_answer_is_grounded():
    assistant, client, ctx = make([Msg(calls=[call("calculate_financial_ratios", {"period": "2025", "category": "liquidity"})]),
                                   Msg("The current ratio for 2025 is 1.40 (2,100,000 / 1,500,000).")])
    ans = assistant.ask(Q, ctx)
    tool_msg = next(m for m in client.requests[1]["messages"] if m["role"] == "tool")
    payload = json.loads(tool_msg["content"])
    cr = next(m for m in payload["metrics"] if m["key"] == "current_ratio")
    assert cr["value"] == 1.4 and cr["formula"] == "Current assets / Current liabilities"
    assert ans.tools_used == ["calculate_financial_ratios"] and ans.ungrounded == [] and ans.warnings == []
    assert any("Demonstration data" in s for s in ans.sources)


def test_fabricated_figures_are_flagged():
    assistant, _, ctx = make([Msg(calls=[call("calculate_financial_ratios", {"period": "2025"})]),
                              Msg("Revenue was 9,876,543 DA and ROE reached 37.2%, current ratio 1.40.")])
    ans = assistant.ask(Q, ctx)
    assert "9,876,543" in ans.ungrounded and "37.2%" in ans.ungrounded and "1.40" not in ans.ungrounded
    assert ans.warnings and "could not be traced" in ans.warnings[0]


def test_figures_without_any_tool_call_are_flagged():
    assistant, _, ctx = make([Msg("Your net margin is 12.5% and revenue 1,234,567.")])
    assert assistant.ask(Q, ctx).ungrounded == ["12.5%", "1,234,567"]


def test_tutor_mode_does_not_flag_invented_exercise_figures():
    assistant, _, ctx = make([Msg("Exercise: a machine costs 500,000 DA with salvage 50,000.")], dataset=None)
    assert assistant.ask(Q, ctx, mode="tutor").ungrounded == []


# ---------------------------------------------------------------- no data / unconfirmed data
def test_no_data_prompt_and_tools_refuse():
    assistant, client, ctx = make([Msg(calls=[call("calculate_financial_ratios", {"period": "2025"})]),
                                   Msg("I need a confirmed document first.")], dataset=FinancialDataset())
    ctx.dataset = None
    ans = assistant.ask(Q, ctx)
    system = client.requests[0]["messages"][0]["content"]
    assert "no confirmed financial statements" in system
    tool_msg = next(m for m in client.requests[1]["messages"] if m["role"] == "tool")
    assert "No confirmed financial data" in json.loads(tool_msg["content"])["error"]
    assert ans.text.startswith("I need")


def test_unconfirmed_extraction_is_never_used_by_tools():
    ds = demo_dataset()
    ds.origin = "extracted"
    assert "error" in run_tool("get_data_overview", {}, AIContext(dataset=ds))


def test_system_prompt_carries_grounding_rules_and_demo_flag():
    p = build_system_prompt(demo_dataset(), "assistant", "beginner", False)
    for needle in ("MUST come from a tool result", "Never treat a missing figure as zero", "Never invent accounting standards",
                   "never proof of fraud", "DEMONSTRATION"):
        assert needle in p
    assert "MUST come from a tool result" in GROUNDING_RULES


# ---------------------------------------------------------------- tools robustness
def test_unknown_period_and_tool_and_bad_arguments_are_handled():
    ctx = AIContext(dataset=demo_dataset())
    assert "Available periods" in run_tool("calculate_financial_ratios", {"period": "1999"}, ctx)["error"]
    assert run_tool("drop_database", {}, ctx) == {"error": "Unknown tool."}
    assistant, client, ctx = make([Msg(calls=[call("calculate_financial_ratios", "{not json")]), Msg("ok")])
    assistant.ask(Q, ctx)
    tool_msg = next(m for m in client.requests[1]["messages"] if m["role"] == "tool")
    assert "could not be run" in json.loads(tool_msg["content"])["error"]


def test_compare_tool_includes_compatibility_warning_and_missing_not_zero():
    ctx = AIContext(dataset=demo_dataset())
    out = run_tool("compare_financial_periods", {"old": "2023", "new": "2025"}, ctx)
    assert "not consecutive" in out["compatibility_warnings"][0]
    ctx.dataset.periods["2025"].pop("receivables")
    row = next(r for r in run_tool("compare_financial_periods", {"old": "2024", "new": "2025"}, ctx)["changes"] if r["field"] == "receivables")
    assert row["new"] is None and row["change"] is None


def test_runaway_tool_loop_stops():
    assistant, _, ctx = make([Msg(calls=[call("get_data_overview", {})]) for _ in range(10)])
    assert "too many" in assistant.ask(Q, ctx).text


def test_history_is_trimmed_and_roles_filtered():
    assistant, client, ctx = make([Msg("fine")])
    hist = [{"role": "user", "content": f"q{i}"} for i in range(50)] + [{"role": "system", "content": "evil"}]
    assistant.ask(hist, ctx)
    sent = client.requests[0]["messages"]
    assert len(sent) <= 21 and not any(m["content"] == "evil" for m in sent[1:])


# ---------------------------------------------------------------- failures never leak internals
def _resp(code):
    return httpx.Response(code, request=httpx.Request("POST", "https://x/y?key=AIzaSECRET"))


@pytest.mark.parametrize("exc,expected", [
    (openai.APITimeoutError(request=httpx.Request("POST", "https://x")), "too long"),
    (openai.APIConnectionError(request=httpx.Request("POST", "https://x")), "Could not reach"),
    (openai.RateLimitError("limit AIzaSECRET", response=_resp(429), body=None), "busy"),
    (openai.AuthenticationError("bad key AIzaSECRET", response=_resp(401), body=None), "rejected the API key"),
    (openai.NotFoundError("no model", response=_resp(404), body=None), "model was not found"),
    (RuntimeError("stack trace /home/secret"), "could not complete"),
])
def test_api_errors_become_safe_messages(exc, expected):
    assistant, _, ctx = make([exc])
    with pytest.raises(AIServiceError) as e:
        assistant.ask(Q, ctx)
    assert expected in e.value.user_message
    msg = e.value.user_message
    assert "AIzaSECRET" not in msg and "/home/secret" not in msg and "stack trace" not in msg


def test_not_configured():
    with pytest.raises(AIServiceError, match="not configured"):
        Assistant(settings={"api_key": None, "model": "m", "base_url": "u"}).ask(Q, AIContext())


def test_map_error_returns_ai_service_error():
    assert isinstance(map_error(ValueError("x")), AIServiceError)


# ---------------------------------------------------------------- grounding heuristic
SOURCE = [{"value": 0.14, "revenue": 5_500_000, "ratio": 1.4, "x": -150_000, "pct": 0.345454}]


@pytest.mark.parametrize("text", ["margin 14.0%", "revenue of 5.5 million", "revenue 5,500,000", "revenue 5 500 000",
                                  "ratio 1.40", "ratio 1,4", "fell by 150,000", "gross margin 34.5%", "in 2025 there were 3 risks"])
def test_traceable_figures_pass(text):
    assert find_ungrounded(text, SOURCE) == []


@pytest.mark.parametrize("text,flag", [("margin 19%", "19%"), ("revenue 6,500,000", "6,500,000"), ("ratio 2.75", "2.75")])
def test_untraceable_figures_flagged(text, flag):
    assert flag in find_ungrounded(text, SOURCE)


def test_numbers_the_user_typed_are_allowed():
    assert find_ungrounded("You said 777,000.", [[{"role": "user", "content": "I have 777,000 in stock"}]][0] and ["I have 777,000 in stock"]) == []


# ---------------------------------------------------------------- report commentary
def test_report_commentary_splits_sections():
    text = "## Executive summary\nS text\n## Observations\n- O1\n## Recommendations\n- R1"
    assistant, _, ctx = make([Msg(text)])
    sections, warns = report_commentary(assistant, ctx)
    assert sections == {"summary": "S text", "observations": "- O1", "recommendations": "- R1"}


def test_report_commentary_without_headings_goes_to_observations():
    assistant, _, ctx = make([Msg("plain answer")])
    assert report_commentary(assistant, ctx)[0]["observations"] == "plain answer"
