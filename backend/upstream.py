import os
import json
import logging
import threading
import time
from typing import Any, Dict, Optional, Tuple

import requests

logger = logging.getLogger(__name__)


def _float_env(name: str, default: float) -> float:
    raw = (os.getenv(name, "") or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _bool_env(name: str, default: bool) -> bool:
    raw = (os.getenv(name, "") or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


# ─── Seller module connection ────────────────────────────────────────

def _seller_module_root() -> str:
    """Local seller-module Flask API root (default http://127.0.0.1:5051)."""
    explicit = (os.getenv("SELLER_MODULE_URL", "") or "").strip().rstrip("/")
    if explicit:
        return explicit
    port = os.getenv("SELLER_MODULE_PORT", "5051").strip()
    return f"http://127.0.0.1:{port}"


# ─── Seller credentials & token cache ────────────────────────────────

_SELLER_USER = os.getenv("SELLER_USER", "carsun").strip()
_SELLER_PASS = os.getenv("SELLER_PASS", "123456").strip()

_token_lock = threading.Lock()
_cached_token: Optional[str] = None
_token_expiry: float = 0  # epoch seconds


def _get_seller_token() -> str:
    """Get a valid seller-module token, refreshing if needed."""
    global _cached_token, _token_expiry

    with _token_lock:
        # Return cached token if still valid (with 60s buffer)
        if _cached_token and time.time() < _token_expiry - 60:
            return _cached_token

        root = _seller_module_root()
        url = f"{root}/api/login"
        logger.debug("Fetching seller token from %s user=%s", url, _SELLER_USER)
        try:
            resp = requests.post(
                url,
                json={"user": _SELLER_USER, "password": _SELLER_PASS},
                timeout=(5.0, 30.0),
            )
            data = resp.json()

            if str(data.get("code")) == "0":
                token_data = data.get("data", {})
                _cached_token = token_data.get("token", "")
                # Default TTL: 2 hours
                _token_expiry = time.time() + 7200
                logger.info("Seller token refreshed for user=%s", _SELLER_USER)
                return _cached_token
            else:
                logger.warning("Seller login failed: %s", data.get('msg', 'unknown'))
                return _cached_token or ""
        except Exception as exc:
            logger.warning("Seller login request failed: %s", exc)
            return _cached_token or ""


def _inject_seller_credentials(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Replace user/token in payload with valid seller credentials."""
    payload = dict(payload)  # shallow copy
    token = _get_seller_token()
    payload["user"] = _SELLER_USER
    payload["token"] = token
    return payload


# ─── URL building ────────────────────────────────────────────────────

def seller_api_url(platform: str, action: str) -> str:
    """Build URL to call the local seller module's platform API."""
    root = _seller_module_root()
    return f"{root}/api/{platform}/{action}"


# ─── HTTP helpers ────────────────────────────────────────────────────

def _encode_form_payload(payload: Dict[str, Any]) -> Dict[str, str]:
    encoded: Dict[str, str] = {}
    for k, v in (payload or {}).items():
        if v is None:
            continue
        if isinstance(v, (dict, list)):
            encoded[k] = json.dumps(v, ensure_ascii=False)
        elif isinstance(v, bool):
            encoded[k] = "true" if v else "false"
        else:
            encoded[k] = str(v)
    return encoded


_SESSION = requests.Session()
_SESSION.trust_env = _bool_env("TOPM_TRUST_ENV", True)


def _response_json(resp: requests.Response) -> Optional[Dict[str, Any]]:
    if resp is None:
        return None
    content = resp.content or b""
    if not content:
        return None
    candidates = []
    if resp.encoding:
        candidates.append(resp.encoding)
    if resp.apparent_encoding:
        candidates.append(resp.apparent_encoding)
    candidates.extend(["utf-8", "utf-8-sig", "gb18030", "gbk"])
    seen = set()
    for enc in candidates:
        enc = (enc or "").strip()
        if not enc or enc in seen:
            continue
        seen.add(enc)
        try:
            return json.loads(content.decode(enc))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    try:
        return resp.json()
    except ValueError:
        return None


# ─── Public API ──────────────────────────────────────────────────────

def post_json(
    script: str,
    action: str,
    payload: Dict[str, Any],
    *,
    connect_timeout: float | None = None,
    read_timeout: float | None = None,
) -> Tuple[int, Dict[str, Any]]:
    """POST to the local seller module with auto-injected seller credentials."""
    platform = script.replace(".php", "").strip().lstrip("/")
    url = seller_api_url(platform, action)
    # Inject seller credentials so upstream PHP API gets valid auth
    payload = _inject_seller_credentials(payload)
    connect_timeout = connect_timeout if connect_timeout is not None else _float_env("TOPM_CONNECT_TIMEOUT", 5.0)
    read_timeout = read_timeout if read_timeout is not None else _float_env("TOPM_READ_TIMEOUT", 60.0)
    resp = _SESSION.post(url, json=payload, timeout=(connect_timeout, read_timeout))
    data = _response_json(resp)
    if data is not None:
        return resp.status_code, data
    raw = resp.text if resp is not None else ""
    if raw and len(raw) > 2000:
        raw = f"{raw[:2000]}..."
    return resp.status_code, {
        "code": "1",
        "msg": "upstream returned non-json",
        "data": {"status_code": resp.status_code, "raw": raw},
    }


# ─── Public Topm API (direct, no auth) ────────────────────────────────

def topm_public_api_url(script: str, action: str) -> str:
    """Build URL to call the public Topm API (default https://topm.tech/api/index)."""
    root = (os.getenv("TOPM_PUBLIC_API_ROOT", "https://topm.tech/api/index") or "").strip().rstrip("/")
    script = script.strip().lstrip("/")
    return f"{root}/{script}?action={action}"


def post_topm_public(
    script: str,
    action: str,
    payload: Dict[str, Any],
    *,
    connect_timeout: float | None = None,
    read_timeout: float | None = None,
) -> Tuple[int, Dict[str, Any]]:
    """POST to the public Topm API without auth."""
    url = topm_public_api_url(script, action)
    connect_timeout = connect_timeout if connect_timeout is not None else _float_env("TOPM_PUBLIC_CONNECT_TIMEOUT", 5.0)
    read_timeout = read_timeout if read_timeout is not None else _float_env("TOPM_PUBLIC_READ_TIMEOUT", 60.0)
    resp = _SESSION.post(
        url,
        data=_encode_form_payload(payload),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=(connect_timeout, read_timeout),
    )
    data = _response_json(resp)
    if data is not None:
        return resp.status_code, data
    raw = resp.text if resp is not None else ""
    if raw and len(raw) > 2000:
        raw = f"{raw[:2000]}..."
    return resp.status_code, {
        "code": "1",
        "msg": "upstream returned non-json",
        "data": {"status_code": resp.status_code, "raw": raw},
    }


def post_multipart(
    script: str,
    action: str,
    fields: Dict[str, Any],
    file_field: str,
    filename: str,
    content: bytes,
    content_type: str | None,
) -> Tuple[int, Dict[str, Any]]:
    """POST multipart to the local seller module with seller credentials."""
    platform = script.replace(".php", "").strip().lstrip("/")
    url = seller_api_url(platform, action)
    # Inject seller credentials into form fields
    fields = dict(fields)
    token = _get_seller_token()
    fields["user"] = _SELLER_USER
    fields["token"] = token
    connect_timeout = _float_env("TOPM_CONNECT_TIMEOUT", 10.0)
    read_timeout = _float_env("TOPM_READ_TIMEOUT", 120.0)
    files = {
        file_field: (
            filename,
            content,
            content_type or "application/octet-stream",
        )
    }
    resp = _SESSION.post(url, data=_encode_form_payload(fields), files=files, timeout=(connect_timeout, read_timeout))
    data = _response_json(resp)
    if data is not None:
        return resp.status_code, data
    return resp.status_code, {
        "code": "1",
        "msg": "upstream returned non-json",
        "data": {"status_code": resp.status_code},
    }
