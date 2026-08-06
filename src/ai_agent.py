"""Calls Claude to select which tests are relevant to a set of changed symbols."""

import json
import logging
from dataclasses import asdict, dataclass
from typing import Literal

from anthropic import Anthropic

from config import Config
from src.diff_parser import ChangedSymbol
from src.test_discovery import TestItem

logger = logging.getLogger(__name__)

Relevance = Literal["low", "medium", "high"]

_RELEVANCE_ORDER: dict[str, int] = {"low": 0, "medium": 1, "high": 2}

_SYSTEM_PROMPT = """\
You are a senior software engineer who selects which pytest tests are relevant \
to review for a given pull request.

You will receive a JSON object with:
- "min_relevance": the minimum relevance level to include ("low", "medium", or "high")
- "changed_symbols": a list of functions/classes/methods (or whole files) modified in the PR,
  each with file_path, symbol_name, symbol_type, and lines_changed
- "available_tests": a list of test functions discovered in the repository, each with
  test_path, test_name, imports, and source_references

Decide which of the available tests are relevant to the changed symbols by considering:
- Whether a test's source_references directly name a changed symbol
- Whether a test's imports point to the module containing a changed symbol
- One level of transitivity: a test that references something which itself references
  a changed symbol (e.g. a helper that calls the changed function)
- The semantic similarity between test names/paths and changed symbol names

Respond with ONLY a JSON array (no prose, no markdown fences, no text outside the array).
Each element must have exactly this shape:
{
  "test_path": "<string>",
  "test_name": "<string>",
  "relevance": "<low|medium|high>",
  "confidence_score": <float between 0.0 and 1.0>,
  "reason": "<short string explaining why this test is relevant>"
}

Only include tests whose relevance is greater than or equal to the given min_relevance
("low" < "medium" < "high"). If no tests are relevant, return an empty array: []
"""


@dataclass
class SelectedTest:
    """A test selected by the AI agent, with its relevance and reasoning."""

    test_path: str
    test_name: str
    relevance: Relevance
    confidence_score: float
    reason: str


class AIAgentError(RuntimeError):
    """Raised when the AI agent fails to produce a valid test selection."""


class AIAgent:
    """Uses Claude to select which discovered tests are relevant to a PR's changed symbols."""

    MAX_RETRIES = 2

    def __init__(self, config: Config, client: Anthropic | None = None) -> None:
        self._config = config
        self._client = client or Anthropic(api_key=config.anthropic_api_key)

    def select_tests(
        self,
        changed_symbols: list[ChangedSymbol],
        available_tests: list[TestItem],
        min_relevance: str = "medium",
    ) -> list[SelectedTest]:
        """Asks Claude which tests are relevant and returns them, filtered by min_relevance."""
        if min_relevance not in _RELEVANCE_ORDER:
            raise ValueError(f"Invalid min_relevance: {min_relevance!r}")

        base_prompt = self._build_user_prompt(changed_symbols, available_tests, min_relevance)
        last_error: Exception | None = None

        for attempt in range(1, self.MAX_RETRIES + 2):
            prompt = base_prompt
            if last_error is not None:
                prompt += (
                    "\n\nYour previous response was not valid JSON matching the required schema. "
                    f"Error: {last_error}. Return ONLY the corrected JSON array, nothing else."
                )

            raw_text = self._call_model(prompt)
            try:
                return self._parse_response(raw_text, min_relevance)
            except (json.JSONDecodeError, ValueError) as exc:
                last_error = exc
                logger.warning(
                    "Invalid AI response on attempt %d/%d: %s", attempt, self.MAX_RETRIES + 1, exc
                )

        raise AIAgentError(
            f"AI agent failed to return valid JSON after {self.MAX_RETRIES + 1} attempts: {last_error}"
        )

    def _call_model(self, prompt: str) -> str:
        response = self._client.messages.create(
            model=self._config.claude_model,
            max_tokens=4096,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(block.text for block in response.content if getattr(block, "type", None) == "text")

    @staticmethod
    def _build_user_prompt(
        changed_symbols: list[ChangedSymbol], available_tests: list[TestItem], min_relevance: str
    ) -> str:
        payload = {
            "min_relevance": min_relevance,
            "changed_symbols": [asdict(symbol) for symbol in changed_symbols],
            "available_tests": [asdict(test) for test in available_tests],
        }
        return (
            "Select the relevant tests for this pull request and return ONLY the JSON array "
            "described in the system prompt.\n\n" + json.dumps(payload, indent=2)
        )

    def _parse_response(self, raw_text: str, min_relevance: str) -> list[SelectedTest]:
        text = self._strip_code_fences(raw_text.strip())
        data = json.loads(text)

        if isinstance(data, dict) and "tests" in data:
            data = data["tests"]
        if not isinstance(data, list):
            raise ValueError("Expected a JSON array of test objects")

        min_rank = _RELEVANCE_ORDER[min_relevance]
        results: list[SelectedTest] = []

        for item in data:
            if not isinstance(item, dict):
                raise ValueError(f"Expected each item to be an object, got {type(item).__name__}")
            for required_field in ("test_path", "test_name", "relevance", "confidence_score", "reason"):
                if required_field not in item:
                    raise ValueError(f"Missing field '{required_field}' in AI response item")

            relevance = item["relevance"]
            if relevance not in _RELEVANCE_ORDER:
                raise ValueError(f"Invalid relevance value: {relevance!r}")
            if _RELEVANCE_ORDER[relevance] < min_rank:
                continue

            results.append(
                SelectedTest(
                    test_path=item["test_path"],
                    test_name=item["test_name"],
                    relevance=relevance,
                    confidence_score=float(item["confidence_score"]),
                    reason=item["reason"],
                )
            )

        return results

    @staticmethod
    def _strip_code_fences(text: str) -> str:
        if not text.startswith("```"):
            return text
        lines = text.splitlines()[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        return "\n".join(lines)
