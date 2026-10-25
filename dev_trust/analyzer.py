"""Main analysis engine that coordinates all detectors."""

from __future__ import annotations

from typing import Optional

from dev_trust.github.client import GitHubClient
from dev_trust.models import AnalysisReport, Repository, SignalResult, StarEvent
from dev_trust.detector.scorer import DetectorRegistry, ScoringEngine
from dev_trust.detector.timing_detector import TimingBurstDetector
from dev_trust.detector.account_age_detector import AccountAgeDetector
from dev_trust.detector.activity_detector import UserActivityDetector
from dev_trust.detector.cluster_detector import CreationClusterDetector
from dev_trust.detector.cross_repo_detector import CrossRepoDetector
from dev_trust.detector.network_detector import NetworkDetector
from dev_trust.detector.commit_depth_detector import CommitDepthDetector
from dev_trust.detector.pattern_detector import BehavioralPatternDetector


class DevTrustAnalyzer:
    """Main analysis engine that coordinates all signal detectors."""

    def __init__(
        self,
        github_client: Optional[GitHubClient] = None,
        sample_size: Optional[int] = None,
    ):
        self.github_client = github_client or GitHubClient()
        self.sample_size = sample_size
        self.registry = DetectorRegistry()
        self.scoring_engine = ScoringEngine(self.github_client)

        # Register all detectors
        self._register_detectors()

    def _register_detectors(self) -> None:
        """Register all signal detectors."""
        self.registry.register(TimingBurstDetector())
        self.registry.register(AccountAgeDetector())
        self.registry.register(UserActivityDetector(self.github_client))
        self.registry.register(CreationClusterDetector())
        self.registry.register(CrossRepoDetector(self.github_client))
        self.registry.register(NetworkDetector(self.github_client))
        self.registry.register(CommitDepthDetector(self.github_client))
        self.registry.register(BehavioralPatternDetector())

    def analyze_repo(self, owner: str, repo: str) -> AnalysisReport:
        """Run full analysis on a repository."""
        repository = self.github_client.get_repository(owner, repo)

        if repository.stars_count == 0:
            return AnalysisReport(
                repo=repository,
                total_stars=0,
                data_source="none",
                assessment_status="no_stars",
                risk_level="unknown",
                limitations=["This repository has no stars to assess."],
                recommendations=["No star legitimacy assessment is available for a zero-star repository."],
            )

        star_events = self.github_client.get_stargazers(owner, repo, self.sample_size)
        unique_events: dict[str, StarEvent] = {}
        for event in star_events:
            unique_events.setdefault(event.user.login.lower(), event)
        star_events = list(unique_events.values())

        if not star_events:
            return self._history_only_report(repository)

        # Convert star_events to serializable format for detectors
        repo_info = {
            "full_name": repository.full_name,
            "stars_count": repository.stars_count,
            "created_at": repository.created_at.isoformat(),
            "language": repository.language,
        }

        # Run all detectors
        signals: list[SignalResult] = []
        failed_signals: list[str] = []
        detectors = self.registry.get_detectors()

        for detector in detectors:
            try:
                result = detector.detect(star_events, repo_info)
                signals.append(result)
            except Exception:
                failed_signals.append(detector.name)
                continue

        if not signals:
            return AnalysisReport(
                repo=repository,
                total_stars=repository.stars_count,
                analyzed_stars=len(star_events),
                coverage_count=len(star_events),
                coverage_ratio=min(1.0, len(star_events) / repository.stars_count),
                data_source="stargazers",
                assessment_status="unknown",
                limitations=["Account signals could not be computed."],
            )

        report = self.scoring_engine.calculate_trust_score(signals)
        report.repo = repository
        report.total_stars = repository.stars_count
        report.analyzed_stars = len(star_events)
        report.coverage_count = len(star_events)
        report.coverage_ratio = min(1.0, len(star_events) / repository.stars_count)
        report.data_source = "stargazers"
        profiles_available = sum(event.user.created_at is not None for event in star_events)
        if failed_signals:
            report.limitations.append(
                "These account signals were unavailable: " + ", ".join(sorted(failed_signals)) + "."
            )
        unavailable_signals = [
            signal.name for signal in signals if signal.total_analyzed == 0
        ]
        if unavailable_signals:
            report.limitations.append(
                "These account signals had no usable observations: "
                + ", ".join(sorted(unavailable_signals)) + "."
            )

        if (
            len(star_events) < repository.stars_count
            or profiles_available < len(star_events)
            or failed_signals
            or unavailable_signals
            or not any(signal.confidence_score > 0 for signal in signals)
        ):
            report.assessment_status = "partial"
            report.trust_score = None
            report.fake_star_percentage = None
            report.risk_level = "unknown"
            if len(star_events) < repository.stars_count:
                report.limitations.append(
                    "The available stargazers are a sequential sample; account findings cannot be extrapolated to all stars."
                )
            if profiles_available < len(star_events):
                report.limitations.append(
                    f"Public profile details were available for {profiles_available} of {len(star_events)} stargazers."
                )
            report.recommendations = [
                "Review the observed account signals and flagged users; this sample does not establish repository-wide star legitimacy."
            ]
        else:
            report.assessment_status = "assessed"
            report.limitations.append(
                "Star signals are indicators, not proof that individual accounts or stars are fake."
            )

        return report

    def _history_only_report(self, repository: Repository) -> AnalysisReport:
        """Report aggregate growth without claiming to know account identities."""
        report = AnalysisReport(
            repo=repository,
            total_stars=repository.stars_count,
            data_source="none",
            assessment_status="unknown",
            risk_level="unknown",
            recommendations=[
                "Account legitimacy is unknown; anonymous star history cannot identify who starred the repository."
            ],
        )
        access = getattr(self.github_client, "last_stargazer_access", "unknown")
        if access == "restricted":
            report.limitations.append("GitHub restricted access to stargazer identities.")
        else:
            report.limitations.append(
                "GitHub returned no stargazer identities despite a positive star count."
            )

        try:
            history = self.github_client.get_star_history(repository.owner, repository.name)
        except Exception as exc:
            report.limitations.append(
                f"Anonymous star history was unavailable ({type(exc).__name__})."
            )
            return report

        if not history:
            report.limitations.append("Anonymous star history returned no usable data.")
            return report

        report.data_source = "star_history"
        report.growth_findings = self._growth_findings(history)
        report.limitations.append(
            "History contains daily counts only and cannot establish whether growth was organic."
        )
        return report

    @staticmethod
    def _growth_findings(history: list[dict]) -> list[str]:
        """Describe strong concentrations in aggregate counts without bot claims."""
        daily_counts: list[int] = []
        weekly_counts: list[int] = []
        for week in history:
            days = week.get("days") if isinstance(week, dict) else None
            if not isinstance(days, list) or len(days) != 7:
                continue
            try:
                counts = [int(day) for day in days]
            except (TypeError, ValueError):
                continue
            if any(count < 0 for count in counts):
                continue
            daily_counts.extend(counts)
            weekly_counts.append(sum(counts))

        total = sum(daily_counts)
        if total == 0:
            return ["No stars appear in the available anonymous history window."]

        findings: list[str] = []
        largest_day = max(daily_counts)
        largest_week = max(weekly_counts)
        if largest_day >= 10 and largest_day / total >= 0.25:
            findings.append(
                f"One day accounts for {largest_day} of {total} stars ({largest_day / total:.0%}) in the available history."
            )
        if largest_week >= 20 and largest_week / total >= 0.5:
            findings.append(
                f"One week accounts for {largest_week} of {total} stars ({largest_week / total:.0%}) in the available history."
            )
        if not findings:
            findings.append("No strong growth concentration appears in the available history.")
        return findings


# Backward-compatible alias
DevTrustAnalyzer = DevTrustAnalyzer
