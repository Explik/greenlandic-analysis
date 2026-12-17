"""Google Cloud Translation (v2 REST) for Greenlandic → English/Danish.

Note: the v2 ``languages`` endpoint does not list Greenlandic ('kl'), but
translation from 'kl' works, so no capability pre-check is done.

Authenticates with Application Default Credentials (ADC), e.g. after
``gcloud auth application-default login``. If the credentials carry no quota
project, ``GOOGLE_CLOUD_PROJECT`` (environment or ``.env``) is used, falling
back to the project ADC reports.
"""
from __future__ import annotations

import html
import os
from pathlib import Path

import google.auth
from dotenv import load_dotenv
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

API_URL = "https://translation.googleapis.com/language/translate/v2"
SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]
PROJECT_ENV = "GOOGLE_CLOUD_PROJECT"


class TranslationError(RuntimeError):
    pass


def get_session() -> AuthorizedSession:
    """An HTTP session authorised with Application Default Credentials."""
    try:
        creds, adc_project = google.auth.default(scopes=SCOPES)
    except GoogleAuthError as exc:
        raise TranslationError(
            "Application Default Credentials not found – run `gcloud auth application-default login`."
        ) from exc
    quota_project = os.environ.get(PROJECT_ENV) or adc_project
    if quota_project and not getattr(creds, "quota_project_id", None) and hasattr(creds, "with_quota_project"):
        creds = creds.with_quota_project(quota_project)
    return AuthorizedSession(creds)


def _error_message(resp) -> str:
    try:
        return resp.json()["error"]["message"]
    except Exception:  # noqa: BLE001
        return f"HTTP {resp.status_code}"


def _call(fn, *args, **kwargs):
    try:
        resp = fn(*args, **kwargs)
    except GoogleAuthError as exc:
        raise TranslationError(f"Authentication failed: {exc}") from exc
    if not resp.ok:
        raise TranslationError(_error_message(resp))
    return resp.json()


def translate(texts: list[str], session: AuthorizedSession, target: str = "en", source: str = "kl",
              timeout: float = 30) -> list[str]:
    """Translate a batch of texts; returns translations in the same order."""
    if not texts:
        return []
    data = _call(
        session.post,
        API_URL,
        json={"q": list(texts), "source": source, "target": target, "format": "text"},
        timeout=timeout,
    )
    return [html.unescape(t["translatedText"]) for t in data["data"]["translations"]]
