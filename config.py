"""Loads and validates application configuration from environment variables."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

DEFAULT_CLAUDE_MODEL = "claude-sonnet-4-6"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_CHATGPT_MODEL = "gpt-4o-mini"

PROVIDERS = ("claude", "gemini", "chatgpt")

_PROVIDER_API_KEY_ENV = {
    "claude": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "chatgpt": "OPENAI_API_KEY",
}


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True)
class Config:
    """Holds validated runtime configuration for the CLI."""

    provider: str
    github_token: str
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    claude_model: str = DEFAULT_CLAUDE_MODEL
    gemini_model: str = DEFAULT_GEMINI_MODEL
    chatgpt_model: str = DEFAULT_CHATGPT_MODEL


def load_config(provider: str | None = None) -> Config:
    """Reads environment variables and returns a validated Config.

    Args:
        provider: Which AI provider to use ("claude", "gemini", or "chatgpt").
            Overrides the AI_PROVIDER environment variable when given.
            Defaults to "claude" if neither is set.

    Raises:
        ConfigError: if the provider is unknown or its required env var(s) are missing.
    """
    resolved_provider = (provider or os.getenv("AI_PROVIDER") or "claude").lower()
    if resolved_provider not in PROVIDERS:
        raise ConfigError(
            f"Invalid provider '{resolved_provider}'. Must be one of: {', '.join(PROVIDERS)}."
        )

    github_token = os.getenv("GITHUB_TOKEN")
    api_key_env = _PROVIDER_API_KEY_ENV[resolved_provider]
    api_key = os.getenv(api_key_env)

    missing = []
    if not github_token:
        missing.append("GITHUB_TOKEN")
    if not api_key:
        missing.append(api_key_env)

    if missing:
        raise ConfigError(
            "Missing required environment variable(s): "
            f"{', '.join(missing)}. Set them in your shell or in a .env file "
            "(see .env.example for the expected format)."
        )

    return Config(
        provider=resolved_provider,
        github_token=github_token,  # type: ignore[arg-type]
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
        gemini_api_key=os.getenv("GEMINI_API_KEY"),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        claude_model=os.getenv("ANTHROPIC_MODEL", DEFAULT_CLAUDE_MODEL),
        gemini_model=os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
        chatgpt_model=os.getenv("OPENAI_MODEL", DEFAULT_CHATGPT_MODEL),
    )
