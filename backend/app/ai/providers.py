"""Thin REST adapters. All ask for JSON and return raw text; grounding happens elsewhere.

No sampling parameters go to cloud providers: several current reasoning models reject them.
Model names are listed live from each provider, so none are hard-coded here.
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import quote, urlparse

import httpx

from .. import credentials
from ..errors import AppError

PROVIDERS = {
    "ollama": {"label": "Ollama (on this computer)", "cloud": False},
    "openai": {"label": "OpenAI", "cloud": True},
    "anthropic": {"label": "Anthropic", "cloud": True},
    "gemini": {"label": "Google Gemini", "cloud": True},
}
OPENAI, ANTHROPIC, GEMINI = "https://api.openai.com/v1", "https://api.anthropic.com/v1", "https://generativelanguage.googleapis.com/v1beta"
MAX_OUTPUT = 8000
transport: httpx.AsyncBaseTransport | None = None  # tests replace this


def is_loopback(url: str) -> bool:
    host = urlparse(url).hostname or ""
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host == "localhost"


def leaves_device(cfg: dict) -> bool:
    p = cfg["provider"]
    return PROVIDERS[p]["cloud"] or not is_loopback(cfg["ollama_url"])


def _headers(provider: str) -> dict:
    if provider == "ollama":
        return {}
    key = credentials.get(provider)
    if not key:
        raise AppError("ai_no_key", f"Add your {PROVIDERS[provider]['label']} API key in Settings first.", 409)
    return {
        "openai": {"Authorization": f"Bearer {key}"},
        "anthropic": {"x-api-key": key, "anthropic-version": "2023-06-01"},
        "gemini": {"x-goog-api-key": key},  # a header, so the key never lands in a URL or log
    }[provider]


async def _call(provider: str, method: str, url: str, body: dict | None = None, timeout: float = 180) -> dict:
    label = PROVIDERS[provider]["label"]
    headers = _headers(provider)
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=8), transport=transport) as h:
            r = await h.request(method, url, json=body, headers=headers)
    except httpx.TimeoutException:
        raise AppError("ai_timeout", f"{label} took too long. Try again or choose a smaller model.", 504) from None
    except httpx.HTTPError:
        hint = "Start it with `ollama serve`." if provider == "ollama" else "Check your internet connection."
        raise AppError("ai_unreachable", f"Could not reach {label}. {hint}", 503) from None
    if r.status_code == 200:
        try:
            return r.json()
        except ValueError:
            raise AppError("ai_bad_response", f"{label} returned something that is not JSON.", 502) from None
    try:
        err = r.json().get("error")
        detail = err if isinstance(err, str) else (err or {}).get("message", "")
    except Exception:
        detail = ""
    if r.status_code in (401, 403):
        raise AppError("ai_auth", f"{label} rejected the API key. Check it in Settings.", 401)
    if r.status_code == 429:
        raise AppError("ai_rate_limit", f"{label} says you have hit a rate or spending limit. {detail[:200]}".strip(), 429)
    raise AppError("ai_error", f"{label} returned an error ({r.status_code}). {detail[:300]}".strip(), 502)


async def list_models(provider: str, cfg: dict) -> list[str]:
    if provider == "ollama":
        d = await _call(provider, "GET", cfg["ollama_url"].rstrip("/") + "/api/tags", timeout=8)
        return sorted(m["name"] for m in d.get("models", []) if "embed" not in m["name"])
    if provider == "openai":
        d = await _call(provider, "GET", f"{OPENAI}/models", timeout=20)
        skip = re.compile(r"embed|whisper|tts|audio|image|dall|realtime|moderation|transcribe|babbage|davinci|sora|instruct")
        return sorted((m["id"] for m in d.get("data", []) if not skip.search(m["id"])), reverse=True)
    if provider == "anthropic":
        d = await _call(provider, "GET", f"{ANTHROPIC}/models?limit=100", timeout=20)
        return [m["id"] for m in d.get("data", [])]
    d = await _call(provider, "GET", f"{GEMINI}/models?pageSize=200", timeout=20)
    return [m["name"].removeprefix("models/") for m in d.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", []) and "embed" not in m["name"]]


async def complete(cfg: dict, system: str, messages: list[dict], schema: dict) -> str:
    p = cfg["provider"]
    model = cfg["models"].get(p)
    if not model:
        raise AppError("ai_no_model", f"No model is chosen for {PROVIDERS[p]['label']}. Pick one in Settings.", 409)
    cut = False
    if p == "ollama":
        d = await _call(p, "POST", cfg["ollama_url"].rstrip("/") + "/api/chat", {
            "model": model, "stream": False, "format": schema, "messages": [{"role": "system", "content": system}, *messages],
            "options": {"temperature": 0, "seed": 7, "num_ctx": 16384, "num_predict": 3000}}, timeout=600)
        text, cut = (d.get("message") or {}).get("content", ""), d.get("done_reason") == "length"
    elif p == "openai":
        d = await _call(p, "POST", f"{OPENAI}/chat/completions", {
            "model": model, "messages": [{"role": "system", "content": system}, *messages], "response_format": {"type": "json_object"}, "max_completion_tokens": MAX_OUTPUT})
        c = (d.get("choices") or [{}])[0]
        text, cut = (c.get("message") or {}).get("content") or "", c.get("finish_reason") == "length"
    elif p == "anthropic":
        d = await _call(p, "POST", f"{ANTHROPIC}/messages", {"model": model, "max_tokens": MAX_OUTPUT, "system": system, "messages": messages})
        text, cut = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text"), d.get("stop_reason") == "max_tokens"
    else:
        d = await _call(p, "POST", f"{GEMINI}/models/{quote(model, safe='-._')}:generateContent", {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in messages],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": MAX_OUTPUT}})
        c = (d.get("candidates") or [{}])[0]
        text = "".join(x.get("text", "") for x in (c.get("content") or {}).get("parts", []) if not x.get("thought"))
        cut = c.get("finishReason") == "MAX_TOKENS"
    if cut:
        raise AppError("ai_truncated", "The model ran out of room before finishing. Try a different model.", 502)
    if not text.strip():
        raise AppError("ai_empty", "The model returned an empty answer. Try again or choose another model.", 502)
    return text
