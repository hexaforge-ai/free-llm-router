"""Zero-dependency HTTP server providing OpenAI-compatible API and HexaForge Web UI."""

from __future__ import annotations

import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from typing import Any
from urllib.parse import urlparse

from . import __version__
from .router import FreeLLMRouter

DEFAULT_COFFEE_URL = "https://buymeacoffee.com/hexaforge"
MAX_BODY_BYTES = 2 * 1024 * 1024  # 2 MiB


def render_dashboard_html(router: FreeLLMRouter, host: str, port: int) -> str:
    """Render the self-contained dark HexaForge Playground & Status HTML page."""
    coffee_url = html.escape(router.coffee_url, quote=True)
    display_host = "127.0.0.1" if host in ("0.0.0.0", "") else host
    base_url = html.escape(f"http://{display_host}:{port}/v1", quote=True)
    version = html.escape(__version__)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>free-llm-router — HexaForge</title>
<style>
  :root {{
    --bg: #0b0e14;
    --card: #121722;
    --border: #232b3d;
    --text: #e6edf7;
    --muted: #8b98b0;
    --accent: #38bdf8;
    --ok: #22c55e;
    --warn: #f59e0b;
    --coffee: #ffdd00;
    --coffee-text: #111318;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
  }}
  .wrap {{ max-width: 1080px; margin: 0 auto; padding: 24px 18px 48px; }}
  header {{
    display: flex; flex-wrap: wrap; gap: 16px;
    align-items: center; justify-content: space-between;
    padding-bottom: 18px; border-bottom: 1px solid var(--border);
    margin-bottom: 22px;
  }}
  .brand h1 {{ margin: 0; font-size: 1.45rem; letter-spacing: -0.02em; }}
  .brand p {{ margin: 4px 0 0; color: var(--muted); font-size: 0.92rem; }}
  .badge {{
    display: inline-block; font-size: 0.72rem; padding: 2px 8px;
    border-radius: 999px; background: #182334; color: var(--accent);
    border: 1px solid #253650; margin-left: 8px; vertical-align: middle;
  }}
  .coffee-btn {{
    display: inline-flex; align-items: center; gap: 8px;
    background: var(--coffee); color: var(--coffee-text);
    text-decoration: none; font-weight: 700; font-size: 0.9rem;
    padding: 10px 16px; border-radius: 10px;
    box-shadow: 0 4px 14px rgba(255, 221, 0, 0.18);
    transition: transform .12s ease;
  }}
  .coffee-btn:hover {{ transform: translateY(-1px); }}
  .stats-row {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 12px; margin-bottom: 20px;
  }}
  .stat {{
    background: var(--card); border: 1px solid var(--border);
    border-radius: 12px; padding: 14px 16px;
  }}
  .stat .label {{ font-size: 0.75rem; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }}
  .stat .val {{ font-size: 1.4rem; font-weight: 700; margin-top: 4px; }}
  .grid {{
    display: grid; grid-template-columns: 1.15fr 1fr; gap: 18px;
    margin-bottom: 22px;
  }}
  @media (max-width: 820px) {{ .grid {{ grid-template-columns: 1fr; }} }}
  .card {{
    background: var(--card); border: 1px solid var(--border);
    border-radius: 14px; padding: 18px;
  }}
  .card h2 {{ margin: 0 0 12px; font-size: 1.05rem; }}
  .provider-item {{
    border: 1px solid var(--border); border-radius: 10px;
    padding: 10px 12px; margin-bottom: 10px; background: #0f141e;
  }}
  .provider-top {{
    display: flex; justify-content: space-between; align-items: center; gap: 8px;
  }}
  .provider-name {{ font-weight: 600; font-size: 0.94rem; }}
  .pill {{
    font-size: 0.72rem; padding: 2px 8px; border-radius: 999px; font-weight: 600;
  }}
  .pill.ready {{ background: rgba(34,197,94,.14); color: #4ade80; border: 1px solid rgba(34,197,94,.3); }}
  .pill.cooldown {{ background: rgba(245,158,11,.14); color: #fbbf24; border: 1px solid rgba(245,158,11,.3); }}
  .pill.tier {{ background: #182334; color: #93c5fd; border: 1px solid #26364d; }}
  .provider-meta {{ font-size: 0.79rem; color: var(--muted); margin-top: 4px; }}
  .provider-meta a {{ color: var(--accent); text-decoration: none; }}
  label {{ display: block; font-size: 0.82rem; color: var(--muted); margin-bottom: 6px; }}
  select, textarea, button {{
    font: inherit; border-radius: 10px;
  }}
  select, textarea {{
    width: 100%; background: #0c1018; color: var(--text);
    border: 1px solid var(--border); padding: 10px 12px; margin-bottom: 12px;
  }}
  textarea {{ min-height: 92px; resize: vertical; }}
  button.primary {{
    background: var(--accent); color: #07131e; border: 0;
    font-weight: 700; padding: 10px 16px; cursor: pointer;
  }}
  button.primary:disabled {{ opacity: 0.6; cursor: not-allowed; }}
  .resp-box {{
    margin-top: 12px; background: #0a0e15; border: 1px solid var(--border);
    border-radius: 10px; padding: 12px; min-height: 110px;
    white-space: pre-wrap; font-size: 0.88rem;
  }}
  .resp-meta {{ font-size: 0.76rem; color: var(--muted); margin-top: 6px; }}
  pre {{
    margin: 8px 0 0; padding: 12px; background: #0a0e15;
    border: 1px solid var(--border); border-radius: 10px;
    overflow-x: auto; font-size: 0.8rem; color: #cbd5e1;
  }}
  .snippets {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
  @media (max-width: 820px) {{ .snippets {{ grid-template-columns: 1fr; }} }}
  footer {{
    margin-top: 28px; padding-top: 16px; border-top: 1px solid var(--border);
    display: flex; flex-wrap: wrap; gap: 12px;
    justify-content: space-between; align-items: center;
    font-size: 0.82rem; color: var(--muted);
  }}
  footer a {{ color: var(--accent); text-decoration: none; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <h1>free-llm-router <span class="badge">v{version}</span></h1>
      <p>100% Free OpenAI-compatible router · Zero API keys required to start · Auto 429 failover</p>
    </div>
    <a class="coffee-btn" href="{coffee_url}" target="_blank" rel="noopener noreferrer">☕ Buy Me a Coffee</a>
  </header>

  <section class="stats-row">
    <div class="stat"><div class="label">Active Free Providers</div><div class="val" id="st-providers">-</div></div>
    <div class="stat"><div class="label">Total Requests</div><div class="val" id="st-requests">-</div></div>
    <div class="stat"><div class="label">Successful Calls</div><div class="val" id="st-successes">-</div></div>
    <div class="stat"><div class="label">Auto Failovers</div><div class="val" id="st-failovers">-</div></div>
  </section>

  <section class="grid">
    <div class="card">
      <h2>Playground (OpenAI-Compatible)</h2>
      <label for="model-select">Model / Route</label>
      <select id="model-select"><option value="auto">auto (best available free tier)</option></select>
      <label for="prompt-input">Prompt</label>
      <textarea id="prompt-input" placeholder="Ask anything...">Give me 3 concise tips for keeping a side project profitable.</textarea>
      <button class="primary" id="send-btn" onclick="sendPrompt()">Send Request</button>
      <div class="resp-box" id="resp-box">Response will appear here...</div>
      <div class="resp-meta" id="resp-meta"></div>
    </div>

    <div class="card">
      <h2>Active Free Providers</h2>
      <div id="provider-list">Loading providers...</div>
    </div>
  </section>

  <section class="card">
    <h2>Plug Into Any Tool (Base URL: <code>{base_url}</code>)</h2>
    <div class="snippets">
      <div>
        <label>curl</label>
        <pre>curl {base_url}/chat/completions \\
  -H "Content-Type: application/json" \\
  -d '{{"model":"auto","messages":[{{"role":"user","content":"Hello!"}}]}}'</pre>
      </div>
      <div>
        <label>Python (openai SDK)</label>
        <pre>from openai import OpenAI

client = OpenAI(base_url="{base_url}", api_key="free")
res = client.chat.completions.create(
    model="auto",
    messages=[{{"role": "user", "content": "Hello!"}}],
)
print(res.choices[0].message.content)</pre>
      </div>
    </div>
  </section>

  <footer>
    <div>MIT License · Open-source forever by <a href="https://github.com/hexaforge-ai/free-llm-router" target="_blank" rel="noopener noreferrer">HexaForge</a></div>
    <div>Saved API bills? <a href="{coffee_url}" target="_blank" rel="noopener noreferrer">☕ Buy Me a Coffee</a></div>
  </footer>
</div>

<script>
async function refreshStats() {{
  try {{
    const res = await fetch('/api/stats');
    const data = await res.json();
    document.getElementById('st-providers').textContent = data.active_providers;
    document.getElementById('st-requests').textContent = data.total_requests;
    document.getElementById('st-successes').textContent = data.total_successes;
    document.getElementById('st-failovers').textContent = data.total_failovers;

    const list = document.getElementById('provider-list');
    const select = document.getElementById('model-select');
    const prev = select.value;

    list.innerHTML = '';
    select.innerHTML = '<option value="auto">auto (best available free tier)</option>';

    for (const p of data.providers) {{
      const opt = document.createElement('option');
      opt.value = p.id + '/' + p.default_model;
      opt.textContent = p.id + '/' + p.default_model + ' (' + p.tier + ')';
      select.appendChild(opt);

      const div = document.createElement('div');
      div.className = 'provider-item';
      const statusCls = p.status === 'ready' ? 'ready' : 'cooldown';
      const statusTxt = p.status === 'ready' ? 'ready' : ('cooldown ' + p.cooldown_remaining_s + 's');
      div.innerHTML =
        '<div class="provider-top">' +
          '<span class="provider-name">' + escapeHtml(p.name) + '</span>' +
          '<span><span class="pill tier">' + escapeHtml(p.tier) + '</span> ' +
          '<span class="pill ' + statusCls + '">' + escapeHtml(statusTxt) + '</span></span>' +
        '</div>' +
        '<div class="provider-meta">' +
          'Default: <code>' + escapeHtml(p.default_model) + '</code> · Priority ' + p.priority +
          '<br>' + escapeHtml(p.rate_limit_note) +
          (p.signup_url ? ' · <a href="' + escapeHtml(p.signup_url) + '" target="_blank" rel="noopener noreferrer">docs/keys</a>' : '') +
        '</div>';
      list.appendChild(div);
    }}
    if ([...select.options].some(o => o.value === prev)) select.value = prev;
  }} catch (err) {{
    document.getElementById('provider-list').textContent = 'Failed to load stats: ' + err;
  }}
}}

function escapeHtml(s) {{
  return String(s).replace(/[&<>"']/g, ch => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[ch]));
}}

async function sendPrompt() {{
  const btn = document.getElementById('send-btn');
  const box = document.getElementById('resp-box');
  const meta = document.getElementById('resp-meta');
  const model = document.getElementById('model-select').value;
  const content = document.getElementById('prompt-input').value.trim();
  if (!content) return;
  btn.disabled = true;
  box.textContent = 'Routing to free provider...';
  meta.textContent = '';
  try {{
    const res = await fetch('/v1/chat/completions', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{model, messages: [{{role: 'user', content}}]}})
    }});
    const data = await res.json();
    if (res.ok) {{
      const msg = data.choices && data.choices[0] && data.choices[0].message && data.choices[0].message.content;
      box.textContent = msg || JSON.stringify(data, null, 2);
      const r = data.x_free_llm_router || {{}};
      meta.textContent = 'Provider: ' + (r.provider || '?') + ' · Model: ' + (r.model || '?') + ' · ' + (r.latency_ms || 0) + ' ms · Failovers: ' + (r.failovers || 0);
    }} else {{
      box.textContent = JSON.stringify(data, null, 2);
      meta.textContent = 'HTTP ' + res.status;
    }}
  }} catch (err) {{
    box.textContent = 'Error: ' + err;
  }} finally {{
    btn.disabled = false;
    refreshStats();
  }}
}}

refreshStats();
setInterval(refreshStats, 15000);
</script>
</body>
</html>
"""


def make_handler(router: FreeLLMRouter, host: str, port: int) -> type[BaseHTTPRequestHandler]:
    """Build a request handler class bound to a router instance."""

    class RouterHTTPHandler(BaseHTTPRequestHandler):
        server_version = f"free-llm-router/{__version__}"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return  # Keep server output clean; stats are exposed via /api/stats

        def _send_cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

        def _send_json(
            self,
            status: int,
            payload: dict[str, Any],
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._send_cors()
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self._send_cors()
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path == "/" or path == "/index.html":
                actual_port = self.server.server_address[1] if port == 0 else port
                page = render_dashboard_html(router, host, actual_port).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self._send_cors()
                self.end_headers()
                self.wfile.write(page)
                return

            if path == "/health":
                stats = router.get_stats()
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "version": __version__,
                        "active_providers": stats["active_providers"],
                        "zero_key_ready": stats["zero_key_ready"],
                        "coffee_url": stats["coffee_url"],
                    },
                )
                return

            if path == "/api/stats":
                self._send_json(200, router.get_stats())
                return

            if path == "/v1/models" or path == "/models":
                self._send_json(200, router.list_models())
                return

            self._send_json(404, {"error": {"message": f"Unknown endpoint: {path}", "type": "not_found"}})

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path not in ("/v1/chat/completions", "/chat/completions"):
                self._send_json(404, {"error": {"message": f"Unknown endpoint: {path}", "type": "not_found"}})
                return

            length_raw = self.headers.get("Content-Length", "0")
            try:
                content_length = int(length_raw)
            except ValueError:
                self._send_json(400, {"error": {"message": "Invalid Content-Length header.", "type": "invalid_request_error"}})
                return

            if content_length < 0 or content_length > MAX_BODY_BYTES:
                self._send_json(413, {"error": {"message": "Request body too large (max 2 MiB).", "type": "invalid_request_error"}})
                return

            raw_body = self.rfile.read(content_length)
            try:
                payload = json.loads(raw_body.decode("utf-8"))
            except Exception as exc:
                self._send_json(400, {"error": {"message": f"Invalid JSON body: {exc}", "type": "invalid_request_error"}})
                return

            status, data, extra_headers = router.chat_completions(payload)
            self._send_json(status, data, extra_headers=extra_headers)

    return RouterHTTPHandler


def create_server(
    router: FreeLLMRouter,
    host: str = "127.0.0.1",
    port: int = 8787,
) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer without starting its loop."""
    handler = make_handler(router, host, port)
    return ThreadingHTTPServer((host, port), handler)
