import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
from pydantic import BaseModel

from models import schemas as s
from services import arxiv_client, config as config_service, llm_client, rag, workflow_engine as engine
from services.config import AppConfig
from services.exporter import export_research_plan_markdown, export_session_json
from services.fulltext import ingest_uploaded_pdf
from test_pdf import make_pdf

ROOT = Path(__file__).resolve().parents[1]


def _example(template):
    text = (ROOT / "prompts" / f"{template}.txt").read_text(encoding="utf-8")
    return json.loads(text.split("Example json output\n", 1)[1])


@pytest.mark.parametrize("use_upload", [False, True], ids=["abstract-fallback", "consented-upload"])
def test_offline_stage_one_through_five(monkeypatch, mock_http, use_upload):
    p1, p2 = "arxiv:2403.14403", "oa:W2"
    pdf = make_pdf()
    requests = []

    def serve(request):
        requests.append(request.url.host)
        if request.url.host == "api.openalex.org":
            if request.url.params["search"] == "seed retrieval":
                return httpx.Response(200, json={"results": [
                    {"id": "https://openalex.org/W1", "ids": {"arxiv": "2403.14403"},
                     "title": "Adaptive retrieval router", "abstract_inverted_index": {"Router": [0]},
                     "publication_year": 2024},
                    {"id": "https://openalex.org/W2", "title": "Iterative retrieval",
                     "abstract_inverted_index": {"Code": [0], "https://github.com/lab/test-tool": [1]},
                     "publication_year": 2023},
                    {"id": "https://openalex.org/W3", "title": "Retrieval evaluation",
                     "abstract_inverted_index": {"Evaluation": [0]}, "publication_year": 2022},
                ]})
            return httpx.Response(200, json={"results": [
                {"id": "https://openalex.org/W91", "title": "An independent verified candidate",
                 "abstract_inverted_index": {"Unrelated": [0], "seed.": [1]}, "publication_year": 2024},
            ]})
        if request.url.host == "export.arxiv.org":
            return httpx.Response(200, text='<feed xmlns="http://www.w3.org/2005/Atom"/>')
        if request.url.host == "arxiv.org":
            return httpx.Response(200, content=pdf, headers={"Content-Type": "application/pdf"})
        if request.url.host == "api.github.com":
            assert request.url.path == "/repos/lab/test-tool"
            return httpx.Response(200, json={"id": 13, "full_name": "lab/test-tool", "private": False,
                                             "html_url": "https://github.com/lab/test-tool"})
        pytest.fail(f"Unexpected mocked host {request.url.host}")

    mock_http(serve)
    monkeypatch.setattr(arxiv_client, "_wait_for_slot", lambda: None)
    mock_vector = np.zeros(s.EMBEDDING_DIM, dtype=np.float32)
    mock_vector[0] = 1
    monkeypatch.setattr(rag, "embed_texts", lambda texts: np.stack([mock_vector] * len(texts)))
    calls = []

    refs = [
        {"paper_id": p1, "section": "Introduction", "page_numbers": [1, 999], "quote_or_claim": "Paired costs."},
        {"paper_id": p2, "section": "Introduction", "page_numbers": [5], "quote_or_claim": "Iterative retrieval."},
        {"paper_id": "arxiv:9999.12345", "section": None, "page_numbers": [], "quote_or_claim": "Fabricated"},
    ]

    def complete(**kwargs):
        prompt = kwargs["messages"][-1]["content"]
        assert "private-student-name.pdf" not in prompt
        calls.append(prompt)
        assert "extra_body" not in kwargs
        if prompt.startswith("Normalize"):
            output = {"canonical_topic": "Adaptive retrieval", "search_queries": ["seed retrieval"],
                      "domain_keywords": ["retrieval"]}
        elif prompt.startswith("Group"):
            output = _example("landscape")
            for direction in output["directions"]:
                direction.update(representative_paper_ids=[p1, p2], recommended_key_paper_ids=[p1, p2])
        elif prompt.startswith("Analyze"):
            output = _example("paper_analysis")
            output["evidence_refs"] = refs
        elif prompt.startswith("Use the supplied analyses"):
            output = _example("direction_synthesis")
            output["evidence_refs"] = refs
        elif prompt.startswith("Generate exactly four"):
            output = _example("idea_generation")
            for idea in output["ideas"]:
                idea["supporting_evidence"] = refs
                idea["research_gap"] += " https://github.com/made-up/repository"
        elif prompt.startswith("Assess"):
            output = _example("prior_art")
            output["closest_works"][0]["paper_id"] = "oa:W91"
            output["closest_works"][0]["title"] = "Fake title from model"
        else:
            assert prompt.startswith("Design")
            output = _example("research_plan")
            output["recommended_baselines"][0]["paper_id"] = "arxiv:9999.12345"
            output["supporting_evidence"] = refs
            output["code_availability"] = {"status": "verified", "verified_repos": [{"url": "https://invalid.example"}]}
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop",
                                                        message=SimpleNamespace(content=json.dumps(output)))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=complete)), close=lambda: None)
    monkeypatch.setattr(llm_client, "OpenAI", lambda **kwargs: client)
    config = AppConfig(llm_api_key="test-key", llm_provider="compatible")

    papers, landscape = engine.run_stage1_explore("Adaptive retrieval", config)
    assert len(papers) == 3 and len(landscape.directions) == 3
    assert len(calls) == 2 and "arxiv.org" not in requests
    papers_by_id = {paper.paper_id: paper for paper in papers}
    direction = landscape.directions[0]
    ids, results = engine.run_stage3_acquire_key_papers(direction, papers_by_id, config)
    assert ids == [p1, p2]
    assert results[p1].status is s.PdfAcquisitionStatus.ACQUIRED
    assert results[p2].status is s.PdfAcquisitionStatus.UNAVAILABLE
    if use_upload:
        results[p2] = ingest_uploaded_pdf(papers_by_id[p2], pdf, "private-student-name.pdf")
        config = config.model_copy(update={"allow_uploaded_text_to_llm": True})
    papers_by_id = engine.sync_paper_evidence(papers_by_id, results)
    synthesis, ideas = engine.run_stage4_analyze_and_ideate(direction, ids, papers_by_id, results, config)
    expected_mode = s.ReadingMode.DIRECT_FULLTEXT if use_upload else s.ReadingMode.MIXED_FULLTEXT_AND_ABSTRACT
    assert synthesis.reading_mode is expected_mode
    assert {ref.paper_id: ref.page_numbers for ref in synthesis.evidence_refs} == {p1: [1], p2: []}
    assert len(ideas) == 4 and len({idea.dimension for idea in ideas}) == 4
    assert all(idea.prior_art.closest_works[0].title == "An independent verified candidate" for idea in ideas)
    assert all("made-up" not in idea.research_gap for idea in ideas)
    assert not any(prompt.startswith("Design") for prompt in calls)
    chosen = ideas[2]
    plan = engine.run_stage5_generate_plan(chosen, synthesis, papers_by_id, results, config)
    assert plan.recommended_baselines[0].paper_id is None
    assert plan.code_availability.verified_repos[0].repo_name == "lab/test-tool"
    assert {ref.paper_id: ref.page_numbers for ref in plan.supporting_evidence} == {p1: [1], p2: []}
    bundle = s.SessionBundle(
        exported_at="2026-12-05T00:00:00Z", run_mode="live", topic="Adaptive retrieval",
        papers=list(papers_by_id.values()), landscape=landscape, selected_direction_id=direction.direction_id,
        key_paper_ids=ids, fulltext_results=results, direction_synthesis=synthesis, ideas=ideas,
        selected_idea_id=chosen.idea_id, research_plans_by_idea_id={chosen.idea_id: plan},
    )
    markdown = export_research_plan_markdown(bundle, chosen.idea_id)
    assert "## Smoke test" in markdown and "pages 1" in markdown
    exported = s.SessionBundle.model_validate_json(export_session_json(bundle))
    if use_upload:
        uploaded = exported.fulltext_results[p2].parsed_full_text
        assert uploaded.origin is s.FullTextOrigin.USER_UPLOAD and uploaded.page_count == 2
        assert uploaded.source_filename is None and uploaded.pages == [] and uploaded.full_markdown == ""
    else:
        assert exported == bundle
    assert len(calls) == 11


def test_upload_success_invalidates_downstream_and_failed_upload_keeps_last_result():
    paper = s.Paper(paper_id="oa:W24", title="Example", abstract="An abstract")
    state = {}
    engine.initialize_session_state(state, AppConfig())
    state.update(rp_key_paper_ids=[paper.paper_id], rp_papers_by_id={paper.paper_id: paper},
                 rp_research_plans_by_idea_id={"old": object()})
    failed = ingest_uploaded_pdf(paper, b"<html>not a PDF</html>", "bad.pdf")
    assert not engine.apply_uploaded_full_text(state, failed)
    assert "old" in state["rp_research_plans_by_idea_id"]
    acquired = ingest_uploaded_pdf(paper, make_pdf(), "uploaded.pdf")
    assert engine.apply_uploaded_full_text(state, acquired)
    assert state["rp_research_plans_by_idea_id"] == {}
    assert state["rp_papers_by_id"][paper.paper_id].evidence_level is s.EvidenceLevel.FULL_TEXT
    assert not engine.apply_uploaded_full_text(state, failed)
    assert not engine.apply_uploaded_full_text(state, acquired)
    assert state["rp_fulltext_results"][paper.paper_id] == acquired


def test_config_precedence_and_no_key_fallback(monkeypatch):
    monkeypatch.setattr(config_service, "dotenv_values", lambda path: {"LLM_API_KEY": "test-dotenv"})
    monkeypatch.setenv("LLM_API_KEY", "test-env")
    assert config_service.load_config().llm_api_key == "test-env"
    monkeypatch.delenv("LLM_API_KEY")
    assert config_service.load_config().llm_api_key == "test-dotenv"
    monkeypatch.setattr(config_service, "dotenv_values", lambda path: {})
    monkeypatch.setenv("RP_DEFAULT_MODE", "live")
    config = config_service.load_config()
    assert config.default_mode is s.RunMode.CACHED_DEMO
    assert not config_service.get_api_health(config).llm_configured


def test_missing_llm_key_is_typed_and_does_not_instantiate_client(monkeypatch):
    class Output(BaseModel):
        answer: int

    monkeypatch.setattr(llm_client, "OpenAI", lambda **kwargs: pytest.fail("No client should be created"))
    with pytest.raises(s.ResearchPilotError) as trapped:
        llm_client.call_llm_json("Return json", "Test", Output, thinking=False, config=AppConfig())
    assert trapped.value.error.code is s.ErrorCode.RP_CONFIG_MISSING_LLM_KEY
