"""Thread-safe OpenAI-compatible router with automatic HTTP 429/5xx cooldown failover."""

from __future__ import annotations

from dataclasses import dataclass
import json
import threading
import time
from typing import Any, Callable
import urllib.error
import urllib.request

from . import __version__
from .providers import ProviderSpec

HttpPostFn = Callable[[str, dict[str, str], dict[str, Any], float], tuple[int, str]]


@dataclass
class ProviderStats:
    """Mutable health and traffic counters for a single provider."""

    requests: int = 0
    successes: int = 0
    failures: int = 0
    rate_limits: int = 0
    cooldown_until: float = 0.0
    last_error: str = ""
    last_latency_ms: float = 0.0


def default_http_post(
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    timeout: float,
) -> tuple[int, str]:
    """Perform a JSON POST using Python stdlib urllib without external dependencies."""
    encoded = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url=url, data=encoded, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return int(resp.getcode() or 200), raw
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = str(exc)
        finally:
            try:
                exc.close()
            except Exception:
                pass
        return int(exc.code), err_body


class FreeLLMRouter:
    """Routes OpenAI `/v1/chat/completions` traffic across free-tier LLM providers."""

    def __init__(
        self,
        providers: list[ProviderSpec],
        *,
        cooldown_seconds: float = 60.0,
        timeout_seconds: float = 30.0,
        coffee_url: str = "https://buymeacoffee.com/hexaforge",
        http_post: HttpPostFn | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.providers: list[ProviderSpec] = sorted(providers, key=lambda p: (p.priority, p.id))
        self.cooldown_seconds = float(cooldown_seconds)
        self.timeout_seconds = float(timeout_seconds)
        self.coffee_url = coffee_url
        self._http_post: HttpPostFn = http_post or default_http_post
        self._clock: Callable[[], float] = clock or time.time
        self._lock = threading.Lock()
        self._stats: dict[str, ProviderStats] = {p.id: ProviderStats() for p in self.providers}
        self._total_requests = 0
        self._total_successes = 0
        self._total_failovers = 0
        self._by_id: dict[str, ProviderSpec] = {p.id: p for p in self.providers}

    def select_candidates(self, requested_model: str | None) -> list[tuple[ProviderSpec, str]]:
        """Return ordered `(provider, upstream_model)` candidates for a request."""
        if not self.providers:
            return []

        model_str = (requested_model or "").strip()
        if "/" in model_str:
            prefix, rest = model_str.split("/", 1)
            if prefix in self._by_id and rest:
                return [(self._by_id[prefix], rest)]

        if model_str and model_str.lower() not in ("auto", "free"):
            matched = [
                (p, model_str)
                for p in self.providers
                if model_str == p.default_model or model_str in p.models
            ]
            if matched:
                return self._sort_by_cooldown(matched)

        return self._sort_by_cooldown([(p, p.default_model) for p in self.providers])

    def _sort_by_cooldown(
        self,
        candidates: list[tuple[ProviderSpec, str]],
    ) -> list[tuple[ProviderSpec, str]]:
        now = self._clock()
        with self._lock:
            ready = [item for item in candidates if self._stats[item[0].id].cooldown_until <= now]
            if ready:
                return ready
            return sorted(candidates, key=lambda item: self._stats[item[0].id].cooldown_until)

    def _build_headers(self, provider: ProviderSpec) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": f"free-llm-router/{__version__}",
        }
        if provider.extra_headers:
            headers.update(provider.extra_headers)
        if provider.api_key:
            headers["Authorization"] = f"Bearer {provider.api_key}"
        return headers

    def chat_completions(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any], dict[str, str]]:
        """Execute a chat completion with automatic failover on 429/5xx/network errors."""
        if not isinstance(payload, dict):
            return (
                400,
                {"error": {"message": "Request body must be a JSON object.", "type": "invalid_request_error"}},
                {},
            )

        messages = payload.get("messages")
        if not isinstance(messages, list) or not messages:
            return (
                400,
                {"error": {"message": "'messages' must be a non-empty list.", "type": "invalid_request_error"}},
                {},
            )

        candidates = self.select_candidates(payload.get("model"))
        if not candidates:
            return (
                503,
                {"error": {"message": "No free LLM providers are configured.", "type": "no_providers_available"}},
                {},
            )

        with self._lock:
            self._total_requests += 1

        attempts: list[dict[str, Any]] = []
        failovers = 0

        for idx, (provider, target_model) in enumerate(candidates):
            upstream_payload = dict(payload)
            upstream_payload["model"] = target_model
            url = f"{provider.base_url.rstrip('/')}/chat/completions"
            headers = self._build_headers(provider)

            started = time.perf_counter()
            with self._lock:
                self._stats[provider.id].requests += 1

            try:
                status, raw_text = self._http_post(url, headers, upstream_payload, self.timeout_seconds)
            except Exception as exc:
                latency_ms = round((time.perf_counter() - started) * 1000.0, 1)
                err_msg = str(exc) or exc.__class__.__name__
                self._record_failure(provider.id, err_msg, latency_ms, is_rate_limit=False, cooldown=True)
                attempts.append({"provider": provider.id, "model": target_model, "status": 0, "error": err_msg[:200]})
                if idx < len(candidates) - 1:
                    failovers += 1
                continue

            latency_ms = round((time.perf_counter() - started) * 1000.0, 1)

            if status == 200:
                try:
                    data = json.loads(raw_text)
                except json.JSONDecodeError as exc:
                    err_msg = f"Invalid JSON response: {exc}"
                    self._record_failure(provider.id, err_msg, latency_ms, is_rate_limit=False, cooldown=True)
                    attempts.append({"provider": provider.id, "model": target_model, "status": status, "error": err_msg})
                    if idx < len(candidates) - 1:
                        failovers += 1
                    continue

                if not isinstance(data, dict):
                    data = {"choices": [], "raw": data}

                data["x_free_llm_router"] = {
                    "provider": provider.id,
                    "provider_name": provider.name,
                    "model": target_model,
                    "latency_ms": latency_ms,
                    "failovers": failovers,
                }
                with self._lock:
                    st = self._stats[provider.id]
                    st.successes += 1
                    st.last_latency_ms = latency_ms
                    st.last_error = ""
                    st.cooldown_until = 0.0
                    self._total_successes += 1
                    self._total_failovers += failovers

                return (
                    200,
                    data,
                    {
                        "X-Free-LLM-Provider": provider.id,
                        "X-Free-LLM-Model": target_model,
                        "X-Free-LLM-Failovers": str(failovers),
                    },
                )

            is_rate_limit = status == 429
            should_cooldown = is_rate_limit or status >= 500 or status in (401, 403, 404)
            err_preview = raw_text.strip().replace("\n", " ")[:220] or f"HTTP {status}"
            self._record_failure(
                provider.id,
                err_preview,
                latency_ms,
                is_rate_limit=is_rate_limit,
                cooldown=should_cooldown,
            )
            attempts.append(
                {
                    "provider": provider.id,
                    "model": target_model,
                    "status": status,
                    "error": err_preview,
                }
            )
            if idx < len(candidates) - 1:
                failovers += 1

        with self._lock:
            self._total_failovers += failovers

        return (
            502,
            {
                "error": {
                    "message": f"All {len(attempts)} free LLM provider attempt(s) failed.",
                    "type": "all_free_providers_failed",
                    "attempts": attempts,
                }
            },
            {},
        )

    def _record_failure(
        self,
        provider_id: str,
        error: str,
        latency_ms: float,
        *,
        is_rate_limit: bool,
        cooldown: bool,
    ) -> None:
        now = self._clock()
        with self._lock:
            st = self._stats[provider_id]
            st.failures += 1
            if is_rate_limit:
                st.rate_limits += 1
            st.last_error = error[:300]
            st.last_latency_ms = latency_ms
            if cooldown:
                st.cooldown_until = max(st.cooldown_until, now + self.cooldown_seconds)

    def list_models(self) -> dict[str, Any]:
        """Return OpenAI-compatible `/v1/models` payload."""
        now_int = int(self._clock())
        data: list[dict[str, Any]] = [
            {
                "id": "auto",
                "object": "model",
                "created": now_int,
                "owned_by": "free-llm-router",
                "description": "Automatic priority routing with 429/5xx failover across active free providers.",
            }
        ]
        for p in self.providers:
            for model in p.models:
                data.append(
                    {
                        "id": f"{p.id}/{model}",
                        "object": "model",
                        "created": now_int,
                        "owned_by": p.id,
                    }
                )
        return {"object": "list", "data": data}

    def get_stats(self) -> dict[str, Any]:
        """Return live router and provider telemetry."""
        now = self._clock()
        with self._lock:
            providers_out: list[dict[str, Any]] = []
            for p in self.providers:
                st = self._stats[p.id]
                cooldown_rem = max(0.0, round(st.cooldown_until - now, 1))
                providers_out.append(
                    {
                        "id": p.id,
                        "name": p.name,
                        "tier": p.tier_label,
                        "priority": p.priority,
                        "default_model": p.default_model,
                        "rate_limit_note": p.rate_limit_note,
                        "signup_url": p.signup_url,
                        "status": "cooldown" if cooldown_rem > 0 else "ready",
                        "cooldown_remaining_s": cooldown_rem,
                        "requests": st.requests,
                        "successes": st.successes,
                        "failures": st.failures,
                        "rate_limits": st.rate_limits,
                        "last_latency_ms": st.last_latency_ms,
                        "last_error": st.last_error,
                    }
                )

            return {
                "version": __version__,
                "active_providers": len(self.providers),
                "zero_key_ready": any(not p.requires_key for p in self.providers),
                "total_requests": self._total_requests,
                "total_successes": self._total_successes,
                "total_failovers": self._total_failovers,
                "coffee_url": self.coffee_url,
                "providers": providers_out,
            }
