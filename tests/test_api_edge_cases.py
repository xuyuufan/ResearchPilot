"""Regression proofs for the web API contract."""

import pytest

from test_api import offline_asgi, offline_live


pytestmark = pytest.mark.usefixtures("offline_asgi")


@pytest.fixture
def api_case(tmp_path):
    from fastapi.testclient import TestClient

    from api.server import create_app
    from services.config import AppConfig
    from services.workflow_engine import load_cached_demo

    demo, config = load_cached_demo(), AppConfig()
    with TestClient(create_app(config=config, dist_dir=tmp_path / "absent"),
                    raise_server_exceptions=False) as client:
        yield client, demo, config


def _new_demo(client, demo, *, select=True):
    response = client.post("/api/sessions", json={"run_mode": "cached_demo"})
    assert response.status_code == 201, response.text
    url = f"/api/sessions/{response.json()['session_id']}"
    explored = client.post(f"{url}/explore", json={"topic": demo.topic})
    assert explored.status_code == 200, explored.text
    if select:
        selected = client.post(f"{url}/directions/select", json={"direction_id": demo.selected_direction_id})
        assert selected.status_code == 200, selected.text
    return url


def _post_pdf(client, url, pid, filename="private.pdf", content=None):
    from test_pdf import make_pdf

    return client.post(f"{url}/uploads", data={"paper_id": pid},
                       files={"file": (filename, make_pdf() if content is None else content, "application/pdf")})


@pytest.mark.parametrize("paper_id", ["doi:10.18653/v1/2024.example-1", "arxiv:cs/0601001"])
def test_api_loophole_02_slash_identifiers_remain_opaque(api_case, monkeypatch, paper_id):
    from api import server
    from models.schemas import SessionBundle

    client, demo, _ = api_case
    previous_id = demo.key_paper_ids[0]
    demo = SessionBundle.model_validate_json(demo.model_dump_json().replace(previous_id, paper_id))
    monkeypatch.setattr(server, "load_cached_demo", lambda: demo)
    url = _new_demo(client, demo)
    keys = client.put(f"{url}/key-papers", json={"key_paper_ids": demo.key_paper_ids})
    uploaded = _post_pdf(client, url, paper_id)
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["result"]["paper_id"] == paper_id
    assert keys.status_code == 200, keys.text
    reverted = client.post(f"{url}/uploads/revert", json={"paper_id": paper_id})
    assert reverted.status_code == 200, reverted.text
    assert reverted.json()["fulltext_results"][paper_id]["origin"] == demo.fulltext_results[paper_id].origin


@pytest.mark.parametrize("unsafe_base_config", [False, True])
def test_api_loophole_07_consent_is_request_local(api_case, monkeypatch, unsafe_base_config):
    from api import server
    from services import workflow_engine as engine

    client, demo, config = api_case
    config.allow_uploaded_text_to_llm = unsafe_base_config
    calls = []

    def ideate(_direction, ids, _papers, results, request_config):
        engine._require_upload_consent(ids, results, request_config)
        calls.append("ideate")
        return demo.direction_synthesis, demo.ideas

    def plan(idea, synthesis, _papers, results, request_config):
        engine._require_upload_consent(synthesis.analyzed_paper_ids, results, request_config)
        calls.append("plan")
        return demo.research_plans_by_idea_id[idea.idea_id]

    monkeypatch.setattr(server, "run_stage4_analyze_and_ideate", ideate)
    monkeypatch.setattr(server, "run_stage5_generate_plan", plan)
    urls = [_new_demo(client, demo) for _ in range(2)]
    for url in urls:
        assert _post_pdf(client, url, demo.key_paper_ids[0]).status_code == 200
    first, second = urls

    def check_conflict(response):
        assert response.status_code == 409, response.text
        assert response.json()["error"]["details"]["requires_upload_consent"] is True

    unapproved = client.post(f"{first}/ideate", json={"force_live": True})
    if unsafe_base_config:
        assert calls == [], "Server configuration implicitly approved a request without consent"
    approved = client.post(f"{first}/ideate",
                           json={"force_live": True, "allow_uploaded_text_to_llm": True})
    assert approved.status_code == 200, approved.text
    assert approved.json()["run_mode"] == "live"
    request = {"idea_id": demo.ideas[0].idea_id}
    denied_plan = client.post(f"{first}/plan", json=request)
    assert calls == ["ideate"], "Ideation consent leaked into the plan endpoint"
    check_conflict(unapproved)
    check_conflict(denied_plan)
    assert client.post(f"{first}/plan", json={**request, "allow_uploaded_text_to_llm": True}).status_code == 200
    check_conflict(client.post(f"{first}/ideate", json={}))
    check_conflict(client.post(f"{second}/ideate", json={"force_live": True}))
    assert calls == ["ideate", "plan"]
    assert config.allow_uploaded_text_to_llm is unsafe_base_config


def test_api_loophole_08_cached_evidence_tracks_exact_active_results(api_case):
    client, demo, _ = api_case
    url = _new_demo(client, demo)
    original = client.get(url).json()
    assert original["cached_evidence_matches"]
    changed = client.put(f"{url}/key-papers", json={"key_paper_ids": demo.key_paper_ids[::-1]})
    assert changed.status_code == 200, changed.text
    assert changed.json()["cached_evidence_matches"] is False
    assert client.post(f"{url}/ideate").status_code == 409
    assert client.post(f"{url}/restore-cached-evidence").json() == original
    pid = demo.key_paper_ids[0]
    uploaded = _post_pdf(client, url, pid).json()["snapshot"]
    assert uploaded["cached_evidence_matches"] is False
    failed = _post_pdf(client, url, pid, content=b"invalid PDF").json()
    assert failed["result"]["status"] == "parse_failed"
    assert failed["snapshot"] == uploaded
    assert client.post(f"{url}/uploads/revert", json={"paper_id": pid}).json() == original
    ideas = client.post(f"{url}/ideate").json()
    failed = _post_pdf(client, url, pid, content=b"invalid PDF").json()
    assert failed["snapshot"] == ideas


def test_api_loophole_09_partial_bundles_export_without_private_pdf(api_case):
    from models.schemas import EvidenceLevel, SessionBundle

    client, demo, _ = api_case
    url = _new_demo(client, demo, select=False)
    response = client.get(f"{url}/export/json")
    assert response.status_code == 200, response.text
    landscape = SessionBundle.model_validate_json(response.content)
    assert landscape.landscape == demo.landscape
    assert not landscape.ideas and not landscape.fulltext_results
    assert all(paper.evidence_level is not EvidenceLevel.FULL_TEXT for paper in landscape.papers)
    assert client.post(f"{url}/directions/select", json={"direction_id": demo.selected_direction_id}).status_code == 200
    upload = _post_pdf(client, url, demo.key_paper_ids[0], filename="private-stage-three.pdf")
    assert upload.status_code == 200, upload.text
    response = client.get(f"{url}/export/json")
    assert response.status_code == 200, response.text
    evidence = SessionBundle.model_validate_json(response.content)
    assert evidence.selected_direction_id == demo.selected_direction_id
    assert evidence.direction_synthesis is None and not evidence.ideas
    private = evidence.fulltext_results[demo.key_paper_ids[0]].parsed_full_text
    assert private.source_filename is None and not private.pages and not private.full_markdown
    assert all(not section.text for section in private.sections)
    assert "private-stage-three.pdf" not in response.text


@pytest.mark.parametrize("force_live", [False, True])
def test_api_loophole_10_unprepared_preview_and_failed_force_preserve_branch(api_case, monkeypatch, force_live):
    from api import server
    from models.schemas import ErrorCode, ResearchPilotError, ServiceError

    client, demo, _ = api_case
    url = _new_demo(client, demo)
    assert client.post(f"{url}/ideate").status_code == 200
    plan = client.post(f"{url}/plan", json={"idea_id": demo.ideas[0].idea_id})
    assert plan.status_code == 200, plan.text
    before = plan.json()
    unprepared = next(d.direction_id for d in demo.landscape.directions if d.direction_id != demo.selected_direction_id)

    def unavailable(*args):
        raise ResearchPilotError(ServiceError(code=ErrorCode.RP_LLM_TIMEOUT, message="Mock upstream timed out."))

    monkeypatch.setattr(server, "run_stage3_acquire_key_papers", unavailable)
    result = client.post(f"{url}/directions/select", json={"direction_id": unprepared, "force_live": force_live})
    assert client.get(url).json() == before
    if force_live:
        assert result.status_code == 504, result.text
    else:
        assert result.status_code == 200
        assert result.json()["notice"] and not result.json()["prepared_offline"]
        assert result.json()["snapshot"] == before


def test_api_loophole_11_request_validation_has_typed_private_error(api_case):
    from models.schemas import ServiceError

    client, demo, _ = api_case
    url = _new_demo(client, demo)
    responses = [
        client.post(f"{url}/mode", json={"run_mode": "PRIVATE_REQUEST_VALUE"}),
        client.post(f"{url}/ideate", content=b"{", headers={"Content-Type": "application/json"}),
        client.get(f"{url}/export/markdown"),
    ]
    for response in responses:
        assert response.status_code == 422, response.text
        assert set(response.json()) == {"error"}
        ServiceError.model_validate(response.json()["error"])
        assert "PRIVATE_REQUEST_VALUE" not in response.text


@pytest.mark.parametrize(("code", "details", "status"), [
    ("RP_LLM_API_ERROR", {}, 502),
    ("RP_LLM_INVALID_JSON", {}, 502),
    ("RP_LLM_TIMEOUT", {}, 504),
    ("RP_SEARCH_ALL_SOURCES_FAILED", {}, 502),
    ("RP_SEARCH_ALL_SOURCES_FAILED", {"rate_limited": True}, 429),
    ("RP_SEARCH_RATE_LIMITED", {}, 429),
    ("RP_CACHE_LOAD_FAILED", {}, 500),
])
def test_api_loophole_12_unhandled_service_errors_keep_status_and_envelope(api_case, monkeypatch, code, details, status):
    from api import server
    from models.schemas import ResearchPilotError, ServiceError

    client, demo, _ = api_case
    service_error = ServiceError(code=code, message="An offline service failed.", retryable=True, details=details)

    def error():
        raise ResearchPilotError(service_error)

    monkeypatch.setattr(server, "load_cached_demo", error)
    fresh = client.post("/api/sessions").json()
    result = client.post(f"/api/sessions/{fresh['session_id']}/explore", json={"topic": demo.topic})
    assert result.status_code == status, result.text
    assert result.json() == {"error": service_error.model_dump(mode="json")}


def test_api_loophole_12_unexpected_service_failure_stays_private(api_case, monkeypatch):
    from api import server
    from models.schemas import ServiceError

    client, demo, _ = api_case
    fresh = client.post("/api/sessions").json()

    def broken_lookup():
        raise KeyError("PRIVATE_INTERNAL_VALUE")

    monkeypatch.setattr(server, "load_cached_demo", broken_lookup)
    response = client.post(f"/api/sessions/{fresh['session_id']}/explore", json={"topic": demo.topic})
    assert response.status_code == 500, response.text
    ServiceError.model_validate(response.json()["error"])
    assert "PRIVATE_INTERNAL_VALUE" not in response.text


def test_api_loophole_16_repeated_uploads_and_revert_have_one_base(api_case):
    client, demo, _ = api_case
    url = _new_demo(client, demo)
    before = client.get(url).json()
    pid = demo.key_paper_ids[0]
    for name in ("first.pdf", "second.pdf"):
        response = _post_pdf(client, url, pid, filename=name)
        assert response.status_code == 200, response.text
    for _ in range(2):
        response = client.post(f"{url}/uploads/revert", json={"paper_id": pid})
        assert response.status_code == 200, response.text
        assert response.json() == before


def test_api_loophole_18_session_data_excludes_http_caching(api_case):
    client, demo, _ = api_case
    url = _new_demo(client, demo)
    responses = [client.get(url), client.get(f"{url}/export/json"), client.get(f"{url}/export/markdown")]
    for response in responses:
        assert response.headers.get("cache-control") == "no-store"


def test_api_loophole_19_cors_rejections_use_error_envelope(api_case):
    from models.schemas import ServiceError

    client, _, _ = api_case
    headers = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        response = client.options("/api/sessions", headers={**headers, "Origin": origin})
        assert response.status_code == 200
        assert response.headers["Access-Control-Allow-Origin"] == origin
        assert "Access-Control-Allow-Credentials" not in response.headers
    refused = client.options("/api/sessions", headers={**headers, "Origin": "https://example.invalid"})
    assert refused.status_code == 400
    assert "Access-Control-Allow-Origin" not in refused.headers
    assert set(refused.json()) == {"error"}
    ServiceError.model_validate(refused.json()["error"])


@pytest.mark.parametrize(("path", "body"), [
    ("reset", {"stage": True}),
    ("reset", {"stage": 2.0}),
    ("ideate", {"allow_uploaded_text_to_llm": "true", "force_live": "true"}),
    ("plan", {"idea_id": "idea_1", "allow_uploaded_text_to_llm": 1}),
    ("directions/select", {"direction_id": "dir_1", "force_live": "false"}),
])
def test_api_loophole_20_json_consent_and_stage_types_are_strict(api_case, path, body):
    client, demo, _ = api_case
    url = _new_demo(client, demo, select=False)
    response = client.post(f"{url}/{path}", json=body)
    assert response.status_code == 422, response.text[:200]


def test_api_loophole_21_reset_cannot_advance_workflow(api_case):
    client, _, _ = api_case
    initial = client.post("/api/sessions").json()
    url = f"/api/sessions/{initial['session_id']}"
    response = client.post(f"{url}/reset", json={"stage": 5})
    assert client.get(url).json() == initial
    assert response.status_code == 409, response.text


def test_api_loophole_01_oversize_upload_stops_consuming_body(monkeypatch):
    import asyncio

    import httpx
    from fastapi.testclient import TestClient

    from api import transport as upload_transport
    from api.server import create_app
    from models.schemas import MAX_PDF_BYTES
    from services.config import AppConfig

    app = create_app(config=AppConfig())
    with TestClient(app) as client:
        started = client.post("/api/sessions", json={"run_mode": "cached_demo"}).json()
        base = f"/api/sessions/{started['session_id']}"
        explored = client.post(f"{base}/explore", json={"topic": "Adaptive Retrieval"}).json()
        selected = client.post(f"{base}/directions/select", json={
            "direction_id": explored["cached_prepared_direction_id"],
        }).json()["snapshot"]

        async def oversized(declared_length=False):
            reads = []
            chunk = b"x" * (1024 * 1024)
            paper_id = selected["key_paper_ids"][0].encode()
            header = (
                b'--boundary\r\nContent-Disposition: form-data; name="paper_id"\r\n\r\n' + paper_id
                + b'\r\n--boundary\r\nContent-Disposition: form-data; name="file"; filename="large.pdf"\r\n'
                b'Content-Type: application/pdf\r\n\r\n%PDF-'
            )
            trailer = b"\r\n--boundary--\r\n"

            async def body():
                reads.append(len(header))
                yield header
                for _ in range(32):
                    reads.append(len(chunk))
                    yield chunk
                reads.append(len(trailer))
                yield trailer

            headers = {"Content-Type": "multipart/form-data; boundary=boundary"}
            if declared_length:
                headers["Content-Length"] = str(len(header) + 32 * len(chunk) + len(trailer))
            transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as asynchronous:
                response = await asynchronous.post(f"{base}/uploads", headers=headers, content=body())
            maximum_read = 0 if declared_length else MAX_PDF_BYTES + len(header)
            assert sum(reads) <= maximum_read
            assert response.status_code == 413, response.text
            assert response.json()["error"]["code"] == "RP_PDF_TOO_LARGE"

        asyncio.run(oversized())
        asyncio.run(oversized(declared_length=True))

        # A small cap exercises the file-versus-framing boundary without parsing a 25 MiB fixture.
        monkeypatch.setattr(upload_transport, "MAX_PDF_BYTES", 1024)
        paper_id = selected["key_paper_ids"][0]
        at_limit = _post_pdf(client, base, paper_id, content=b"x" * 1024)
        assert at_limit.status_code == 200 and at_limit.json()["result"]["status"] == "parse_failed"
        over_limit = _post_pdf(client, base, paper_id, content=b"x" * 1025)
        assert over_limit.status_code == 413 and over_limit.json()["error"]["code"] == "RP_PDF_TOO_LARGE"
        assert client.get(base).json() == selected


def test_api_loophole_05_spa_fallback_keeps_api_namespace_json(tmp_path):
    from fastapi.testclient import TestClient

    from api.server import create_app
    from services.config import AppConfig

    (tmp_path / "index.html").write_text("<main>SPA shell</main>", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "bundle.js").write_text("console.log('bundle');", encoding="utf-8")
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "unknown").write_text("bundled file in reserved namespace", encoding="utf-8")
    with TestClient(create_app(config=AppConfig(), dist_dir=tmp_path)) as client:
        assert "SPA shell" in client.get("/landscape/dir_1").text
        assert "bundle" in client.get("/assets/bundle.js").text
        assert client.head("/assets/bundle.js").status_code == 200
        assert client.get("/api/health").json()["status"] == "ok"
        for path in ("/api", "/api/", "/api/unknown", "/api/missing"):
            for method in ("GET", "POST"):
                response = client.request(method, path, follow_redirects=False)
                assert response.status_code == 404, (path, method, response.text)
                assert set(response.json()) == {"error"}
        wrong_method = client.post("/api/health", follow_redirects=False)
        assert wrong_method.status_code == 405
        assert "GET" in wrong_method.headers["allow"]


def test_api_loophole_06_static_traversal_is_rejected(tmp_path):
    from fastapi.testclient import TestClient

    from api.server import create_app
    from services.config import AppConfig

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("SPA shell", encoding="utf-8")
    (tmp_path / "test-sentinel.txt").write_text("outside dist sentinel", encoding="utf-8")
    with TestClient(create_app(config=AppConfig(), dist_dir=dist)) as client:
        for path in (
            "/%2e%2e/test-sentinel.txt",
            "/assets/%2e%2e/index.html",
            "/assets%5C..%5Cindex.html",
            "/%00/test-sentinel.txt",
        ):
            response = client.get(path, follow_redirects=False)
            assert response.status_code == 404, (path, response.text)
            assert set(response.json()) == {"error"}


@pytest.mark.parametrize("invalid_form", ["duplicate", "unterminated"])
def test_api_loophole_15_multipart_requires_one_complete_pair(invalid_form):
    from fastapi.testclient import TestClient

    from api.server import create_app
    from services.config import AppConfig

    with TestClient(create_app(config=AppConfig())) as client:
        started = client.post("/api/sessions", json={"run_mode": "cached_demo"}).json()
        base = f"/api/sessions/{started['session_id']}"
        explored = client.post(f"{base}/explore", json={"topic": "Adaptive Retrieval"}).json()
        selected = client.post(f"{base}/directions/select", json={
            "direction_id": explored["cached_prepared_direction_id"],
        }).json()["snapshot"]
        paper_id = selected["key_paper_ids"][0]
        if invalid_form == "duplicate":
            response = client.post(f"{base}/uploads", files=[
                ("paper_id", (None, paper_id)), ("paper_id", (None, paper_id)),
                ("file", ("test.pdf", b"not a PDF", "application/pdf")),
            ])
        else:
            body = (
                b'--boundary\r\nContent-Disposition: form-data; name="paper_id"\r\n\r\n' + paper_id.encode()
                + b'\r\n--boundary\r\nContent-Disposition: form-data; name="file"; filename="test.pdf"\r\n'
                b'Content-Type: application/pdf\r\n\r\nnot a PDF\r\n--boundary\r\n'
            )
            response = client.post(f"{base}/uploads", content=body, headers={
                "Content-Type": "multipart/form-data; boundary=boundary",
            })
        assert response.status_code == 422, response.text[:400]
        assert set(response.json()) == {"error"}
        assert client.get(base).json() == selected


def test_api_loophole_17_incomplete_upload_closes_uncommitted_spool(api_case, monkeypatch):
    from starlette import formparsers

    client, demo, _ = api_case
    base = _new_demo(client, demo)
    spool_factory = formparsers.SpooledTemporaryFile
    opened = []

    def track_spool(*args, **kwargs):
        spool = spool_factory(*args, **kwargs)
        opened.append(spool)
        return spool

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", track_spool)
    body = (
        b'--boundary\r\nContent-Disposition: form-data; name="paper_id"\r\n\r\n' + demo.key_paper_ids[0].encode()
        + b'\r\n--boundary\r\nContent-Disposition: form-data; name="file"; filename="test.pdf"\r\n'
        b'Content-Type: application/pdf\r\n\r\n%PDF-' + b"x" * (2 * 1024 * 1024)
    )
    try:
        response = client.post(f"{base}/uploads", content=body, headers={
            "Content-Type": "multipart/form-data; boundary=boundary",
        })
        assert response.status_code == 422, response.text
        assert set(response.json()) == {"error"}
        assert len(opened) == 1
        assert opened[0].closed, "unfinished file parts must be closed before responding"
    finally:
        for spool in opened:
            spool.close()


def test_api_loophole_03_same_session_writes_serialize():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from api.session_store import SessionStore

    store = SessionStore()
    session = store.create({"counter": 0})
    other_session = store.create({})
    waiting = Event()
    entered = Event()

    def increment():
        waiting.set()
        with store.access(session.session_id) as current:
            current.state["counter"] += 1
            entered.set()

    def read_other():
        with store.access(other_session.session_id) as other:
            return other.session_id

    with ThreadPoolExecutor(max_workers=2) as pool:
        with store.access(session.session_id) as current:
            original = current.state["counter"]
            following = pool.submit(increment)
            assert waiting.wait(5)
            assert pool.submit(read_other).result(timeout=5) == other_session.session_id
            entered_early = entered.wait(0.1)
            current.state["counter"] = original + 1
        following.result(timeout=5)

    assert not entered_early, "another request entered the same session while its state was borrowed"
    with store.access(session.session_id) as current:
        assert current.state["counter"] == 2


def test_api_concurrent_explore_and_mode_reset(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    from threading import Event

    from fastapi.testclient import TestClient

    from api import server
    from api.session_store import SessionStore
    from services.config import AppConfig
    from services.workflow_engine import load_cached_demo

    stage_started = Event()
    release_stage = Event()
    reset_reached_store = Event()
    demo = load_cached_demo()

    class ObservedStore(SessionStore):
        observed_session = None

        @contextmanager
        def access(self, session_id):
            if session_id == self.observed_session and stage_started.is_set():
                reset_reached_store.set()
            with super().access(session_id) as session:
                yield session

    def blocked_explore(topic, config):
        stage_started.set()
        assert release_stage.wait(5)
        return demo.papers, demo.landscape

    store = ObservedStore()
    monkeypatch.setattr(server, "run_stage1_explore", blocked_explore)
    app = server.create_app(config=AppConfig(llm_api_key="offline-fake-key"), store=store)
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=2) as pool:
        started = client.post("/api/sessions", json={"run_mode": "live"}).json()
        store.observed_session = started["session_id"]
        base = f"/api/sessions/{store.observed_session}"
        active = pool.submit(client.post, f"{base}/explore", json={"topic": demo.topic})
        try:
            assert stage_started.wait(5)
            following = pool.submit(client.post, f"{base}/mode", json={"run_mode": "cached_demo"})
            assert reset_reached_store.wait(5)
            other = client.post("/api/sessions")
            assert other.status_code == 201
            assert not following.done()
        finally:
            release_stage.set()
        explored = active.result(timeout=5)
        reset = following.result(timeout=5)
        assert explored.status_code == 200 and explored.json()["current_stage"] == 2
        assert reset.status_code == 200 and reset.json()["current_stage"] == 1
        assert client.get(base).json() == reset.json()


def test_api_loophole_04_lru_and_idle_ttl_evict_sessions(monkeypatch):
    from api import session_store

    clock = [0.0]
    monkeypatch.setattr(session_store, "monotonic", lambda: clock[0])
    store = session_store.SessionStore(max_sessions=2, ttl_seconds=10)
    first = store.create({}).session_id
    second = store.create({}).session_id
    clock[0] = 4
    with store.access(first):
        pass
    third = store.create({}).session_id

    with pytest.raises(session_store.SessionNotFoundError):
        with store.access(second):
            pytest.fail("capacity must evict the least recently used session")
    clock[0] = 13
    with store.access(first):
        pass
    clock[0] = 14
    with pytest.raises(session_store.SessionNotFoundError):
        with store.access(third):
            pytest.fail("idle sessions must expire at the TTL boundary")
    with store.access(first):
        pass


def test_api_loophole_13_active_sessions_survive_capacity_and_ttl(monkeypatch):
    from api import session_store

    clock = [0.0]
    monkeypatch.setattr(session_store, "monotonic", lambda: clock[0])
    store = session_store.SessionStore(max_sessions=2, ttl_seconds=10)
    active = store.create({"counter": 0}).session_id
    idle = store.create({}).session_id

    with store.access(active) as current:
        clock[0] = 11
        replacement = store.create({}).session_id
        with pytest.raises(session_store.SessionNotFoundError):
            with store.access(idle):
                pytest.fail("the stale idle session should have been removed")
        with store.access(replacement):
            with pytest.raises(session_store.SessionCapacityError):
                store.create({})
        current.state["counter"] += 1

    with store.access(active) as current:
        assert current.state["counter"] == 1


def test_api_loophole_13_saturation_returns_503_with_sessions_intact():
    from fastapi.testclient import TestClient

    from api.server import create_app
    from api.session_store import SessionStore
    from models.schemas import ServiceError
    from services.config import AppConfig

    store = SessionStore(max_sessions=1)
    app = create_app(config=AppConfig(), store=store)
    with TestClient(app, raise_server_exceptions=False) as client:
        started = client.post("/api/sessions").json()
        url = f"/api/sessions/{started['session_id']}"
        with store.access(started["session_id"]):
            saturated = client.post("/api/sessions")
        assert saturated.status_code == 503, saturated.text
        assert set(saturated.json()) == {"error"}
        ServiceError.model_validate(saturated.json()["error"])
        assert client.get(url).json() == started
        assert client.post("/api/sessions").status_code == 201
        assert client.get(url).status_code == 404


_RETRIEVAL_KEYS = {
    "openalex_api_key": "offline-openalex-round4-secret",
    "openalex_email": "offline+round4@example.test",
    "semantic_scholar_api_key": "offline-s2-round4-secret",
    "github_token": "offline-github-round4-secret",
}


def _assert_credentials_private(responses, caplog, *secrets):
    from urllib.parse import quote_plus

    for secret in secrets:
        for value in {secret, quote_plus(secret)}:
            assert value not in caplog.text
            for response in responses:
                assert value not in response.text
                assert value not in str(response.headers)


def _sse_events(response):
    import json

    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "text/event-stream; charset=utf-8"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-accel-buffering"] == "no"
    frames = response.text.split("\n\n")
    assert len(frames) >= 2 and frames[-1] == ""
    events = []
    for frame in frames[:-1]:
        event, data = frame.split("\n")
        assert event.startswith("event: ") and data.startswith("data: ")
        events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    assert events[-1][0] in {"done", "error"}
    assert all(event not in {"done", "error"} for event, _ in events[:-1])
    return events


def _sse_error(response, status, *, reason=None):
    from models.schemas import ServiceError

    event, payload = _sse_events(response)[-1]
    assert event == "error"
    assert set(payload) == {"status", "error"} and payload["status"] == status
    error = ServiceError.model_validate(payload["error"])
    if reason is not None:
        assert error.details["reason"] == reason
    return error


def test_api_loophole_22_retrieval_overrides_round_trip(api_case, caplog):
    client, demo, config = api_case
    config.github_token = "offline-github-base-secret"
    health = client.get("/api/health").json()
    first = _new_demo(client, demo)
    second = _new_demo(client, demo, select=False)
    url = f"{first}/retrieval-keys"
    original = client.get(first).json()
    assert original["api_health"] == health["api_health"]
    set_keys = client.post(url, json={field: f"  {value}\t" for field, value in _RETRIEVAL_KEYS.items()})
    assert set_keys.status_code == 200, set_keys.text
    expected = {**original, "api_health": {**original["api_health"], "openalex_has_key": True,
                                         "semantic_scholar_has_key": True, "github_token_configured": True}}
    assert set_keys.json() == expected
    omitted = client.post(url, json={})
    null = client.post(url, json=dict.fromkeys(_RETRIEVAL_KEYS))
    assert omitted.json() == null.json() == client.get(first).json() == expected

    cleared = client.post(url, json={"openalex_api_key": ""})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["api_health"] == {**expected["api_health"], "openalex_has_key": False}
    assert client.get(second).json()["api_health"] == health["api_health"]
    assert client.get("/api/health").json() == health

    preflight = client.options(url, headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "DELETE",
    })
    assert preflight.status_code == 200, preflight.text
    assert "DELETE" in preflight.headers["access-control-allow-methods"].split(", ")
    assert client.post(f"{first}/ideate").status_code == 200
    idea_id = demo.ideas[0].idea_id
    plan = client.post(f"{first}/plan", json={"idea_id": idea_id})
    exported = [client.get(f"{first}/export/json"),
                client.get(f"{first}/export/markdown", params={"idea_id": idea_id})]
    assert all(response.status_code == 200 for response in [plan, *exported])
    reset = client.delete(url)
    assert reset.status_code == 200, reset.text
    assert reset.json() == {**plan.json(), "api_health": health["api_health"]}
    assert client.get(first).json() == reset.json()
    responses = [set_keys, omitted, null, cleared, preflight, plan, *exported, reset]
    assert all(response.headers["cache-control"] == "no-store" for response in responses)
    _assert_credentials_private(responses, caplog, *_RETRIEVAL_KEYS.values(), config.github_token)


@pytest.mark.parametrize("missing", ["unknown", "expired", "evicted"])
def test_api_loophole_22_retrieval_keys_require_an_active_session(monkeypatch, missing):
    from fastapi.testclient import TestClient

    from api import session_store
    from api.server import create_app
    from models.schemas import ServiceError
    from services.config import AppConfig

    clock = [0.0]
    monkeypatch.setattr(session_store, "monotonic", lambda: clock[0])
    store = session_store.SessionStore(max_sessions=1, ttl_seconds=10)
    with TestClient(create_app(config=AppConfig(), store=store)) as client:
        session_id = "unknown"
        if missing != "unknown":
            session_id = client.post("/api/sessions").json()["session_id"]
        if missing == "expired":
            clock[0] = 10.0
        if missing == "evicted":
            assert client.post("/api/sessions").status_code == 201
        url = f"/api/sessions/{session_id}/retrieval-keys"
        for response in (client.post(url, json=_RETRIEVAL_KEYS), client.delete(url)):
            assert response.status_code == 404, response.text
            assert set(response.json()) == {"error"}
            error = ServiceError.model_validate(response.json()["error"])
            assert error.details["reason"] == "session_not_found"
            assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("field", ["llm_api_key", "llm_provider", "llm_model", "llm_base_url", "extra_private_field"])
def test_api_loophole_23_rejects_non_retrieval_fields_privately(api_case, caplog, field):
    from models.schemas import ServiceError

    client, _, _ = api_case
    initial = client.post("/api/sessions").json()
    url = f"/api/sessions/{initial['session_id']}"
    rejected = "offline-rejected-round4-secret"
    response = client.post(f"{url}/retrieval-keys", json={**_RETRIEVAL_KEYS, field: rejected})
    assert response.status_code == 422, response.text
    assert set(response.json()) == {"error"}
    assert ServiceError.model_validate(response.json()["error"]).details["reason"] == "invalid_request"
    assert field not in response.text and field not in caplog.text
    assert response.headers["cache-control"] == "no-store"
    assert client.get(url).json() == initial
    _assert_credentials_private([response], caplog, rejected, *_RETRIEVAL_KEYS.values())


@pytest.mark.parametrize("stream", [False, True])
def test_api_loophole_24_retrieval_overrides_reach_each_live_call(api_case, monkeypatch, caplog, stream):
    from api import server
    from models.schemas import FullTextAcquisitionResult
    from services.config import get_api_health

    client, demo, config = api_case
    config.llm_api_key = "offline-server-llm-secret"
    config.llm_provider = "server-provider"
    config.llm_model = "server-model"
    config.llm_base_url = "https://server-provider.example.test/v1"
    config.openalex_email = "server@example.test"
    config.openalex_api_key = "offline-openalex-base-secret"
    original = config.model_dump()
    received = []

    def observe(label, result):
        def run(*args):
            received.append((label, args[-1].model_dump()))
            return result
        return run

    added = next(paper for paper in demo.papers if paper.paper_id not in demo.key_paper_ids)
    monkeypatch.setattr(server, "run_stage1_explore", observe("explore", (demo.papers, demo.landscape)))
    monkeypatch.setattr(server, "run_stage3_acquire_key_papers",
                        observe("select", (demo.key_paper_ids, demo.fulltext_results)))
    monkeypatch.setattr(server, "acquire_full_text", observe("acquire", FullTextAcquisitionResult(
        paper_id=added.paper_id, status="unavailable", evidence_level=server.abstract_or_metadata(added),
    )))
    monkeypatch.setattr(server, "run_stage4_analyze_and_ideate", observe("ideate", (demo.direction_synthesis, demo.ideas)))
    idea_id = demo.ideas[0].idea_id
    monkeypatch.setattr(server, "run_stage5_generate_plan", observe("plan", demo.research_plans_by_idea_id[idea_id]))
    fresh = client.post("/api/sessions", json={"run_mode": "live"}).json()
    url = f"/api/sessions/{fresh['session_id']}"
    keys_url = f"{url}/retrieval-keys"
    installed = client.post(keys_url, json={key: f" {value} " for key, value in _RETRIEVAL_KEYS.items()})
    assert installed.status_code == 200, installed.text
    assert client.post(keys_url, json={"openalex_email": None}).status_code == 200
    suffix = "/stream" if stream else ""

    def run_step(path, request):
        response = client.post(f"{url}/{path}{suffix}", json=request)
        assert response.status_code == 200, response.text
        responses.append(response)
        if stream:
            event, payload = _sse_events(response)[-1]
            assert event == "done", payload
            return payload
        return response.json()

    responses = [installed]
    live_health = get_api_health(config.model_copy(update=_RETRIEVAL_KEYS)).model_dump(mode="json")
    assert run_step("explore", {"topic": demo.topic})["api_health"] == live_health
    assert run_step("directions/select", {"direction_id": demo.selected_direction_id})["snapshot"]["api_health"] == live_health
    keys = client.put(f"{url}/key-papers", json={"key_paper_ids": [*demo.key_paper_ids[:-1], added.paper_id]})
    assert keys.status_code == 200, keys.text
    assert keys.json()["api_health"] == live_health
    assert run_step("ideate", {"allow_uploaded_text_to_llm": True})["api_health"] == live_health
    assert run_step("plan", {"idea_id": idea_id})["api_health"] == live_health
    expected = {**original, **_RETRIEVAL_KEYS}
    assert received == [(step, {**expected, "allow_uploaded_text_to_llm": step == "ideate"})
                        for step in ("explore", "select", "acquire", "ideate", "plan")]

    assert client.post(keys_url, json={"openalex_email": " \t "}).status_code == 200
    run_step("explore", {"topic": demo.topic})
    assert received[-1] == ("explore", {**expected, "openalex_email": original["openalex_email"]})
    reset = client.delete(keys_url)
    assert reset.status_code == 200, reset.text
    assert run_step("explore", {"topic": demo.topic})["api_health"] == fresh["api_health"]
    assert received[-1] == ("explore", original)
    assert config.model_dump() == original
    _assert_credentials_private([*responses, keys, reset], caplog, *_RETRIEVAL_KEYS.values(),
                                config.llm_api_key, config.openalex_api_key, config.openalex_email)


@pytest.mark.parametrize("stream", [False, True])
def test_api_loophole_24_retrieval_secrets_are_private_in_http_logs(api_case, monkeypatch, caplog, stream):
    import logging

    import httpx

    from api import server

    client, demo, _ = api_case
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200)

    def explore(_, config):
        with httpx.Client(transport=httpx.MockTransport(respond)) as source:
            source.get("https://api.openalex.org/works", params={
                "api_key": config.openalex_api_key, "mailto": config.openalex_email,
            })
        return demo.papers, demo.landscape

    monkeypatch.setattr(server, "run_stage1_explore", explore)
    caplog.set_level(logging.INFO, logger="httpx")
    fresh = client.post("/api/sessions", json={"run_mode": "live"}).json()
    url = f"/api/sessions/{fresh['session_id']}"
    installed = client.post(f"{url}/retrieval-keys", json=_RETRIEVAL_KEYS)
    assert installed.status_code == 200, installed.text
    suffix = "/stream" if stream else ""
    response = client.post(f"{url}/explore{suffix}", json={"topic": demo.topic})
    assert response.status_code == 200, response.text
    if stream:
        assert _sse_events(response)[-1][0] == "done"
    assert len(requests) == 1
    assert requests[0].url.params["api_key"] == _RETRIEVAL_KEYS["openalex_api_key"]
    assert requests[0].url.params["mailto"] == _RETRIEVAL_KEYS["openalex_email"]
    _assert_credentials_private([installed, response], caplog, *_RETRIEVAL_KEYS.values())


def test_api_loophole_25_live_streams_report_real_work(api_case, monkeypatch, caplog):
    import json
    from types import SimpleNamespace

    from api import server
    from models.schemas import WorkflowStage
    from services import llm_client, workflow_engine as engine

    client, demo, config = api_case
    config.llm_api_key = "offline-streaming-llm-secret"
    plan = demo.research_plans_by_idea_id[demo.ideas[0].idea_id]
    output = {
        "query_normalize": demo.landscape.normalized_query.model_dump(mode="json"),
        "landscape": demo.landscape.model_dump(mode="json"),
        "paper_analysis": demo.direction_synthesis.paper_analyses[0].model_dump(mode="json"),
        "direction_synthesis": demo.direction_synthesis.model_dump(mode="json"),
        "idea_generation": {"ideas": [idea.model_dump(mode="json") for idea in demo.ideas]},
        "research_plan": plan.model_dump(mode="json"),
    }
    for direction in output["landscape"]["directions"]:
        direction["recommended_key_paper_ids"] = demo.key_paper_ids
    reasoning = "Comparing the available research evidence.\n"

    def create(*, messages, stream, **_):
        assert stream is True
        content = json.dumps(output[messages[-1]["content"]])
        for delta, finish in [({"reasoning_content": reasoning}, None), ({"content": content[:10]}, None),
                              ({"content": content[10:]}, None), ({}, "stop")]:
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(**delta), finish_reason=finish)])

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)), close=lambda: None)
    monkeypatch.setattr(llm_client, "OpenAI", lambda **kwargs: fake)
    monkeypatch.setattr(engine, "render_prompt", lambda name, **_: name)
    monkeypatch.setattr(engine, "search_papers", lambda *_: (demo.papers, []))
    monkeypatch.setattr(engine.VectorIndex, "build", lambda ids, _: SimpleNamespace(
        query=lambda *_: [(pid, 0.5) for pid in ids],
    ))
    monkeypatch.setattr(engine, "acquire_full_text", lambda paper, _: demo.fulltext_results[paper.paper_id])
    monkeypatch.setattr(engine, "run_prior_art_check", lambda *_: None)
    monkeypatch.setattr(engine, "verify_repositories", lambda *_: plan.code_availability)
    fresh = client.post("/api/sessions", json={"run_mode": "live"}).json()
    url = f"/api/sessions/{fresh['session_id']}"
    responses = []

    def run_step(path, request, stage, *, llm=True):
        response = client.post(f"{url}/{path}/stream", json=request)
        responses.append(response)
        events = _sse_events(response)
        assert events[0][0] == "phase" and events[-1][0] == "done", events[-1]
        phases = [payload for event, payload in events if event == "phase"]
        for phase in phases:
            assert set(phase) == {"step", "message", "detail"}
            assert isinstance(phase["step"], str) and phase["step"]
            assert isinstance(phase["message"], str) and phase["message"]
            assert phase["detail"] is None or isinstance(phase["detail"], str)
        thoughts = [payload for event, payload in events if event == "thinking"]
        writes = [payload for event, payload in events if event == "writing"]
        if llm:
            assert len(phases) > 1 and thoughts and writes
            assert all(payload == {"delta": reasoning} for payload in thoughts)
            assert all(type(payload["chars"]) is int and payload["chars"] > 0 for payload in writes)
            snapshot = server.SessionSnapshot.model_validate(events[-1][1])
        else:
            assert not thoughts and not writes
            selected = server.DirectionSelectResponse.model_validate(events[-1][1])
            assert not selected.prepared_offline
            snapshot = selected.snapshot
            assert set(snapshot.key_paper_ids) == set(demo.key_paper_ids)
            assert sum(phase["detail"] is not None for phase in phases) >= len(snapshot.key_paper_ids)
        assert snapshot.current_stage is stage
        assert snapshot.model_dump(mode="json") == client.get(url).json()
        return snapshot

    explored = run_step("explore", {"topic": demo.topic}, WorkflowStage.LANDSCAPE)
    direction_id = explored.landscape.directions[0].direction_id
    run_step("directions/select", {"direction_id": direction_id}, WorkflowStage.EVIDENCE, llm=False)
    ideas = run_step("ideate", {}, WorkflowStage.IDEATION)
    idea_id = ideas.ideas[0].idea_id
    planned = run_step("plan", {"idea_id": idea_id}, WorkflowStage.RESEARCH_PLAN)
    assert planned.research_plans_by_idea_id[idea_id].idea_id == idea_id
    _assert_credentials_private(responses, caplog, config.llm_api_key)


def test_api_loophole_26_cached_demo_streams_finish_with_only_done(api_case, monkeypatch):
    from api import server

    client, demo, _ = api_case
    fresh = client.post("/api/sessions").json()
    url = f"/api/sessions/{fresh['session_id']}"

    def unexpected(*_):
        raise AssertionError("Cached Demo must use only prepared artifacts")

    for name in ("run_stage1_explore", "run_stage3_acquire_key_papers",
                 "run_stage4_analyze_and_ideate", "run_stage5_generate_plan"):
        monkeypatch.setattr(server, name, unexpected)

    for path, body, stage in [
        ("explore", {"topic": demo.topic}, 2),
        ("directions/select", {"direction_id": demo.selected_direction_id}, 3),
        ("ideate", None, 4),
        ("plan", {"idea_id": demo.ideas[0].idea_id}, 5),
    ]:
        response = client.post(f"{url}/{path}/stream", **({} if body is None else {"json": body}))
        [(event, payload)] = _sse_events(response)
        assert event == "done"
        if path == "directions/select":
            selected = server.DirectionSelectResponse.model_validate(payload)
            assert selected.prepared_offline
            payload = payload["snapshot"]
        snapshot = server.SessionSnapshot.model_validate(payload)
        assert snapshot.current_stage == stage and snapshot.run_mode == "cached_demo"
        assert payload == client.get(url).json()


@pytest.mark.parametrize(("path", "body"), [
    ("explore", {"topic": "Retrieval"}),
    ("directions/select", {"direction_id": "dir_1"}),
    ("ideate", {}),
    ("plan", {"idea_id": "idea_1"}),
])
def test_api_loophole_27_streams_frame_missing_sessions(api_case, path, body):
    client, _, _ = api_case
    response = client.post(f"/api/sessions/unknown/{path}/stream", json=body)
    _sse_error(response, 404, reason="session_not_found")
    assert len(_sse_events(response)) == 1


def test_api_loophole_27_streams_frame_business_conflicts(api_case):
    from models.schemas import ErrorCode

    client, demo, _ = api_case
    fresh = client.post("/api/sessions", json={"run_mode": "live"}).json()
    url = f"/api/sessions/{fresh['session_id']}"
    absent_key = client.post(f"{url}/explore/stream", json={"topic": demo.topic})
    assert _sse_error(absent_key, 409).code is ErrorCode.RP_CONFIG_MISSING_LLM_KEY
    not_ready = client.post(f"{url}/plan/stream", json={"idea_id": demo.ideas[0].idea_id})
    _sse_error(not_ready, 409, reason="stage_not_ready")
    assert client.get(url).json() == fresh

    uploaded = _new_demo(client, demo)
    assert _post_pdf(client, uploaded, demo.key_paper_ids[0]).status_code == 200
    before = client.get(uploaded).json()
    denied = client.post(f"{uploaded}/ideate/stream", json={"force_live": True})
    assert _sse_error(denied, 409).details["requires_upload_consent"] is True
    assert client.get(uploaded).json() == before


@pytest.mark.parametrize("fail", [False, True])
def test_api_loophole_28_streams_heartbeat_and_release_the_worker_lock(monkeypatch, caplog, fail):
    from contextlib import contextmanager
    from threading import Event, current_thread

    from fastapi.testclient import TestClient

    from api import server
    from api.session_store import SessionStore
    from services.config import AppConfig
    from services.workflow_engine import load_cached_demo

    release = Event()
    ownership = []
    workers = []
    senders = []
    sessions = []
    demo = load_cached_demo()
    worker_value = "offline-private-worker-failure"

    class ObservedStore(SessionStore):
        @contextmanager
        def access(self, session_id):
            try:
                with super().access(session_id) as session:
                    ownership.append(("entered", current_thread()))
                    sessions.append(session)
                    yield session
            finally:
                ownership.append(("released", current_thread()))

    def blocked_stage(*_):
        from services.progress import emit_progress

        workers.append(current_thread())
        emit_progress("phase", step="search", message="Searching papers", detail=None)
        assert release.wait(5), "a heartbeat must reach the client while the worker is blocked"
        if fail:
            raise RuntimeError(worker_value)
        return demo.papers, demo.landscape

    monkeypatch.setattr(server, "run_stage1_explore", blocked_stage)
    monkeypatch.setattr(server, "_SSE_HEARTBEAT_SECONDS", 0.02, raising=False)
    app = server.create_app(config=AppConfig(), store=ObservedStore())

    async def observe_stream(scope, receive, send):
        async def watch(message):
            await send(message)
            if message.get("body", b"").startswith(b"event: heartbeat\n"):
                senders.append(current_thread())
                release.set()

        await app(scope, receive, watch)

    with TestClient(observe_stream) as client:
        fresh = client.post("/api/sessions", json={"run_mode": "live"}).json()
        url = f"/api/sessions/{fresh['session_id']}"
        response = client.post(f"{url}/explore/stream", json={"topic": demo.topic})
        events = _sse_events(response)
        assert events[0][0] == "phase"
        times = [payload["elapsed_sec"] for event, payload in events if event == "heartbeat"]
        assert times and all(isinstance(elapsed, float) and elapsed > 0 for elapsed in times)
        assert times == sorted(times)
        [worker] = workers
        assert senders and all(sender is not worker for sender in senders)
        assert ownership == [("entered", worker), ("released", worker)]
        [session] = sessions
        assert session._leases == 0
        assert session._lock.acquire(blocking=False), "worker left the session's RLock held"
        session._lock.release()
        if fail:
            _sse_error(response, 500, reason="internal_error")
            assert client.get(url).json() == fresh
            _assert_credentials_private([response], caplog, worker_value)
        else:
            assert events[-1] == ("done", client.get(url).json())
