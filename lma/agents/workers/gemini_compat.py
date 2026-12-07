"""Gemini through its OpenAI-compatible endpoint, with thought signatures kept.

Gemini 3+ models put a thought signature on each tool call they make
(`tool_calls[].extra_content.google.thought_signature`) and reject the next request with
HTTP 400 when the assistant turn that made the call comes back without it. LangChain's
ChatOpenAI drops that non-standard field in both directions, so a multi-turn tool loop
(the ReAct worker) fails on the second model call. This subclass keeps it:

- on a response, the `extra_content` of every tool call is stored on the AIMessage
  (`additional_kwargs["gemini_extra_content"]`, keyed by tool call id);
- on a request, it is put back on the matching tool call of the assistant message. An
  assistant turn with tool calls but no signature at all (a history from another model)
  gets Google's documented placeholder on its first call instead.

Streaming is off: the streamed chunks would lose the field again.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import openai
from langchain_core.language_models import LanguageModelInput
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatResult
from langchain_openai import ChatOpenAI

EXTRA_KEY = "gemini_extra_content"
SKIP_SIGNATURE = "skip_thought_signature_validator"  # Google's placeholder for old turns


def _dump(response: dict[str, Any] | openai.BaseModel) -> Mapping[str, Any]:
    if isinstance(response, dict):
        return response
    return response.model_dump(warnings=False)


class GeminiChatOpenAI(ChatOpenAI):
    """ChatOpenAI that round-trips Gemini thought signatures on tool calls."""

    disable_streaming: bool = True

    def _create_chat_result(
        self,
        response: dict[str, Any] | openai.BaseModel,
        generation_info: dict[str, Any] | None = None,
    ) -> ChatResult:
        result = super()._create_chat_result(response, generation_info)
        choices = _dump(response).get("choices") or []
        for gen, choice in zip(result.generations, choices, strict=False):
            raw_calls = (choice.get("message") or {}).get("tool_calls") or []
            extra = {str(tc.get("id")): tc["extra_content"] for tc in raw_calls
                     if tc.get("extra_content")}  # fmt: skip
            if extra and isinstance(gen.message, AIMessage):
                gen.message.additional_kwargs[EXTRA_KEY] = extra
        return result

    def _get_request_payload(
        self, input_: LanguageModelInput, *, stop: list[str] | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        payload: dict[str, Any] = super()._get_request_payload(input_, stop=stop, **kwargs)
        messages = self._convert_input(input_).to_messages()
        sent = payload.get("messages") or []
        if len(sent) != len(messages):
            return payload  # not the chat-completions shape: leave it alone
        for msg, out in zip(messages, sent, strict=True):
            if not isinstance(msg, AIMessage) or not out.get("tool_calls"):
                continue
            stored: dict[str, Any] = msg.additional_kwargs.get(EXTRA_KEY) or {}
            for tc in out["tool_calls"]:
                if str(tc.get("id")) in stored:
                    tc["extra_content"] = stored[str(tc.get("id"))]
            if not any("extra_content" in tc for tc in out["tool_calls"]):
                first = out["tool_calls"][0]
                first["extra_content"] = {"google": {"thought_signature": SKIP_SIGNATURE}}
        return payload
