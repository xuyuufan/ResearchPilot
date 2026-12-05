"""Report progress to a sink bound to the current execution context."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

ProgressSink = Callable[[str, dict[str, object]], None]
_sink: ContextVar[ProgressSink | None] = ContextVar("progress_sink", default=None)


@contextmanager
def progress_scope(sink: ProgressSink) -> Iterator[None]:
    """Send events as (name, payload) pairs for the duration of this scope."""
    token = _sink.set(sink)
    try:
        yield
    finally:
        _sink.reset(token)


def progress_active() -> bool:
    return _sink.get() is not None


def emit_progress(event: str, **payload: object) -> None:
    sink = _sink.get()
    if sink is not None:
        sink(event, payload)
