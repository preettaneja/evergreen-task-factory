"""Provider-agnostic LLM layer: live providers, deterministic replay, and recording.

* ``replay``    serves committed cassettes, so a judge needs no API key and gets identical output.
* ``anthropic`` / ``openai`` call live endpoints over plain HTTPS (stdlib only, no SDK).
* ``--record``  wraps any live provider and writes each response to a cassette.
* A budget guard caps calls and tokens so a runaway repair loop cannot burn the event quota.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


class LLMError(RuntimeError):
    pass


class BudgetExceeded(LLMError):
    pass


@dataclass
class LLMRequest:
    key: str  # cassette key, e.g. "propose" or "generate/click-duration-type"
    system: str
    user: str
    max_tokens: int = 8000

    @property
    def digest(self) -> str:
        return hashlib.sha256((self.system + "\n\x00\n" + self.user).encode()).hexdigest()


@dataclass
class LLMResponse:
    text: str
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    replayed: bool = False
    prompt_digest: str = ""


@dataclass
class Budget:
    max_calls: int = 40
    max_tokens: int = 400_000
    calls: int = 0
    tokens: int = 0
    log: list[dict] = field(default_factory=list)

    def charge(self, resp: LLMResponse, key: str) -> None:
        self.calls += 1
        self.tokens += resp.input_tokens + resp.output_tokens
        self.log.append({"key": key, "provider": resp.provider, "model": resp.model,
                         "in": resp.input_tokens, "out": resp.output_tokens,
                         "replayed": resp.replayed})
        if not resp.replayed and (self.calls > self.max_calls or self.tokens > self.max_tokens):
            raise BudgetExceeded(f"LLM budget exceeded: {self.calls} calls, {self.tokens} tokens")


class Provider:
    name = "base"
    model = ""

    def complete(self, req: LLMRequest) -> LLMResponse:  # pragma: no cover - interface
        raise NotImplementedError


def _post_json(url: str, headers: dict, body: dict, retries: int = 4) -> dict:
    data = json.dumps(body).encode()
    for attempt in range(retries):
        request = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=180) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as err:
            if err.code in (429, 500, 502, 503, 529) and attempt < retries - 1:
                time.sleep(2 ** attempt * 2)
                continue
            raise LLMError(f"HTTP {err.code} from {url}: {err.read()[:300]!r}") from err
        except urllib.error.URLError as err:
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise LLMError(f"network error calling {url}: {err}") from err
    raise LLMError("unreachable")


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, model: str):
        self.model = model
        self.key = os.environ.get("ANTHROPIC_API_KEY")
        if not self.key:
            raise LLMError("ANTHROPIC_API_KEY is not set")
        self.url = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com") + "/v1/messages"

    def complete(self, req: LLMRequest) -> LLMResponse:
        body = {"model": self.model, "max_tokens": req.max_tokens, "system": req.system,
                "messages": [{"role": "user", "content": req.user}]}
        headers = {"content-type": "application/json", "x-api-key": self.key,
                   "anthropic-version": "2023-06-01"}
        out = _post_json(self.url, headers, body)
        text = "".join(b.get("text", "") for b in out.get("content", []) if b.get("type") == "text")
        usage = out.get("usage", {})
        return LLMResponse(text, self.model, self.name, usage.get("input_tokens", 0),
                           usage.get("output_tokens", 0), prompt_digest=req.digest)


class OpenAIProvider(Provider):
    """Any OpenAI-compatible chat endpoint (OpenAI, Gemini compat layer, OpenRouter, vLLM...)."""

    name = "openai"

    def __init__(self, model: str):
        self.model = model
        self.key = os.environ.get("OPENAI_API_KEY")
        if not self.key:
            raise LLMError("OPENAI_API_KEY is not set")
        base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        self.url = base.rstrip("/") + "/chat/completions"

    def complete(self, req: LLMRequest) -> LLMResponse:
        body = {"model": self.model, "max_tokens": req.max_tokens,
                "messages": [{"role": "system", "content": req.system},
                             {"role": "user", "content": req.user}]}
        headers = {"content-type": "application/json", "authorization": f"Bearer {self.key}"}
        out = _post_json(self.url, headers, body)
        text = out["choices"][0]["message"]["content"] or ""
        usage = out.get("usage", {})
        return LLMResponse(text, self.model, self.name, usage.get("prompt_tokens", 0),
                           usage.get("completion_tokens", 0), prompt_digest=req.digest)


class ReplayProvider(Provider):
    name = "replay"

    def __init__(self, cassette_dir: Path):
        self.dir = cassette_dir
        self.model = "cassette"

    def path(self, key: str) -> Path:
        return self.dir / f"{key}.txt"

    def complete(self, req: LLMRequest) -> LLMResponse:
        path = self.path(req.key)
        if not path.exists():
            raise LLMError(f"no cassette for {req.key!r} at {path}; run with a live provider and --record")
        text = path.read_text()
        meta = {ln[2:].split(":", 1)[0].strip(): ln.split(":", 1)[1].strip()
                for ln in text.splitlines() if ln.startswith("#!") and ":" in ln}
        return LLMResponse(text, meta.get("model", "cassette"), self.name, replayed=True,
                           prompt_digest=meta.get("prompt_sha256", ""))


class RecordingProvider(Provider):
    def __init__(self, inner: Provider, cassette_dir: Path):
        self.inner, self.dir = inner, cassette_dir
        self.name, self.model = inner.name, inner.model

    def complete(self, req: LLMRequest) -> LLMResponse:
        resp = self.inner.complete(req)
        path = self.dir / f"{req.key}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        header = (f"#!model: {resp.model}\n#!provider: {resp.provider}\n"
                  f"#!prompt_sha256: {req.digest}\n"
                  f"#!recorded_at: {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n")
        path.write_text(header + resp.text.strip("\n") + "\n")
        return resp


def make_provider(name: str, model: str, cassette_dir: Path, record: bool = False) -> Provider:
    if name == "replay":
        return ReplayProvider(cassette_dir)
    inner: Provider
    if name == "anthropic":
        inner = AnthropicProvider(model)
    elif name == "openai":
        inner = OpenAIProvider(model)
    else:
        raise LLMError(f"unknown provider {name!r}")
    return RecordingProvider(inner, cassette_dir) if record else inner
