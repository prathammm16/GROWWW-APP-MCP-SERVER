"""Google OAuth 2.0 authentication for Docs and Gmail APIs."""

import base64
import json
import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/gmail.compose",
]

BASE_DIR = Path(__file__).resolve().parent
CREDENTIALS_FILE = BASE_DIR / "credentials.json"
TOKEN_FILE = BASE_DIR / "token.json"


def is_production() -> bool:
    return (
        os.getenv("RAILWAY_ENVIRONMENT") is not None
        or os.getenv("ENV", "").lower() == "production"
    )


def _get_env_raw(name: str) -> str | None:
    """Read env var as string, or decode from {NAME}_B64 if set."""
    raw = os.getenv(name)
    if raw:
        return raw
    b64 = os.getenv(f"{name}_B64")
    if b64:
        return base64.b64decode(b64).decode("utf-8")
    return None


def _token_storage_path() -> Path | None:
    custom = os.getenv("GOOGLE_TOKEN_PATH")
    if custom:
        return Path(custom)
    if not is_production():
        return TOKEN_FILE
    return None


def _bootstrap_token_file() -> None:
    """Copy GOOGLE_TOKEN_JSON to GOOGLE_TOKEN_PATH on first boot (Railway Volume)."""
    token_path = _token_storage_path()
    if token_path is None or token_path.exists():
        return
    raw = _get_env_raw("GOOGLE_TOKEN_JSON")
    if not raw:
        return
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(raw, encoding="utf-8")


def _load_token_credentials() -> Credentials | None:
    _bootstrap_token_file()

    token_path = _token_storage_path()
    if token_path and token_path.exists():
        return Credentials.from_authorized_user_file(str(token_path), SCOPES)

    raw = _get_env_raw("GOOGLE_TOKEN_JSON")
    if raw:
        return Credentials.from_authorized_user_info(json.loads(raw), SCOPES)

    if TOKEN_FILE.exists():
        return Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    return None


def _persist_token(creds: Credentials) -> None:
    token_json = creds.to_json()
    token_path = _token_storage_path()
    if token_path:
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(token_json, encoding="utf-8")
        return
    if not is_production():
        TOKEN_FILE.write_text(token_json, encoding="utf-8")


def _load_client_config() -> dict:
    raw = _get_env_raw("GOOGLE_CREDENTIALS_JSON")
    if raw:
        return json.loads(raw)
    if CREDENTIALS_FILE.exists():
        return json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
    raise FileNotFoundError(
        "Missing Google OAuth credentials. Set GOOGLE_CREDENTIALS_JSON or add credentials.json."
    )


def get_credentials() -> Credentials:
    """Load saved token or run OAuth flow (local dev only), then persist token."""
    creds = _load_token_credentials()

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        elif is_production():
            raise RuntimeError(
                "OAuth token is missing or invalid in production. "
                "Set GOOGLE_TOKEN_JSON or mount a valid token at GOOGLE_TOKEN_PATH."
            )
        else:
            client_config = _load_client_config()
            flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
            creds = flow.run_local_server(port=0)

        _persist_token(creds)

    return creds
