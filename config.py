"""Loads and validates application configuration from environment variables."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

DEFAULT_CLAUDE_MODEL = "claude-sonnet-4-6"


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True)
class Config:
    """Holds validated runtime configuration for the CLI."""

    anthropic_api_key: str
    github_token: str
    claude_model: str = DEFAULT_CLAUDE_MODEL


def load_config() -> Config:
    """Reads environment variables and returns a validated Config.

    Raises:
        ConfigError: if any required environment variable is missing.
    """
    anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")
    github_token = os.getenv("GITHUB_TOKEN")

    missing = []
    if not anthropic_api_key:
        missing.append("ANTHROPIC_API_KEY")
    if not github_token:
        missing.append("GITHUB_TOKEN")

    if missing:
        raise ConfigError(
            "Missing required environment variable(s): "
            f"{', '.join(missing)}. Set them in your shell or in a .env file "
            "(see .env.example for the expected format)."
        )

    claude_model = os.getenv("ANTHROPIC_MODEL", DEFAULT_CLAUDE_MODEL)

    return Config(
        anthropic_api_key=anthropic_api_key,  # type: ignore[arg-type]
        github_token=github_token,  # type: ignore[arg-type]
        claude_model=claude_model,
    )
