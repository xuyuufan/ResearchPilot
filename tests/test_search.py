import httpx
import pytest

from models.schemas import ErrorCode, EvidenceLevel, Paper, ResearchPilotError
from services import arxiv_client, paper_search
from services.config import AppConfig
from services.openalex_client import reconstruct_abstract, search_openalex
from services.semantic_scholar_client import search_semantic_scholar


def test_openalex_mapping_and_empty_index(mock_http):
    assert reconstruct_abstract(None) is None
    assert reconstruct_abstract({"generation": [2], "Retrieval": [0], "augmented": [1]}) == "Retrieval augmented generation"

    def serve(request):
        assert request.url.params["api_key"] == "test-key"
        assert request.url.params["mailto"] == "test@example.org"
        return httpx.Response(200, json={"results": [{
            "id": "https://openalex.org/W123", "display_name": "A verified title", "publication_year": 2024,
            "doi": "https://doi.org/10.1000/ABC", "cited_by_count": 12,
            "authorships": [{"author": {"display_name": "Example Author"}}],
            "abstract_inverted_index": {"A": [0], "summary.": [1]},
            "best_oa_location": {"pdf_url": "https://publisher.example/article.pdf"},
            "content_url": "https://content.openalex.org/works/W123.pdf",
        }]})

    mock_http(serve)
    item, = search_openalex("OpenAlex", 4, AppConfig(openalex_api_key="test-key", openalex_email="test@example.org"))
    assert item.paper_id == "doi:10.1000/abc" and item.openalex_id == "W123"
    assert item.evidence_level is EvidenceLevel.ABSTRACT_ONLY and item.abstract == "A summary."
    assert len(item.pdf_candidates) == 2 and item.pdf_candidates[1].requires_api_key


def test_live_atom_and_year_slop_deduplicate(monkeypatch, mock_http):
    monkeypatch.setattr(arxiv_client, "_wait_for_slot", lambda: None)
    xml = """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
    <entry><id>http://arxiv.org/abs/2401.00001v3</id><title>Multi-source   Search</title>
    <summary>Short summary</summary><author><name>Test Author</name></author>
    <arxiv:doi>10.1000/Test</arxiv:doi><published>2024-01-03T00:00:00Z</published></entry></feed>"""
    mock_http(lambda request: httpx.Response(200, text=xml))
    atom, = arxiv_client.search_arxiv("multi-source", 10, AppConfig())
    location = Paper(paper_id="oa:W14", title="multi-SOURCE search", year=2025,
                     abstract="The longer summary from the other API.", citation_count=3, sources=["openalex"])
    merged, = paper_search.deduplicate_papers([atom, location])
    assert merged.paper_id == "arxiv:2401.00001"
    assert merged.doi == "10.1000/test"
    assert merged.abstract == location.abstract and merged.citation_count == 3
    assert set(merged.sources) == {"openalex", "arxiv"}


def test_s2_disabled_and_search_failures_are_distinguishable(monkeypatch, mock_http):
    assert search_semantic_scholar("Unused", 6, AppConfig()) == []
    monkeypatch.setattr(arxiv_client, "_wait_for_slot", lambda: None)
    mock_http(lambda request: httpx.Response(429))
    with pytest.raises(ResearchPilotError) as failed:
        paper_search.search_papers(["empty"], 5, AppConfig())
    assert failed.value.error.code is ErrorCode.RP_SEARCH_ALL_SOURCES_FAILED
    assert failed.value.error.details["rate_limited"]
    mock_http(lambda request: httpx.Response(200, json={"results": []}) if request.url.host == "api.openalex.org"
              else httpx.Response(503))
    with pytest.raises(ResearchPilotError) as empty:
        paper_search.search_papers(["empty"], 5, AppConfig())
    assert empty.value.error.code is ErrorCode.RP_SEARCH_EMPTY_RESULT
