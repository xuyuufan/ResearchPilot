"""Offline HTTP journeys through the Cached Demo and Live workflows."""

import socket
import sys
from uuid import UUID

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import server
from models import schemas as s
from services import rag, workflow_engine as engine
from services.config import AppConfig
from services.fulltext import abstract_or_metadata
from test_pdf import make_pdf
from test_pipeline import _example


_PRIVATE_FILENAME = "private-research-notes.pdf"
_PRIVATE_TEXT = "Retrieval cost is measured for each paired query."
_PRIVATE_CLAIM = "Private evidence claim from the uploaded PDF."
_DOI = "doi:10.18653/v1/2024.example-1"
_ARXIV = "arxiv:cs/0601001"
_SOCKET_CONNECT = socket.socket.connect


@pytest.fixture
def offline_asgi(monkeypatch, forbid_live_network):
    if sys.platform == "win32":
        blocked_connect = socket.socket.connect

        def connect_socketpair_only(sock, address):
            # Windows asyncio wakes its event loop with a private stdlib socketpair.
            if sys._getframe(1).f_code is socket.socketpair.__code__:
                return _SOCKET_CONNECT(sock, address)
            return blocked_connect(sock, address)

        monkeypatch.setattr(socket.socket, "connect", connect_socketpair_only)


pytestmark = pytest.mark.usefixtures("offline_asgi")


def _snapshot(response, stage, *, status=200):
    assert response.status_code == status, response.text
    snapshot = server.SessionSnapshot.model_validate(response.json())
    UUID(str(snapshot.session_id))
    assert snapshot.current_stage is stage
    return snapshot


def _session_url(snapshot):
    return f"/api/sessions/{snapshot.session_id}"


def _upload(client, url, paper_id, pdf):
    response = client.post(
        f"{url}/uploads",
        data={"paper_id": paper_id},
        files={"file": (_PRIVATE_FILENAME, pdf, "application/pdf")},
    )
    assert response.status_code == 200, response.text
    return server.UploadPdfResponse.model_validate(response.json())


def _consent_required(response):
    assert response.status_code == 409, response.text
    assert set(response.json()) == {"error"}
    error = s.ServiceError.model_validate(response.json()["error"])
    assert error.code is s.ErrorCode.RP_FULLTEXT_UNAVAILABLE
    assert error.details["requires_upload_consent"] is True


def test_cached_demo_http_journey(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>ResearchPilot SPA</html>", encoding="utf-8")
    (dist / "main.js").write_text("window.researchPilot = true;", encoding="utf-8")
    demo = engine.load_cached_demo()

    with TestClient(server.create_app(config=AppConfig(), dist_dir=dist)) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["default_mode"] == "cached_demo"
        assert not s.ApiHealthStatus.model_validate(health.json()["api_health"]).llm_configured
        for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
            preflight = client.options("/api/sessions", headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            })
            assert preflight.status_code == 200
            assert preflight.headers["access-control-allow-origin"] == origin
            assert "access-control-allow-credentials" not in preflight.headers
        assert client.get("/research/directions").text == "<html>ResearchPilot SPA</html>"
        assert client.get("/main.js").text == "window.researchPilot = true;"
        unknown = client.get("/api/not-a-route")
        assert unknown.status_code == 404
        assert set(unknown.json()) == {"error"}
        s.ServiceError.model_validate(unknown.json()["error"])

        fresh = _snapshot(client.post("/api/sessions"), s.WorkflowStage.TOPIC_INPUT, status=201)
        url = _session_url(fresh)
        assert fresh.run_mode is s.RunMode.CACHED_DEMO
        assert not fresh.papers_by_id and not fresh.has_uploaded_evidence
        assert _snapshot(client.get(url), s.WorkflowStage.TOPIC_INPUT) == fresh

        landscape = _snapshot(
            client.post(f"{url}/explore", json={"topic": demo.topic}), s.WorkflowStage.LANDSCAPE,
        )
        assert landscape.landscape == demo.landscape
        assert landscape.cached_prepared_direction_id == demo.selected_direction_id
        assert landscape.paper_order == [paper.paper_id for paper in demo.papers]
        assert all(paper.evidence_level is not s.EvidenceLevel.FULL_TEXT for paper in landscape.papers_by_id.values())
        assert not landscape.cached_evidence_matches

        response = client.post(f"{url}/directions/select", json={"direction_id": demo.selected_direction_id})
        assert response.status_code == 200, response.text
        selected = server.DirectionSelectResponse.model_validate(response.json())
        assert selected.prepared_offline and selected.notice is None
        assert selected.snapshot.current_stage is s.WorkflowStage.EVIDENCE
        assert selected.snapshot.key_paper_ids == demo.key_paper_ids
        assert selected.snapshot.fulltext_results == demo.fulltext_results
        assert selected.snapshot.cached_evidence_matches

        unprepared = next(d.direction_id for d in demo.landscape.directions if d.direction_id != demo.selected_direction_id)
        response = client.post(f"{url}/directions/select", json={"direction_id": unprepared})
        assert response.status_code == 200, response.text
        preview = server.DirectionSelectResponse.model_validate(response.json())
        assert not preview.prepared_offline and preview.notice
        assert preview.snapshot == selected.snapshot

        reduced_ids = demo.key_paper_ids[:2]
        changed = _snapshot(
            client.put(f"{url}/key-papers", json={"key_paper_ids": reduced_ids}),
            s.WorkflowStage.EVIDENCE,
        )
        assert changed.key_paper_ids == reduced_ids
        assert set(changed.fulltext_results) == set(reduced_ids)
        assert not changed.cached_evidence_matches
        assert client.post(f"{url}/ideate", json={}).status_code == 409
        restored = _snapshot(client.post(f"{url}/restore-cached-evidence"), s.WorkflowStage.EVIDENCE)
        assert restored == selected.snapshot

        paper_id = demo.key_paper_ids[0]
        uploaded = _upload(client, url, paper_id, make_pdf())
        assert uploaded.result.status is s.PdfAcquisitionStatus.ACQUIRED
        assert uploaded.snapshot.has_uploaded_evidence and not uploaded.snapshot.cached_evidence_matches
        partial_response = client.get(f"{url}/export/json")
        assert partial_response.status_code == 200, partial_response.text
        partial = s.SessionBundle.model_validate_json(partial_response.content)
        assert partial.direction_synthesis is None and not partial.ideas
        assert partial.fulltext_results[paper_id].parsed_full_text.full_markdown == ""
        failed = _upload(client, url, paper_id, b"Malformed PDF")
        assert failed.result.status is s.PdfAcquisitionStatus.PARSE_FAILED
        assert failed.result.error.code is s.ErrorCode.RP_PDF_INVALID_CONTENT
        assert failed.snapshot == uploaded.snapshot
        reverted = _snapshot(
            client.post(f"{url}/uploads/revert", json={"paper_id": paper_id}), s.WorkflowStage.EVIDENCE,
        )
        assert reverted == restored

        ideas = _snapshot(client.post(f"{url}/ideate", json={}), s.WorkflowStage.IDEATION)
        assert ideas.direction_synthesis == demo.direction_synthesis
        assert ideas.ideas == demo.ideas
        idea_id = ideas.ideas[0].idea_id
        planned = _snapshot(
            client.post(f"{url}/plan", json={"idea_id": idea_id}), s.WorkflowStage.RESEARCH_PLAN,
        )
        assert planned.selected_idea_id == idea_id
        assert planned.research_plans_by_idea_id[idea_id] == demo.research_plans_by_idea_id[idea_id]
        document = client.get(f"{url}/export/json")
        assert document.status_code == 200
        assert document.headers["content-type"].startswith("application/json")
        exported = s.SessionBundle.model_validate_json(document.content)
        assert exported.fulltext_results == demo.fulltext_results
        assert exported.selected_idea_id == idea_id
        markdown = client.get(f"{url}/export/markdown", params={"idea_id": idea_id})
        assert markdown.status_code == 200
        assert markdown.headers["content-type"] == "text/markdown; charset=utf-8"
        assert "## Smoke test" in markdown.text

        reset = _snapshot(client.post(f"{url}/reset", json={"stage": None}), s.WorkflowStage.TOPIC_INPUT)
        assert reset == fresh


@pytest.fixture
def offline_live(monkeypatch):
    papers = [
        s.Paper(paper_id=_DOI, title="Router calibration", abstract="An adaptive retrieval router."),
        s.Paper(paper_id=_ARXIV, title="Retrieval controls", abstract="A matched retrieval benchmark."),
        s.Paper(paper_id="oa:W3", title="Retrieval costs", abstract="An analysis of retrieval costs."),
    ]
    calls = []
    acquisitions = []

    def search(queries, limit, config):
        assert queries == ["retrieval"]
        return papers, []

    def acquire(paper, config):
        acquisitions.append(paper.paper_id)
        assert not config.allow_uploaded_text_to_llm
        return s.FullTextAcquisitionResult(
            paper_id=paper.paper_id,
            status=s.PdfAcquisitionStatus.UNAVAILABLE,
            evidence_level=abstract_or_metadata(paper),
        )

    ref = {"paper_id": _DOI, "section": "Introduction", "page_numbers": [1], "quote_or_claim": _PRIVATE_CLAIM}

    def prompt(name, model, config, *, thinking=False, **values):
        calls.append(name)
        assert _PRIVATE_FILENAME not in str(values)
        if name == "query_normalize":
            output = {"canonical_topic": "Retrieval", "search_queries": ["retrieval"], "domain_keywords": ["retrieval"]}
        else:
            output = _example(name)
        if name == "landscape":
            for direction in output["directions"]:
                direction.update(representative_paper_ids=[_DOI], recommended_key_paper_ids=[_DOI, _ARXIV])
        elif name == "paper_analysis":
            assert config.allow_uploaded_text_to_llm
            output["evidence_refs"] = [ref] if values["paper_id"] == _DOI else []
            if values["paper_id"] == _DOI:
                assert _PRIVATE_TEXT in values["paper_content"]
        elif name in {"direction_synthesis", "research_plan"}:
            assert config.allow_uploaded_text_to_llm
            output["evidence_refs" if name == "direction_synthesis" else "supporting_evidence"] = [ref]
        elif name == "idea_generation":
            assert config.allow_uploaded_text_to_llm
            for idea in output["ideas"]:
                idea["supporting_evidence"] = [ref]
        return model.model_validate(output)

    vector = np.zeros(s.EMBEDDING_DIM, dtype=np.float32)
    vector[0] = 1
    monkeypatch.setattr(rag, "embed_texts", lambda texts: np.stack([vector] * len(texts)))
    monkeypatch.setattr(engine, "search_papers", search)
    monkeypatch.setattr(engine, "_prompt", prompt)
    monkeypatch.setattr(engine, "acquire_full_text", acquire)
    monkeypatch.setattr(server, "acquire_full_text", acquire)
    monkeypatch.setattr(engine, "run_prior_art_check", lambda *_: None)
    monkeypatch.setattr(engine, "verify_repositories", lambda *_: s.CodeAvailability())
    return calls, acquisitions


def test_mocked_live_http_journey(offline_live):
    calls, acquisitions = offline_live
    config = AppConfig(llm_api_key="offline-placeholder")
    with TestClient(server.create_app(config=config)) as client:
        fresh = _snapshot(
            client.post("/api/sessions", json={"run_mode": "cached_demo"}), s.WorkflowStage.TOPIC_INPUT,
            status=201,
        )
        url = _session_url(fresh)
        live = _snapshot(client.post(f"{url}/mode", json={"run_mode": "live"}), s.WorkflowStage.TOPIC_INPUT)
        assert live.run_mode is s.RunMode.LIVE and live.api_health.llm_configured
        landscape = _snapshot(
            client.post(f"{url}/explore", json={"topic": "Retrieval costs"}), s.WorkflowStage.LANDSCAPE,
        )
        assert landscape.topic == "Retrieval costs"
        assert calls == ["query_normalize", "landscape"]
        partial = s.SessionBundle.model_validate(client.get(f"{url}/export/json").json())
        assert partial.landscape == landscape.landscape
        assert partial.selected_direction_id is None and not partial.ideas

        result = client.post(
            f"{url}/directions/select", json={"direction_id": landscape.landscape.directions[0].direction_id},
        )
        assert result.status_code == 200, result.text
        selected = server.DirectionSelectResponse.model_validate(result.json()).snapshot
        assert selected.key_paper_ids == [_DOI, _ARXIV]
        assert selected.current_stage is s.WorkflowStage.EVIDENCE
        assert acquisitions == [_DOI, _ARXIV]

        updated_keys = [_DOI, _ARXIV, "oa:W3"]
        changed = _snapshot(
            client.put(f"{url}/key-papers", json={"key_paper_ids": updated_keys}), s.WorkflowStage.EVIDENCE,
        )
        assert changed.key_paper_ids == updated_keys
        assert acquisitions == updated_keys
        uploaded = _upload(client, url, _DOI, make_pdf())
        assert uploaded.snapshot.has_uploaded_evidence
        assert uploaded.result.parsed_full_text.source_filename == _PRIVATE_FILENAME
        assert uploaded.result.parsed_full_text.origin is s.FullTextOrigin.USER_UPLOAD
        assert _PRIVATE_TEXT in uploaded.result.parsed_full_text.full_markdown

        _consent_required(client.post(f"{url}/ideate", json={}))
        assert calls == ["query_normalize", "landscape"]
        ideas = _snapshot(
            client.post(f"{url}/ideate", json={"allow_uploaded_text_to_llm": True}), s.WorkflowStage.IDEATION,
        )
        assert len(ideas.ideas) == s.DEFAULT_IDEA_COUNT
        assert ideas.direction_synthesis.analyzed_paper_ids == updated_keys
        assert ideas.ideas[0].supporting_evidence[0].quote_or_claim == _PRIVATE_CLAIM

        idea_id = ideas.ideas[0].idea_id
        _consent_required(client.post(f"{url}/plan", json={"idea_id": idea_id}))
        assert "research_plan" not in calls
        plan = _snapshot(
            client.post(f"{url}/plan", json={"idea_id": idea_id, "allow_uploaded_text_to_llm": True}),
            s.WorkflowStage.RESEARCH_PLAN,
        )
        assert plan.research_plans_by_idea_id[idea_id].supporting_evidence[0].quote_or_claim == _PRIVATE_CLAIM
        assert calls.count("research_plan") == 1
        assert not config.allow_uploaded_text_to_llm

        json_response = client.get(f"{url}/export/json")
        markdown_response = client.get(f"{url}/export/markdown", params={"idea_id": idea_id})
        for response in [json_response, markdown_response]:
            assert response.status_code == 200, response.text
            assert response.headers["content-disposition"].startswith("attachment;")
            for private_value in [_PRIVATE_FILENAME, _PRIVATE_TEXT, _PRIVATE_CLAIM]:
                assert private_value not in response.text
            assert "Upload-derived evidence text omitted from the export." in response.text
        bundle = s.SessionBundle.model_validate_json(json_response.content)
        parsed = bundle.fulltext_results[_DOI].parsed_full_text
        assert parsed.origin is s.FullTextOrigin.USER_UPLOAD
        assert parsed.source_filename is None and parsed.full_markdown == "" and parsed.pages == []
        assert parsed.sections[0].heading == "Introduction" and parsed.sections[0].text == ""
        assert "pages 1" in markdown_response.text

        current = _snapshot(client.get(url), s.WorkflowStage.RESEARCH_PLAN)
        assert current == plan
        reverted = _snapshot(
            client.post(f"{url}/uploads/revert", json={"paper_id": _DOI}), s.WorkflowStage.EVIDENCE,
        )
        assert reverted == changed


def test_unprepared_demo_direction_can_be_forced_live(offline_live):
    _, acquisitions = offline_live
    demo = engine.load_cached_demo()
    config = AppConfig(llm_api_key="offline-placeholder")
    with TestClient(server.create_app(config=config)) as client:
        fresh = _snapshot(client.post("/api/sessions"), s.WorkflowStage.TOPIC_INPUT, status=201)
        url = _session_url(fresh)
        landscape = _snapshot(
            client.post(f"{url}/explore", json={"topic": demo.topic}), s.WorkflowStage.LANDSCAPE,
        )
        direction = next(d for d in landscape.landscape.directions if d.direction_id != demo.selected_direction_id)
        preview = client.post(f"{url}/directions/select", json={"direction_id": direction.direction_id})
        assert preview.status_code == 200
        assert server.DirectionSelectResponse.model_validate(preview.json()).snapshot == landscape
        assert acquisitions == []
        response = client.post(
            f"{url}/directions/select", json={"direction_id": direction.direction_id, "force_live": True},
        )
        assert response.status_code == 200, response.text
        selected = server.DirectionSelectResponse.model_validate(response.json())
        assert not selected.prepared_offline
        assert selected.snapshot.run_mode is s.RunMode.LIVE
        assert selected.snapshot.current_stage is s.WorkflowStage.EVIDENCE
        assert selected.snapshot.selected_direction_id == direction.direction_id
        assert selected.snapshot.key_paper_ids == acquisitions == direction.recommended_key_paper_ids
