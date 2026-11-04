"""Report rendering when star account evidence is unavailable."""

import json
from datetime import datetime, timezone

from dev_trust.models import AnalysisReport, Repository
from dev_trust.reporter import Reporter


def test_unknown_assessment_is_explicit_in_all_formats(capsys):
    now = datetime.now(timezone.utc)
    repo = Repository(
        full_name="owner/skill-repo",
        owner="owner",
        name="skill-repo",
        description=None,
        html_url="https://github.com/owner/skill-repo",
        stars_count=125,
        forks_count=0,
        open_issues=0,
        created_at=now,
        updated_at=now,
    )
    report = AnalysisReport(
        repo=repo,
        total_stars=125,
        data_source="star_history",
        assessment_status="unknown",
        risk_level="unknown",
        growth_findings=["Daily star count rose sharply."],
        limitations=["Stargazer identities are unavailable."],
    )

    reporter = Reporter(report)
    data = json.loads(reporter.print_json_report())
    assert data["trust_score"] is None
    assert data["fake_star_percentage"] is None
    assert data["assessment_status"] == "unknown"
    assert data["data_source"] == "star_history"
    assert data["growth_findings"] == ["Daily star count rose sharply."]

    reporter.print_text_report()
    text = capsys.readouterr().out
    markdown = reporter.generate_markdown_report()
    assert "Trust score: unavailable" in text
    assert "No account signals available." in text
    assert "Stargazer identities are unavailable." in text
    assert "**Trust Score:** unavailable" in markdown
    assert "No account signals available." in markdown
    assert "## Star Growth Observations" in markdown
