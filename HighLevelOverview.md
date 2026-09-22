# DevTrust: High-Level Overview

DevTrust is a Python command-line tool for estimating whether a GitHub repository's star count is trustworthy. Its central idea is that a suspicious star is rarely identified by one attribute alone; instead, the project combines independent signals from account metadata, activity, timing, and relationship patterns. The result is an explainable trust score, estimated fake-star percentage, risk level, evidence per detector, and a list of accounts worth reviewing.

## Product and architecture

The public interface is a packaged CLI (`devtrust`), built with Click and presented with Rich progress and terminal output. A user runs `devtrust analyze owner/repo` (or supplies a GitHub URL), optionally choosing a sample size, output format, cache behavior, and confidence threshold. The reporting layer can render the same `AnalysisReport` as readable terminal text, JSON for automation, or Markdown for sharing.

The main pipeline is deliberately modular:

```text
Click CLI → DevTrustAnalyzer → GitHubClient → StarEvent / GitHubUser models
                                  ↓
                         eight signal detectors
                                  ↓
                       ScoringEngine → Reporter
```

`GitHubClient` isolates external data access. It uses PyGithub for core GitHub objects and requests for endpoints that need custom handling, including timestamped stargazers and the Events API fallback. It enriches accounts with profile data, supports authenticated and unauthenticated access, applies Tenacity exponential-backoff retries, checks rate limits, and persists JSON responses in a TTL-based file cache. Pydantic Settings loads configuration from environment variables and `.env`, keeping tokens and runtime options out of application logic.

The internal data model is intentionally simple and typed with Python dataclasses: `GitHubUser`, `StarEvent`, `UserActivity`, `SignalResult`, and `AnalysisReport`. The detector abstraction (`BaseSignalDetector`) gives each signal a uniform `detect(star_events, repo_info)` contract, making the analysis engine easy to extend without changing the CLI, score aggregation, or report formats.

## Detection approach

DevTrust registers eight detectors that look at complementary evidence:

- **Timing burst:** NumPy-based analysis of star timestamps finds dense one-hour/one-day windows, recent surges, and unusually regular gaps.
- **Account age:** Flags accounts created shortly before starring, especially when profiles are incomplete, inactive, or use default avatars.
- **User activity:** Uses recent GitHub events to distinguish normal coding/community activity from accounts that primarily star repositories.
- **Creation clusters:** Applies scikit-learn's DBSCAN to account-creation dates, then augments the result with username entropy and sequential-name checks to identify coordinated registrations.
- **Cross-repository similarity:** Samples stargazers' starred repositories and looks for repeated co-starring sets and high Jaccard similarity, a common star-farm footprint.
- **Network analysis:** Samples follower/following relationships to identify isolated accounts, imbalanced social graphs, and mutual-following clusters.
- **Commit depth:** Uses public repositories, account age, profile, and social indicators as pragmatic proxies for genuine development history.
- **Behavioral patterns:** Scores rapid aggregate starring, generated or sequential usernames, default avatars, and unusual account types.

Each detector returns both flagged users and a confidence score, rather than asserting a binary verdict. The `ScoringEngine` converts each detector's flagged ratio into a confidence-weighted contribution, calculates `trust score = 1 − estimated fake-star percentage`, assigns low/medium/high/critical risk bands, aggregates reasons for repeat-offending accounts, and creates review recommendations. This is a practical, interpretable heuristic system—not a claim of ground-truth bot identification.

## Engineering toolkit and interview talking points

The project uses modern Python (3.10+) and setuptools packaging, with PyGithub, requests, Tenacity, Pydantic/Pydantic Settings, Click, Rich, NumPy, and scikit-learn. Pytest-based tests cover CLI parsing, detector behavior, scoring, cache handling, client fallbacks, reporting, and mocked end-to-end runs; the development toolchain also includes Ruff, Black, mypy, and pytest-cov.

The strongest design choices to discuss are the separation between API access, detection strategies, score fusion, and presentation; dependency injection of the GitHub client for testability; defensive API behavior through caching, retries, timeouts, rate-limit awareness, sampling, and a fallback data source; and explainable per-user/per-signal evidence. The main trade-off is cost and coverage: the most relationship-intensive detectors deliberately sample users to control GitHub API usage, so DevTrust is best framed as a scalable triage and investigation tool whose findings should guide human review rather than automatically remove stars.
