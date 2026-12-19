"""One client for every free model API (all speak the OpenAI chat format), with a disk cache.

A model is named "<provider>:<model>", e.g. "groq:openai/gpt-oss-120b" or "gemini:gemini-flash-latest".
Every call is cached by (provider, model, messages, params), so re-running a report never spends
quota twice. There is no silent fallback: when a provider's daily quota runs out, complete()
raises QuotaExhausted, and only a backup named in config/system.yaml may answer instead. The
reply records which provider served it, so every trace and run file shows the switch.
"""

import hashlib
import json
import os
import time
from dataclasses import asdict, dataclass

import yaml
from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, RateLimitError

from llm_evals.config import ROOT

CACHE = ROOT / "storage" / "llm_cache"
MODEL_DEFAULTS = yaml.safe_load((ROOT / "config" / "models.yaml").read_text()) or {}

PROVIDERS = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "cloudflare": ("https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1", "CLOUDFLARE_API_TOKEN"),
    "ollama": ("http://localhost:11434/v1", None),
}


class QuotaExhausted(RuntimeError):
    """The provider's daily quota is used up: waiting minutes will not help."""


@dataclass
class Reply:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_s: float
    cached: bool
    served_by: str = ""  # "<provider>:<model>" that produced this reply

    def to_dict(self) -> dict:
        return asdict(self)


def split_name(name: str) -> tuple[str, str]:
    provider, _, model = name.partition(":")
    if provider not in PROVIDERS or not model:
        raise ValueError(f"model must look like '<provider>:<model>' with provider in {list(PROVIDERS)}")
    return provider, model


def _client(provider: str) -> OpenAI:
    base, key_name = PROVIDERS[provider]
    base = base.format(account=os.getenv("CLOUDFLARE_ACCOUNT_ID", ""))
    key = os.getenv(key_name) if key_name else "ollama"
    if not key:
        raise RuntimeError(f"{key_name} is not set in .env")
    return OpenAI(base_url=base, api_key=key, max_retries=0, timeout=180)


def cache_key(name: str, messages: list[dict], params: dict) -> str:
    blob = json.dumps({"model": name, "messages": messages, "params": params}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def lookup(name: str, messages: list[dict], temperature: float = 0.0, max_tokens: int = 600, extra=None):
    """The cached reply for exactly this call, or None. Never calls the API."""
    extra = {**MODEL_DEFAULTS.get(name, {}), **(extra or {})}
    params = {"temperature": temperature, "max_tokens": max_tokens, **extra}
    path = CACHE / (key := cache_key(name, messages, params))[:2] / f"{key}.json"
    if path.exists():
        return Reply(**{"served_by": name, **json.loads(path.read_text()), "cached": True})
    return None


def complete(
    name: str,
    messages: list[dict],
    temperature: float = 0.0,
    max_tokens: int = 600,
    extra: dict | None = None,
    use_cache: bool = True,
    max_attempts: int = 6,
    timeout: float | None = None,
) -> Reply:
    extra = {**MODEL_DEFAULTS.get(name, {}), **(extra or {})}
    params = {"temperature": temperature, "max_tokens": max_tokens, **extra}
    key = cache_key(name, messages, params)
    path = CACHE / key[:2] / f"{key}.json"
    if use_cache and path.exists():
        return Reply(**{"served_by": name, **json.loads(path.read_text()), "cached": True})
    if os.getenv("EVALS_REPLAY_ONLY"):
        raise RuntimeError(f"replay mode: no cached answer for {name} (key {key[:12]})")
    provider, model = split_name(name)
    client = _client(provider)
    if timeout:
        client = client.with_options(timeout=timeout)
    for attempt in range(max_attempts):
        start = time.perf_counter()
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                extra_body=extra or None,
            )
            break
        except (APITimeoutError, APIConnectionError) as err:  # free tiers are sometimes very slow
            if attempt == max_attempts - 1:
                raise RuntimeError(f"{name}: no reply after {max_attempts} attempts") from err
            time.sleep(min(2**attempt, 60))
            continue
        except (RateLimitError, APIStatusError) as err:
            status = getattr(err, "status_code", None)
            if status not in (429, 500, 502, 503) or attempt == max_attempts - 1:
                raise
            headers = err.response.headers
            retry_after = float(headers.get("retry-after", 0) or 0)
            if status == 429 and (retry_after > 300 or headers.get("x-ratelimit-remaining-requests") == "0"):
                raise QuotaExhausted(f"{name}: daily quota used up (retry in {retry_after:.0f} s)") from err
            time.sleep(min(max(retry_after, 2**attempt), 90))
    usage = resp.usage
    reply = Reply(
        text=(resp.choices[0].message.content or "").strip(),
        model=resp.model or model,
        prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
        completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
        latency_s=round(time.perf_counter() - start, 3),
        cached=False,
        served_by=name,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reply.to_dict()))
    return reply
