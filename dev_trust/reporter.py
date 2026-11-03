"""Rich terminal reporter for analysis results."""

from __future__ import annotations

import json
from pathlib import Path

from dev_trust.models import AnalysisReport


class Reporter:
    """Generate reports in various formats."""

    def __init__(self, report: AnalysisReport):
        self.report = report

    def print_text_report(self) -> None:
        """Print a rich text report to the terminal."""
        r = self.report
        risk_color = r.get_risk_color()
        reset = "\033[0m"
        bold = "\033[1m"

        # Header
        print()
        print(f"{'='*70}")
        print(f"{bold}  DevTrust Analysis Report{reset}")
        print(f"{'='*70}")
        print()

        # Repository info
        print(f"  Repository:  {r.repo.full_name}")
        print(f"  URL:         {r.repo.html_url}")
        print(f"  Language:    {r.repo.language or 'N/A'}")
        print(f"  Total Stars: {r.repo.stars_count:,}")
        print(f"  Accounts examined: {r.analyzed_stars:,}")
        print(f"  Data source: {r.data_source}")
        if r.coverage_ratio is not None:
            print(f"  Account coverage: {r.coverage_ratio*100:.1f}%")
        print()

        # Trust score
        print(f"  {bold}STAR ACCOUNT ASSESSMENT{reset}")
        print(f"  Status: {r.assessment_status}")
        if r.trust_score is not None:
            trust_pct = r.trust_score * 100
            bar_length = 30
            filled = int(bar_length * r.trust_score)
            bar = f"{'█' * filled}{'░' * (bar_length - filled)}"
            print(f"  [{bar}] {trust_pct:.1f}% trust score")
        else:
            print("  Trust score: unavailable")
        if r.fake_star_percentage is not None:
            print(f"  Estimated fake stars: {r.fake_star_percentage*100:.1f}%")
        else:
            print("  Estimated fake stars: unavailable")
        print(
            f"  Risk Level: {risk_color}{bold}{r.risk_level.upper()}{reset} "
            f"(confidence: {r.confidence*100:.0f}%)"
        )
        if r.growth_findings:
            print("  Star growth observations:")
            for finding in r.growth_findings:
                print(f"    - {finding}")
        if r.limitations:
            print("  Limitations:")
            for limitation in r.limitations:
                print(f"    - {limitation}")
        print()

        # Signal breakdown
        print(f"  {bold}DETECTION SIGNALS{reset}")
        if r.signals:
            print(f"  {'Signal':<25} {'Confidence':>10} {'Flagged':>10}  {'Status'}")
            print(f"  {'-'*25} {'-'*10} {'-'*10}  {'-'*15}")
        else:
            print("  No account signals available.")

        for signal in r.signals:
            pct = signal.confidence_score * 100
            status = (
                "\033[91mCRITICAL\033[0m"
                if signal.confidence_score > 0.7 and signal.suspicious_count > 0
                else (
                    "\033[93mHIGH\033[0m"
                    if signal.confidence_score > 0.5 and signal.suspicious_count > 0
                    else (
                        "\033[92mLOW\033[0m"
                        if signal.confidence_score > 0.3 and signal.suspicious_count > 0
                        else "\033[90mNONE\033[0m"
                    )
                )
            )
            print(
                f"  {signal.name:<25} {pct:>9.0f}% {signal.suspicious_count:>9}  {status}"
            )

        print()

        # Top flagged users
        if r.flagged_users:
            print(f"  {bold}TOP FLAGGED USERS{reset}")
            print(f"  {'Username':<25} {'Score':>8}  {'Reason'}")
            print(f"  {'-'*25} {'-'*8}  {'-'*30}")

            for username, score, reason in r.flagged_users[:15]:
                print(f"  {username:<25} {score*100:>7.0f}%  {reason}")

            if len(r.flagged_users) > 15:
                print(f"  ... and {len(r.flagged_users) - 15} more")

            print()

        # Recommendations
        if r.recommendations:
            print(f"  {bold}RECOMMENDATIONS{reset}")
            for i, rec in enumerate(r.recommendations, 1):
                print(f"  {i}. {rec}")
            print()

        # Footer
        print(f"  Analyzed at: {r.analyzed_at.strftime('%Y-%m-%d %H:%M:%S')} UTC")
        print(f"{'='*70}")
        print()

    def to_dict(self) -> dict:
        """Return a JSON-compatible report for CLI and MCP consumers."""
        r = self.report
        data = {
            "repository": {
                "full_name": r.repo.full_name,
                "url": r.repo.html_url,
                "language": r.repo.language,
                "total_stars": r.repo.stars_count,
            },
            "trust_score": round(r.trust_score, 4) if r.trust_score is not None else None,
            "fake_star_percentage": round(r.fake_star_percentage, 4) if r.fake_star_percentage is not None else None,
            "confidence": round(r.confidence, 4),
            "risk_level": r.risk_level,
            "analyzed_stars": r.analyzed_stars,
            "data_source": r.data_source,
            "assessment_status": r.assessment_status,
            "coverage_count": r.coverage_count,
            "coverage_ratio": round(r.coverage_ratio, 4) if r.coverage_ratio is not None else None,
            "growth_findings": r.growth_findings,
            "limitations": r.limitations,
            "signals": [
                {
                    "name": s.name,
                    "confidence": round(s.confidence_score, 4),
                    "suspicious_count": s.suspicious_count,
                    "total_analyzed": s.total_analyzed,
                    "flagged_users": s.flagged_users,
                }
                for s in r.signals
            ],
            "flagged_users": [
                {"username": u, "score": round(s, 4), "reason": reason}
                for u, s, reason in r.flagged_users
            ],
            "recommendations": r.recommendations,
            "analyzed_at": r.analyzed_at.isoformat(),
        }
        return data

    def print_json_report(self) -> str:
        """Generate JSON report."""
        return json.dumps(self.to_dict(), indent=2)

    def generate_markdown_report(self) -> str:
        """Generate a Markdown report."""
        r = self.report
        lines: list[str] = []

        lines.append(f"# DevTrust Analysis: {r.repo.full_name}")
        lines.append("")
        lines.append(f"**Repository:** [{r.repo.full_name}]({r.repo.html_url})")
        lines.append(f"**Language:** {r.repo.language or 'N/A'}")
        lines.append(f"**Total Stars:** {r.repo.stars_count:,}")
        lines.append(f"**Accounts examined:** {r.analyzed_stars:,}")
        lines.append(f"**Data source:** {r.data_source}")
        if r.coverage_ratio is not None:
            lines.append(f"**Account coverage:** {r.coverage_ratio*100:.1f}%")
        lines.append("")
        lines.append("## Star Account Assessment")
        lines.append("")
        lines.append(f"**Status:** {r.assessment_status}")
        lines.append(f"**Trust Score:** {r.trust_score*100:.1f}%" if r.trust_score is not None else "**Trust Score:** unavailable")
        lines.append(f"**Estimated Fake Stars:** {r.fake_star_percentage*100:.1f}%" if r.fake_star_percentage is not None else "**Estimated Fake Stars:** unavailable")
        lines.append(f"**Risk Level:** {r.risk_level.upper()} (confidence: {r.confidence*100:.0f}%)")
        lines.append("")

        if r.growth_findings:
            lines.append("## Star Growth Observations")
            lines.append("")
            lines.extend(f"- {finding}" for finding in r.growth_findings)
            lines.append("")

        if r.limitations:
            lines.append("## Limitations")
            lines.append("")
            lines.extend(f"- {limitation}" for limitation in r.limitations)
            lines.append("")

        lines.append("## Signal Breakdown")
        lines.append("")
        if r.signals:
            lines.append("| Signal | Confidence | Flagged | Status |")
            lines.append("|--------|-----------|---------|--------|")
        else:
            lines.append("No account signals available.")

        for signal in r.signals:
            status = (
                "🔴 CRITICAL"
                if signal.confidence_score > 0.7
                else (
                    "🟡 HIGH"
                    if signal.confidence_score > 0.5
                    else (
                        "🟢 LOW"
                        if signal.confidence_score > 0.3
                        else "⚪ NONE"
                    )
                )
            )
            pct = f"{signal.confidence_score*100:.0f}%"
            lines.append(
                f"| {signal.name} | {pct} | {signal.suspicious_count}/{signal.total_analyzed} | {status} |"
            )

        lines.append("")

        if r.flagged_users:
            lines.append("## Top Flagged Users")
            lines.append("")
            lines.append("| Username | Score | Reason |")
            lines.append("|----------|-------|--------|")
            for username, score, reason in r.flagged_users[:20]:
                lines.append(f"| {username} | {score*100:.0f}% | {reason} |")
            lines.append("")

        if r.recommendations:
            lines.append("## Recommendations")
            lines.append("")
            for i, rec in enumerate(r.recommendations, 1):
                lines.append(f"{i}. {rec}")
            lines.append("")

        lines.append("---")
        lines.append(f"*Generated by DevTrust at {r.analyzed_at.isoformat()}*")
        lines.append("")

        return "\n".join(lines)

    def save_report(self, file_path: Path, format: str = "text") -> None:
        """Save report to a file."""
        file_path = Path(file_path)
        file_path.parent.mkdir(parents=True, exist_ok=True)

        if format == "json":
            content = self.print_json_report()
        elif format == "markdown":
            content = self.generate_markdown_report()
        else:
            # Redirect text output
            import io
            import sys

            old_stdout = sys.stdout
            sys.stdout = buffer = io.StringIO()
            try:
                self.print_text_report()
                content = buffer.getvalue()
            finally:
                sys.stdout = old_stdout

        file_path.write_text(content, encoding="utf-8")
