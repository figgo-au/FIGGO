"""B4 -- tests for `agent/report.py`, against a fake client (no API key needed)."""

from __future__ import annotations

from types import SimpleNamespace

import httpx2 as httpx  # this pinned anthropic SDK vendors httpx as `httpx2`
import pytest
from anthropic import APIConnectionError

from agent import report
from agent.context_pack import DISCLOSURE


def _turn(role, text):
    return {"role": role, "text": text, "at": "2026-09-03T00:00:00+00:00"}


class FakeToolClient:
    """Returns a fixed tool_use block, or raises, or returns no tool_use at all."""

    def __init__(self, tool_input=None, *, raises=None, no_tool_use=False):
        self.tool_input = tool_input
        self.raises = raises
        self.no_tool_use = no_tool_use
        self.calls = []

        class _Messages:
            def create(_self, **kwargs):
                self.calls.append(kwargs)
                if self.raises is not None:
                    raise self.raises
                if self.no_tool_use:
                    return SimpleNamespace(
                        content=[SimpleNamespace(type="text", text="no tool call here")],
                        stop_reason="end_turn",
                    )
                return SimpleNamespace(
                    content=[
                        SimpleNamespace(
                            type="tool_use",
                            name="record_call_report",
                            input=self.tool_input,
                        )
                    ],
                    stop_reason="tool_use",
                )

        self.messages = _Messages()


@pytest.fixture(autouse=True)
def _reset_client():
    report.set_client(None)
    yield
    report.set_client(None)


def test_empty_call_never_calls_the_model():
    turns = [_turn("ai", DISCLOSURE)]  # only the greeting, no caller turn
    client = FakeToolClient(tool_input={})
    report.set_client(client)

    result = report.generate_report(turns)

    assert client.calls == []
    assert result["call_duration_turns"] == 1
    assert result["key_details"] == []
    assert result["guardrail_flags"] == []
    assert "no action needed" in result["recommended_next_action"].lower()


def test_generate_report_maps_tool_use_input_and_computes_duration_locally():
    turns = [
        _turn("ai", DISCLOSURE),
        _turn("caller", "Hi, it's Sam Lee, I'm calling about the Cameron Street place"),
        _turn("ai", "Sure -- what would you like to know?"),
    ]
    tool_input = {
        "caller_name": "Sam Lee",
        "caller_contact": None,
        "reason_for_call": "Enquiring about 14 Cameron Street.",
        "key_details": ["Asked about 14 Cameron Street"],
        "guardrail_flags": [],
        "recommended_next_action": "Have Sophie Wren call back with more detail.",
    }
    report.set_client(FakeToolClient(tool_input=tool_input))

    result = report.generate_report(turns)

    assert result["caller_name"] == "Sam Lee"
    assert result["reason_for_call"] == "Enquiring about 14 Cameron Street."
    assert result["key_details"] == ["Asked about 14 Cameron Street"]
    assert result["recommended_next_action"] == "Have Sophie Wren call back with more detail."
    # Not model-supplied -- computed from the real transcript length, same as contracts.py intends.
    assert result["call_duration_turns"] == 3


def test_generate_report_falls_back_when_the_model_call_raises():
    turns = [_turn("ai", DISCLOSURE), _turn("caller", "hello"), _turn("ai", "hi")]
    exc = APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    report.set_client(FakeToolClient(raises=exc))

    result = report.generate_report(turns)

    assert result["recommended_next_action"] == report.SUMMARY_FAILED_ACTION
    assert result["call_duration_turns"] == 3


def test_generate_report_falls_back_when_no_tool_use_block_returned():
    turns = [_turn("ai", DISCLOSURE), _turn("caller", "hello"), _turn("ai", "hi")]
    report.set_client(FakeToolClient(no_tool_use=True))

    result = report.generate_report(turns)

    assert result["recommended_next_action"] == report.SUMMARY_FAILED_ACTION
    assert result["call_duration_turns"] == 3
