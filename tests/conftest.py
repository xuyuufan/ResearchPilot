import socket

import httpx
import pytest


@pytest.fixture(autouse=True)
def forbid_live_network(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Tests must use offline mocks for every network call")

    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    for key in (
        "LLM_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY", "OPENALEX_API_KEY",
        "SEMANTIC_SCHOLAR_API_KEY", "GITHUB_TOKEN",
    ):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def mock_http(monkeypatch):
    original_init = httpx.Client.__init__

    def install(handler):
        def init(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            original_init(self, *args, **kwargs)

        monkeypatch.setattr(httpx.Client, "__init__", init)

    return install
