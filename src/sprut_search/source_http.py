"""Bounded, read-only transport shared by the public API adapters."""

import http.client
import json
import re
import ssl
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import __version__, quota
from .cancel import checkpoint

BASE = {
    "crossref": "https://api.crossref.org/works",
    "datacite": "https://api.datacite.org/dois",
    "europe_pmc": "https://www.ebi.ac.uk/europepmc/webservices/rest",
    "eric": "https://api.ies.ed.gov/eric/",
}
METADATA_TIMEOUT = 18
FULL_TEXT_TIMEOUT = 25
MAX_RUN_SECONDS = 65
MAX_RUN_ATTEMPTS = 12
_MAX_JSON = 3_000_000
_MAX_XML = 5_000_000
_cooldowns = {}
_lock = threading.Lock()
_window = ContextVar("sprut_request_window", default=None)
_peer_reserve = ContextVar("sprut_peer_reserve", default=None)
_next_request = {}
_intervals = {"eutils.ncbi.nlm.nih.gov": 0.4, "doaj.org": 0.55,
              "api.github.com": 1.0, "api.biorxiv.org": 1.0, "www.openml.org": 0.55,
              "www.ncbi.nlm.nih.gov": 0.4, "openlibrary.org": 1.1, "index.commoncrawl.org": 1.1,
              "rest.kegg.jp": 0.4, "www.guidetopharmacology.org": 1.1}


def attempts():
    window = _window.get()
    return window["attempts"] if window else 0


def requested_hosts():
    window = _window.get()
    return window["hosts"] if window else []


def valid_budget(seconds):
    return type(seconds) is int and 1 <= seconds <= MAX_RUN_SECONDS


def run_deadline():
    """Absolute end of the current bounded run, including its nested operations."""
    return _window.get()["deadline"]


@contextmanager
def reserve_for_second_study(reserve):
    """Let the first study use up to half the remaining time and HTTP attempts."""
    if not reserve:
        yield
        return
    start = time.monotonic()
    used = attempts()
    cutoff = start + max(0, run_deadline() - start) / 2
    token = _peer_reserve.set((cutoff, used + (MAX_RUN_ATTEMPTS - used) // 2))
    try:
        yield
    finally:
        _peer_reserve.reset(token)


def request_deadline(deadline):
    reserve = _peer_reserve.get()
    return min(deadline, reserve[0]) if reserve else deadline


@contextmanager
def reserve_pacing_interval(interval):
    """Set aside a required provider wait in the existing opt-in budget."""
    window = _window.get()
    if not window or not window["custom_budget"]:
        yield None
        return
    original = window["deadline"]
    window["deadline"] -= interval
    try:
        yield window["deadline"]
    finally:
        window["deadline"] = original


def deadline_reason(deadline):
    window = _window.get()
    reserve = _peer_reserve.get()
    if reserve and deadline == reserve[0] and deadline < window["deadline"]:
        return "study_time_budget_exhausted"
    if window and deadline == window["deadline"]:
        return "time_budget_exhausted" if window["custom_budget"] else "budget_exhausted"
    return "timeout"


def bounded_run(method):
    """Share one deadline and HTTP-attempt limit across providers, retries and nested calls."""
    @wraps(method)
    def wrapper(*args, **kwargs):
        if _window.get() is not None:
            return method(*args, **kwargs)
        seconds = kwargs.get("budget_seconds")
        custom = valid_budget(seconds)
        window = {"deadline": time.monotonic() + (seconds if custom else MAX_RUN_SECONDS),
                  "custom_budget": custom, "attempts": 0, "hosts": []}
        token = _window.set(window)
        try:
            report = method(*args, **kwargs)
            report["http_requests"] = window["attempts"]
            return report
        finally:
            _window.reset(token)
    return wrapper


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
    expected_length = getattr(response, "length", None)
    data = bytearray()
    while len(data) <= size:
        checkpoint()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise SourceError(provider, deadline_reason(deadline))
        # urllib's body-read timeout is otherwise the timeout from the initial connection.
        if isinstance(response, http.client.HTTPResponse) and response.fp is not None:
            sock = getattr(getattr(response.fp, "raw", None), "_sock", None)
            if sock is not None:
                sock.settimeout(min(sock.gettimeout() or remaining, remaining))
        part = response.read1(min(65536, size + 1 - len(data)))
        if not part:
            # HTTPResponse.read1() can return EOF before the advertised Content-Length.
            # Route truncated bodies through the ordinary bounded connection retry.
            if isinstance(expected_length, int) and len(data) < expected_length:
                raise http.client.IncompleteRead(b"", expected_length - len(data))
            return bytes(data)
        data.extend(part)
    raise SourceError(provider, "response_too_large")


def fetch(provider, url, *, xml=False, prefixes=None, headers=None):
    if prefixes is None and provider not in BASE:
        raise ValueError("unknown provider")
    dest = urlsplit(url)
    allowed = [urlsplit(p) for p in (prefixes if prefixes is not None else [BASE[provider]])]
    escaped_path = unquote(dest.path)
    if (dest.scheme != "https" or dest.username is not None or dest.fragment
            or any(piece in {".", ".."} for piece in escaped_path.split("/"))
            or not any(dest.netloc == p.netloc and
                       (dest.path == p.path or dest.path.startswith(p.path.rstrip("/") + "/")) for p in allowed)):
        raise SourceError(provider, "blocked_endpoint")
    request = Request(url, headers={
        "Accept": "application/xml" if xml else "application/json",
        "User-Agent": f"sprut-search/{__version__}",
        **(headers or {}),
    })
    timeout = FULL_TEXT_TIMEOUT if xml else METADATA_TIMEOUT
    deadline = time.monotonic() + timeout + 4
    window = _window.get()
    if window:
        deadline = request_deadline(min(deadline, window["deadline"]))
    for attempt in range(2):
        checkpoint()
        with _lock:
            until, reason = _cooldowns.get(provider, (0, ""))
            if until > time.monotonic():
                # A concurrent caller can establish a cooldown before our retry.
                # Report "not called" only if we have made no HTTP attempt.
                raise SourceError(provider, reason if attempt else "cooldown")
        if dest.hostname in _intervals:
            with _lock:
                start = max(time.monotonic(), _next_request.get(dest.hostname, 0))
                if start >= deadline:
                    raise SourceError(provider, deadline_reason(deadline))
                _next_request[dest.hostname] = start + _intervals[dest.hostname]
            time.sleep(max(0, start - time.monotonic()))
            checkpoint()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise SourceError(provider, deadline_reason(deadline))
        if window:
            if window["attempts"] >= MAX_RUN_ATTEMPTS:
                raise SourceError(provider, "budget_exhausted")
            reserve = _peer_reserve.get()
            if reserve and window["attempts"] >= reserve[1]:
                raise SourceError(provider, "study_request_budget_exhausted")
        try:
            quota.reserve(dest.hostname)
        except quota.LimitReached as exc:
            raise SourceError(provider, str(exc)) from None
        try:
            with quota.connection_slot(dest.hostname, deadline):
                checkpoint()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise SourceError(provider, deadline_reason(deadline))
                opener = build_opener(_NoRedirects())
                if window:
                    window["attempts"] += 1
                    window["hosts"].append(dest.hostname)
                try:
                    with opener.open(request, timeout=min(timeout, remaining)) as response:
                        return _read_limited(response, provider, _MAX_XML if xml else _MAX_JSON, deadline)
                except HTTPError as error:
                    error.close()
                    raise
        except quota.SlotTimeout:
            reason = deadline_reason(deadline)
            raise SourceError(provider, "provider_slot_unavailable" if reason == "timeout" else reason) from None
        except quota.LimitReached as exc:
            raise SourceError(provider, str(exc)) from None
        except HTTPError as error:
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
                if code == "timeout" and time.monotonic() >= deadline:
                    code = deadline_reason(deadline)
                raise SourceError(provider, code) from None
            if attempt:
                raise SourceError(provider, "unavailable") from None
            delay = None
        checkpoint()
        pause = max(0.3, delay or 0)
        if time.monotonic() + pause >= deadline:
            raise SourceError(provider, deadline_reason(deadline))
        time.sleep(pause)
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
