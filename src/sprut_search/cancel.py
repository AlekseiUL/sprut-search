"""Cooperative cancellation of new provider requests within one agent call."""

from concurrent.futures import CancelledError
from contextvars import ContextVar
from threading import Event

current_cancel_event: ContextVar[Event | None] = ContextVar("sprut_cancel", default=None)


def checkpoint() -> None:
    event = current_cancel_event.get()
    if event is not None and event.is_set():
        raise CancelledError()
