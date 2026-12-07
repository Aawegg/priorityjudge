"""Thin wrapper around the google-genai SDK.

All LLM calls in this project go through `complete_json` or `complete_text`.
That gives us one place for retries, structured-output mode, model selection,
and cost accounting. Direct SDK use elsewhere is forbidden by AGENTS.md.
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types as genai_types
from pydantic import BaseModel

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-3.1-pro-preview"
DEFAULT_MAX_TOKENS = 4000
DEFAULT_THINKING_BUDGET = 8192

_client: genai.Client | None = None


class LLMError(RuntimeError):
    """Raised when the LLM fails after retries or returns an unusable response."""


@dataclass
class CallStats:
    model: str
    prompt_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    elapsed_ms: int = 0


@dataclass
class Session:
    """A bag of stats accumulated across a pipeline run."""

    calls: list[CallStats] = field(default_factory=list)

    def total_tokens(self) -> int:
        return sum(c.prompt_tokens + c.output_tokens + c.thinking_tokens for c in self.calls)

    def total_ms(self) -> int:
        return sum(c.elapsed_ms for c in self.calls)


def _ensure_client() -> genai.Client:
    global _client
    if _client is not None:
        return _client
    load_dotenv()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise LLMError(
            "GEMINI_API_KEY is not set. Copy .env.example to .env and fill it in."
        )
    _client = genai.Client(api_key=key)
    return _client


def _model() -> str:
    return os.environ.get("PRIORITYJUDGE_MODEL", DEFAULT_MODEL)


def _max_tokens() -> int:
    raw = os.environ.get("PRIORITYJUDGE_MAX_TOKENS")
    return int(raw) if raw else DEFAULT_MAX_TOKENS


def _thinking_budget() -> int:
    raw = os.environ.get("PRIORITYJUDGE_THINKING_BUDGET")
    return int(raw) if raw else DEFAULT_THINKING_BUDGET


def _build_config(
    response_schema: type[BaseModel] | None,
    temperature: float,
    max_tokens: int | None = None,
) -> genai_types.GenerateContentConfig:
    """Construct a GenerateContentConfig with our standard knobs.

    `temperature=0` is the default everywhere except the deliberately stochastic
    test-retest stability check (see benchmarks/score.py).
    """
    cfg_kwargs: dict[str, Any] = {
        "temperature": temperature,
        "max_output_tokens": max_tokens or _max_tokens(),
    }
    budget = _thinking_budget()
    if budget > 0:
        cfg_kwargs["thinking_config"] = genai_types.ThinkingConfig(
            thinking_budget=budget,
        )
    if response_schema is not None:
        cfg_kwargs["response_mime_type"] = "application/json"
        cfg_kwargs["response_schema"] = response_schema
    return genai_types.GenerateContentConfig(**cfg_kwargs)


def _record(
    session: Session | None,
    model: str,
    response: Any,
    started_at: float,
) -> None:
    if session is None:
        return
    usage = getattr(response, "usage_metadata", None)
    stats = CallStats(
        model=model,
        prompt_tokens=getattr(usage, "prompt_token_count", 0) or 0,
        output_tokens=getattr(usage, "candidates_token_count", 0) or 0,
        thinking_tokens=getattr(usage, "thoughts_token_count", 0) or 0,
        elapsed_ms=int((time.time() - started_at) * 1000),
    )
    session.calls.append(stats)


def complete_text(
    prompt: str,
    *,
    temperature: float = 0.0,
    session: Session | None = None,
    retries: int = 2,
    max_tokens: int | None = None,
) -> str:
    """Single-turn text completion. Returns the raw text."""
    client = _ensure_client()
    model = _model()
    config = _build_config(response_schema=None, temperature=temperature, max_tokens=max_tokens)
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        started = time.time()
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=config,
            )
            _record(session, model, response, started)
            text = (response.text or "").strip()
            if not text:
                raise LLMError("LLM returned empty text")
            return text
        except Exception as exc:  # noqa: BLE001 - we genuinely want to retry on anything
            last_err = exc
            wait = 1.5 ** attempt
            logger.warning("LLM text call failed (attempt %d): %s", attempt + 1, exc)
            time.sleep(wait)
    raise LLMError(f"LLM text call failed after {retries + 1} attempts: {last_err}")


def complete_json(
    prompt: str,
    schema: type[BaseModel],
    *,
    temperature: float = 0.0,
    session: Session | None = None,
    retries: int = 2,
    max_tokens: int | None = None,
) -> BaseModel:
    """Structured-output call. Returns a validated Pydantic instance."""
    client = _ensure_client()
    model = _model()
    config = _build_config(response_schema=schema, temperature=temperature, max_tokens=max_tokens)
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        started = time.time()
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=config,
            )
            _record(session, model, response, started)
            parsed = getattr(response, "parsed", None)
            if parsed is not None and isinstance(parsed, schema):
                return parsed
            raw = (response.text or "").strip()
            if not raw:
                raise LLMError("LLM returned empty JSON")
            data = json.loads(raw)
            return schema.model_validate(data)
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            wait = 1.5 ** attempt
            logger.warning("LLM JSON call failed (attempt %d): %s", attempt + 1, exc)
            time.sleep(wait)
    raise LLMError(f"LLM JSON call failed after {retries + 1} attempts: {last_err}")


def load_prompt(name: str) -> str:
    """Load a raw prompt template from prompts/<name>.md."""
    here = Path(__file__).resolve().parent.parent.parent
    path = here / "prompts" / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    return path.read_text(encoding="utf-8")


def render(name: str, **vars: Any) -> str:
    """Load a prompt template and substitute `{key}` placeholders.

    We deliberately use `str.replace`, not `str.format`. Our prompts contain
    literal JSON-shape examples with `{` and `}` characters that `str.format`
    misinterprets as placeholder syntax. Using replace lets prompts stay
    readable without doubling every brace.

    Unknown placeholders left in the template are not an error here; the
    prompt-regression tests are the place where missing placeholders fail.
    """
    template = load_prompt(name)
    for key, value in vars.items():
        template = template.replace("{" + key + "}", str(value))
    return template
