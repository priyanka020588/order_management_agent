"""HTTP client for the Restful Booker order/booking API."""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

from .logging_config import configure_logging, log_trace, preview, redact_body, redact_headers

DEFAULT_BASE_URL = "https://restful-booker.herokuapp.com"
DEFAULT_USERNAME = "admin"
DEFAULT_PASSWORD = "password123"

log = logging.getLogger(__name__)


def _is_health_url(url: str) -> bool:
    return url.rstrip("/").endswith("/ping")


def _log_http_request(request: httpx.Request) -> None:
    method = request.method.upper()
    url = str(request.url)
    if _is_health_url(url):
        return
    raw_body = request.content.decode("utf-8", errors="replace") if request.content else ""
    log.info(
        "[HTTP %s] url=%s params=%s body=%s headers=%s",
        method,
        url,
        preview(dict(request.url.params)),
        preview(redact_body(raw_body)),
        preview(redact_headers(request.headers)),
    )
    if url.rstrip("/").endswith("/auth"):
        log_trace(
            "mcp_auth",
            action="login",
            method=method,
            url=url,
            body=redact_body(raw_body),
        )
    else:
        log_trace(
            "mcp_http",
            direction="request",
            method=method,
            url=url,
            body=redact_body(raw_body),
        )


def _log_http_response(response: httpx.Response) -> None:
    try:
        if not response.is_stream_consumed:
            response.read()
        body = response.text
    except Exception as err:
        body = f"<unreadable:{err}>"
    url = str(response.request.url)
    if _is_health_url(url):
        return
    log.info(
        "[RESPONSE] status=%s url=%s preview=%s",
        response.status_code,
        url,
        preview(body),
    )
    if url.rstrip("/").endswith("/auth"):
        log_trace(
            "mcp_auth",
            action="login_result",
            method=response.request.method.upper(),
            url=url,
            status=response.status_code,
            authenticated=response.status_code == 200,
            preview=redact_body(body),
        )
    else:
        log_trace(
            "mcp_http",
            direction="response",
            method=response.request.method.upper(),
            url=url,
            status=response.status_code,
            preview=redact_body(body),
        )


class BookerClient:
    def __init__(
        self,
        base_url: str | None = None,
        username: str | None = None,
        password: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        configure_logging()
        self.base_url = (base_url or os.environ.get("BOOKER_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.username = username or os.environ.get("BOOKER_USERNAME") or DEFAULT_USERNAME
        self.password = password or os.environ.get("BOOKER_PASSWORD") or DEFAULT_PASSWORD
        self._token: str | None = None
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            event_hooks={
                "request": [_log_http_request],
                "response": [_log_http_response],
            },
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> BookerClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def ping(self) -> dict[str, Any]:
        response = self._http.get("/ping")
        return self._result(response, expect=(201,))

    def authenticate(self) -> dict[str, Any]:
        response = self._http.post(
            "/auth",
            json={"username": self.username, "password": self.password},
            headers={"Content-Type": "application/json"},
        )
        result = self._result(response, expect=(200,))
        token = ""
        if result["ok"] and isinstance(result["data"], dict):
            token = str(result["data"].get("token") or "")
        if not token:
            self._token = None
            result["ok"] = False
            result["error"] = result.get("error") or "Auth succeeded but no token was returned."
            log.warning("[AUTH] Booker login returned no token status=%s", result.get("status"))
            return result
        self._token = token
        result["data"] = {"authenticated": True}
        return result

    def list_bookings(
        self,
        firstname: str | None = None,
        lastname: str | None = None,
        checkin: str | None = None,
        checkout: str | None = None,
    ) -> dict[str, Any]:
        params = {
            key: value
            for key, value in {
                "firstname": firstname,
                "lastname": lastname,
                "checkin": checkin,
                "checkout": checkout,
            }.items()
            if value
        }
        response = self._http.get("/booking", params=params, headers={"Accept": "application/json"})
        return self._result(response, expect=(200,))

    def get_booking(self, booking_id: int) -> dict[str, Any]:
        response = self._http.get(
            f"/booking/{booking_id}",
            headers={"Accept": "application/json"},
        )
        return self._result(response, expect=(200,))

    def create_booking(self, booking: dict[str, Any]) -> dict[str, Any]:
        response = self._http.post(
            "/booking",
            json=booking,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        return self._result(response, expect=(200,))

    def patch_booking(self, booking_id: int, updates: dict[str, Any]) -> dict[str, Any]:
        auth = self._auth_headers()
        if not auth["ok"]:
            return auth
        response = self._http.patch(
            f"/booking/{booking_id}",
            json=updates,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                **auth["headers"],
            },
        )
        return self._result(response, expect=(200,))

    def replace_booking(self, booking_id: int, booking: dict[str, Any]) -> dict[str, Any]:
        auth = self._auth_headers()
        if not auth["ok"]:
            return auth
        response = self._http.put(
            f"/booking/{booking_id}",
            json=booking,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                **auth["headers"],
            },
        )
        return self._result(response, expect=(200,))

    def delete_booking(self, booking_id: int) -> dict[str, Any]:
        auth = self._auth_headers()
        if not auth["ok"]:
            return auth
        response = self._http.delete(
            f"/booking/{booking_id}",
            headers={
                "Content-Type": "application/json",
                **auth["headers"],
            },
        )
        result = self._result(response, expect=(201,))
        if result["ok"]:
            result["data"] = {"bookingid": booking_id, "deleted": True, "body": result["data"]}
        return result

    def _auth_headers(self) -> dict[str, Any]:
        if not self._token:
            auth = self.authenticate()
            if not auth["ok"]:
                return auth
        return {"ok": True, "headers": {"Cookie": f"token={self._token}"}}

    def _result(self, response: httpx.Response, expect: tuple[int, ...]) -> dict[str, Any]:
        data: Any
        text = response.text
        try:
            data = response.json()
        except ValueError:
            data = text
        ok = response.status_code in expect
        result: dict[str, Any] = {
            "ok": ok,
            "status": response.status_code,
            "data": data,
        }
        if not ok:
            result["error"] = f"HTTP {response.status_code}: {text[:300]}"
            log.warning(
                "[HTTP] %s %s unexpected status=%s",
                response.request.method.upper(),
                response.request.url,
                response.status_code,
            )
        return result
