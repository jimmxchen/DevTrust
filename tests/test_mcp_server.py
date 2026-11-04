"""Contract tests for DevTrust's local MCP entry point."""

from __future__ import annotations

import sys
import types
from unittest.mock import Mock

import pytest

from dev_trust import mcp_server


def test_mcp_analysis_maps_skill_url_to_repo_and_returns_structured_report(monkeypatch, capsys):
    report = object()
    analyzer = Mock()
    analyzer.analyze_repo.return_value = report
    analyzer_factory = Mock(return_value=analyzer)
    monkeypatch.setattr(mcp_server, "DevTrustAnalyzer", analyzer_factory)

    reporter = Mock()
    reporter.to_dict.return_value = {
        "repository": {"full_name": "owner/repo"},
        "data_source": "star_history",
        "assessment_status": "unknown",
        "trust_score": None,
    }
    reporter_factory = Mock(return_value=reporter)
    monkeypatch.setattr(mcp_server, "Reporter", reporter_factory)

    url = "https://github.com/owner/repo/tree/main/skills/example"
    result = mcp_server.analyze_repository(url)

    analyzer_factory.assert_called_once_with(sample_size=100)
    analyzer.analyze_repo.assert_called_once_with("owner", "repo")
    reporter_factory.assert_called_once_with(report)
    assert result["assessment_status"] == "unknown"
    assert result["input"] == url
    assert "not inspected" in result["scope_note"]
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("size", [0, -1, 201])
def test_mcp_rejects_unbounded_samples(size):
    with pytest.raises(ValueError, match="between 1 and 200"):
        mcp_server.analyze_repository("owner/repo", sample_size=size)


def test_mcp_rejects_non_github_url():
    with pytest.raises(ValueError, match="GitHub|repository"):
        mcp_server.analyze_repository("https://example.com/owner/repo")


def test_mcp_tool_registers_and_uses_shared_analysis(monkeypatch):
    class FakeFastMCP:
        def __init__(self, name):
            self.name = name
            self.tools = []

        def tool(self):
            def register(fn):
                self.tools.append(fn)
                return fn

            return register

    fake_mcp = types.ModuleType("mcp")
    fake_server = types.ModuleType("mcp.server")
    fake_fastmcp = types.ModuleType("mcp.server.fastmcp")
    fake_fastmcp.FastMCP = FakeFastMCP
    monkeypatch.setitem(sys.modules, "mcp", fake_mcp)
    monkeypatch.setitem(sys.modules, "mcp.server", fake_server)
    monkeypatch.setitem(sys.modules, "mcp.server.fastmcp", fake_fastmcp)
    analyze = Mock(return_value={"assessment_status": "unknown"})
    monkeypatch.setattr(mcp_server, "analyze_repository", analyze)

    server = mcp_server.create_server()

    assert server.name == "DevTrust"
    assert len(server.tools) == 1
    assert server.tools[0].__name__ == "analyze_repo"
    assert server.tools[0]("owner/repo", 50) == {"assessment_status": "unknown"}
    analyze.assert_called_once_with("owner/repo", 50)


def test_mcp_server_uses_stdio(monkeypatch):
    server = Mock()
    monkeypatch.setattr(mcp_server, "create_server", Mock(return_value=server))
    mcp_server.run_server()
    server.run.assert_called_once_with(transport="stdio")
