from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

from backend.app.core.config import get_settings
from backend.app.monitoring.metrics import metrics_tracker

OperatingMode = Literal["CLOUD", "LOCAL", "HYBRID"]
ComplexityLevel = Literal["low", "medium", "high"]


@dataclass
class ModelRequest:
    prompt: str
    system_prompt: str = "You are SYNAPSE v1.0, a precise, security-conscious universal intelligence."
    operating_mode: OperatingMode | None = None
    preferred_provider: str | None = None
    preferred_model: str | None = None
    complexity: ComplexityLevel = "medium"
    privacy_sensitive: bool = False
    internet_available: bool = True
    temperature: float = 0.2
    max_tokens: int = 1200


@dataclass
class ModelResponse:
    text: str
    provider: str
    model_name: str
    latency_ms: float
    token_usage: dict[str, int] = field(default_factory=lambda: {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
    is_local: bool = False
    fallback_used: bool = False
    routing_reason: str = ""


class ModelRouter:
    """Routes AI inference across Gemini, OpenAI, Anthropic, and local Ollama."""

    def __init__(self) -> None:
        self._runtime_mode: OperatingMode | None = None

    def set_operating_mode(self, mode: OperatingMode) -> None:
        self._runtime_mode = mode

    def get_operating_mode(self) -> OperatingMode:
        return self._runtime_mode or get_settings().synapse_operating_mode

    async def probe_ollama(self) -> tuple[bool, list[str]]:
        settings = get_settings()
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                resp = await client.get(f"{settings.ollama_base_url}/api/tags")
                if resp.status_code == 200:
                    models = [m["name"] for m in resp.json().get("models", []) if "name" in m]
                    return True, models
        except Exception:
            pass
        return False, []

    def available_cloud_providers(self) -> list[str]:
        settings = get_settings()
        providers: list[str] = []
        if settings.gemini_api_key:
            providers.append("gemini")
        if settings.openai_api_key:
            providers.append("openai")
        if settings.anthropic_api_key:
            providers.append("anthropic")
        return providers

    async def select_route(self, req: ModelRequest) -> tuple[list[tuple[str, str]], str]:
        """Compute ordered candidate [(provider, model_name), ...] and routing rationale."""
        settings = get_settings()
        mode = req.operating_mode or self.get_operating_mode()
        cloud_providers = self.available_cloud_providers()
        ollama_up, ollama_models = await self.probe_ollama()
        ollama_model = (
            req.preferred_model
            if (req.preferred_provider == "ollama" and req.preferred_model)
            else (settings.ollama_default_model if settings.ollama_default_model in ollama_models or not ollama_models else ollama_models[0])
        )

        cloud_model_map = {
            "gemini": settings.gemini_default_model,
            "openai": settings.openai_default_model,
            "anthropic": settings.anthropic_default_model,
        }

        if req.preferred_provider and req.preferred_provider != "auto":
            prov = req.preferred_provider.lower()
            model = req.preferred_model or (ollama_model if prov == "ollama" else cloud_model_map.get(prov, ""))
            if prov == "ollama":
                candidates = [("ollama", model)]
                if mode == "HYBRID" and req.internet_available:
                    candidates.extend((p, cloud_model_map[p]) for p in cloud_providers)
                return candidates, f"Explicit preference for local Ollama ({model})"
            if prov in cloud_providers and req.internet_available:
                candidates = [(prov, model)]
                if mode == "HYBRID" and ollama_up:
                    candidates.append(("ollama", ollama_model))
                return candidates, f"Explicit preference for cloud {prov} ({model})"

        if mode == "LOCAL":
            return [("ollama", ollama_model)], "LOCAL mode enforced: routing strictly to local Ollama"

        if mode == "CLOUD":
            if not req.internet_available:
                raise RuntimeError("CLOUD mode selected but internet connectivity is unavailable")
            if not cloud_providers:
                raise RuntimeError("CLOUD mode selected but no cloud API keys (GEMINI/OPENAI/ANTHROPIC) are configured")
            return [(p, cloud_model_map[p]) for p in cloud_providers], "CLOUD mode enforced: routing to configured cloud providers"

        # HYBRID mode routing logic
        candidates: list[tuple[str, str]] = []
        if req.privacy_sensitive:
            if ollama_up:
                candidates.append(("ollama", ollama_model))
            if not ollama_up and req.internet_available:
                candidates.extend((p, cloud_model_map[p]) for p in cloud_providers)
            return candidates or [("ollama", ollama_model)], "HYBRID privacy-sensitive routing: prioritizing local Ollama"

        if not req.internet_available:
            return [("ollama", ollama_model)], "HYBRID offline fallback: routing to local Ollama"

        if req.complexity == "high" and cloud_providers:
            candidates.extend((p, cloud_model_map[p]) for p in cloud_providers)
            if ollama_up:
                candidates.append(("ollama", ollama_model))
            return candidates, "HYBRID high-complexity routing: cloud primary with local Ollama fallback"

        if ollama_up:
            candidates.append(("ollama", ollama_model))
        candidates.extend((p, cloud_model_map[p]) for p in cloud_providers)
        if not candidates:
            candidates.append(("ollama", ollama_model))
        return candidates, "HYBRID balanced routing: low-latency local Ollama first, cloud fallback"

    async def generate(self, req: ModelRequest) -> ModelResponse:
        candidates, reason = await self.select_route(req)
        errors: list[str] = []

        for idx, (provider, model_name) in enumerate(candidates):
            t0 = time.perf_counter()
            try:
                if provider == "ollama":
                    text, usage = await self._call_ollama(model_name, req)
                    is_local = True
                elif provider == "gemini":
                    text, usage = await self._call_gemini(model_name, req)
                    is_local = False
                elif provider == "openai":
                    text, usage = await self._call_openai(model_name, req)
                    is_local = False
                elif provider == "anthropic":
                    text, usage = await self._call_anthropic(model_name, req)
                    is_local = False
                else:
                    raise ValueError(f"Unsupported provider: {provider}")

                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                metrics_tracker.record_model_inference(provider, model_name, latency_ms)
                return ModelResponse(
                    text=text,
                    provider=provider,
                    model_name=model_name,
                    latency_ms=latency_ms,
                    token_usage=usage,
                    is_local=is_local,
                    fallback_used=idx > 0,
                    routing_reason=reason,
                )
            except Exception as exc:
                errors.append(f"{provider}/{model_name}: {exc}")

        raise RuntimeError(f"All routed model providers failed ({reason}): {'; '.join(errors)}")

    async def _call_ollama(self, model: str, req: ModelRequest) -> tuple[str, dict[str, int]]:
        settings = get_settings()
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": req.system_prompt},
                {"role": "user", "content": req.prompt},
            ],
            "stream": False,
            "options": {"temperature": req.temperature, "num_predict": req.max_tokens},
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(f"{settings.ollama_base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
            msg = data.get("message", {}).get("content", "").strip()
            p_tok = int(data.get("prompt_eval_count", 0))
            c_tok = int(data.get("eval_count", 0))
            return msg, {"prompt_tokens": p_tok, "completion_tokens": c_tok, "total_tokens": p_tok + c_tok}

    async def _call_gemini(self, model: str, req: ModelRequest) -> tuple[str, dict[str, int]]:
        from google import genai
        from google.genai import types

        settings = get_settings()
        client = genai.Client(api_key=settings.gemini_api_key)
        response = await client.aio.models.generate_content(
            model=model,
            contents=req.prompt,
            config=types.GenerateContentConfig(
                system_instruction=req.system_prompt,
                temperature=req.temperature,
                max_output_tokens=req.max_tokens,
            ),
        )
        text = (response.text or "").strip()
        meta = getattr(response, "usage_metadata", None)
        p_tok = int(getattr(meta, "prompt_token_count", 0) or 0)
        c_tok = int(getattr(meta, "candidates_token_count", 0) or 0)
        return text, {"prompt_tokens": p_tok, "completion_tokens": c_tok, "total_tokens": p_tok + c_tok}

    async def _call_openai(self, model: str, req: ModelRequest) -> tuple[str, dict[str, int]]:
        from openai import AsyncOpenAI

        settings = get_settings()
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        resp = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": req.system_prompt},
                {"role": "user", "content": req.prompt},
            ],
            temperature=req.temperature,
            max_tokens=req.max_tokens,
        )
        text = (resp.choices[0].message.content or "").strip()
        usage = resp.usage
        p_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
        c_tok = int(getattr(usage, "completion_tokens", 0) or 0)
        return text, {"prompt_tokens": p_tok, "completion_tokens": c_tok, "total_tokens": p_tok + c_tok}

    async def _call_anthropic(self, model: str, req: ModelRequest) -> tuple[str, dict[str, int]]:
        from anthropic import AsyncAnthropic

        settings = get_settings()
        client = AsyncAnthropic(api_key=settings.anthropic_api_key)
        resp = await client.messages.create(
            model=model,
            system=req.system_prompt,
            max_tokens=req.max_tokens,
            temperature=req.temperature,
            messages=[{"role": "user", "content": req.prompt}],
        )
        text = "".join(block.text for block in resp.content if getattr(block, "type", "") == "text").strip()
        usage = resp.usage
        p_tok = int(getattr(usage, "input_tokens", 0) or 0)
        c_tok = int(getattr(usage, "output_tokens", 0) or 0)
        return text, {"prompt_tokens": p_tok, "completion_tokens": c_tok, "total_tokens": p_tok + c_tok}


model_router = ModelRouter()
