import httpx

from scripts.diagnose_kimi import (
    classify_error,
    model_ids,
    response_error,
    usage_fields,
)


def test_kimi_429_classification_distinguishes_rate_limit_and_quota():
    assert (
        classify_error(429, "rate_limit_exceeded", "requests_per_minute")
        == "rate_limit_or_capacity"
    )
    assert classify_error(429, "insufficient_quota") == "account_quota_or_billing"
    assert classify_error(429) == "throttled_reason_not_exposed"


def test_kimi_error_diagnostics_keep_only_safe_tags_and_headers():
    response = httpx.Response(
        429,
        headers={
            "retry-after": "12",
            "x-request-id": "req-123",
            "authorization": "secret-value",
        },
        json={
            "error": {
                "code": "rate_limit_exceeded",
                "type": "requests_per_minute",
                "message": "private response text",
            }
        },
    )

    result = response_error(response)

    assert result["status"] == 429
    assert result["category"] == "rate_limit_or_capacity"
    assert result["provider_error_code"] == "rate_limit_exceeded"
    assert result["diagnostic_headers"] == {
        "retry-after": "12",
        "x-request-id": "req-123",
    }
    assert "private response text" not in str(result)
    assert "secret-value" not in str(result)


def test_model_list_and_usage_are_normalized():
    response = httpx.Response(
        200,
        json={
            "data": [
                {"id": "kimi-k3.1-pro"},
                {"id": "bad model id"},
                {"name": "missing id"},
            ]
        },
    )
    assert model_ids(response) == ["kimi-k3.1-pro"]
    assert usage_fields({"usage": {"prompt_tokens": 4, "completion_tokens": 1}}) == {
        "input_tokens": 4,
        "output_tokens": 1,
    }
