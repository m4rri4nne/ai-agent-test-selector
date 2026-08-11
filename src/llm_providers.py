"""Thin wrappers so AIAgent can call Claude, Gemini, or ChatGPT interchangeably."""

from typing import Protocol

from config import Config


class LLMProvider(Protocol):
    """Something that can turn a system + user prompt into a text completion."""

    def complete(self, system_prompt: str, user_prompt: str) -> str: ...


class ClaudeProvider:
    """Calls Anthropic's Claude models."""

    def __init__(self, api_key: str, model: str) -> None:
        from anthropic import Anthropic

        self._client = Anthropic(api_key=api_key)
        self._model = model

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        response = self._client.messages.create(
            model=self._model,
            max_tokens=4096,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return "".join(block.text for block in response.content if getattr(block, "type", None) == "text")


class GeminiProvider:
    """Calls Google's Gemini models."""

    def __init__(self, api_key: str, model: str) -> None:
        from google import genai

        self._client = genai.Client(api_key=api_key)
        self._model = model

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        from google.genai import types

        response = self._client.models.generate_content(
            model=self._model,
            contents=user_prompt,
            config=types.GenerateContentConfig(system_instruction=system_prompt),
        )
        return response.text or ""


class ChatGPTProvider:
    """Calls OpenAI's ChatGPT models."""

    def __init__(self, api_key: str, model: str) -> None:
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key)
        self._model = model

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content or ""


def create_provider(config: Config) -> LLMProvider:
    """Builds the LLMProvider for config.provider, using the matching API key and model."""
    if config.provider == "claude":
        assert config.anthropic_api_key is not None
        return ClaudeProvider(api_key=config.anthropic_api_key, model=config.claude_model)
    if config.provider == "gemini":
        assert config.gemini_api_key is not None
        return GeminiProvider(api_key=config.gemini_api_key, model=config.gemini_model)
    if config.provider == "chatgpt":
        assert config.openai_api_key is not None
        return ChatGPTProvider(api_key=config.openai_api_key, model=config.chatgpt_model)
    raise ValueError(f"Unknown provider: {config.provider!r}")
