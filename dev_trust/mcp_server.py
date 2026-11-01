"""Read-only MCP interface for repository star analysis."""

from __future__ import annotations

from typing import Any

import click

from dev_trust.analyzer import DevTrustAnalyzer
from dev_trust.cli import parse_repo_input
from dev_trust.reporter import Reporter


def analyze_repository(repository: str, sample_size: int = 100) -> dict[str, Any]:
    """Analyze a GitHub repository or a GitHub-hosted skill URL.

    A skill URL is mapped to its containing repository. This tool assesses star
    signals only; it does not inspect the skill's instructions or code.
    """
    if not 1 <= sample_size <= 200:
        raise ValueError("sample_size must be between 1 and 200")

    try:
        owner, name = parse_repo_input(repository)
    except click.BadParameter as exc:
        raise ValueError(exc.message) from exc

    report = DevTrustAnalyzer(sample_size=sample_size).analyze_repo(owner, name)
    result = Reporter(report).to_dict()
    result["input"] = repository
    result["scope"] = "repository star signals"
    result["scope_note"] = (
        "GitHub paths within a repository, including skill paths, are mapped "
        "to the containing repository. Skill instructions and code are not inspected."
    )
    return result


def create_server():
    """Create the local MCP server, importing the optional SDK on demand."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            "MCP support is not installed. Run: pip install 'devtrust[mcp]'"
        ) from exc

    server = FastMCP("DevTrust")

    @server.tool()
    def analyze_repo(repository: str, sample_size: int = 100) -> dict[str, Any]:
        """Check GitHub repository star signals before considering an install.

        Accepts owner/repo, a GitHub repository URL, or a GitHub-hosted skill URL.
        Reports evidence and data coverage. It does not review skill code or
        establish that a repository or skill is safe to install.
        """
        return analyze_repository(repository, sample_size)

    return server


def run_server() -> None:
    """Serve the MCP protocol over standard input and output."""
    create_server().run(transport="stdio")


if __name__ == "__main__":
    run_server()
