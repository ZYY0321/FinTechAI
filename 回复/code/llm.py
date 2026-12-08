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
        "default_model": "claude-sonnet-5/anthropic_L/sfa",
    },
    "gpt": {
        "key": ENV.get("TOKENHUB_KEY_GPT", ""),
        "default_model": "gpt-4.1/azure_L/qwb",
    },
}


def chat(
    messages: list[dict],
    *,
    channel: str = "gpt",
    model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 2048,
    retries: int = 4,
) -> str:
    ch = CHANNELS[channel]
    key = ch["key"]
    if not key:
        raise RuntimeError(f"missing key for channel={channel}")
    model = model or ch["default_model"]
    body = json.dumps(
        {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
    ).encode()
    last_err: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(
            BASE + "/v1/chat/completions",
            data=body,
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
            last_err = e
            detail = e.read().decode("utf-8", "replace")
            time.sleep(1.5 * (attempt + 1))
            last_err = RuntimeError(f"HTTP {e.code}: {detail[:500]}")
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"chat failed channel={channel} model={model}: {last_err}")
