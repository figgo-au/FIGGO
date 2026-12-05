"""agent/makers.py: choosing the tools from the settings, and failed job ids."""

from __future__ import annotations

import pytest

import config
from agent import makers
from agent.maker_openai import OpenAIImageMaker
from agent.maker_runware import RunwareVideoMaker
from agent.makers import DryRunMaker, MakerUnavailable, failed_job, failure_of, get_makers


def by_output(found) -> dict[str, str]:
    return {output: m.name for m in found for output in m.outputs}


def test_dry_run_by_default_so_nothing_spends_money():
    found = get_makers()
    assert by_output(found) == {"image": "dryrun", "video": "dryrun"}
    assert all(isinstance(m, DryRunMaker) for m in found)


def test_the_real_tools_when_named(monkeypatch):
    monkeypatch.setattr(config, "AGENT_IMAGE_TOOL", "openai")
    monkeypatch.setattr(config, "AGENT_VIDEO_TOOL", "runware")
    found = get_makers()
    assert by_output(found) == {"image": "openai", "video": "runware"}
    assert any(isinstance(m, OpenAIImageMaker) for m in found)
    assert any(isinstance(m, RunwareVideoMaker) for m in found)


def test_one_real_and_one_dry(monkeypatch):
    monkeypatch.setattr(config, "AGENT_IMAGE_TOOL", "openai")
    assert by_output(get_makers()) == {"image": "openai", "video": "dryrun"}


@pytest.mark.parametrize("setting, key", [("AGENT_IMAGE_TOOL", "OPENAI_API_KEY"),
                                          ("AGENT_VIDEO_TOOL", "RUNWARE_API_KEY")])
def test_a_real_tool_without_its_key_is_refused_never_a_quiet_dry_run(monkeypatch, setting, key):
    monkeypatch.setattr(config, setting, "openai" if setting == "AGENT_IMAGE_TOOL" else "runware")
    monkeypatch.setattr(config, key, "")
    with pytest.raises(MakerUnavailable, match=key):
        get_makers()


@pytest.mark.parametrize("setting", ["AGENT_IMAGE_TOOL", "AGENT_VIDEO_TOOL"])
def test_a_tool_we_dont_know_is_refused(monkeypatch, setting):
    monkeypatch.setattr(config, setting, "leonardo")
    with pytest.raises(MakerUnavailable, match="leonardo"):
        get_makers()


def test_a_failed_job_id_carries_its_reason():
    assert failure_of(failed_job("the model refused")) == "the model refused"
    assert failure_of("biz/prod/generated/tmp/123") is None
    assert failure_of("6a1f-uuid") is None


def test_makers_still_satisfy_nikhils_contract():
    for maker in (OpenAIImageMaker(), RunwareVideoMaker()):
        assert isinstance(maker.name, str) and maker.outputs
        assert callable(maker.start) and callable(maker.check)
    assert makers.IMAGE_TOOLS == ("dryrun", "openai") and makers.VIDEO_TOOLS == ("dryrun", "runware")
