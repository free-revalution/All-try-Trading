"""MiniMax OpenAI-compatible client — sole LLM provider for this project.

Docs (2026-12-07):
- CN: https://platform.minimax.cn/docs/api-reference/text-openai-api
- Intl: https://platform.minimax.io/docs/api-reference/text-openai-api

Hard rule: never default to api.openai.com / api.anthropic.com.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DEFAULT_BASE_URL = "https://api.minimax.cn/v1"
DEFAULT_MODEL = "MiniMax-M4"
FORBIDDEN_HOSTS = {"api.openai.com", "api.anthropic.com"}
_ENV_LOADED = False


def load_dotenv(path: Path | str | None = None) -> Path | None:
    """Load repo `.env` into os.environ (does not override existing exports)."""
    global _ENV_LOADED
    if path is None:
        # src/app/llm/minimax_client.py -> repo root
        path = Path(__file__).resolve().parents[3] / ".env"
    env_path = Path(path)
    if not env_path.exists():
        return None
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        # Expand simple ${VAR} references using already-seen values
        if val.startswith("${") and val.endswith("}"):
            ref = val[2:-1]
            val = os.environ.get(ref, "")
        if key and key not in os.environ:
            os.environ[key] = val
    # Ensure OpenAI-compatible aliases point at MiniMax key/base when unset/placeholder
    mm_key = os.environ.get("MINIMAX_API_KEY", "").strip()
    if mm_key:
        oa = os.environ.get("OPENAI_API_KEY", "").strip()
        if not oa or oa.startswith("${"):
            os.environ["OPENAI_API_KEY"] = mm_key
    base = os.environ.get("MINIMAX_BASE_URL") or DEFAULT_BASE_URL
    if not os.environ.get("OPENAI_API_BASE"):
        os.environ["OPENAI_API_BASE"] = base
    if not os.environ.get("OPENAI_BASE_URL"):
        os.environ["OPENAI_BASE_URL"] = base
    _ENV_LOADED = True
    return env_path


def _require_env(name: str) -> str:
    if not _ENV_LOADED:
        load_dotenv()
    val = os.environ.get(name, "").strip()
    if not val or val.startswith("${"):
        raise RuntimeError(
            f"{name} is required for MiniMax calls. "
            f"Put it in .env or export it in the shell, then retry: "
            f"python -m app.main minimax-smoke"
        )
    return val


def resolve_base_url() -> str:
    base = os.environ.get("MINIMAX_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or os.environ.get(
        "OPENAI_API_BASE"
    ) or DEFAULT_BASE_URL
    host = urlparse(base).hostname or ""
    if host in FORBIDDEN_HOSTS:
        raise RuntimeError(
            f"Forbidden LLM host {host}. This project only allows MiniMax "
            f"({DEFAULT_BASE_URL} or https://api.minimax.io/v1)."
        )
    if "minimax" not in host:
        # Allow only explicit MiniMax hosts by default
        raise RuntimeError(
            f"LLM base_url host must be MiniMax, got {host!r}. "
            f"Set MINIMAX_BASE_URL={DEFAULT_BASE_URL}"
        )
    return base.rstrip("/")


def make_client():
    from openai import OpenAI

    api_key = _require_env("MINIMAX_API_KEY")
    # Keep RD-Agent / LiteLLM env aliases in sync when only MiniMax is set
    os.environ.setdefault("OPENAI_API_KEY", api_key)
    base = resolve_base_url()
    os.environ.setdefault("OPENAI_API_BASE", base)
    os.environ.setdefault("OPENAI_BASE_URL", base)
    return OpenAI(api_key=api_key, base_url=base)


def chat(messages: list[dict[str, Any]], model: str | None = None, **kwargs: Any):
    """Chat Completions via MiniMax OpenAI-compatible API.

    Note: temperature/top_p may be ignored by MiniMax; prefer reasoning_effort.
    """
    client = make_client()
    model = model or os.environ.get("MINIMAX_CHAT_MODEL") or os.environ.get("CHAT_MODEL") or DEFAULT_MODEL
    params = {
        "model": model,
        "messages": messages,
        "reasoning_effort": kwargs.pop("reasoning_effort", "high"),
    }
    params.update(kwargs)
    return client.chat.completions.create(**params)


def smoke_chat(prompt: str = "Reply with exactly: pong") -> str:
    """Minimal connectivity check; returns assistant text (may be empty on failure)."""
    resp = chat([{"role": "user", "content": prompt}], reasoning_effort="low")
    choice = resp.choices[0].message
    content = getattr(choice, "content", None) or ""
    return str(content).strip()
