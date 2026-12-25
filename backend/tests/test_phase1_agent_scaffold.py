"""Phase 1 end-to-end test for LangGraph supervisor scaffold and stub sub-agents."""

import logging

from app.graph import graph_app


def _base_state(target: str) -> dict:
    return {
        "email_data": {"sender": "a@example.com", "subject": "Test", "body": "Hello"},
        "user_info": {},
        "classification": None,
        "category": None,
        "urgency_score": None,
        "short_summary": None,
        "context": None,
        "command_package": None,
        "supervisor_target": target,
        "supervisor_trace": [],
    }


def test_supervisor_routes_to_platform_agent_stub(caplog):
    with caplog.at_level(logging.INFO):
        result = graph_app.invoke(_base_state("platform_agent"))

    assert result["supervisor_trace"] == ["platform_agent"]
    assert result["platform_agent_response"]["agent"] == "platform_agent"
    assert result["platform_agent_response"]["connectors"] == ["jira", "slack"]
    assert "Platform Agent invoked" in caplog.text


def test_supervisor_routes_to_context_agent_stub(caplog):
    with caplog.at_level(logging.INFO):
        result = graph_app.invoke(_base_state("context_agent"))

    assert result["supervisor_trace"] == ["context_agent"]
    assert result["context_agent_response"]["agent"] == "context_agent"
    assert result["context_agent_response"]["classification"] in (
        "legitimate_actionable",
        "fyi_informational",
        "spam_noise",
    )
    assert "Context Agent invoked" in caplog.text


def test_supervisor_routes_to_both_stubs_end_to_end(caplog):
    with caplog.at_level(logging.INFO):
        result = graph_app.invoke(_base_state("both"))

    assert result["supervisor_trace"] == ["platform_agent", "context_agent"]
    assert result["platform_agent_response"]["agent"] == "platform_agent"
    assert result["context_agent_response"]["agent"] == "context_agent"
    assert "Platform Agent invoked" in caplog.text
    assert "Context Agent invoked" in caplog.text
