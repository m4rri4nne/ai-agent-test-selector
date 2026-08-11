"""Fetches pull request data from the GitHub REST API."""

import logging
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"


class GitHubClientError(RuntimeError):
    """Raised when the GitHub API returns an unrecoverable error."""


class GitHubAuthError(GitHubClientError):
    """Raised when the GitHub API rejects the provided token."""


class GitHubClient:
    """Retrieves PR files and metadata for a single repository via the GitHub REST API."""

    MAX_RETRIES = 3
    RETRY_BACKOFF_SECONDS = 2.0

    def __init__(self, token: str, repo: str, session: requests.Session | None = None) -> None:
        if "/" not in repo:
            raise ValueError(f"repo must be in 'owner/repo' format, got {repo!r}")
        self._owner, self._name = repo.split("/", 1)
        self._session = session or requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )

    def get_pr_files(self, pr_number: int) -> list[dict]:
        """Returns the list of files changed in the PR, with their unified diff patches."""
        url = f"{GITHUB_API_BASE}/repos/{self._owner}/{self._name}/pulls/{pr_number}/files"
        files: list[dict] = []
        page = 1
        while True:
            data = self._request("GET", url, params={"per_page": 100, "page": page})
            if not data:
                break
            files.extend(
                {
                    "filename": item["filename"],
                    "status": item["status"],
                    "patch": item.get("patch", ""),
                    "additions": item["additions"],
                    "deletions": item["deletions"],
                }
                for item in data
            )
            if len(data) < 100:
                break
            page += 1
        return files

    def get_pr_metadata(self, pr_number: int) -> dict:
        """Returns title, author, base/head branch, and head repo (owner/name) for the PR."""
        url = f"{GITHUB_API_BASE}/repos/{self._owner}/{self._name}/pulls/{pr_number}"
        data = self._request("GET", url)
        head_repo = data["head"]["repo"]
        if head_repo is None:
            raise GitHubClientError(
                f"PR #{pr_number}'s source repository no longer exists (fork was deleted); "
                "cannot scan its tests."
            )
        return {
            "title": data["title"],
            "author": data["user"]["login"],
            "base_branch": data["base"]["ref"],
            "head_branch": data["head"]["ref"],
            "head_repo": head_repo["full_name"],
        }

    def _request(self, method: str, url: str, **kwargs: Any) -> Any:
        last_exc: Exception | None = None
        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                response = self._session.request(method, url, timeout=30, **kwargs)
            except requests.RequestException as exc:
                last_exc = exc
                logger.warning(
                    "Network error calling %s (attempt %d/%d): %s", url, attempt, self.MAX_RETRIES, exc
                )
                time.sleep(self.RETRY_BACKOFF_SECONDS * attempt)
                continue

            if response.status_code == 401:
                raise GitHubAuthError(
                    "GitHub authentication failed: check that GITHUB_TOKEN is valid and has repo access."
                )
            if response.status_code == 404:
                raise GitHubClientError(f"GitHub resource not found: {url}")
            if response.status_code == 429 or (
                response.status_code == 403 and "rate limit" in response.text.lower()
            ):
                wait_seconds = self._retry_after(response, attempt)
                logger.warning(
                    "GitHub rate limit hit, retrying in %.1fs (attempt %d/%d)",
                    wait_seconds,
                    attempt,
                    self.MAX_RETRIES,
                )
                time.sleep(wait_seconds)
                continue
            if not response.ok:
                raise GitHubClientError(f"GitHub API error {response.status_code} for {url}: {response.text}")

            return response.json()

        raise GitHubClientError(f"GitHub API request failed after {self.MAX_RETRIES} attempts: {last_exc}")

    @staticmethod
    def _retry_after(response: requests.Response, attempt: int) -> float:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return float(retry_after)
            except ValueError:
                pass
        reset = response.headers.get("X-RateLimit-Reset")
        if reset:
            try:
                return max(1.0, float(reset) - time.time())
            except ValueError:
                pass
        return 2.0 * attempt
