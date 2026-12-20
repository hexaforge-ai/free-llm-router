"""End-to-end and unit tests for free-llm-router (offline, deterministic)."""

from __future__ import annotations

import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from free_llm_router import cli
from free_llm_router.providers import (
    ProviderSpec,
    RETIRED_OR_CARD_REQUIRED_NOTES,
    build_active_providers,
    load_dotenv,
)
from free_llm_router.router import FreeLLMRouter
from free_llm_router.server import create_server


class _MockUpstreamHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))

        if self.path == "/p1/chat/completions":
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": {"message": "rate limit exceeded"}}).encode("utf-8"))
            return

        if self.path == "/p2/chat/completions":
            resp = {
                "id": "chatcmpl-mock-p2",
                "object": "chat.completion",
                "model": body.get("model", "demo-model"),
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": f"ok from p2 ({body.get('model')})"},
                        "finish_reason": "stop",
                    }
                ],
            }
            payload = json.dumps(resp).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if self.path == "/p3/chat/completions":
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": {"message": "internal failure"}}).encode("utf-8"))
            return

        self.send_response(404)
        self.end_headers()


class FreeLLMRouterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mock_server = ThreadingHTTPServer(("127.0.0.1", 0), _MockUpstreamHandler)
        cls.mock_port = cls.mock_server.server_address[1]
        cls.mock_thread = threading.Thread(target=cls.mock_server.serve_forever, daemon=True)
        cls.mock_thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.mock_server.shutdown()
        cls.mock_server.server_close()

    def _make_providers(self) -> list[ProviderSpec]:
        base = f"http://127.0.0.1:{self.mock_port}"
        return [
            ProviderSpec(
                id="p1",
                name="Mock Primary (429)",
                base_url=f"{base}/p1",
                default_model="model-1",
                models=("model-1",),
                requires_key=False,
                priority=10,
                rate_limit_note="Mock 429 provider",
                signup_url="https://example.com/p1",
            ),
            ProviderSpec(
                id="p2",
                name="Mock Fallback (200)",
                base_url=f"{base}/p2",
                default_model="demo-model",
                models=("demo-model",),
                requires_key=False,
                priority=20,
                rate_limit_note="Mock healthy provider",
                signup_url="https://example.com/p2",
            ),
            ProviderSpec(
                id="p3",
                name="Mock Broken (500)",
                base_url=f"{base}/p3",
                default_model="broken-model",
                models=("broken-model",),
                requires_key=False,
                priority=30,
                rate_limit_note="Mock 500 provider",
                signup_url="https://example.com/p3",
            ),
        ]

    def test_auto_failover_on_429_and_cooldown(self) -> None:
        now = [1000.0]
        router = FreeLLMRouter(self._make_providers(), cooldown_seconds=60.0, clock=lambda: now[0])

        status, data, headers = router.chat_completions(
            {"model": "auto", "messages": [{"role": "user", "content": "hi"}]}
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Free-LLM-Provider"], "p2")
        self.assertEqual(headers["X-Free-LLM-Failovers"], "1")
        self.assertEqual(data["x_free_llm_router"]["provider"], "p2")
        self.assertIn("ok from p2", data["choices"][0]["message"]["content"])

        stats = router.get_stats()
        p1 = next(p for p in stats["providers"] if p["id"] == "p1")
        self.assertEqual(p1["rate_limits"], 1)
        self.assertEqual(p1["status"], "cooldown")
        self.assertGreater(p1["cooldown_remaining_s"], 0)

        # Second call skips cooling p1 directly with zero extra failover.
        status2, _, headers2 = router.chat_completions(
            {"model": "auto", "messages": [{"role": "user", "content": "again"}]}
        )
        self.assertEqual(status2, 200)
        self.assertEqual(headers2["X-Free-LLM-Provider"], "p2")
        self.assertEqual(headers2["X-Free-LLM-Failovers"], "0")

    def test_explicit_provider_model_pinning(self) -> None:
        router = FreeLLMRouter(self._make_providers())
        status, data, headers = router.chat_completions(
            {"model": "p2/custom-model", "messages": [{"role": "user", "content": "pin test"}]}
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Free-LLM-Provider"], "p2")
        self.assertEqual(headers["X-Free-LLM-Model"], "custom-model")
        self.assertIn("custom-model", data["choices"][0]["message"]["content"])

    def test_all_providers_fail_returns_502_with_attempts(self) -> None:
        only_failing = [p for p in self._make_providers() if p.id in ("p1", "p3")]
        router = FreeLLMRouter(only_failing)
        status, data, _ = router.chat_completions(
            {"model": "auto", "messages": [{"role": "user", "content": "fail me"}]}
        )
        self.assertEqual(status, 502)
        self.assertEqual(data["error"]["type"], "all_free_providers_failed")
        self.assertEqual(len(data["error"]["attempts"]), 2)
        self.assertEqual(data["error"]["attempts"][0]["status"], 429)
        self.assertEqual(data["error"]["attempts"][1]["status"], 500)

    def test_http_server_endpoints_and_coffee_ui(self) -> None:
        coffee = "https://buymeacoffee.com/hexaforge"
        router = FreeLLMRouter(self._make_providers(), coffee_url=coffee)
        srv = create_server(router, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

            with opener.open(f"http://127.0.0.1:{port}/health", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                health = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health["status"], "ok")
                self.assertTrue(health["zero_key_ready"])
                self.assertEqual(health["coffee_url"], coffee)

            with opener.open(f"http://127.0.0.1:{port}/v1/models", timeout=5) as resp:
                models = json.loads(resp.read().decode("utf-8"))
                ids = [m["id"] for m in models["data"]]
                self.assertIn("auto", ids)
                self.assertIn("p2/demo-model", ids)

            with opener.open(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                html_body = resp.read().decode("utf-8")
                self.assertIn(coffee, html_body)
                self.assertIn("Buy Me a Coffee", html_body)

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/chat/completions",
                data=json.dumps({"model": "auto", "messages": [{"role": "user", "content": "hello"}]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("X-Free-LLM-Provider"), "p2")
                body = json.loads(resp.read().decode("utf-8"))
                self.assertIn("ok from p2", body["choices"][0]["message"]["content"])

            with opener.open(f"http://127.0.0.1:{port}/api/stats", timeout=5) as resp:
                stats = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(stats["total_requests"], 1)
                self.assertEqual(stats["total_successes"], 1)
                self.assertEqual(stats["total_failovers"], 1)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_zero_key_default_config_and_retired_warnings(self) -> None:
        active = build_active_providers(env={}, include_ollama=False)
        ids = {p.id for p in active}
        self.assertEqual(ids, {"kilo", "llm7", "ovh"})
        for p in active:
            self.assertEqual(p.api_key, "")
            self.assertFalse(p.requires_key)

        warned = {item["provider"] for item in RETIRED_OR_CARD_REQUIRED_NOTES}
        self.assertIn("GitHub Models", warned)
        self.assertIn("Cerebras", warned)

    def test_optional_keys_prioritized_ahead_of_zero_key(self) -> None:
        active = build_active_providers(
            env={"GEMINI_API_KEY": "dummy-test-value", "GROQ_API_KEY": "dummy-groq-value"},
            include_ollama=False,
        )
        ids = [p.id for p in active]
        self.assertEqual(ids[:2], ["gemini", "groq"])
        self.assertIn("kilo", ids)

    def test_load_dotenv_does_not_override_existing(self) -> None:
        key_existing = "FLR_TEST_EXISTING_VAR"
        key_new = "FLR_TEST_NEW_VAR"
        os.environ[key_existing] = "keep-me"
        os.environ.pop(key_new, None)
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                env_file = Path(tmpdir) / ".env"
                env_file.write_text(
                    f'# comment\n{key_existing}=override\n{key_new}="loaded-value"\n',
                    encoding="utf-8",
                )
                count = load_dotenv(env_file)
                self.assertEqual(count, 1)
                self.assertEqual(os.environ[key_existing], "keep-me")
                self.assertEqual(os.environ[key_new], "loaded-value")
        finally:
            os.environ.pop(key_existing, None)
            os.environ.pop(key_new, None)

    def test_cli_list_providers(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["--list-providers"])
        out = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("kilo", out)
        self.assertIn("gemini", out)
        self.assertIn("GitHub Models", out)
        self.assertIn("buymeacoffee.com/hexaforge", out)


if __name__ == "__main__":
    unittest.main()
