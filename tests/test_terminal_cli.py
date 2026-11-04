"""Terminal entry point behavior without network requests."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import MagicMock

import click
import pytest
from click.testing import CliRunner

from dev_trust.cli import cli, parse_repo_input
from dev_trust.config import settings
from dev_trust.models import AnalysisReport, Repository


@pytest.fixture(autouse=True)
def isolate_cli_settings(monkeypatch):
    for name in (
        "github_token",
        "sample_size",
        "min_confidence_threshold",
        "output_format",
        "output_file",
        "verbose",
        "no_cache",
    ):
        monkeypatch.setattr(settings, name, getattr(settings, name))


@pytest.fixture
def mocked_analysis(monkeypatch):
    repo = Repository(
        full_name="owner/repo",
        owner="owner",
        name="repo",
        description=None,
        html_url="https://github.com/owner/repo",
        stars_count=10,
        forks_count=0,
        open_issues=0,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    report = AnalysisReport(
        repo=repo,
        trust_score=0.8,
        fake_star_percentage=0.2,
        confidence=0.5,
        risk_level="low",
        total_stars=10,
        analyzed_stars=10,
    )
    analyzer = MagicMock()
    analyzer.analyze_repo.return_value = report
    factory = MagicMock(return_value=analyzer)
    monkeypatch.setattr("dev_trust.cli.DevTrustAnalyzer", factory)
    return factory, analyzer


def test_parse_skill_url_and_reject_other_hosts():
    assert parse_repo_input("https://github.com/owner/repo/tree/main/skills/check?x=1#readme") == (
        "owner", "repo"
    )
    assert parse_repo_input("owner/repo") == ("owner", "repo")
    for invalid in ("https://example.com/owner/repo", "https://github.com/owner", "https://github.com/owner/%2Frepo", "owner/repo/extra"):
        with pytest.raises(click.BadParameter):
            parse_repo_input(invalid)


def test_direct_url_uses_bounded_default_and_legacy_command_does_not(mocked_analysis):
    factory, analyzer = mocked_analysis
    runner = CliRunner()
    direct = runner.invoke(cli, ["https://github.com/owner/repo"])
    assert direct.exit_code == 0, direct.output
    assert factory.call_args.kwargs["sample_size"] == 100
    assert analyzer.analyze_repo.call_args.args == ("owner", "repo")

    legacy = runner.invoke(cli, ["analyze", "owner/repo"])
    assert legacy.exit_code == 0, legacy.output
    assert factory.call_args.kwargs["sample_size"] is None


def test_direct_json_is_single_object(mocked_analysis):
    runner = CliRunner()
    result = runner.invoke(cli, ["owner/repo", "--format", "json"])
    assert result.exit_code == 0, result.output
    parsed = json.loads(result.stdout)
    assert parsed["repository"]["full_name"] == "owner/repo"


def test_bare_command_checks_multiple_links_then_quits(mocked_analysis, monkeypatch):
    _, analyzer = mocked_analysis
    monkeypatch.setattr("dev_trust.cli._is_interactive", lambda: True)
    result = CliRunner().invoke(cli, input="owner/repo\nhttps://github.com/owner/repo/tree/main/skill\nq\n")
    assert result.exit_code == 0, result.output
    assert analyzer.analyze_repo.call_count == 2


def test_bare_command_exits_on_eof(mocked_analysis, monkeypatch):
    monkeypatch.setattr("dev_trust.cli._is_interactive", lambda: True)
    result = CliRunner().invoke(cli, input="")
    assert result.exit_code == 0


def test_bare_command_exits_on_blank(mocked_analysis, monkeypatch):
    _, analyzer = mocked_analysis
    monkeypatch.setattr("dev_trust.cli._is_interactive", lambda: True)
    result = CliRunner().invoke(cli, input="\n")
    assert result.exit_code == 0
    analyzer.analyze_repo.assert_not_called()


def test_bare_command_requires_terminal(monkeypatch):
    monkeypatch.setattr("dev_trust.cli._is_interactive", lambda: False)
    result = CliRunner().invoke(cli)
    assert result.exit_code == 2
    assert "Provide a GitHub URL" in result.output


def test_invalid_direct_url_and_unknown_subcommand(mocked_analysis):
    runner = CliRunner()
    invalid = runner.invoke(cli, ["https://not-github.com/owner/repo"])
    assert invalid.exit_code == 2
    typo = runner.invoke(cli, ["analyz"])
    assert typo.exit_code == 2
