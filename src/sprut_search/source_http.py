"""Bounded, read-only transport shared by the public API adapters."""

import http.client
import json
import re
import ssl
import threading
import time
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .cancel import checkpoint

BASE = {
    "crossref": "https://api.crossref.org/works",
    "datacite": "https://api.datacite.org/dois",
    "europe_pmc": "https://www.ebi.ac.uk/europepmc/webservices/rest",
    "eric": "https://api.ies.ed.gov/eric/",
}
METADATA_TIMEOUT = 18
FULL_TEXT_TIMEOUT = 25
_MAX_JSON = 3_000_000
_MAX_XML = 5_000_000
_cooldowns = {}
_lock = threading.Lock()


class SourceError(Exception):
    """Safe diagnostic for inclusion in reports, with no response body or query."""

    def __init__(self, provider, code):
        self.provider = provider
        self.code = code
        super().__init__(f"{provider}: {code}")


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _retry_after(value):
    if value:
        if re.fullmatch(r"[0-9]{1,8}", value.strip()):
            return int(value)
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError):
            pass
    return None


def _read_limited(response, provider, size, deadline):
    data = bytearray()
    while len(data) <= size:
        checkpoint()
        if time.monotonic() >= deadline:
            raise SourceError(provider, "timeout")
        part = response.read1(min(65536, size + 1 - len(data)))
        if not part:
            return bytes(data)
        data.extend(part)
    raise SourceError(provider, "response_too_large")


def fetch(provider, url, *, xml=False):
    if provider not in BASE:
        raise ValueError("unknown provider")
    dest = urlsplit(url)
    allowed = urlsplit(BASE[provider])
    escaped_path = unquote(dest.path)
    if (dest.scheme != "https" or dest.netloc != allowed.netloc or dest.fragment
            or any(piece in {".", ".."} for piece in escaped_path.split("/"))
            or (dest.path != allowed.path and not dest.path.startswith(allowed.path.rstrip("/") + "/"))):
        raise SourceError(provider, "blocked_endpoint")
    request = Request(url, headers={
        "Accept": "application/xml" if xml else "application/json",
        "User-Agent": "sprut-search/0.1.0",
    })
    opener = build_opener(_NoRedirects())
    timeout = FULL_TEXT_TIMEOUT if xml else METADATA_TIMEOUT
    deadline = time.monotonic() + timeout + 4
    for attempt in range(2):
        checkpoint()
        with _lock:
            until, reason = _cooldowns.get(provider, (0, ""))
            if until > time.monotonic():
                # A concurrent caller can establish a cooldown before our retry.
                # Report "not called" only if we have made no HTTP attempt.
                raise SourceError(provider, reason if attempt else "cooldown")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise SourceError(provider, "timeout")
        try:
            with opener.open(request, timeout=min(timeout, remaining)) as response:
                return _read_limited(response, provider, _MAX_XML if xml else _MAX_JSON, deadline)
        except HTTPError as error:
            with error:
                delay = _retry_after(error.headers.get("Retry-After"))
                if error.code == 429 or (error.code == 503 and (delay or 0) > 2):
                    reason = "rate_limited" if error.code == 429 else "unavailable"
                    with _lock:
                        until = time.monotonic() + (delay if delay is not None else 30)
                        if until > _cooldowns.get(provider, (0, ""))[0]:
                            _cooldowns[provider] = (until, reason)
                    raise SourceError(provider, reason) from None
                if error.code == 404:
                    return None
                if error.code in (401, 403):
                    raise SourceError(provider, "access_denied") from None
                if error.code not in (502, 503, 504) or attempt or (delay or 0) > 2:
                    raise SourceError(provider, "unavailable") from None
        except (TimeoutError, URLError, OSError, http.client.HTTPException) as error:
            if isinstance(getattr(error, "reason", error), (TimeoutError, ssl.SSLError)):
                code = "timeout" if isinstance(getattr(error, "reason", error), TimeoutError) else "tls_error"
                raise SourceError(provider, code) from None
            if attempt:
                raise SourceError(provider, "unavailable") from None
            delay = None
        checkpoint()
        time.sleep(max(0.3, delay or 0))
    raise SourceError(provider, "unavailable")


def fetch_json(provider, url):
    raw = fetch(provider, url)
    if raw is None:
        return None
    try:
        obj = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError):
        raise SourceError(provider, "invalid_response") from None
    if not isinstance(obj, dict):
        raise SourceError(provider, "invalid_response")
    return obj
