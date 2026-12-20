# free-llm-router

**100% Free OpenAI-compatible LLM API router — zero API keys required to start, automatic `429` failover across official 2026 free tiers, and zero Python dependencies.**

<p align="left">
  <a href="https://github.com/hexaforge-ai/free-llm-router/actions"><img src="https://img.shields.io/github/actions/workflow/status/hexaforge-ai/free-llm-router/ci.yml?branch=main&label=CI" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/dependencies-0-brightgreen.svg" alt="Zero Dependencies">
  <a href="https://buymeacoffee.com/hexaforge"><img src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-FFDD00?logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee"></a>
</p>

Run one command and get a local drop-in OpenAI endpoint (`http://127.0.0.1:8787/v1`) plus a dark **Playground & Provider Status Web UI** — with **no signup, no credit card, and no `pip install` needed** to start.

---

## Why This Exists

- **Works in 10 seconds with zero API keys:** Instant free routing across official anonymous free tiers (`Kilo Code`, `LLM7.io`, `OVHcloud AI Endpoints`) and local `Ollama`.
- **Automatic `429` / `5xx` Failover:** When one free provider hits a rate limit, `free-llm-router` automatically places it in cooldown and routes the request to the next healthy free tier.
- **Scale Up With Optional Free Keys (No Credit Card):** Drop in optional free keys for `Google Gemini AI Studio`, `Groq Cloud`, `OpenRouter (:free)`, `Mistral Free Mode`, or `Cloudflare Workers AI` in `.env` — they are automatically prioritized ahead of anonymous endpoints.
- **Up-to-Date 2026 Reality:** Explicitly warns about retired/card-required providers (e.g., GitHub Models retired; Cerebras moved to a card-required trial).
- **Zero Dependencies & Private:** Pure Python 3.10+ stdlib. Runs locally on `127.0.0.1`. Zero telemetry, zero tracking, zero hardcoded keys.

---

## 30-Second Quickstart

```bash
git clone https://github.com/hexaforge-ai/free-llm-router.git
cd free-llm-router
PYTHONPATH=src python3 -m free_llm_router
```

Then open **http://127.0.0.1:8787/** for the interactive Web UI, or call the OpenAI-compatible API directly:

### Python (`openai` SDK)
```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8787/v1", api_key="free")
res = client.chat.completions.create(
    model="auto",
    messages=[{"role": "user", "content": "Give me 3 sharp productivity habits."}],
)
print(res.choices[0].message.content)
```

### `curl`
```bash
curl http://127.0.0.1:8787/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Hello!"}]}'
```

### Pin a Specific Provider
Use `<provider_id>/<model_name>` as the `model` field (e.g., `groq/openai/gpt-oss-120b`, `gemini/gemini-2.5-flash`, `kilo/kilo-auto/free`, `ollama/llama3.2`).

### Optional Docker Run
```bash
docker compose up -d
```

---

## Official 2026 Free-Tier Providers

### Tier 1 — Zero-Key / Instant Free (Enabled Out of the Box)
| Provider | Default Model | Limits | Link |
|---|---|---|---|
| **Ollama (Local)** | `llama3.2` (auto-detected) | Unlimited local, private | [ollama.com](https://ollama.com/download) |
| **Kilo Code Gateway** | `kilo-auto/free` | No key · 200 req/hr | [app.kilo.ai](https://app.kilo.ai/profile) |
| **LLM7.io** | `gpt-oss:20b` | Anonymous free · 60 RPM w/ free token | [token.llm7.io](https://token.llm7.io) |
| **OVHcloud AI Endpoints** | `gpt-oss-120b` | Anonymous · 2 RPM (EU-hosted) | [ovhcloud.com](https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/) |

### Tier 2 — Optional Free API Keys (No Credit Card, Higher Limits)
Copy `.env.example` to `.env` and fill any key you want:

| Provider | Env Variable | Default Model | Free Tier Limits | Keys |
|---|---|---|---|---|
| **Google Gemini AI Studio** | `GEMINI_API_KEY` | `gemini-2.5-flash` | 1M context, free tier* | [AI Studio](https://aistudio.google.com/app/apikey) |
| **Groq Cloud** | `GROQ_API_KEY` | `openai/gpt-oss-120b` | 30 RPM, 1,000 RPD, 200K TPD | [Groq Console](https://console.groq.com/keys) |
| **OpenRouter (`:free`)** | `OPENROUTER_API_KEY` | `openrouter/free` | 20 RPM, 50 RPD (1,000 w/ $10 credit) | [OpenRouter](https://openrouter.ai/keys) |
| **Mistral AI (Free Mode)** | `MISTRAL_API_KEY` | `mistral-small-latest` | Free Mode, strict RPS cap* | [Mistral Console](https://console.mistral.ai/api-keys) |
| **Cloudflare Workers AI** | `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` | `@cf/meta/llama-3.3-70b-instruct-fp8-fast` | 10,000 neurons/day | [Cloudflare](https://dash.cloudflare.com/profile/api-tokens) |

\* Note: Free tiers on Google AI Studio and Mistral Free Mode may use prompts to improve models unless opted out. Never send confidential secrets to public free endpoints — use local Ollama for private data.

### 2026 Warnings (Intentionally Excluded)
- **GitHub Models:** Officially retired.
- **Cerebras:** Switched from a permanent free tier to a $5 / 30-day trial requiring a payment method.

---

## Useful Commands

```bash
PYTHONPATH=src python3 -m free_llm_router --list-providers   # Print full 2026 provider table
PYTHONPATH=src python3 -m free_llm_router --check            # Check active providers without calling remote APIs
PYTHONPATH=src python3 -m free_llm_router --port 9000        # Custom port
PYTHONPATH=src python3 -m unittest discover -s tests -v      # Run unit tests
```

---

## Support the Project

`free-llm-router` is **100% free and MIT open-source forever** — no paywalls, no accounts, no strings attached.

If it saved you time or API bills, consider buying us a coffee!

<a href="https://buymeacoffee.com/hexaforge" target="_blank"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="45"></a>

---

## More Free Open-Source Tools by HexaForge

- [**invoice-chaser**](https://github.com/hexaforge-ai/invoice-chaser) — Offline PDF invoice renamer, SQLite/CSV ledger & EN/TR overdue follow-up email drafter.
- [**yt-retention-audit**](https://github.com/hexaforge-ai/yt-retention-audit) — Zero-VRAM `ffmpeg`/`ffprobe` YouTube pre-publish retention & color compliance auditor.

---

## Disclaimer & License

This project routes only to **official, publicly documented free tiers** and your local Ollama instance. It does **not** bypass authentication, rate limits, or provider Terms of Service. Always respect each provider's current free-tier terms.

Licensed under the [MIT License](LICENSE) © 2026 HexaForge.
