"""Safely diagnose Kimi API access without exposing credentials or raw responses.

Run from the Agora repository root with the Agora virtual environment.
The model-list check is read-only. A tiny chat request is sent only when the
caller explicitly provides --send-small-request. Neither request is retried.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import re
import sys
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.providers import Providers  # noqa: E402

MODELS_URL = "https://api.moonshot.cn/v1/models"
CHAT_URL = "https://api.moonshot.cn/v1/chat/completions"
DEFAULT_MODEL = "kimi-k3.1-pro"
SAFE_HEADERS = (
    "retry-after",
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-reset-requests",
    "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens",
    "x-ratelimit-reset-tokens",
    "x-request-id",
    "request-id",
    "x-trace-id",
    "x-kimi-request-id",
)


def safe_tag(value: Any) -> str | None:
    """Return a short machine-readable provider tag, never a raw message."""
    if not isinstance(value, str) or not value:
        return None
    return re.sub(r"[^A-Za-z0-9_.-]", "_", value)[:80]


def classify_error(
    status: int,
    error_code: str | None = None,
    error_type: str | None = None,
    message: str | None = None,
) -> str:
    """Classify common API failures while keeping the provider message private."""
    combined = " ".join(x for x in (error_code, error_type, message) if x).lower()
    if status == 401:
        return "authentication_rejected"
    if status == 402:
        return "billing_or_balance"
    if status == 403:
        return "permission_or_account_policy"
    if status == 404:
        return "endpoint_or_model_unavailable"
    if status == 429:
        if any(word in combined for word in ("quota", "balance", "credit", "billing")):
            return "account_quota_or_billing"
        if any(
            word in combined
            for word in ("rate", "rpm", "tpm", "limit", "capacity", "overload")
        ):
            return "rate_limit_or_capacity"
        return "throttled_reason_not_exposed"
    if 400 <= status < 500:
        return "request_or_model_configuration"
    if status >= 500:
        return "provider_service_error"
    return "unexpected_http_status"


def response_error(response: httpx.Response) -> dict[str, Any]:
    """Extract only safe error tags, approved headers, and a coarse category."""
    payload: dict[str, Any] = {}
    try:
        obj = response.json()
        if isinstance(obj, dict):
            err = obj.get("error")
            if isinstance(err, dict):
                payload = err
            elif isinstance(err, str):
                payload = {"message": err}
    except (ValueError, json.JSONDecodeError):
        pass

    code = payload.get("code")
    error_type = payload.get("type")
    message = payload.get("message")
    headers = safe_headers(response)
    return {
        "status": response.status_code,
        "category": classify_error(
            response.status_code,
            code if isinstance(code, str) else None,
            error_type if isinstance(error_type, str) else None,
            message if isinstance(message, str) else None,
        ),
        "provider_error_code": safe_tag(code),
        "provider_error_type": safe_tag(error_type),
        "diagnostic_headers": headers,
    }


def safe_headers(response: httpx.Response) -> dict[str, str]:
    return {
        name: value[:120]
        for name in SAFE_HEADERS
        if (value := response.headers.get(name)) is not None
    }


def model_ids(response: httpx.Response) -> list[str]:
    try:
        obj = response.json()
    except (ValueError, json.JSONDecodeError):
        return []
    data = obj.get("data") if isinstance(obj, dict) else None
    if not isinstance(data, list):
        return []
    return sorted(
        item["id"]
        for item in data
        if isinstance(item, dict)
        and isinstance(item.get("id"), str)
        and re.fullmatch(r"[A-Za-z0-9._-]{1,100}", item["id"])
    )


def usage_fields(obj: Any) -> dict[str, int | None]:
    usage = obj.get("usage") if isinstance(obj, dict) else None
    usage = usage if isinstance(usage, dict) else {}

    def integer(*names: str) -> int | None:
        for name in names:
            value = usage.get(name)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                return value
        return None

    return {
        "input_tokens": integer("prompt_tokens", "input_tokens"),
        "output_tokens": integer("completion_tokens", "output_tokens"),
    }


def get_models(client: httpx.Client, key: str) -> dict[str, Any]:
    try:
        response = client.get(
            MODELS_URL,
            headers={"Authorization": "Bearer " + key},
        )
    except httpx.HTTPError as exc:
        return {"status": "connection_error", "error_class": type(exc).__name__}
    if response.status_code != 200:
        return {"status": "error", **response_error(response)}
    return {
        "status": "ok",
        "models": model_ids(response),
        "diagnostic_headers": safe_headers(response),
    }


def send_small_request(
    client: httpx.Client, key: str, model: str, output_tokens: int
) -> dict[str, Any]:
    request = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with OK only."}],
        "max_completion_tokens": output_tokens,
        "stream": False,
    }
    try:
        response = client.post(
            CHAT_URL,
            json=request,
            headers={"Authorization": "Bearer " + key},
        )
    except httpx.HTTPError as exc:
        return {"status": "connection_error", "error_class": type(exc).__name__}
    if response.status_code != 200:
        return {"status": "error", **response_error(response)}

    try:
        obj = response.json()
    except (ValueError, json.JSONDecodeError):
        return {"status": "invalid_response"}
    choices = obj.get("choices") if isinstance(obj, dict) else None
    first = choices[0] if isinstance(choices, list) and choices else {}
    finish_reason = first.get("finish_reason") if isinstance(first, dict) else None
    reply_received = bool(
        isinstance(first, dict)
        and isinstance(first.get("message"), dict)
        and isinstance(first["message"].get("content"), str)
        and first["message"]["content"].strip()
    )
    complete = finish_reason == "stop" and reply_received
    return {
        "status": "ok" if complete else "incomplete",
        "model_returned": safe_tag(obj.get("model")) if isinstance(obj, dict) else None,
        "finish_reason": safe_tag(finish_reason),
        "usage": usage_fields(obj),
        "reply_received": reply_received,
        "diagnostic_headers": safe_headers(response),
    }


def run(model: str, send_chat: bool, output_tokens: int) -> tuple[dict[str, Any], int]:
    key = Providers().key("kimi")
    result: dict[str, Any] = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "provider_host": "api.moonshot.cn",
        "configured_model": model,
        "credential_configured": bool(key),
        "raw_response_or_credential_printed": False,
        "automatic_retries": 0,
        "chat_output_cap": output_tokens if send_chat else None,
    }
    if not key:
        result["models_check"] = {"status": "credential_missing_or_invalid"}
        return result, 2

    timeout = httpx.Timeout(20, connect=8)
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            models = get_models(client, key)
            result["models_check"] = models
            ids = models.get("models", [])
            model_list_checked = models.get("status") == "ok"
            model_available = model in ids if model_list_checked else None
            result["configured_model_listed"] = model_available

            if send_chat:
                http_status = models.get("status")
                if http_status in {401, 402, 403, 429}:
                    result["chat_check"] = {
                        "status": "skipped",
                        "reason": "model catalog request was rejected",
                    }
                elif models.get("status") == "connection_error":
                    result["chat_check"] = {
                        "status": "skipped",
                        "reason": "model catalog connection failed",
                    }
                elif isinstance(http_status, int) and http_status >= 500:
                    result["chat_check"] = {
                        "status": "skipped",
                        "reason": "model catalog reported a provider service error",
                    }
                else:
                    result["chat_check"] = send_small_request(
                        client, key, model, output_tokens
                    )
    except httpx.HTTPError as exc:
        result["client_error_class"] = type(exc).__name__
        return result, 1

    model_check = result.get("models_check", {})
    chat_check = result.get("chat_check")
    success = model_check.get("status") == "ok"
    if result.get("configured_model_listed") is False and not send_chat:
        success = False
    if send_chat:
        success = (
            success
            and isinstance(chat_check, dict)
            and chat_check.get("status") == "ok"
        )
    return result, 0 if success else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safely check Kimi model access without printing credentials or raw responses."
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Kimi model ID to check")
    parser.add_argument(
        "--send-small-request",
        action="store_true",
        help="send one synthetic chat request with no retry",
    )
    parser.add_argument(
        "--max-output-tokens",
        type=int,
        default=64,
        help="output cap for the optional synthetic request, between 16 and 256",
    )
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", args.model):
        parser.error(
            "model ID may contain only letters, numbers, dot, underscore, and hyphen"
        )
    if not 16 <= args.max_output_tokens <= 256:
        parser.error("max-output-tokens must be between 16 and 256")
    result, code = run(args.model, args.send_small_request, args.max_output_tokens)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
