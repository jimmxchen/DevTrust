"""Focused tests for evidence coverage and restricted star data."""

from __future__ import annotations

from datetime import datetime, timezone

import requests
from github import GithubException

from dev_trust.analyzer import DevTrustAnalyzer
from dev_trust.github.client import GitHubClient
from dev_trust.models import GitHubUser, Repository, SignalResult, StarEvent


def repository(stars: int) -> Repository:
    now = datetime.now(timezone.utc)
    return Repository(
        full_name="owner/repo",
        owner="owner",
        name="repo",
        description=None,
        html_url="https://github.com/owner/repo",
        stars_count=stars,
        forks_count=0,
        open_issues=0,
        created_at=now,
        updated_at=now,
    )


def star(login: str) -> StarEvent:
    return StarEvent(
        user=GitHubUser(
            login=login,
            id=1,
            avatar_url="",
            html_url=f"https://github.com/{login}",
            type="User",
            site_admin=False,
            created_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
        ),
        starred_at=datetime.now(timezone.utc),
        repo_full_name="owner/repo",
    )


class StubClient:
    def __init__(self, stars: int, events: list[StarEvent], history: list[dict] | None = None):
        self.repo = repository(stars)
        self.events = events
        self.history = history if history is not None else []
        self.last_stargazer_access = "available"

    def get_repository(self, owner: str, name: str) -> Repository:
        return self.repo

    def get_stargazers(self, owner: str, name: str, sample_size=None) -> list[StarEvent]:
        return self.events

    def get_star_history(self, owner: str, name: str) -> list[dict]:
        return self.history


class OneSignal:
    name = "account_age"

    def detect(self, events, repo_info):
        return SignalResult(
            name=self.name,
            suspicious_count=1,
            total_analyzed=len(events),
            confidence_score=0.8,
            flagged_users=[events[0].user.login],
        )


def analyzer_with_one_signal(client: StubClient) -> DevTrustAnalyzer:
    analyzer = DevTrustAnalyzer(github_client=client)
    analyzer.registry.get_detectors = lambda: [OneSignal()]
    return analyzer


def test_partial_sample_never_estimates_population_or_prints(capsys):
    analyzer = analyzer_with_one_signal(StubClient(1000, [star("alice"), star("bob")]))
    report = analyzer.analyze_repo("owner", "repo")
    assert capsys.readouterr().out == ""
    assert report.assessment_status == "partial"
    assert report.data_source == "stargazers"
    assert report.analyzed_stars == 2
    assert report.coverage_ratio == 0.002
    assert report.trust_score is None
    assert report.fake_star_percentage is None
    assert report.risk_level == "unknown"


def test_full_coverage_keeps_account_score():
    analyzer = analyzer_with_one_signal(StubClient(2, [star("alice"), star("bob")]))
    report = analyzer.analyze_repo("owner", "repo")
    assert report.assessment_status == "assessed"
    assert report.analyzed_stars == 2
    assert report.coverage_ratio == 1.0
    assert report.trust_score is not None


def test_missing_profiles_prevent_full_assessment():
    event = star("alice")
    event.user.created_at = None
    report = analyzer_with_one_signal(StubClient(1, [event])).analyze_repo("owner", "repo")
    assert report.assessment_status == "partial"
    assert report.coverage_ratio == 1.0
    assert report.trust_score is None
    assert any("Public profile details" in item for item in report.limitations)


def test_zero_stars_is_distinct_from_restricted_data():
    report = DevTrustAnalyzer(github_client=StubClient(0, [])).analyze_repo("owner", "repo")
    assert report.assessment_status == "no_stars"
    assert report.data_source == "none"
    assert report.trust_score is None


def test_empty_positive_count_uses_anonymous_history():
    history = [{"week": 1, "total": 40, "days": [0, 0, 0, 30, 10, 0, 0]}]
    report = DevTrustAnalyzer(github_client=StubClient(40, [], history)).analyze_repo(
        "owner", "repo"
    )
    assert report.assessment_status == "unknown"
    assert report.data_source == "star_history"
    assert report.trust_score is None
    assert any("One day" in finding for finding in report.growth_findings)


def test_history_error_remains_unknown():
    client = StubClient(10, [])
    client.get_star_history = lambda owner, name: (_ for _ in ()).throw(RuntimeError("oops"))
    report = DevTrustAnalyzer(github_client=client).analyze_repo("owner", "repo")
    assert report.assessment_status == "unknown"
    assert report.data_source == "none"
    assert any("unavailable" in limitation for limitation in report.limitations)


def test_stargazer_403_is_restricted(monkeypatch, tmp_path):
    from dev_trust import config
    from dev_trust.github import client as client_module

    monkeypatch.setattr(config.settings, "cache_dir", tmp_path)
    monkeypatch.setattr(config.settings, "no_cache", True)
    client = GitHubClient(token="example")
    monkeypatch.setattr(client, "_handle_rate_limit", lambda: None)

    class ForbiddenResponse:
        status_code = 403
        headers = {}

        def raise_for_status(self):
            raise requests.HTTPError(response=self)

    monkeypatch.setattr(client_module._requests, "get", lambda *args, **kwargs: ForbiddenResponse())
    assert client.get_stargazers("owner", "repo", 100) == []
    assert client.last_stargazer_access == "restricted"


def test_unavailable_user_activity_is_not_reported_as_zero(monkeypatch, tmp_path):
    from dev_trust import config

    monkeypatch.setattr(config.settings, "cache_dir", tmp_path)
    monkeypatch.setattr(config.settings, "no_cache", True)
    client = GitHubClient(token="example")

    def forbidden(login):
        raise GithubException(403, {"message": "Forbidden"}, None)

    monkeypatch.setattr(client, "_get_user", forbidden)
    try:
        client.get_user_events("alice")
    except GithubException:
        pass
    else:
        raise AssertionError("Inaccessible activity must not appear as zero activity")
