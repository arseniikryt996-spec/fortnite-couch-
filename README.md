# Backend for Fortnite AI Coach

Python stdlib HTTP backend for the Android app. No provider key is compiled into the APK.

## Environment

Gemini:
```text
AI_PROVIDER=gemini
GEMINI_MODEL=gemini-3.8-flash
GEMINI_API_KEY=<provider secret>
APP_ACCESS_TOKEN=<long random app password>
PORT=8000
```

For an OpenAI-compatible vision/chat provider use `AI_PROVIDER=openai-compatible`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, `OPENAI_API_KEY`, and `APP_ACCESS_TOKEN`.

`APP_ACCESS_TOKEN` protects `/api/chat` and `/api/coach` when set. Configure it as a hosting secret, then enter the same value in the Android app under **Settings → Server access code**. Android encrypts that app token with Android Keystore. Never set the provider's `GEMINI_API_KEY` in the Android app.

## Local run
```bash
python3 server.py
```

## Deployment
`Dockerfile` and `render.yaml` are included as a starting point for a Docker-capable host. Deploy behind public HTTPS, add all secret environment variables in the host dashboard, and configure the HTTPS backend URL in the Android app. Keep rate limits and usage/billing alerts enabled at the provider. `/api/status` reports whether server-side provider credentials are configured. Images are not written to disk or logged by this backend.

## Endpoints
- `GET /api/status` — backend status.
- `POST /api/chat` — text chat with recent messages and player context.
- `POST /api/coach` — image frame analysis endpoint for the earlier camera prototype; not used by the current native MVP.
