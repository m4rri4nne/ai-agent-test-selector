"""Clones a single branch of a GitHub repository into a temporary directory for local scanning."""

import logging
import shutil
import subprocess
import tempfile

logger = logging.getLogger(__name__)


class RepoFetchError(RuntimeError):
    """Raised when the target repository/branch cannot be cloned."""


class RepoFetcher:
    """Shallow-clones a single branch of a repository so its tests can be scanned locally."""

    def __init__(self, token: str | None = None) -> None:
        self._token = token
        self._tmp_dir: str | None = None

    def fetch(self, repo: str, ref: str) -> str:
        """Clones `repo` (owner/name) at branch `ref` and returns the local checkout path."""
        self._tmp_dir = tempfile.mkdtemp(prefix="ai-test-selector-")
        cmd = [
            "git",
            "clone",
            "--depth",
            "1",
            "--branch",
            ref,
            "--single-branch",
            self._clone_url(repo),
            self._tmp_dir,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            shutil.rmtree(self._tmp_dir, ignore_errors=True)
            self._tmp_dir = None
            raise RepoFetchError(f"Failed to clone {repo}@{ref}: {result.stderr.strip()}")
        return self._tmp_dir

    def cleanup(self) -> None:
        """Removes the temporary checkout, if one was created."""
        if self._tmp_dir:
            shutil.rmtree(self._tmp_dir, ignore_errors=True)
            self._tmp_dir = None

    def _clone_url(self, repo: str) -> str:
        if self._token:
            return f"https://x-access-token:{self._token}@github.com/{repo}.git"
        return f"https://github.com/{repo}.git"
