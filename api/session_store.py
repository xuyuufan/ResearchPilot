"""Process-local storage for web workflow sessions."""

from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import Lock, RLock
from time import monotonic
from uuid import uuid4

from models.schemas import FullTextAcquisitionResult, SessionBundle


class SessionNotFoundError(KeyError):
    """The session is absent or expired."""


class SessionCapacityError(RuntimeError):
    """Every slot is occupied by a session with an outstanding request."""


@dataclass(slots=True)
class Session:
    session_id: str
    state: dict[str, object] = field(repr=False)
    pre_upload: dict[str, FullTextAcquisitionResult | None] = field(default_factory=dict, repr=False)
    cached_demo: SessionBundle | None = field(default=None, repr=False)
    retrieval_overrides: dict[str, str] = field(default_factory=dict, repr=False)
    _lock: RLock = field(default_factory=RLock, init=False, repr=False)
    _last_used: float = field(default_factory=lambda: monotonic(), init=False, repr=False)
    _leases: int = field(default=0, init=False, repr=False)


class SessionStore:
    def __init__(self, max_sessions: int = 64, ttl_seconds: float = 3600) -> None:
        if max_sessions < 1 or ttl_seconds <= 0:
            raise ValueError("Session capacity and TTL must be positive")
        self.max_sessions = max_sessions
        self.ttl_seconds = ttl_seconds
        self._sessions: OrderedDict[str, Session] = OrderedDict()
        self._lock = Lock()

    def create(self, state: dict[str, object]) -> Session:
        with self._lock:
            self._prune_expired(monotonic())
            if len(self._sessions) >= self.max_sessions:
                oldest_idle = next((entry for entry in self._sessions.values() if not entry._leases), None)
                if oldest_idle is None:
                    raise SessionCapacityError
                del self._sessions[oldest_idle.session_id]
            session = Session(session_id=str(uuid4()), state=state)
            self._sessions[session.session_id] = session
            return session

    @contextmanager
    def access(self, session_id: str) -> Iterator[Session]:
        with self._lock:
            self._prune_expired(monotonic())
            session = self._sessions.get(session_id)
            if session is None:
                raise SessionNotFoundError(session_id)
            # Pin waiting callers as well as the caller holding the session lock.
            session._leases += 1
        try:
            with session._lock:
                yield session
        finally:
            with self._lock:
                session._leases -= 1
                session._last_used = monotonic()
                self._sessions.move_to_end(session_id)

    def _prune_expired(self, now: float) -> None:
        # Called with the catalog lock held. The bounded scan visits at most 64 entries by default.
        expired = [
            sid for sid, session in self._sessions.items()
            if not session._leases and now - session._last_used >= self.ttl_seconds
        ]
        for sid in expired:
            del self._sessions[sid]
