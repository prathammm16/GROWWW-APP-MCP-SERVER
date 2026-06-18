# Deployment Plan — Google MCP Server on Railway

This document describes how to deploy the FastAPI Google MCP server (`server.py`) to [Railway](https://railway.app). It covers prerequisites, required code changes, Railway configuration, OAuth handling, and a post-deploy verification checklist.

---

## 1. Current state vs. production readiness

The server works locally but has three behaviors that **must be addressed** before Railway deployment:

| Local behavior | Railway impact | Required change |
|---|---|---|
| Terminal approval via `input("dep in `require_approval()` | No interactive stdin in cloud containers; requests hang or fail | Replace with env-based approval, API key gate, or remove approval for trusted callers |
| `credentials.json` / `token.json` on disk | Ephemeral filesystem; files are lost on redeploy | Store credentials as Railway **variables/secrets** or mount a **Volume** |
| OAuth via `run_local_server()` (browser popup) | Cannot open a browser inside Railway | Generate `token.json` **locally once**, then inject as a secret |

Plan on a short pre-deploy code pass (Section 4) before connecting Railway.

---

## 2. Target architecture on Railway

```
Client (curl / MCP client / frontend)
        │
        ▼
Railway public URL  ──►  FastAPI (uvicorn)
                              │
                              ├── auth.py  ◄── GOOGLE_CREDENTIALS_JSON
                              │              GOOGLE_TOKEN_JSON (or Volume)
                              ├── docs_tool.py  ──► Google Docs API
                              └── gmail_tool.py ──► Gmail API
```

**Recommended Railway resources**

- **1 Web Service** — runs the FastAPI app
- **Optional Volume** (recommended) — persist refreshed OAuth token at `/data/token.json`
- **Environment variables / secrets** — Google credentials and app secrets

---

## 3. Prerequisites

### Google Cloud (already done locally)

- [x] Google Docs API enabled
- [x] Gmail API enabled
- [x] OAuth Desktop client → `credentials.json`
- [x] First OAuth login → `token.json`

### Railway account

- [ ] [Railway account](https://railway.app/) created
- [ ] GitHub repo containing `google-mcp-server/` (or deploy from local CLI)

### Repo hygiene

Ensure these are **not** committed (already in `.gitignore`):

```
credentials.json
token.json
.venv/
```

---

## 4. Pre-deploy code changes (required)

Complete these changes in the repo **before** or **during** the first Railway deploy.

### 4.1 Bind to Railway’s `PORT`

Railway injects `PORT`. Update the production start command (do not hardcode `8000`):

```bash
uvicorn server:app --host 0.0.0.0 --port ${PORT:-8000}
```

### 4.2 Load Google credentials from environment

Extend `auth.py` to prefer env vars, fall back to local files for dev:

| Variable | Purpose |
|---|---|
| `GOOGLE_CREDENTIALS_JSON` | Full JSON string of OAuth client secrets (from `credentials.json`) |
| `GOOGLE_TOKEN_JSON` | Full JSON string of authorized user token (from `token.json`) |
| `GOOGLE_TOKEN_PATH` | Optional path on a Railway Volume, e.g. `/data/token.json` |

**Logic:**

1. If `GOOGLE_TOKEN_PATH` exists on disk → load token from file (Volume).
2. Else if `GOOGLE_TOKEN_JSON` is set → parse and use it; on refresh, write back to Volume path if configured.
3. Else fall back to local `token.json` / `credentials.json` (local dev only).
4. **Never** call `run_local_server()` in production (`RAILWAY_ENVIRONMENT` or `ENV=production`).

### 4.3 Replace terminal approval for cloud

Pick **one** strategy:

**Option A — API key (simplest for Railway)**

- Add header check: `X-API-Key: <secret>`.
- Set `API_KEY` in Railway secrets.
- Skip `input()` when `API_KEY` is valid; return 401 otherwise.

**Option B — Explicit approve flag in request body**

- Add `"approved": true` to payloads; reject if missing/false.
- Suitable only if the caller is trusted and you accept weaker human-in-the-loop.

**Option C — Disable approval in production**

- Gate with `REQUIRE_APPROVAL=false` env var for Railway only.
- Keep terminal approval when running locally.

Document the docs you choose in `README.md`.

### 4.4 Add deployment files

Create these in `google-mcp-server/`:

**`Procfile`** (optional; Railway can use custom start command instead):

```
web: uvicorn server:app --host 0.0.0.0 --port $PORT
```

**`railway.toml`** (optional):

```toml
[build]
builder = "NIXPACKS"

[deploy]
startCommand = "uvicorn server:app --host 0.0.0.0 --port $PORT"
healthcheckPath = "/health"
healthcheckTimeout = 100
restartPolicyType = "ON_FAILURE"
```

**`runtime.txt`** (optional, if you want to pin Python):

```
python-3.12
```

Nixpacks auto-detects Python from `requirements.txt`; no Dockerfile is required unless you prefer one.

---

## 5. Prepare secrets for Railway

### 5.1 Serialize local JSON to one-line strings

From PowerShell in `google-mcp-server/`:

```powershell
$creds = Get-Content credentials.json -Raw
$token = Get-Content token.json -Raw
# Copy output into Railway Variables (paste as single line)
$creds
$token
```

Or use base64 to avoid escaping issues:

```powershell
[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((Get-Content credentials.json -Raw)))
[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((Get-Content token.json -Raw)))
```

If using base64, decode in `auth.py` at startup.

### 5.2 Railway variables to set

| Name | Type | Value |
|---|---|---|
| `GOOGLE_CREDENTIALS_JSON` | Secret | Contents of `credentials.json` |
| `GOOGLE_TOKEN_JSON` | Secret | Contents of `token.json` (initial bootstrap) |
| `GOOGLE_TOKEN_PATH` | Variable | `/data/token.json` (if using Volume) |
| `API_KEY` | Secret | Random string (if using Option A approval) |
| `ENV` | Variable | `production` |
| `REQUIRE_APPROVAL` | Variable | `false` (if disabling terminal approval) |

Railway sets `PORT` automatically — do not override it.

---

## 6. Railway deployment steps

### Step 1 — Push code to GitHub

```bash
git init
git add google-mcp-server/
git commit -m "Add Google MCP server"
git remote add origin <your-repo-url>
git push -u origin main
```

### Step 2 — Create Railway project

1. Go to [railway.app/new](https://railway.app/new).
2. **Deploy from GitHub repo** → select your repository.
3. Set **Root Directory** to `google-mcp-server` if the repo root is the parent folder.

### Step 3 — Configure build & start

In **Settings → Deploy**:

- **Build command:** (leave empty; Nixpacks runs `pip install -r requirements.txt`)
- **Start command:**
  ```bash
  uvicorn server:app --host 0.0.0.0 --port $PORT
  ```
- **Health check path:** `/health`

### Step 4 — Add environment variables

In **Variables**, add all secrets from Section 5.2. Mark sensitive values as **secrets**.

### Step 5 — (Recommended) Attach a Volume for token persistence

OAuth refresh tokens update on disk when access tokens expire. Without persistence, a redeploy can force re-auth.

1. **Volumes → Add Volume** → mount path `/data`
2. Set `GOOGLE_TOKEN_PATH=/data/token.json`
3. On first boot, copy `GOOGLE_TOKEN_JSON` into that path in app startup if the file does not exist

### Step 6 — Generate public domain

1. **Settings → Networking → Generate Domain**
2. Note the URL, e.g. `https://google-mcp-server-production.up.railway.app`

### Step 7 — Deploy

Trigger deploy (push to `main` or **Deploy** in Railway dashboard). Watch **Build Logs** and **Deploy Logs** for:

```
INFO:     Uvicorn running on http://0.0.0.0:<PORT>
```

---

## 7. OAuth considerations in production

### Desktop client vs. Web client

The current flow uses a **Desktop** OAuth client (`InstalledAppFlow`). That is fine if you:

1. Complete OAuth **locally** (already done → `token.json`).
2. Upload the resulting token JSON to Railway as a secret.
3. Rely on **refresh_token** for long-lived access.

You do **not** need to re-run the browser flow on Railway unless the refresh token is revoked or missing.

### If token refresh fails

Symptoms: `500` errors mentioning invalid_grant or expired credentials.

Fix:

1. Re-run OAuth locally:
   ```powershell
   .venv\Scripts\python -c "from auth import get_credentials; get_credentials()"
   ```
2. Update `GOOGLE_TOKEN_JSON` (or Volume file) in Railway with the new `token.json`.
3. Redeploy or restart the service.

### Optional: switch to Web application client

For a multi-user or browser-based OAuth callback on Railway, create a **Web application** OAuth client in Google Cloud with redirect URI:

```
https://<your-railway-domain>/oauth/callback
```

That requires additional routes in `server.py` and is out of scope for the current single-user MCP server unless you expand auth later.

---

## 8. Security checklist

- [ ] `credentials.json` and `token.json` are not in git
- [ ] All Google JSON and API keys are Railway **secrets**, not plain variables
- [ ] Public endpoints require `API_KEY` or equivalent (Railway URLs are publicly reachable)
- [ ] OAuth consent screen limits test users if app is in **Testing** mode
- [ ] Rotate `API_KEY` if leaked
- [ ] Consider Railway **IP allowlisting** or a private network if only specific clients should call the server

---

## 9. Post-deploy verification

Replace `BASE_URL` with your Railway domain.

### Health check

```bash
curl https://BASE_URL/health
# Expected: {"status":"ok"}
```

### Append to Google Doc

```bash
curl -X POST https://BASE_URL/append_to_doc \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{"doc_id": "YOUR_DOC_ID", "content": "\nDeployed from Railway!"}'
```

### Create Gmail draft

```bash
curl -X POST https://BASE_URL/create_email_draft \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{"to": "you@example.com", "subject": "Railway test", "body": "Draft from Railway MCP server."}'
```

Confirm in Google Docs / Gmail that changes appeared under the authenticated account.

---

## 10. Monitoring & operations

| Task | Where |
|---|---|
| View logs | Railway → Service → **Deployments → View Logs** |
| Restart service | Railway → **Restart** |
| Update env vars | Railway → **Variables** → redeploy |
| Roll back | Railway → **Deployments** → select previous deployment |
| Scale | Railway → **Settings** → replicas (1 is enough for this MCP server) |

**Useful log patterns**

- `Uvicorn running` — service started
- Google API 403/401 — token or scope issue
- Hang on POST — likely still using `input()` approval; fix Section 4.3

---

## 11. Estimated effort

| Phase | Tasks | Time estimate |
|---|---|---|
| **Phase 1** | Env-based auth in `auth.py`, production start command | 1–2 hours |
| **Phase 2** | Replace terminal approval (API key or env flag) | 30–60 min |
| **Phase 3** | Railway project, variables, Volume, first deploy | 30–45 min |
| **Phase 4** | Smoke tests, README update | 30 min |

**Total:** ~3–4 hours for a first production deploy.

---

## 12. Rollback plan

1. In Railway, open **Deployments** and **Rollback** to the last green deployment.
2. If OAuth token was corrupted, restore the previous `GOOGLE_TOKEN_JSON` secret from your local backup.
3. If a bad commit caused the issue, revert on `main` and push; Railway auto-redeploys.

---

## 13. Future improvements (optional)

- **Dockerfile** for reproducible builds across platforms
- **Web OAuth callback** route for token renewal without local CLI
- **Structured logging** (JSON) for Railway log drains
- **Rate limiting** on public endpoints
- **True MCP transport** (stdio/SSE) in addition to REST, if integrating with MCP clients directly

---

## Quick reference — minimum Railway config

```yaml
Root Directory: google-mcp-server
Start Command:  uvicorn server:app --host 0.0.0.0 --port $PORT
Healthcheck:    GET /health

Secrets:
  GOOGLE_CREDENTIALS_JSON  → credentials.json (one line)
  GOOGLE_TOKEN_JSON        → token.json (one line)
  API_KEY                    → random secret

Optional:
  GOOGLE_TOKEN_PATH=/data/token.json  + Volume mounted at /data
  ENV=production
  REQUIRE_APPROVAL=false
```

Once Section 4 code changes are merged, follow Sections 5–9 to go live on Railway.
