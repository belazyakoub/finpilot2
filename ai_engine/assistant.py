"""Language-model assistant: tool-calling loop with timeouts, safe errors and a grounding check."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import config
from utils.error_handler import AIServiceError, log_exception
from .grounding import find_ungrounded
from .prompts import build_system_prompt
from .tools import SCHEMAS, AIContext, run_tool

MAX_TOOL_STEPS = 8
MAX_HISTORY = 20


@dataclass
class AIAnswer:
    text: str
    warnings: List[str] = field(default_factory=list)
    tools_used: List[str] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)
    ungrounded: List[str] = field(default_factory=list)


def map_error(exc: BaseException) -> AIServiceError:
    """Translate provider exceptions into messages that are safe to show (no internals, no keys)."""
    try:
        import openai
    except ImportError:
        return AIServiceError("The AI library is not installed on this server.")
    table = [
        (openai.APITimeoutError, "The AI service took too long to respond. Please try again."),
        (openai.APIConnectionError, "Could not reach the AI service. Check the connection and try again."),
        (openai.RateLimitError, "The AI service is busy or its usage limit was reached. Wait a minute and try again."),
        (openai.AuthenticationError, "The AI service rejected the API key. Check the key in your Streamlit secrets."),
        (openai.PermissionDeniedError, "The AI service refused the request. Check that the key may use this model."),
        (openai.NotFoundError, "The configured AI model was not found. Check FINPILOT_MODEL in your settings."),
    ]
    for cls, message in table:
        if isinstance(exc, cls):
            return AIServiceError(message)
    return AIServiceError("The AI service could not complete the request. Please try again.")


class Assistant:
    def __init__(self, settings: Optional[Dict[str, Any]] = None, client: Any = None):
        self.settings = settings if settings is not None else config.ai_settings()
        self._client = client

    @property
    def configured(self) -> bool:
        return self._client is not None or bool(self.settings.get("api_key"))

    def _get_client(self):
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key=self.settings["api_key"], base_url=self.settings["base_url"],
                                  timeout=self.settings.get("timeout", config.AI_TIMEOUT_SECONDS),
                                  max_retries=config.AI_MAX_RETRIES)
        return self._client

    def ask(self, history: List[Dict[str, str]], ctx: AIContext, mode: str = "assistant",
            level: str = "intermediate") -> AIAnswer:
        if not self.configured:
            raise AIServiceError("The AI assistant is not configured. Add GEMINI_API_KEY to your Streamlit secrets "
                                 "or environment (see Settings).")
        system = build_system_prompt(ctx.dataset, mode, level, ctx.transactions is not None)
        clean = [{"role": m["role"], "content": str(m["content"])} for m in history[-MAX_HISTORY:]
                 if m.get("role") in ("user", "assistant") and m.get("content")]
        messages: List[Dict[str, Any]] = [{"role": "system", "content": system}, *clean]
        tool_results: List[Dict[str, Any]] = []
        tools_used: List[str] = []
        client = self._get_client()
        for _ in range(MAX_TOOL_STEPS):
            try:
                response = client.chat.completions.create(model=self.settings["model"], messages=messages,
                                                          tools=SCHEMAS)
                msg = response.choices[0].message
            except AIServiceError:
                raise
            except Exception as exc:
                log_exception(exc, "AI request")
                raise map_error(exc) from None
            if not getattr(msg, "tool_calls", None):
                return self._finish(msg.content, mode, clean, tool_results, tools_used)
            messages.append(msg.model_dump(exclude_none=True))
            for call in msg.tool_calls:
                try:
                    args = json.loads(call.function.arguments or "{}")
                    if not isinstance(args, dict):
                        raise ValueError("arguments must be an object")
                    out = run_tool(call.function.name, args, ctx)
                except Exception as exc:
                    log_exception(exc, f"tool {call.function.name}")
                    out = {"error": "The tool could not be run with these arguments."}
                tools_used.append(call.function.name)
                tool_results.append(out)
                messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(out, default=str)})
        return AIAnswer(text="I stopped after too many calculation steps. Please ask a narrower question.",
                        tools_used=tools_used)

    @staticmethod
    def _finish(content: Optional[str], mode: str, history, tool_results, tools_used) -> AIAnswer:
        text = (content or "").strip() or "No answer was returned. Please try again."
        sources = sorted({r["source"] for r in tool_results if isinstance(r, dict) and r.get("source")})
        answer = AIAnswer(text=text, tools_used=tools_used, sources=sources)
        if mode != "tutor":
            user_text = [m["content"] for m in history if m["role"] == "user"]
            answer.ungrounded = find_ungrounded(text, [*tool_results, *user_text])
            if answer.ungrounded:
                answer.warnings.append(
                    "Some figures in this answer could not be traced to FinPilot's calculations: "
                    + ", ".join(answer.ungrounded) + ". Verify them before relying on them.")
        return answer
