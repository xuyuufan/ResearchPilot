import pytest
from fastapi.testclient import TestClient

from api import server
from models.schemas import Paper
from services.config import AppConfig
from services.custom_idea_assessment import assess_custom_idea, Review
from test_api import offline_asgi

pytestmark = pytest.mark.usefixtures("offline_asgi")


def session(client, mode):
    sid = client.post("/api/sessions", json={"run_mode": mode}).json()["session_id"]
    return f"/api/sessions/{sid}/idea-review"


draft = {"original": "Can I reduce calls?", "constraints": ["Keep F1"], "keywords": "adaptive retrieval"}


def test_example_and_mode_guard():
    with TestClient(server.create_app()) as client:
        example = client.get("/api/idea-review/example").json()
        assert len(example["review"]["comparisons"]) == 2
        url = session(client, "cached_demo")
        assert client.post(url, json=draft).status_code == 409
        assert client.post(url, json={**draft, "original": " "}).status_code == 400


def test_review_with_abstract(monkeypatch):
    def search(queries, limit, config):
        assert queries == [draft["keywords"]]
        return [Paper(paper_id="oa:W98", title="Example", abstract="A sentence.")], []

    def generate(*args, **kwargs):
        return Review(questions=["When?"], suggestions=["Check costs."],
                      feasibility=["Try a small dataset first."], risks=["Answer quality may fall."], comparisons=[
            dict(paper_id="oa:W98", sentence_index=0, comparison="Check this"),
        ])

    monkeypatch.setattr(server, "search_papers", search)
    monkeypatch.setattr(server, "assess_custom_idea", lambda *args: assess_custom_idea(*args, generate=generate))
    with TestClient(server.create_app(config=AppConfig(llm_api_key="test-key"))) as client:
        url = session(client, "live")
        response = client.post(url, json=draft)
        assert response.status_code == 200, response.text
        review = response.json()["review"]
        assert review["original"] == draft["original"]
        assert review["constraints"] == draft["constraints"]
        assert review["feasibility"] == ["Try a small dataset first."]
        assert review["risks"] == ["Answer quality may fall."]
        assert review["comparisons"][0]["source_sentence"] == "A sentence."
        monkeypatch.setattr(server, "search_papers", lambda *args: ([], []))
        assert client.post(url, json=draft).status_code == 422
