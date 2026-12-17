from recovery_engine import classify_error

def test_timeout_is_transient():
    assert classify_error("TimeoutError", "request timed out") == ("TRANSIENT", True)

def test_rate_limit_is_transient():
    assert classify_error("APIException", "HTTP 429 Too Many Requests") == ("TRANSIENT", True)

def test_auth_error_is_never_retried():
    assert classify_error("APIException", "401 Unauthorized") == ("AUTH", False)

def test_insufficient_margin_is_never_retried():
    assert classify_error("APIException", "insufficient margin") == ("REJECTED", False)

def test_unknown_error_is_not_retried():
    assert classify_error("APIException", "unexpected payload") == ("UNKNOWN", False)

from lnmarkets_sdk.rest.v3.models.perp import PerpStoploss

def test_sdk_accepts_exchange_native_trailing_stop():
    stop = PerpStoploss(mode="trailing", value=0.0015)
    assert stop.mode == "trailing"
    assert stop.value == 0.0015

def test_api_429_is_transient_from_structured_status():
    assert classify_error("APIException", "API error", 429, "TOO_MANY_REQUESTS") == ("TRANSIENT", True)

def test_api_503_is_transient_from_structured_status():
    assert classify_error("APIException", "API error", 503, "SERVICE_UNAVAILABLE") == ("TRANSIENT", True)

def test_api_403_scope_error_is_not_retried():
    assert classify_error("APIException", "Forbidden", 403, "FORBIDDEN") == ("AUTH", False)

def test_api_404_not_found_is_not_retried():
    assert classify_error("APIException", "Trade not found", 404, "NOT_FOUND") == ("REJECTED", False)