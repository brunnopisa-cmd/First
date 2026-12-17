"""Bounded, idempotency-aware recovery and diagnostics for LN Markets execution."""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

TRANSIENT_MARKERS = (
    "TIMEOUT", "TIMED OUT", "CONNECTION RESET", "CONNECTION ABORTED",
    "TEMPORARILY UNAVAILABLE", "SERVICE UNAVAILABLE", "GATEWAY",
    "HTTP 429", "429 TOO MANY", "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504",
    "RATE LIMIT", "NETWORK ERROR",
)

def classify_error(error_type, message, http_status=None, api_code=None):
    text = (str(error_type) + " " + str(message) + " " + str(api_code or "")).upper()
    try:
        status = int(http_status) if http_status is not None else None
    except (TypeError, ValueError):
        status = None
    if status in (408, 425, 429, 500, 502, 503, 504):
        return "TRANSIENT", True
    if status in (401, 403) or any(x in text for x in ("401", "403", "UNAUTHORIZED", "FORBIDDEN", "INVALID API KEY", "SIGNATURE")):
        return "AUTH", False
    if status in (400, 404, 409, 422) or any(x in text for x in ("INSUFFICIENT", "BALANCE", "MARGIN", "INVALID PARAM", "VALIDATION", "BAD REQUEST", "HTTP 400", "HTTP 404", "HTTP 409", "HTTP 422")):
        return "REJECTED", False
    if any(x in text for x in TRANSIENT_MARKERS) or any(x in str(error_type).upper() for x in ("TIMEOUT", "CONNECTION")):
        return "TRANSIENT", True
    return "UNKNOWN", False

class RecoveryEngine:
    def __init__(self, reports_dir, max_retries=2):
        self.reports_dir = Path(reports_dir)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.reports_dir / "live_recovery.jsonl"
        self.max_retries = max(0, min(int(max_retries), 2))
        self.last_event = None
        self.last_error = None
        self.recovered = 0
        self.failures = 0
        self.retry_count = 0

    def record(self, event, **data):
        row = {"timestamp": datetime.now(timezone.utc).isoformat(), "event": event, **data}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        self.last_event = event
        if event.endswith("RECOVERED"):
            self.recovered += 1
        if "ERROR" in event or "FAILED" in event:
            self.failures += 1
        return row

    def status(self):
        return {"engine": "LN BOT RECOVERY", "status": "MONITORING",
                "last_event": self.last_event, "last_error": self.last_error,
                "recovered": self.recovered, "failures": self.failures,
                "retries": self.retry_count, "max_retries_per_order": self.max_retries}

    async def preflight(self, executor):
        for attempt in range(self.max_retries + 1):
            try:
                result = await executor.preflight()
                if attempt:
                    self.record("PREFLIGHT_RECOVERED", attempt=attempt, outcome="API_ONLINE")
                return result
            except Exception as exc:
                api_error = getattr(exc, "error", None)
                category, retryable = classify_error(type(exc).__name__, str(exc),
                    getattr(api_error, "status", None), getattr(api_error, "code", None))
                self.last_error = f"{type(exc).__name__}: {str(exc)[:400]}"
                self.record("PREFLIGHT_ERROR", attempt=attempt, category=category,
                            retryable=retryable, error_type=type(exc).__name__, error=str(exc)[:600])
                if not retryable or attempt >= self.max_retries:
                    raise
                self.retry_count += 1
                await asyncio.sleep(min(2 ** attempt, 4))
        raise RuntimeError("Preflight recovery exhausted")

    async def execute(self, executor, signal):
        for attempt in range(self.max_retries + 1):
            try:
                result = await executor.execute_signal(signal)
            except Exception as exc:
                api_error = getattr(exc, "error", None)
                category, retryable = classify_error(type(exc).__name__, str(exc),
                    getattr(api_error, "status", None), getattr(api_error, "code", None))
                self.last_error = f"{type(exc).__name__}: {str(exc)[:400]}"
                self.record("EXECUTION_ERROR", attempt=attempt, category=category,
                            retryable=retryable, error_type=type(exc).__name__, error=str(exc)[:600])
                # An exception escaping the executor is never retried: submission
                # stage is unknown, so the only safe action is reconciliation/lockout.
                return {"status": "UNKNOWN", "reason": "Unhandled executor exception; no retry to avoid duplicate order",
                        "error_type": type(exc).__name__, "error": str(exc)[:400]}
            status = result.get("status")
            if status == "RETRYABLE_PRECHECK_ERROR":
                category, retryable = classify_error(result.get("error_type"), result.get("error", ""),
                                                        result.get("http_status"), result.get("api_code"))
                if retryable and attempt < self.max_retries:
                    self.last_error = result.get("error")
                    self.record("SAFE_PRECHECK_RETRY", attempt=attempt + 1, category=category,
                                error_type=result.get("error_type"), error=result.get("error"))
                    self.retry_count += 1
                    await asyncio.sleep(min(2 ** attempt, 4))
                    continue
                self.record("PRECHECK_FAILED_NO_ORDER_SENT", attempt=attempt, category=category, result=result)
                return result
            if status == "OPEN":
                self.record("ORDER_CONFIRMED_OPEN", attempt=attempt, result=result)
                return result
            if status == "REJECTED":
                category, retryable = classify_error(result.get("submit_error_type"), result.get("submit_error", ""),
                                                        result.get("submit_http_status"), result.get("submit_api_code"))
                safe_absence = result.get("reconciliation") == "CONFIRMED_NOT_FOUND"
                if retryable and safe_absence and attempt < self.max_retries:
                    self.last_error = result.get("submit_error", "Transient submission failure")
                    self.record("ORDER_RETRY_SCHEDULED", attempt=attempt + 1, category=category,
                                client_id=result.get("client_id"), same_idempotency_key=True)
                    self.retry_count += 1
                    await asyncio.sleep(min(2 ** attempt, 4))
                    continue
                self.record("ORDER_NOT_SENT_OR_REJECTED", attempt=attempt, category=category,
                            safe_absence=safe_absence, result=result)
                return result
            if status == "UNKNOWN":
                self.last_error = result.get("reason")
                self.record("ORDER_UNKNOWN_LOCKED", attempt=attempt, result=result)
                return result
            self.record("EXECUTION_RESULT", attempt=attempt, result=result)
            return result
        return {"status": "REJECTED", "reason": "Recovery retry budget exhausted"}