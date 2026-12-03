# TrendPilot public tunnel

Exposes the local app at `http://127.0.0.1:8080` on the public internet over HTTPS.

- Run `.\start-tunnel.ps1` (PowerShell, in this folder). It kills any old `cloudflared`, starts a new tunnel, waits for the URL and prints it.
- The URL looks like `https://<random-words>.trycloudflare.com` and **changes on every restart**. Treat it as temporary.
- No Cloudflare account is needed for quick tunnels, but they are rate-limited and not guaranteed.
- Logs: `tunnel.log`. Stop the tunnel with `Get-Process cloudflared | Stop-Process -Force`.
- Read-only surface: `GET /` and `GET /api/health` are open. Every write
  (`/api/feedback`, `/api/run`, `/api/jobs/*`) needs `Authorization: Bearer <token>`
  from `[server] token` in `config.toml` — also when the tunnel calls from 127.0.0.1,
  because a forwarded request always carries the client address header.
- Writes are capped at `[server] writes_per_minute` (default 30) per client.
- If QUIC is blocked the tunnel falls back to HTTP/2; the script already uses `--protocol http2`.
- For a stable hostname, create a **named tunnel** in a free Cloudflare account (`cloudflared tunnel login`, `cloudflared tunnel create`, then a DNS route to your domain).
