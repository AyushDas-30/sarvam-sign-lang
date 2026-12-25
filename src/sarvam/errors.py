"""Typed error hierarchy for SignSetu Sarvam integrations."""

from __future__ import annotations


class SarvamIntegrationError(Exception):
    """Base error with safe user-facing recovery guidance (never includes secrets)."""

    code: str = "sarvam_error"
    http_status: int = 502
    retryable: bool = False

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        http_status: int | None = None,
        retryable: bool | None = None,
        recovery_action: str = "Keep the current draft and retry manually if needed.",
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = http_status
        if retryable is not None:
            self.retryable = retryable
        self.recovery_action = recovery_action
        self.retry_after_seconds = retry_after_seconds

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "error": self.code,
            "message": str(self),
            "retryable": self.retryable,
            "recovery_action": self.recovery_action,
        }
        if self.retry_after_seconds is not None:
            payload["retry_after_seconds"] = self.retry_after_seconds
        return payload


class AuthError(SarvamIntegrationError):
    code = "auth_error"
    http_status = 401
    retryable = False


class DepletedCreditsError(SarvamIntegrationError):
    code = "credits_depleted"
    http_status = 402
    retryable = False


class RateLimitError(SarvamIntegrationError):
    code = "rate_limited"
    http_status = 429
    retryable = True


class TimeoutError_(SarvamIntegrationError):
    code = "timeout"
    http_status = 504
    retryable = True


class MalformedResponseError(SarvamIntegrationError):
    code = "malformed_response"
    http_status = 502
    retryable = False


class UnsupportedOptionError(SarvamIntegrationError):
    code = "unsupported_option"
    http_status = 400
    retryable = False


class AudioValidationError(SarvamIntegrationError):
    code = "invalid_audio"
    http_status = 400
    retryable = False


class TTSFailureError(SarvamIntegrationError):
    code = "tts_failed"
    http_status = 502
    retryable = True


class NetworkBlockedError(SarvamIntegrationError):
    code = "network_blocked"
    http_status = 503
    retryable = False


class OfflineModeError(SarvamIntegrationError):
    code = "offline_demo_mode"
    http_status = 503
    retryable = False


class StaleRevisionError(SarvamIntegrationError):
    code = "stale_revision"
    http_status = 409
    retryable = False


class ConfirmationRequiredError(SarvamIntegrationError):
    code = "confirmation_required"
    http_status = 400
    retryable = False
