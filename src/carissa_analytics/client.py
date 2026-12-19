from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Tuple

DEFAULT_HOST = "https://api.carissa.io"
BATCH_MAX = 100

# (method, url, headers, body, timeout) -> (status, body)
Transport = Callable[[str, str, Dict[str, str], bytes, float], Tuple[int, str]]


class AnalyticsError(Exception):
    """Raised only by a client created with ``raise_errors=True``.

    ``status`` is the HTTP status (0 = no answer) and ``code`` Carissa's code, e.g. ``analytics_no_credits``.
    """

    def __init__(self, message: str, status: int = 0, code: Optional[str] = None):
        super().__init__(message)
        self.status = status
        self.code = code


def _urllib_transport(method: str, url: str, headers: Dict[str, str], body: bytes, timeout: float) -> Tuple[int, str]:
    request = urllib.request.Request(url, data=body if method == "POST" else None, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (https host, set by the caller)
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:  # 4xx / 5xx still carry Carissa's JSON answer
        return error.code, error.read().decode("utf-8", "replace")


class Client:
    """Sends events to Carissa with your analytics credentials (dashboard -> Analytics -> Credentials).

    The secret must never reach a browser or a repository: read it from the environment.

    By default a failure never breaks your request: the call returns ``False`` and ``last_error`` says why.
    Pass ``raise_errors=True`` to get an :class:`AnalyticsError` instead.
    """

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        *,
        host: str = DEFAULT_HOST,
        timeout: float = 3.0,
        raise_errors: bool = False,
        transport: Optional[Transport] = None,
    ) -> None:
        self._client_id = client_id if client_id is not None else os.environ.get("CARISSA_ANALYTICS_CLIENT_ID", "")
        self._client_secret = client_secret if client_secret is not None else os.environ.get("CARISSA_ANALYTICS_CLIENT_SECRET", "")
        self._host = host.rstrip("/")
        self._timeout = timeout
        self._raise = raise_errors
        self._transport: Transport = transport or _urllib_transport
        self.last_error: Optional[str] = None

    def track(self, key: str, fields: Optional[Mapping[str, Any]] = None, user_id: Optional[str] = None) -> bool:
        """One event. ``fields``: up to 50 scalar values (str, int, float, bool, None), names ``A-Za-z0-9_.-``,
        strings up to 255 characters. ``user_id`` is your own id of the person (leave it out for no session)."""
        return self._post("/api/v1/public/analytics/events", self._event(key, fields, user_id))

    def track_many(self, events: Iterable[Mapping[str, Any]]) -> bool:
        """Up to 100 events at once, all or nothing. Each item: ``{"key": "signup", "user_id": "u1", "fields": {...}}``
        or the flat form ``{"key": "signup", "plan": "pro"}``."""
        items = list(events)
        if not items:
            return True
        if len(items) > BATCH_MAX:
            return self._fail("At most %d events per call." % BATCH_MAX, 0, "analytics_too_many_events")
        body = []
        for item in items:
            if isinstance(item.get("fields"), Mapping):
                fields = item["fields"]
            else:
                fields = {k: v for k, v in item.items() if k not in ("key", "user_id", "fields")}
            user = item.get("user_id")
            body.append(self._event(str(item.get("key", "")), fields, None if user is None else str(user)))
        return self._post("/api/v1/public/analytics/events/batch", {"events": body})

    def check(self) -> Optional[Dict[str, Any]]:
        """Checks the credentials and reads the balance (``organization_id``, ``events_left``...); ``None`` on failure."""
        status, body = self._request("GET", "/api/v1/public/analytics", None)
        if not self._accepted(status, body):
            return None
        response = self._decode(body).get("response")
        return response if isinstance(response, dict) else {}

    @staticmethod
    def _event(key: str, fields: Optional[Mapping[str, Any]], user_id: Optional[str]) -> Dict[str, Any]:
        # The event's own handle and user always win over same-named fields.
        event = {k: v for k, v in (fields or {}).items() if k not in ("key", "user_id")}
        event["key"] = key
        if user_id:
            event["user_id"] = user_id
        return event

    def _post(self, path: str, payload: Mapping[str, Any]) -> bool:
        try:
            data = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        except (TypeError, ValueError) as error:
            return self._fail("The event could not be encoded as JSON: %s" % error, 0, "analytics_encode")
        status, body = self._request("POST", path, data)
        return self._accepted(status, body)

    def _request(self, method: str, path: str, data: Optional[bytes]) -> Tuple[int, str]:
        if not self._client_id or not self._client_secret:
            self._fail("Missing analytics credentials (client id and secret).", 0, "analytics_credentials")
            return 0, ""
        headers = {
            "X-Client-Id": self._client_id,
            "X-Client-Secret": self._client_secret,
            "Accept": "application/json",
            "User-Agent": "carissa-analytics-python/0.1",
        }
        if method == "POST":
            headers["Content-Type"] = "application/json"
        try:
            return self._transport(method, self._host + path, headers, data or b"", self._timeout)
        except AnalyticsError:
            raise
        except Exception as error:  # network down, timeout, DNS...
            self._fail("Carissa could not be reached: %s" % error, 0, None)
            return 0, ""

    def _accepted(self, status: int, body: str) -> bool:
        if 200 <= status < 300:
            self.last_error = None
            return True
        if status == 0 and self.last_error is not None:
            return False  # _request already failed
        decoded = self._decode(body)
        errors = decoded.get("errors")
        code = errors.get("error") if isinstance(errors, dict) else None
        suffix = " (%s)" % code if code else ""
        return self._fail("Carissa answered %d%s." % (status, suffix), status, code if isinstance(code, str) else None)

    @staticmethod
    def _decode(body: str) -> Dict[str, Any]:
        try:
            decoded = json.loads(body)
        except ValueError:
            return {}
        return decoded if isinstance(decoded, dict) else {}

    def _fail(self, message: str, status: int, code: Optional[str]) -> bool:
        self.last_error = message
        if self._raise:
            raise AnalyticsError(message, status, code)
        return False
