"""Shared external HTTP client and structured service exceptions."""

from __future__ import annotations

import logging
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger("routing")


class ExternalServiceError(Exception):
    """Base exception for external API integration failures."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 502,
        code: str = "external_service_error",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class ExternalServiceConfigError(ExternalServiceError):
    """Raised when required external API configuration (e.g. API key) is missing."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=503, code="service_not_configured")


class LocationNotFoundError(ExternalServiceError):
    """Raised when geocoding yields no matching coordinates for an address/place."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=422, code="location_not_found")


class RouteNotFoundError(ExternalServiceError):
    """Raised when the routing engine cannot compute a drivable route."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=422, code="route_not_found")


def _extract_error_detail(response: requests.Response) -> str:
    """Safely extract a concise error message from an upstream JSON/text response."""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            for key in ("message", "reason", "error"):
                val = payload.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    except ValueError:
        pass
    text = (response.text or "").strip()
    return text[:200] if text else f"HTTP {response.status_code}"


def request_json(
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float | None = None,
    service_name: str = "External API",
) -> Any:
    """Execute an HTTP request with timeouts, safe logging, and normalized errors."""
    effective_timeout = (
        float(timeout)
        if timeout is not None
        else float(getattr(settings, "EXTERNAL_API_TIMEOUT_SECONDS", 15.0))
    )

    try:
        response = requests.request(
            method=method.upper(),
            url=url,
            params=params,
            json=json_body,
            headers=headers,
            timeout=effective_timeout,
        )
    except requests.Timeout as exc:
        logger.warning("%s request timed out after %.1fs (%s)", service_name, effective_timeout, url)
        raise ExternalServiceError(
            f"{service_name} timed out after {effective_timeout:.0f} seconds.",
            status_code=504,
            code="upstream_timeout",
        ) from exc
    except requests.RequestException as exc:
        logger.error("%s connection error (%s): %s", service_name, url, exc.__class__.__name__)
        raise ExternalServiceError(
            f"Unable to reach {service_name}. Please try again shortly.",
            status_code=502,
            code="upstream_connection_error",
        ) from exc

    if response.status_code in (401, 403):
        logger.error("%s authentication failed (HTTP %s)", service_name, response.status_code)
        raise ExternalServiceError(
            f"{service_name} authentication failed. Check server API credentials.",
            status_code=502,
            code="upstream_auth_error",
        )

    if response.status_code == 429:
        logger.warning("%s rate limit exceeded", service_name)
        raise ExternalServiceError(
            f"{service_name} rate limit exceeded. Please wait and retry.",
            status_code=429,
            code="upstream_rate_limit",
        )

    if response.status_code == 400:
        detail = _extract_error_detail(response)
        logger.warning("%s rejected request (HTTP 400): %s", service_name, detail)
        raise ExternalServiceError(
            f"{service_name} rejected the request: {detail}",
            status_code=400,
            code="upstream_bad_request",
        )

    if response.status_code >= 400:
        detail = _extract_error_detail(response)
        logger.error("%s failed with HTTP %s: %s", service_name, response.status_code, detail)
        raise ExternalServiceError(
            f"{service_name} returned an unexpected error (HTTP {response.status_code}).",
            status_code=502,
            code="upstream_http_error",
        )

    try:
        return response.json()
    except ValueError as exc:
        logger.error("%s returned invalid JSON", service_name)
        raise ExternalServiceError(
            f"{service_name} returned an invalid JSON response.",
            status_code=502,
            code="upstream_invalid_json",
        ) from exc
