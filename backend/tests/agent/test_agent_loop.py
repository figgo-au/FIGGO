"""agent/loop.py: one turn, with a scripted model."""

from __future__ import annotations

import json

from agent import loop, tools
from agent.tools import Tool, ToolContext
from agent_fakes import ScriptedModel, say, use

CTX = ToolContext(business={"id": "biz-1", "name": "B", "category": "c"},
                  product_id="prod-1", session_id="ses-1")


def recording_tool(name="lookup", result=None):
    seen = []

    def run(ctx, args):
        seen.append((ctx, args))
        return result if result is not None else {"ok": True}

    return Tool(name=name, description="d", parameters=tools.NO_INPUT, run=run,
                status=f"Doing {name}…"), seen


def events():
    got = []
    return got, lambda kind, data: got.append((kind, data))


def test_a_plain_reply(monkeypatch):
    model = ScriptedModel(monkeypatch, say("Hi! What's the campaign for?"))
    got, on_event = events()
    result = loop.run_turn([], "Hello", CTX, on_event=on_event, tool_list=[])
    assert result.reply == "Hi! What's the campaign for?"
    assert result.messages == [{"role": "user", "content": "Hello"},
                               {"role": "assistant", "content": "Hi! What's the campaign for?"}]
    assert "".join(d["text"] for k, d in got if k == "text") == result.reply
    assert got[-1] == ("done", {})
    sent = model.requests[0]["messages"]
    assert sent[0]["role"] == "system" and sent[1:] == [{"role": "user", "content": "Hello"}]


def test_a_tool_call_then_a_reply(monkeypatch):
    tool, seen = recording_tool(result={"name": "Candle"})
    model = ScriptedModel(monkeypatch, use(("lookup", {})), say("It's a candle."))
    got, on_event = events()
    result = loop.run_turn([], "What is it?", CTX, on_event=on_event, tool_list=[tool])

    assert result.reply == "It's a candle." and result.tool_calls == ["lookup"]
    assert seen == [(CTX, {})]
    call_id = result.messages[1]["tool_calls"][0]["id"]
    assert result.messages[2] == {"role": "tool", "tool_call_id": call_id,
                                  "content": json.dumps({"name": "Candle"})}
    assert ("status", {"tool": "lookup", "text": "Doing lookup…"}) in got
    # The second request carries the tool's result.
    assert model.requests[1]["messages"][-1]["role"] == "tool"
    assert model.requests[0]["tools"][0]["function"]["name"] == "lookup"


def test_several_calls_in_one_answer_are_all_answered(monkeypatch):
    a, _ = recording_tool("a")
    b, _ = recording_tool("b")
    ScriptedModel(monkeypatch, use(("a", {}), ("b", {})), say("Done."))
    result = loop.run_turn([], "Go", CTX, tool_list=[a, b])
    asked = [c["id"] for c in result.messages[1]["tool_calls"]]
    answered = [m["tool_call_id"] for m in result.messages if m["role"] == "tool"]
    assert answered == asked and result.tool_calls == ["a", "b"]


def test_bad_arguments_go_back_to_the_model_and_the_turn_carries_on(monkeypatch):
    tool, seen = recording_tool()
    ScriptedModel(monkeypatch, use(("lookup", "{broken")), say("Sorry, let me answer anyway."))
    result = loop.run_turn([], "Hi", CTX, tool_list=[tool])
    assert seen == []
    assert "not valid JSON" in json.loads(result.messages[2]["content"])["error"]
    assert result.reply == "Sorry, let me answer anyway."


def test_a_tool_the_agent_doesnt_have_is_refused(monkeypatch):
    ScriptedModel(monkeypatch, use(("publish_post", {})), say("I can't post."))
    result = loop.run_turn([], "Post it now", CTX, tool_list=[])
    assert json.loads(result.messages[2]["content"]) == {
        "error": "there is no tool called 'publish_post'"}


def test_a_model_that_never_stops_calling_tools_is_stopped(monkeypatch):
    tool, seen = recording_tool()
    model = ScriptedModel(monkeypatch, use(("lookup", {})), repeat_last=True)
    got, on_event = events()
    result = loop.run_turn([], "Hi", CTX, on_event=on_event, tool_list=[tool])

    assert result.stopped_at_limit and result.reply == loop.STOPPED_AT_LIMIT
    assert len(model.requests) == loop.MAX_MODEL_CALLS_PER_TURN
    # Still a well-formed conversation: every call answered, the agent has the last word.
    asked = [c["id"] for m in result.messages for c in m.get("tool_calls", [])]
    answered = [m["tool_call_id"] for m in result.messages if m["role"] == "tool"]
    assert asked == answered
    assert result.messages[-1] == {"role": "assistant", "content": loop.STOPPED_AT_LIMIT}
    assert got[-1] == ("done", {})


def test_tool_calls_per_turn_are_capped(monkeypatch):
    tool, seen = recording_tool()
    many = use(*[("lookup", {})] * (loop.MAX_TOOL_CALLS_PER_TURN + 5))
    ScriptedModel(monkeypatch, many, say("OK."))
    result = loop.run_turn([], "Hi", CTX, tool_list=[tool])
    assert len(seen) == loop.MAX_TOOL_CALLS_PER_TURN
    refused = [m for m in result.messages if m["role"] == "tool" and "too many" in m["content"]]
    assert len(refused) == 5


def test_the_saved_conversation_is_not_changed_in_place(monkeypatch):
    ScriptedModel(monkeypatch, say("Again!"))
    before = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}]
    copy = [dict(m) for m in before]
    result = loop.run_turn(before, "More", CTX, tool_list=[])
    assert before == copy and len(result.messages) == 4


def test_usage_is_summed_over_the_turn(monkeypatch):
    tool, _ = recording_tool()
    ScriptedModel(monkeypatch, use(("lookup", {})), say("Done."))
    usage = loop.run_turn([], "Hi", CTX, tool_list=[tool]).usage
    assert (usage.calls, usage.input_tokens, usage.output_tokens) == (2, 200, 40)


def test_a_huge_tool_result_is_cut(monkeypatch):
    tool, _ = recording_tool(result={"blob": "x" * (loop.MAX_TOOL_RESULT_CHARS * 2)})
    ScriptedModel(monkeypatch, use(("lookup", {})), say("OK."))
    result = loop.run_turn([], "Hi", CTX, tool_list=[tool])
    assert len(result.messages[2]["content"]) < loop.MAX_TOOL_RESULT_CHARS + 50


def test_the_system_prompt_is_the_agents_own_and_names_no_pai():
    assert "marketing assistant" in loop.SYSTEM_PROMPT
    assert "pai" not in loop.SYSTEM_PROMPT.lower().split()
