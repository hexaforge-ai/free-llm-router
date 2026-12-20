"""Official 2026 free-tier LLM provider registry and pure-stdlib .env loader."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import socket
from typing import Mapping


@dataclass(frozen=True)
class ProviderSpec:
    """Configuration for a single OpenAI-compatible free LLM provider."""

    id: str
    name: str
    base_url: str
    default_model: str
    models: tuple[str, ...]
    env_key: str = ""
    requires_key: bool = False
    priority: int = 50
    rate_limit_note: str = ""
    signup_url: str = ""
    extra_headers: dict[str, str] = field(default_factory=dict)
    is_local: bool = False
    api_key: str = ""

    @property
    def tier_label(self) -> str:
        if self.is_local:
            return "local"
        return "free-key" if self.requires_key else "zero-key"


RETIRED_OR_CARD_REQUIRED_NOTES: tuple[dict[str, str], ...] = (
    {
        "provider": "GitHub Models",
        "status": "retired",
        "note": "Officially retired — intentionally excluded from active free endpoints.",
    },
    {
        "provider": "Cerebras",
        "status": "card-required",
        "note": "Switched from permanent free tier to a $5 / 30-day trial requiring a payment method.",
    },
)


def _make_base_catalog(env: Mapping[str, str]) -> list[ProviderSpec]:
    ollama_url = env.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").strip() or "http://127.0.0.1:11434/v1"
    ollama_model = env.get("OLLAMA_MODEL", "llama3.2").strip() or "llama3.2"
    cf_account = env.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    cf_url = (
        f"https://api.cloudflare.com/client/v4/accounts/{cf_account}/ai/v1"
        if cf_account
        else "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1"
    )

    return [
        # Tier A — Local & Zero-Key / Instant Free (no signup or API key required)
        ProviderSpec(
            id="ollama",
            name="Ollama (Local)",
            base_url=ollama_url,
            default_model=ollama_model,
            models=(ollama_model, "qwen2.5:7b", "mistral"),
            requires_key=False,
            priority=10,
            rate_limit_note="Unlimited local inference · zero API key · private",
            signup_url="https://ollama.com/download",
            is_local=True,
        ),
        ProviderSpec(
            id="kilo",
            name="Kilo Code Gateway",
            base_url="https://api.kilo.ai/api/gateway",
            default_model="kilo-auto/free",
            models=(
                "kilo-auto/free",
                "nvidia/nemotron-3-ultra-550b-a55b:free",
                "cohere/north-mini-code:free",
                "nvidia/nemotron-3.5-lightning:free",
            ),
            requires_key=False,
            priority=20,
            rate_limit_note="No key required · 200 req/hr",
            signup_url="https://app.kilo.ai/profile",
        ),
        ProviderSpec(
            id="llm7",
            name="LLM7.io",
            base_url="https://api.llm7.io/v1",
            default_model="gpt-oss:20b",
            models=(
                "gpt-oss:20b",
                "mistral-Nemo-Instruct-2407",
                "codestral-latest",
            ),
            env_key="LLM7_API_KEY",
            requires_key=False,
            priority=30,
            rate_limit_note="Anonymous free or free token · 60 RPM, 250 req/hr w/ free token",
            signup_url="https://token.llm7.io",
        ),
        ProviderSpec(
            id="ovh",
            name="OVHcloud AI Endpoints",
            base_url="https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
            default_model="gpt-oss-120b",
            models=(
                "gpt-oss-120b",
                "gpt-oss-20b",
                "Meta-Llama-3_3-70B-Instruct",
                "Qwen3.5-397B-A17B",
            ),
            requires_key=False,
            priority=40,
            rate_limit_note="No key required · 2 RPM anonymous (EU-hosted)",
            signup_url="https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/",
        ),
        # Tier B — Optional Free-Tier API Keys (no credit card, higher limits)
        ProviderSpec(
            id="gemini",
            name="Google Gemini AI Studio",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            default_model="gemini-2.5-flash",
            models=(
                "gemini-2.5-flash",
                "gemini-2.5-flash-lite",
            ),
            env_key="GEMINI_API_KEY",
            requires_key=True,
            priority=12,
            rate_limit_note="Free tier (no CC) · 1M context (prompts may improve products)",
            signup_url="https://aistudio.google.com/app/apikey",
        ),
        ProviderSpec(
            id="groq",
            name="Groq Cloud",
            base_url="https://api.groq.com/openai/v1",
            default_model="openai/gpt-oss-120b",
            models=(
                "openai/gpt-oss-120b",
                "openai/gpt-oss-20b",
                "qwen/qwen3.8-27b",
            ),
            env_key="GROQ_API_KEY",
            requires_key=True,
            priority=14,
            rate_limit_note="Free tier (no CC) · 30 RPM, 1,000 RPD, 200K TPD",
            signup_url="https://console.groq.com/keys",
        ),
        ProviderSpec(
            id="openrouter",
            name="OpenRouter (:free)",
            base_url="https://openrouter.ai/api/v1",
            default_model="openrouter/free",
            models=(
                "openrouter/free",
                "google/gemma-4-26b-a4b-it:free",
                "cohere/north-mini-code:free",
                "nvidia/nemotron-3-ultra-550b-a55b:free",
            ),
            env_key="OPENROUTER_API_KEY",
            requires_key=True,
            priority=16,
            rate_limit_note="Free :free models · 20 RPM, 50 RPD (1,000 RPD w/ $10 credit)",
            signup_url="https://openrouter.ai/keys",
            extra_headers={
                "HTTP-Referer": "https://github.com/hexaforge-ai/free-llm-router",
                "X-Title": "free-llm-router",
            },
        ),
        ProviderSpec(
            id="mistral",
            name="Mistral AI (Free Mode)",
            base_url="https://api.mistral.ai/v1",
            default_model="mistral-small-latest",
            models=("mistral-small-latest",),
            env_key="MISTRAL_API_KEY",
            requires_key=True,
            priority=18,
            rate_limit_note="Free Mode (no CC) · strict RPS cap",
            signup_url="https://console.mistral.ai/api-keys",
        ),
        ProviderSpec(
            id="cloudflare",
            name="Cloudflare Workers AI",
            base_url=cf_url,
            default_model="@cf/meta/llama-3.3-70b-instruct-fp8-fast",
            models=(
                "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
                "@cf/openai/gpt-oss-120b",
                "@cf/deepseek-ai/deepseek-r1-distill-qwen-32b",
            ),
            env_key="CLOUDFLARE_API_TOKEN",
            requires_key=True,
            priority=19,
            rate_limit_note="Free tier (no CC) · 10,000 neurons/day (requires ACCOUNT_ID)",
            signup_url="https://dash.cloudflare.com/profile/api-tokens",
        ),
    ]


def load_dotenv(path: str | Path) -> int:
    """Parse a simple .env file into os.environ without overwriting existing keys.

    Returns the number of newly loaded variables.
    """
    env_path = Path(path)
    if not env_path.is_file():
        return 0
    loaded = 0
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key not in os.environ:
            os.environ[key] = value
            loaded += 1
    return loaded


def is_ollama_reachable(base_url: str = "http://127.0.0.1:11434/v1", timeout: float = 0.25) -> bool:
    """Fast TCP probe to see if a local Ollama server is listening."""
    try:
        from urllib.parse import urlparse

        parsed = urlparse(base_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def get_provider_catalog(env: Mapping[str, str] | None = None) -> list[ProviderSpec]:
    """Return the full catalog of supported 2026 official free providers."""
    source = env if env is not None else os.environ
    return sorted(_make_base_catalog(source), key=lambda p: (p.priority, p.id))


def build_active_providers(
    env: Mapping[str, str] | None = None,
    include_ollama: bool = True,
    probe_ollama: bool = True,
) -> list[ProviderSpec]:
    """Build the ordered list of active free providers from environment variables.

    Zero-key providers are always active so the router works out of the box with no API keys.
    Optional free-key providers are enabled automatically when their env var is populated.
    """
    source = env if env is not None else os.environ
    active: list[ProviderSpec] = []

    for spec in _make_base_catalog(source):
        if spec.is_local:
            if not include_ollama:
                continue
            if probe_ollama and not is_ollama_reachable(spec.base_url):
                continue
            active.append(spec)
            continue

        if spec.id == "cloudflare":
            token = source.get("CLOUDFLARE_API_TOKEN", "").strip()
            account_id = source.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
            if not (token and account_id):
                continue
            active.append(
                ProviderSpec(
                    **{
                        **spec.__dict__,
                        "api_key": token,
                    }
                )
            )
            continue

        token = source.get(spec.env_key, "").strip() if spec.env_key else ""
        if spec.requires_key and not token:
            continue

        active.append(
            ProviderSpec(
                **{
                    **spec.__dict__,
                    "api_key": token,
                }
            )
        )

    return sorted(active, key=lambda p: (p.priority, p.id))
