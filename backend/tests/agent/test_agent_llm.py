"""agent/llm.py: the request we send, and reading the streamed answer."""

from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

import config
from agent import llm

TOOL = {"name": "get_context", "description": "d",
        "parameters": {"type": "object", "properties": {}, "required": [],
                       "additionalProperties": False}}


def test_text_arrives_in_pieces_and_is_passed_on_as_it_comes():
    seen = []
    chunks = [{"choices": [{"delta": {"content": "Hel"}}]},
              {"choices": [{"delta": {"content": "lo"}}]},
              {"choices": [{"delta": {}, "finish_reason": "stop"}]},
              {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 3}}]
    reply = llm.assemble(chunks, seen.append)
    assert reply.text == "Hello" and seen == ["Hel", "lo"]
    assert reply.finish_reason == "stop" and reply.tool_calls == []
    assert (reply.usage.input_tokens, reply.usage.output_tokens, reply.usage.calls) == (12, 3, 1)


def test_tool_calls_in_pieces_openai_style():
    chunks = [
        {"choices": [{"delta": {"tool_calls": [
            {"index": 0, "id": "call_a", "function": {"name": "first", "arguments": '{"x"'}}]}}]},
        {"choices": [{"delta": {"tool_calls": [
            {"index": 1, "id": "call_b", "function": {"name": "second", "arguments": "{}"}}]}}]},
        {"choices": [{"delta": {"tool_calls": [
            {"index": 0, "function": {"arguments": ": 1}"}}]}}]},
    ]
    reply = llm.assemble(chunks)
    assert [(c.id, c.name, c.arguments) for c in reply.tool_calls] == [
        ("call_a", "first", '{"x": 1}'), ("call_b", "second", "{}")]


def test_tool_calls_whole_without_index_or_id_gemini_style():
    chunks = [{"choices": [{"delta": {"tool_calls": [
        {"function": {"name": "first", "arguments": "{}"}},
        {"function": {"name": "second", "arguments": '{"a": 2}'}}]}}]}]
    reply = llm.assemble(chunks)
    assert [(c.name, c.arguments) for c in reply.tool_calls] == [("first", "{}"),
                                                                 ("second", '{"a": 2}')]
    ids = [c.id for c in reply.tool_calls]
    assert all(ids) and len(set(ids)) == 2               # made up, and distinct


def test_the_librarys_objects_read_the_same_as_dicts():
    chunk = NS(usage=None, choices=[NS(finish_reason="stop", delta=NS(content="Hi", tool_calls=None))])
    assert llm.assemble([chunk]).text == "Hi"


def test_a_call_with_no_arguments_gets_an_empty_object():
    chunks = [{"choices": [{"delta": {"tool_calls": [
        {"index": 0, "id": "c1", "function": {"name": "get_context"}}]}}]}]
    assert llm.assemble(chunks).tool_calls[0].arguments == "{}"


def test_the_request_has_only_what_openai_supports():
    request = llm.build_request([{"role": "user", "content": "hi"}], [TOOL])
    assert set(request) == {"model", "messages", "tools", "tool_choice"}
    assert request["model"] == "test-model" and request["tool_choice"] == "auto"
    assert request["tools"][0]["type"] == "function"
    assert request["tools"][0]["function"]["name"] == "get_context"


def test_no_tools_means_no_tool_fields():
    assert set(llm.build_request([], [])) == {"model", "messages"}


def test_strict_schemas_only_for_openai_itself(monkeypatch):
    monkeypatch.setattr(config, "AGENT_LLM_BASE_URL", "")
    assert llm.build_request([], [TOOL])["tools"][0]["function"]["strict"] is True
    monkeypatch.setattr(config, "AGENT_LLM_BASE_URL",
                        "https://generativelanguage.googleapis.com/v1beta/openai/")
    assert "strict" not in llm.build_request([], [TOOL])["tools"][0]["function"]


def test_not_configured_is_a_clear_error_and_calls_nothing(monkeypatch):
    monkeypatch.setattr(config, "AGENT_LLM_API_KEY", "")
    with pytest.raises(llm.LLMError) as caught:
        llm.complete([], [])
    assert caught.value.kind == "not_configured"


def test_a_reply_becomes_an_assistant_message_in_openai_format():
    reply = llm.Reply(text="", tool_calls=[llm.ToolCall("c1", "get_context", "{}")])
    assert reply.as_message() == {
        "role": "assistant", "content": None,
        "tool_calls": [{"id": "c1", "type": "function",
                        "function": {"name": "get_context", "arguments": "{}"}}]}
    assert llm.Reply(text="Hi").as_message() == {"role": "assistant", "content": "Hi"}


@pytest.mark.parametrize("raw, reason", [("{oops", "not valid JSON"), ("[1]", "JSON object")])
def test_bad_arguments_give_a_reason_the_model_can_act_on(raw, reason):
    with pytest.raises(ValueError, match=reason):
        llm.parse_arguments(raw)


def test_usage_adds_up_and_round_trips():
    total = llm.Usage.from_dict({"input_tokens": 5, "output_tokens": 1, "calls": 1})
    total.add(llm.Usage(10, 2, 1))
    assert total.as_dict() == {"input_tokens": 15, "output_tokens": 3, "calls": 2}
    assert llm.Usage.from_dict(None).as_dict() == {"input_tokens": 0, "output_tokens": 0, "calls": 0}


# --- Fields other services attach (Gemini 3's thought signatures) -----------------------

SIGNED = {"google": {"thought_signature": "c2lnbmF0dXJl"}}


def test_a_thought_signature_is_kept_and_sent_back_with_its_call():
    chunks = [{"choices": [{"delta": {"tool_calls": [
        {"id": "call_1", "type": "function", "extra_content": SIGNED,
         "function": {"name": "get_context", "arguments": "{}"}}]}}]}]
    message = llm.assemble(chunks).as_message()
    assert message["tool_calls"][0]["extra_content"] == SIGNED


def test_gemini_gets_the_signature_back_and_openai_never_sees_the_field(monkeypatch):
    history = [{"role": "user", "content": "hi"},
               {"role": "assistant", "content": None, "tool_calls": [
                   {"id": "c1", "type": "function", "extra_content": SIGNED,
                    "function": {"name": "get_context", "arguments": "{}"}}]},
               {"role": "tool", "tool_call_id": "c1", "content": "{}"}]
    monkeypatch.setattr(config, "AGENT_LLM_BASE_URL",
                        "https://generativelanguage.googleapis.com/v1beta/openai/")
    sent = llm.build_request(history, [])["messages"]
    assert sent[1]["tool_calls"][0]["extra_content"] == SIGNED

    monkeypatch.setattr(config, "AGENT_LLM_BASE_URL", "")
    sent = llm.build_request(history, [])["messages"]
    assert "extra_content" not in sent[1]["tool_calls"][0]
    assert sent[1]["tool_calls"][0]["function"]["name"] == "get_context"
    assert "extra_content" in history[1]["tool_calls"][0]        # the saved copy is untouched
