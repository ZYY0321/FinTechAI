"""TokenHub OpenAI-compatible client. Keys from repo-local .env (gitignored)."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / ".env"


def load_env() -> dict[str, str]:
    env = dict(os.environ)
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


ENV = load_env()
BASE = ENV.get("TOKENHUB_URL", "https://tokenhub.sensetime.com").rstrip("/")

CHANNELS = {
    "claude55": {
        "key": ENV.get("TOKENHUB_KEY_CLAUDE55", ""),
        "default_model": "claude-opus-5-5/awsb_L/sfa",
    },
    "gpt": {
        "key": ENV.get("TOKENHUB_KEY_GPT", ""),
        "default_model": "gpt-6-astra/azure_L/qwb",
    },
    "fableo": {
        "key": ENV.get("TOKENHUB_KEY_FABLEO", ""),
        "default_model": "claude-opus-5-5/anthropic_L/sfo",
    },
    "fableg": {
        "key": ENV.get("TOKENHUB_KEY_FABLEG", ""),
        "default_model": "claude-opus-5-5/anthropic_L/sfg",
    },
    "fablen": {
        "key": ENV.get("TOKENHUB_KEY_FABLEN", ""),
        "default_model": "claude-fable-5-2/awsb_L/sfn",
    },
}


def _needs_max_completion_tokens(model: str) -> bool:
    m = model.lower()
    return any(x in m for x in ("gpt-5.6", "gpt-6-sol", "gpt-6.1", "gpt-6-luna", "o1", "o3"))


def _omit_temperature(model: str) -> bool:
    """Newer Claude Opus/Fable and some GPT-6 reject temperature=0."""
    m = model.lower()
    return any(
        x in m
        for x in (
            "opus-5-5",
            "opus-5/",
            "fable-5-2",
            "fable-5/",
            "gpt-6-sol",
            "gpt-6.1",
            "gpt-6-luna",
            "gpt-5.6-sol",
        )
    )


def chat(
    messages: list[dict],
    *,
    channel: str = "gpt",
    model: str | None = None,
    temperature: float | None = 0.0,
    max_tokens: int = 2048,
    retries: int = 4,
) -> str:
    ch = CHANNELS[channel]
    key = ch["key"]
    if not key:
        raise RuntimeError(f"missing key for channel={channel}")
    model = model or ch["default_model"]
    body: dict = {"model": model, "messages": messages}
    if temperature is not None and not _omit_temperature(model):
        body["temperature"] = temperature
    if _needs_max_completion_tokens(model):
        body["max_completion_tokens"] = max_tokens
    else:
        body["max_tokens"] = max_tokens

    payload = json.dumps(body).encode()
    last_err: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(
            BASE + "/v1/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.load(resp)
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")
            time.sleep(1.5 * (attempt + 1))
            last_err = RuntimeError(f"HTTP {e.code}: {detail[:500]}")
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"chat failed channel={channel} model={model}: {last_err}")
