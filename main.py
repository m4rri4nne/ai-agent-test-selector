"""CLI entrypoint: selects relevant tests for a GitHub pull request using an LLM."""

import argparse
import logging
import sys

from config import PROVIDERS, ConfigError, load_config
from src.ai_agent import AIAgent, AIAgentError
from src.diff_parser import DiffParser
from src.github_client import GitHubClient, GitHubClientError
from src.language_adapters import ADAPTERS
from src.reporter import Reporter
from src.repo_fetcher import RepoFetcher, RepoFetchError
from src.test_discovery import TestDiscovery

logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ai-test-selector",
        description="Selects the tests relevant to a GitHub pull request using an LLM.",
    )
    parser.add_argument("--pr", type=int, required=True, help="Pull request number.")
    parser.add_argument("--repo", type=str, required=True, help="Repository in 'owner/repo' format.")
    parser.add_argument(
        "--provider",
        type=str,
        choices=PROVIDERS,
        default=None,
        help="AI provider to use for test selection (default: $AI_PROVIDER or 'claude').",
    )
    parser.add_argument(
        "--min-relevance",
        type=str,
        choices=["low", "medium", "high"],
        default="medium",
        help="Minimum relevance level to include in the results (default: medium).",
    )
    parser.add_argument(
        "--output-format",
        type=str,
        choices=["table", "json"],
        default="table",
        help="Output format for the result (default: table).",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable verbose (debug) logging.")
    return parser.parse_args(argv)


def configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def run(args: argparse.Namespace) -> dict:
    """Runs the full PR -> diff -> tests -> AI selection pipeline and returns the result dict."""
    config = load_config(provider=args.provider)

    github_client = GitHubClient(token=config.github_token, repo=args.repo)
    logger.info("Fetching PR #%d from %s", args.pr, args.repo)
    pr_files = github_client.get_pr_files(args.pr)
    pr_metadata = github_client.get_pr_metadata(args.pr)
    logger.info(
        "PR #%d: '%s' by %s (%s -> %s)",
        args.pr,
        pr_metadata["title"],
        pr_metadata["author"],
        pr_metadata["head_branch"],
        pr_metadata["base_branch"],
    )

    logger.info("Parsing diff for %d changed file(s)", len(pr_files))
    changed_symbols = DiffParser().parse(pr_files)

    repo_fetcher = RepoFetcher(token=config.github_token)
    try:
        logger.info(
            "Cloning %s@%s to scan its tests", pr_metadata["head_repo"], pr_metadata["head_branch"]
        )
        repo_path = repo_fetcher.fetch(pr_metadata["head_repo"], pr_metadata["head_branch"])
        available_tests = TestDiscovery().scan(repo_path)
    finally:
        repo_fetcher.cleanup()
    logger.info("Discovered %d test(s)", len(available_tests))

    logger.info(
        "Selecting relevant tests with %s (min_relevance=%s)", config.provider, args.min_relevance
    )
    ai_agent = AIAgent(config)
    selected = ai_agent.select_tests(changed_symbols, available_tests, min_relevance=args.min_relevance)

    avg_confidence = round(sum(t.confidence_score for t in selected) / len(selected), 2) if selected else 0.0
    selected_paths = sorted({t.test_path for t in selected})
    run_commands = [
        adapter.format_run_command([path for path in selected_paths if adapter.owns_file(path)])
        for adapter in ADAPTERS
        if any(adapter.owns_file(path) for path in selected_paths)
    ]
    run_command = "\n".join(run_commands)

    return {
        "pr": args.pr,
        "repo": args.repo,
        "total_available": len(available_tests),
        "total_selected": len(selected),
        "avg_confidence": avg_confidence,
        "run_command": run_command,
        "tests": [
            {
                "test_path": t.test_path,
                "test_name": t.test_name,
                "relevance": t.relevance,
                "confidence_score": t.confidence_score,
                "reason": t.reason,
            }
            for t in selected
        ],
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging(args.verbose)

    try:
        result = run(args)
    except ConfigError as exc:
        logger.error("Configuration error: %s", exc)
        return 1
    except GitHubClientError as exc:
        logger.error("GitHub API error: %s", exc)
        return 1
    except RepoFetchError as exc:
        logger.error("Repository fetch error: %s", exc)
        return 1
    except AIAgentError as exc:
        logger.error("AI agent error: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001 - top-level safety net with a clear exit code
        logger.error("Unexpected error: %s", exc, exc_info=True)
        return 1

    reporter = Reporter()
    if args.output_format == "json":
        reporter.print_json(result)
    else:
        reporter.print_table(result)

    return 0


if __name__ == "__main__":
    sys.exit(main())
