"""Confirmed ideas keep the user's wording and remain separate from plan generation."""

import json
import socket
import sys

import pytest
from fastapi.testclient import TestClient

from api import server
from api.session_store import SessionStore
from models.schemas import SessionBundle, WorkflowStage
from services.config import AppConfig
from services import workflow_engine as engine
from services.workflow_engine import load_cached_demo


_SOCKET_CONNECT = socket.socket.connect


@pytest.fixture(autouse=True)
def offline_asgi(monkeypatch, forbid_live_network):
    if sys.platform == "win32":
        blocked_connect = socket.socket.connect

        def connect_socketpair_only(sock, address):
            # Windows asyncio uses a private socketpair to wake its event loop.
            if sys._getframe(1).f_code is socket.socketpair.__code__:
                return _SOCKET_CONNECT(sock, address)
            return blocked_connect(sock, address)

        monkeypatch.setattr(socket.socket, "connect", connect_socketpair_only)


def _session(client, store):
    demo = load_cached_demo()
    sid = client.post("/api/sessions", json={"run_mode": "live"}).json()["session_id"]
    with store.access(sid) as entry:
        entry.state.update(
            rp_current_stage=WorkflowStage.IDEATION,
            rp_topic_input=demo.topic,
            rp_papers_by_id={paper.paper_id: paper for paper in demo.papers},
            rp_paper_order=[paper.paper_id for paper in demo.papers],
            rp_landscape=demo.landscape,
            rp_selected_direction_id=demo.selected_direction_id,
            rp_key_paper_ids=demo.key_paper_ids,
            rp_fulltext_results=demo.fulltext_results,
            rp_direction_synthesis=demo.direction_synthesis,
            rp_ideas=demo.ideas,
        )
    return f"/api/sessions/{sid}", demo


def test_confirming_an_idea_does_not_generate_a_plan(monkeypatch):
    store = SessionStore()
    monkeypatch.setattr(server, "run_stage5_generate_plan",
                        lambda idea, *_: load_cached_demo().research_plans_by_idea_id["idea_1"].model_copy(
                            update={"idea_id": idea.idea_id, "idea_title": idea.title,
                                    "research_question": idea.research_question}))
    with TestClient(server.create_app(config=AppConfig(llm_api_key="test-key"), store=store)) as client:
        url, demo = _session(client, store)
        first = demo.ideas[0].idea_id
        response = client.post(f"{url}/ideas/confirm", json={"idea_id": first})
        assert response.status_code == 200, response.text
        assert response.json()["selected_idea_id"] == first
        assert response.json()["research_plans_by_idea_id"] == {}
        assert response.json()["current_stage"] == 4
        assert client.post(f"{url}/ideas/confirm", json={"idea_id": "missing"}).status_code == 400
        plan = client.post(f"{url}/plan", json={"idea_id": first})
        assert plan.status_code == 200, plan.text
        assert plan.json()["current_stage"] == 5


def test_user_idea_is_registered_without_changing_its_words(monkeypatch):
    store = SessionStore()
    seen = []

    def proposed_plan(idea, *_):
        seen.append(idea)
        return load_cached_demo().research_plans_by_idea_id["idea_1"].model_copy(
            update={"idea_id": idea.idea_id, "idea_title": idea.title,
                    "research_question": idea.research_question})

    monkeypatch.setattr(server, "run_stage5_generate_plan", proposed_plan)
    with TestClient(server.create_app(config=AppConfig(llm_api_key="test-key"), store=store)) as client:
        url, demo = _session(client, store)
        original = {"title": " My question ", "description": " Can we reduce calls?\nKeep F1 stable. ",
                    "constraints": "Keep the retriever fixed."}
        response = client.post(f"{url}/ideas/custom", json=original)
        assert response.status_code == 200, response.text
        data = response.json()
        own = data["ideas"][-1]
        assert own["source"] == "user_defined"
        assert own["dimension"] == "user_defined"
        assert own["original_idea"] == original
        assert own["research_question"] == original["description"]
        assert data["selected_idea_id"] == own["idea_id"]
        assert data["research_plans_by_idea_id"] == {}
        assert len(data["ideas"]) == len(demo.ideas) + 1
        again = client.post(f"{url}/ideas/custom", json=original).json()
        assert again["selected_idea_id"] == own["idea_id"]
        assert len(again["ideas"]) == len(data["ideas"])
        changed = client.post(f"{url}/ideas/custom", json={**original, "description": "A revised question"}).json()
        assert changed["selected_idea_id"] != own["idea_id"]
        assert len(changed["ideas"]) == len(data["ideas"]) + 1
        assert client.post(f"{url}/ideas/custom", json={**original, "description": " "}).status_code == 400
        client.post(f"{url}/ideas/confirm", json={"idea_id": own["idea_id"]})
        planned = client.post(f"{url}/plan", json={"idea_id": own["idea_id"]})
        assert planned.status_code == 200, planned.text
        assert seen[0].original_idea == original
        assert planned.json()["research_plans_by_idea_id"][own["idea_id"]]["research_question"] == original["description"]
        exported = SessionBundle.model_validate_json(client.get(f"{url}/export/json").content)
        assert exported.ideas[-2].original_idea == original
        assert exported.selected_idea_id == own["idea_id"]
        markdown = client.get(f"{url}/export/markdown", params={"idea_id": own["idea_id"]})
        assert markdown.status_code == 200
        assert "## Idea source\n\nUser-defined" in markdown.text
        assert "## Original constraints\n\nKeep the retriever fixed." in markdown.text


def test_cached_demo_does_not_register_an_arbitrary_idea():
    with TestClient(server.create_app()) as client:
        sid = client.post("/api/sessions", json={"run_mode": "cached_demo"}).json()["session_id"]
        response = client.post(f"/api/sessions/{sid}/ideas/custom",
                               json={"title": "", "description": "My idea", "constraints": ""})
        assert response.status_code == 409


def test_generated_plan_keeps_the_exact_user_question(monkeypatch):
    demo = load_cached_demo()
    original = {"title": "Mine", "description": " Can we use fewer calls?\nKeep F1 stable. ",
                "constraints": "Only one GPU"}
    idea = demo.ideas[0].model_copy(update={
        "idea_id": "custom_test", "dimension": "user_defined", "source": "user_defined",
        "original_idea": original, "research_question": original["description"], "scores": None,
    })
    example_plan = demo.research_plans_by_idea_id[demo.ideas[0].idea_id]
    raw_data = example_plan.model_dump(exclude={
        "idea_id", "idea_title", "research_question", "code_availability", "warnings", "supporting_evidence",
    })
    raw_data.update(hypothesis="A proposed testable hypothesis", supporting_evidence=[])

    def prompt(name, model, config, **kwargs):
        assert name == "research_plan"
        sent = json.loads(kwargs["idea_json"])
        assert sent["original_idea"] == original
        assert sent["research_question"] == original["description"]
        return model.model_validate(raw_data)

    monkeypatch.setattr(engine, "_prompt", prompt)
    monkeypatch.setattr(engine, "verify_repositories", lambda *_: example_plan.code_availability)
    plan = engine.run_stage5_generate_plan(
        idea, demo.direction_synthesis, {paper.paper_id: paper for paper in demo.papers},
        demo.fulltext_results, AppConfig(llm_api_key="test-key"),
    )
    assert plan.research_question == original["description"]
    assert plan.hypothesis == "A proposed testable hypothesis"


@pytest.mark.parametrize("enabled", [False, True])
def test_custom_prior_art_is_opt_in_and_saved_once(monkeypatch, enabled):
    store = SessionStore()
    calls = []

    def check(idea, papers, config):
        calls.append(idea.idea_id)
        assert set(papers) == set(demo.direction_synthesis.analyzed_paper_ids)
        return demo.ideas[0].prior_art.model_copy(update={"idea_id": idea.idea_id})

    def generate(idea, *_):
        assert (idea.prior_art is not None) == enabled
        return demo.research_plans_by_idea_id["idea_1"].model_copy(update={
            "idea_id": idea.idea_id, "idea_title": idea.title, "research_question": idea.research_question,
        })

    monkeypatch.setattr(server, "run_prior_art_check", check)
    monkeypatch.setattr(server, "run_stage5_generate_plan", generate)
    with TestClient(server.create_app(config=AppConfig(llm_api_key="test-key"), store=store)) as client:
        url, demo = _session(client, store)
        original = {"title": "Budget", "description": "Reduce calls?", "constraints": "Fixed retriever"}
        sid = client.post(f"{url}/ideas/custom", json=original).json()["selected_idea_id"]
        assert not calls
        body = {"idea_id": sid, "check_prior_art": enabled}
        assert client.post(f"{url}/plan", json={**body, "check_prior_art": "true"}).status_code == 422
        for _ in range(2):
            response = client.post(f"{url}/plan", json=body)
            assert response.status_code == 200, response.text
        assert calls == ([sid] if enabled else [])
        bundle = SessionBundle.model_validate_json(client.get(f"{url}/export/json").content)
        own = next(i for i in bundle.ideas if i.idea_id == sid)
        assert own.original_idea == original
        assert (own.prior_art is not None) == enabled
        md = client.get(f"{url}/export/markdown", params={"idea_id": sid}).text
        assert ("## Prior-art comparison" in md) == enabled
