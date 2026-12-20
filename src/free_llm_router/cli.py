"""Command-line interface for free-llm-router."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .providers import (
    RETIRED_OR_CARD_REQUIRED_NOTES,
    build_active_providers,
    get_provider_catalog,
    is_ollama_reachable,
    load_dotenv,
)
from .router import FreeLLMRouter
from .server import DEFAULT_COFFEE_URL, create_server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="free-llm-router",
        description="100% Free OpenAI-compatible LLM API router with automatic 429 failover.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8787, help="Port to listen on (default: 8787)")
    parser.add_argument("--env-file", default=".env", help="Optional .env file to load (default: .env)")
    parser.add_argument("--cooldown", type=float, default=60.0, help="Cooldown seconds after 429/5xx (default: 60)")
    parser.add_argument("--timeout", type=float, default=30.0, help="Upstream request timeout seconds (default: 30)")
    parser.add_argument(
        "--coffee-url",
        default="",
        help=f"Support link shown in Web UI (default: BUY_ME_A_COFFEE_URL or {DEFAULT_COFFEE_URL})",
    )
    parser.add_argument("--no-ollama", action="store_true", help="Disable local Ollama auto-detection")
    parser.add_argument("--list-providers", action="store_true", help="List 2026 official free providers and exit")
    parser.add_argument("--check", action="store_true", help="Show active ready providers without calling remote APIs")
    parser.add_argument("--version", action="version", version=f"free-llm-router {__version__}")
    return parser


def _print_providers_table(coffee_url: str) -> None:
    print(f"free-llm-router v{__version__} — Official 2026 Free LLM Providers")
    print("=" * 72)
    catalog = get_provider_catalog()
    for p in catalog:
        key_hint = "No key needed" if not p.requires_key else f"Optional key: {p.env_key}"
        print(f"[{p.tier_label:8}] P{p.priority:<2}  {p.id:<10}  {p.default_model:<38}  {key_hint}")
        print(f"           Limits: {p.rate_limit_note}")
        print(f"           Keys:   {p.signup_url}")
    print("-" * 72)
    print("2026 Status Warnings (excluded from active router):")
    for item in RETIRED_OR_CARD_REQUIRED_NOTES:
        print(f"  - {item['provider']} [{item['status']}]: {item['note']}")
    print("-" * 72)
    print(f"100% Free & MIT forever. Support: {coffee_url}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    load_dotenv(args.env_file)
    coffee_url = (
        args.coffee_url.strip()
        or os.environ.get("BUY_ME_A_COFFEE_URL", "").strip()
        or DEFAULT_COFFEE_URL
    )

    if args.list_providers:
        _print_providers_table(coffee_url)
        return 0

    include_ollama = not args.no_ollama
    active = build_active_providers(include_ollama=include_ollama, probe_ollama=True)

    if args.check:
        ollama_up = is_ollama_reachable(os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"))
        print(f"Active providers: {len(active)} | Local Ollama reachable: {ollama_up}")
        for p in active:
            print(f"  READY  P{p.priority:<2}  {p.id:<10}  ({p.tier_label})  default={p.default_model}")
        print(f"Support: {coffee_url}")
        return 0

    router = FreeLLMRouter(
        active,
        cooldown_seconds=args.cooldown,
        timeout_seconds=args.timeout,
        coffee_url=coffee_url,
    )
    server = create_server(router, host=args.host, port=args.port)
    display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    print(f"free-llm-router v{__version__} listening on http://{args.host}:{args.port}")
    print(f"  Web UI:   http://{display_host}:{args.port}/")
    print(f"  API Base: http://{display_host}:{args.port}/v1")
    print(f"  Active:   {', '.join(p.id for p in active)} ({len(active)} free provider(s))")
    print(f"  Support:  {coffee_url}")
    sys.stdout.flush()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down cleanly.")
    finally:
        server.server_close()
    return 0
