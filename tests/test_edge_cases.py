from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
import sys
import time

import httpx
import numpy as np
import pymupdf
import pytest
from pydantic import BaseModel, ValidationError

from models import schemas as s
from services import (
    arxiv_client, embeddings, fulltext, llm_client, paper_search, prior_art, rag,
    repo_verifier, workflow_engine as engine,
)
from services.config import AppConfig
from services.exporter import export_research_plan_markdown, export_session_json
from services.openalex_client import reconstruct_abstract
from services.pdf_parser import parse_pdf_bytes
from test_api import offline_asgi


def _paper(pid="arxiv:2305.06983", title="Active Retrieval Augmented Generation", **kwargs):
    values = {"abstract": "Retrieval adapts during generation."}
    values.update(kwargs)
    values.setdefault("evidence_level", s.EvidenceLevel.ABSTRACT_ONLY if values["abstract"] else
                      s.EvidenceLevel.METADATA_ONLY)
    return s.Paper(paper_id=pid, title=title, **values)


def _acquired(pid, parts, origin=s.FullTextOrigin.ARXIV_PDF):
    pages = [s.ParsedPage(page_number=i, text=body, char_count=len(body))
             for i, (_, body) in enumerate(parts, 1)]
    sections = [
        s.PaperSection(section_id=f"{pid}::sec_{i}", paper_id=pid, heading=heading,
                       page_start=i, page_end=i, text=body, char_count=len(body))
        for i, (heading, body) in enumerate(parts, 1)
    ]
    size = sum(page.char_count for page in pages)
    return s.FullTextAcquisitionResult(
        paper_id=pid, status="acquired", origin=origin, evidence_level="full_text",
        parsed_full_text=s.ParsedFullText(
            paper_id=pid, origin=origin, page_count=len(pages), pages=pages, sections=sections,
            total_chars=size, avg_chars_per_page=size / len(pages),
            full_markdown="\n\n".join(f"## {heading}\n{body}" for heading, body in parts),
        ),
    )


def _directions(ids):
    return [
        s.ResearchDirection(direction_id=f"dir_{i}", name=f"Direction {i}", summary="Summary",
                            rationale="Rationale", representative_paper_ids=ids,
                            recommended_key_paper_ids=ids)
        for i in range(1, 4)
    ]


def _idea(index=1, **kwargs):
    return s.IdeaCard(
        idea_id=f"idea_{index}", direction_id="dir_1", title=f"Routing idea {index}",
        dimension=list(s.InnovationDimension)[index - 1], dimension_label="Routing",
        research_question="Can the system route retrieval?", research_gap="Uncalibrated routing",
        hypothesis="Calibration lowers error.", proposed_approach="Calibrate a retrieval gate.",
        why_it_might_work="The gate can use held-out scores.",
        scores=s.IdeaScores(novelty="medium", feasibility="high", evidence_strength="medium", risk="low"),
        **kwargs,
    )


def _plan(idea, evidence):
    return s.ResearchPlan(
        idea_id=idea.idea_id, idea_title=idea.title, research_question=idea.research_question,
        hypothesis=idea.hypothesis, recommended_baselines=[s.BaselineSpec(name="Fixed-k", rationale="Control")],
        datasets=[s.DatasetSpec(name="HotpotQA", task_or_domain="QA", reason="Includes multihop examples")],
        metrics=[s.MetricSpec(name="F1", target_property="Correctness")],
        comparison_experiment="Fix the retriever and corpus.",
        ablations=[s.AblationItem(variant_name="No gate", component_modified="Gate", expected_effect="More calls")],
        smoke_test=s.SmokeTestSpec(objective="Check routing", minimal_dataset_slice="20 queries",
                                    estimated_runtime="10 minutes", steps=["Run paired routes"],
                                    success_signal="Routes recorded", failure_signal="Missing predictions"),
        failure_signals=["No routing logs"], estimated_difficulty="low", difficulty_rationale="Small slice",
        code_availability=s.CodeAvailability(), supporting_evidence=[evidence],
    )


def _bundle(papers, results, **kwargs):
    ids = [paper.paper_id for paper in papers]
    landscape = s.ResearchLandscape(
        topic="RAG", normalized_query=s.NormalizedQuery(raw_topic="RAG", canonical_topic="RAG",
                                                         search_queries=["retrieval"], domain_keywords=["QA"]),
        overview="RAG", directions=_directions(ids), rag_retrieval_count=len(papers),
    )
    return s.SessionBundle(
        run_mode="cached_demo", topic="RAG", exported_at="2026-12-05T00:00:00Z",
        papers=papers, landscape=landscape, selected_direction_id="dir_1",
        key_paper_ids=ids, fulltext_results=results, **kwargs,
    )


def test_loophole_01_openalex_sparse_unicode_and_bad_positions():
    assert reconstruct_abstract({}) is None
    dirty = {"  Café ": [0], "模型": [3], " déjà ": [3], "vu.": [9], "ignored": [-1, "7", True]}
    assert reconstruct_abstract(dirty) == "Café 模型 déjà vu."


def test_loophole_02_arxiv_legacy_atom_identity(mock_http):
    atom = """<feed xmlns="http://www.w3.org/2005/Atom">
    <entry><id>https://arxiv.org/abs/cs/0601001v1</id><title>Two line
    Atom title</title><published>2006-01-03T00:00:00Z</published><summary>First version</summary></entry>
    <entry><id>https://arxiv.org/abs/cs/0601001v2</id><title>Two line Atom title</title>
    <published>2006-01-03T00:00:00Z</published><summary>A more detailed summary</summary></entry>
    </feed>"""
    mock_http(lambda request: httpx.Response(200, text=atom))
    papers = arxiv_client.search_arxiv("Atom", 2, AppConfig())
    merged, = paper_search.deduplicate_papers(papers)
    assert merged.paper_id == "arxiv:cs/0601001"
    assert merged.title == "Two line Atom title"
    assert merged.doi is None
    assert merged.abstract == "A more detailed summary"


def test_loophole_03_pdf_cascade_stops_oversize_stream(monkeypatch, mock_http):
    chunks_seen = []

    class Oversized(httpx.SyncByteStream):
        def __iter__(self):
            for chunk in (b"%PDF-" + b"X" * 27, b"Y" * 40, b"Z" * 50):
                chunks_seen.append(len(chunk))
                yield chunk

    def serve(request):
        if request.url.path == "/login.pdf":
            return httpx.Response(200, text="<html>Login</html>", headers={"Content-Type": "application/pdf"})
        if request.url.path == "/redirect.pdf":
            return httpx.Response(302, headers={"Location": "/large.pdf"})
        return httpx.Response(200, stream=Oversized())

    monkeypatch.setattr(fulltext, "MAX_PDF_BYTES", 64)
    mock_http(serve)
    paper = _paper("oa:W20", pdf_candidates=[
        s.PdfCandidate(url="https://publisher.example/login.pdf", origin="arxiv_pdf"),
        s.PdfCandidate(url="https://publisher.example/redirect.pdf", origin="openalex_oa_pdf"),
    ])
    result = fulltext.acquire_full_text(paper, AppConfig())
    assert chunks_seen == [32, 40]
    assert result.evidence_level is s.EvidenceLevel.ABSTRACT_ONLY
    assert result.error.code is s.ErrorCode.RP_PDF_TOO_LARGE
    assert result.attempted_origins == [s.FullTextOrigin.ARXIV_PDF, s.FullTextOrigin.OPENALEX_OA_PDF]


def test_loophole_04_pdf_columns_headings_and_appendix():
    with pymupdf.open() as doc:
        page = doc.new_page()
        line = "A retrieval gate has a calibrated decision threshold."
        page.insert_text((45, 70), "1. Introduction", fontname="hebo", fontsize=13)
        page.insert_text((315, 70), "2. Experiments", fontname="hebo", fontsize=13)
        for y in range(95, 235, 16):
            page.insert_text((45, y), line, fontsize=9)
            page.insert_text((315, y), "Right column reports measured latency.", fontsize=9)
        page.insert_text((45, 250), "Method results are illustrative in this toy PDF.", fontsize=9)
        page.insert_text((315, 250), "References", fontname="hebo", fontsize=13)
        page.insert_text((315, 270), "Bibliography entry should be omitted.", fontsize=9)
        last = doc.new_page()
        last.insert_text((45, 70), "Appendix A Experimental Details", fontname="hebo", fontsize=13)
        last.insert_text((45, 90), "The appendix defines the latency accounting settings.", fontsize=9)
        data = doc.tobytes()
    parsed = parse_pdf_bytes(data, "local:0123456789ab", s.FullTextOrigin.USER_UPLOAD)
    assert [section.heading for section in parsed.sections] == [
        "Introduction", "Experiments", "Appendix A Experimental Details",
    ]
    assert "Method results are illustrative" in parsed.sections[0].text
    assert "Right column" not in parsed.sections[0].text
    assert parsed.sections[2].page_start == 2
    assert "Bibliography entry" not in parsed.full_markdown


def test_loophole_05_fallback_reserves_each_papers_anchors(monkeypatch):
    p1, p2 = _paper("arxiv:2305.06983"), _paper("arxiv:2310.11511")
    papers = [p1, p2, _paper("oa:W3", abstract="A" * 800)]
    parts = lambda key: [
        ("Abstract", f"{key} abstract anchor\n" + "a" * 60_000),
        ("Introduction", f"{key} introduction anchor\n" + "i" * 60_000),
        ("Method", f"{key} method\n" + "m" * 130_000),
        ("Limitations", f"{key} limitations anchor\n" + "l" * 60_000),
        ("Conclusion", f"{key} conclusion anchor\n" + "c" * 60_000),
    ]
    results = {paper.paper_id: _acquired(paper.paper_id, parts(str(i)))
               for i, paper in enumerate(papers[:2], 1)}
    monkeypatch.setattr(
        engine.VectorIndex, "build",
        lambda ids, texts: SimpleNamespace(query=lambda query, k: [(ids[0], 1.0)]),
    )
    mode, contexts, used_sections = engine._reading_contexts(papers, results, "adaptive retrieval")
    assert mode is s.ReadingMode.SECTION_RAG_FALLBACK
    for i, paper in enumerate(papers[:2], 1):
        assert all(f"{i} {anchor} anchor" in contexts[paper.paper_id]
                   for anchor in ("abstract", "introduction", "limitations", "conclusion"))
        assert len(contexts[paper.paper_id]) <= s.MAX_SINGLE_PAPER_CHARS
        assert {section.heading for section in used_sections[paper.paper_id]} >= {
            "Abstract", "Introduction", "Limitations", "Conclusion",
        }
    assert sum(map(len, contexts.values())) <= s.FULLTEXT_DIRECT_CHAR_BUDGET


def _completion(content, finish_reason="stop"):
    return SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=content), finish_reason=finish_reason,
    )])


@pytest.mark.parametrize("provider", ["deepseek", "other"])
def test_loophole_06_json_retries_and_provider_extensions(monkeypatch, provider):
    class Output(BaseModel):
        answer: int

    sent = []
    responses = iter([_completion("   "), _completion('{"answer": 0}', "length"),
                      _completion("\n" + chr(96) * 3 + 'json\n{"answer": 7}\n' + chr(96) * 3)])

    def create(**kwargs):
        sent.append(kwargs)
        if provider == "other" and ({"extra_body", "reasoning_effort"} & kwargs.keys()):
            raise RuntimeError("Compatible endpoint rejected unsupported thinking parameters")
        return next(responses)

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)), close=lambda: None)
    monkeypatch.setattr(llm_client, "OpenAI", lambda **kwargs: fake)
    config = AppConfig(llm_api_key="test-key", llm_provider=provider)
    assert llm_client.call_llm_json("Return json", "Try", Output, thinking=True, config=config).answer == 7
    assert len(sent) == 3
    for index, request in enumerate(sent):
        assert request["response_format"] == {"type": "json_object"}
        assert request["max_tokens"] == s.LLM_MAX_TOKENS_THINKING
        if provider == "deepseek" and index == 2:
            assert request["extra_body"]["thinking"]["type"] == "disabled"
            assert "reasoning_effort" not in request
        elif provider == "deepseek":
            assert request["extra_body"]["thinking"]["type"] == "enabled"
            assert request["reasoning_effort"] == "max"
        else:
            assert "extra_body" not in request and "reasoning_effort" not in request


def test_loophole_07_refs_use_actual_visible_pages_and_scope():
    p1 = _paper(evidence_level="full_text")
    p2 = _paper("oa:W2")
    p3 = _paper("oa:W3", title="Unshown paper")
    section = _acquired(p1.paper_id, [("Introduction", "The actual seen section")]).parsed_full_text.sections
    raw = [
        engine.EvidenceRefRaw(paper_id=pid, section="Introduction", page_numbers=[-1, 1, 1, 9],
                              quote_or_claim="A claim")
        for pid in (p1.paper_id, p2.paper_id, p3.paper_id, "oa:ghost")
    ]
    warnings = []
    refs = engine._ground_refs(raw, {p.paper_id: p for p in (p1, p2, p3)},
                               {p1.paper_id: section, p2.paper_id: []}, warnings)
    assert [(ref.paper_id, ref.page_numbers, ref.paper_title) for ref in refs] == [
        (p1.paper_id, [1], p1.title), (p2.paper_id, [], p2.title),
    ]
    assert refs[1].section is None
    assert warnings


def test_loophole_08_prior_art_filters_alternate_seed_identity(monkeypatch):
    seed = _paper(doi="10.1000/shared")
    alias = _paper("doi:10.1000/shared", title=seed.title, doi="https://doi.org/10.1000/SHARED")
    monkeypatch.setattr(prior_art, "search_papers", lambda *args: ([alias], []))
    monkeypatch.setattr(prior_art.VectorIndex, "build", lambda ids, texts: SimpleNamespace(
        query=lambda query, k: [(ids[0], 0.9)]))
    monkeypatch.setattr(prior_art, "call_llm_json", lambda _s, _u, dto, **kw: dto.model_validate({
        "overlap_level": "high", "closest_works": [{"paper_id": alias.paper_id,
                                                    "overlap_summary": "Same", "key_difference": "None"}],
        "remaining_difference": "None", "novelty_risk_rationale": "Same paper",
    }))
    assessment = prior_art.run_prior_art_check(_idea(), {seed.paper_id: seed}, AppConfig())
    assert assessment.overlap_level is s.OverlapLevel.UNKNOWN
    assert assessment.closest_works == []


def test_loophole_09_fastembed_cold_start_one_constructor(monkeypatch, tmp_path):
    started = Barrier(4)
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        time.sleep(0.06)
        return object()

    blocked_cache = tmp_path / "is_a_file"
    blocked_cache.write_text("not a cache directory", encoding="utf-8")
    fallback = tmp_path / "tmp"
    fallback.mkdir()
    monkeypatch.setitem(sys.modules, "fastembed", SimpleNamespace(TextEmbedding=create))
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", str(blocked_cache))
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(fallback))
    embeddings._load_embedding_model.cache_clear()
    try:
        def load():
            started.wait(timeout=5)
            return embeddings.get_embedding_model()

        with ThreadPoolExecutor(4) as pool:
            models = list(pool.map(lambda _: load(), range(4)))
        assert len(calls) == 1
        assert all(model is models[0] for model in models)
        assert calls[0]["threads"] == 1
        assert Path(calls[0]["cache_dir"]).is_relative_to(fallback)
    finally:
        embeddings._load_embedding_model.cache_clear()


def test_loophole_10_rerun_downgrades_removed_papers_and_clears_plans():
    p1 = _paper(evidence_level="full_text", sources=["arxiv", "user_upload"])
    p2 = _paper("oa:W2", title="Second", evidence_level="full_text")
    p3 = _paper("oa:W3", title="Third")
    state = {"foreign_key": "preserve", "rp_run_mode": s.RunMode.LIVE}
    engine.initialize_session_state(state, AppConfig(llm_api_key="test-key"))
    state.update({
        "rp_current_stage": s.WorkflowStage.RESEARCH_PLAN, "rp_topic_input": "RAG",
        "rp_selected_direction_id": "dir_1", "rp_key_paper_ids": [p2.paper_id, p3.paper_id],
        "rp_papers_by_id": {p.paper_id: p for p in (p1, p2, p3)},
        "rp_fulltext_results": {
            p1.paper_id: _acquired(p1.paper_id, [("Method", "One")], s.FullTextOrigin.USER_UPLOAD),
            p2.paper_id: _acquired(p2.paper_id, [("Method", "Two")]),
        },
        "rp_ideas": [_idea()], "rp_selected_idea_id": "idea_1",
        "rp_research_plans_by_idea_id": {"idea_1": object()},
        f"rp_uploader_{p1.paper_id}": b"stale",
    })
    engine.reset_from_stage(state, s.WorkflowStage.IDEATION)
    assert list(state["rp_fulltext_results"]) == [p2.paper_id]
    assert state["rp_papers_by_id"][p1.paper_id].evidence_level is s.EvidenceLevel.ABSTRACT_ONLY
    assert s.PaperSource.USER_UPLOAD not in state["rp_papers_by_id"][p1.paper_id].sources
    assert f"rp_uploader_{p1.paper_id}" not in state
    assert state["rp_research_plans_by_idea_id"] == {}
    assert state["rp_current_stage"] is s.WorkflowStage.EVIDENCE
    engine.reset_from_stage(state, s.WorkflowStage.EVIDENCE)
    assert state["rp_papers_by_id"][p2.paper_id].evidence_level is s.EvidenceLevel.ABSTRACT_ONLY
    engine.reset_from_stage(state, s.WorkflowStage.TOPIC_INPUT)
    assert state["rp_topic_input"] == "RAG" and not state["rp_papers_by_id"]
    state["rp_run_mode"] = s.RunMode.CACHED_DEMO
    engine.reset_from_stage(state)
    assert state["rp_run_mode"] is s.RunMode.CACHED_DEMO and state["rp_topic_input"] == ""
    assert state["foreign_key"] == "preserve"


def test_loophole_11_novelty_claim_and_overlap_without_verified_matches(monkeypatch):
    candidate = _paper("oa:W4")
    monkeypatch.setattr(prior_art, "search_papers", lambda *args: ([candidate], []))
    monkeypatch.setattr(prior_art.VectorIndex, "build", lambda ids, texts: SimpleNamespace(
        query=lambda query, k: [(ids[0], 0.3)]))
    monkeypatch.setattr(prior_art, "call_llm_json", lambda _s, _u, dto, **kw: dto.model_validate({
        "overlap_level": "low", "closest_works": [{"paper_id": "oa:ghost",
                                                   "overlap_summary": "Overlap", "key_difference": "None"}],
        "remaining_difference": "Novel: YES", "novelty_risk_rationale": "This is the first of its kind.",
    }))
    assessment = prior_art.run_prior_art_check(_idea(), {}, AppConfig())
    assert "Novel: YES" not in assessment.remaining_difference
    assert "first of its kind" not in assessment.novelty_risk_rationale
    assert assessment.overlap_level is s.OverlapLevel.UNKNOWN and not assessment.closest_works
    assert assessment.novelty_confidence_note == s.NOVELTY_DISCLAIMER and assessment.warnings


def test_loophole_12_dedup_transitive_aliases_and_identifier_conflicts():
    papers = [
        _paper("doi:10.1000/main", doi="10.1000/main", year=2024),
        _paper(arxiv_id="2305.06983v1", doi="10.1000/main", year=2023),
        _paper("arxiv:2305.06983", arxiv_id="2305.06983v2", year=2023,
               abstract="A much longer authoritative abstract from the preprint."),
        _paper("arxiv:2405.00001", arxiv_id="2405.00001", doi="10.1000/other", year=2024),
    ]
    merged = paper_search.deduplicate_papers(papers)
    assert [paper.paper_id for paper in merged] == ["arxiv:2305.06983", "arxiv:2405.00001"]
    assert merged[0].abstract.startswith("A much longer")
    assert merged[1].doi == "10.1000/other"


def test_loophole_13_ground_landscape_after_filtering():
    p1, p2 = _paper(), _paper("oa:W2")
    raw = [
        {"direction_id": "dup", "name": f"Direction {i}", "summary": "Summary", "rationale": "Rationale",
         "representative_paper_ids": ["oa:ghost"], "recommended_key_paper_ids": [p1.paper_id] * 2}
        for i in range(3)
    ]
    warnings = []
    directions = engine._ground_directions(raw, [p1, p2], warnings)
    assert len({direction.direction_id for direction in directions}) == s.MIN_DIRECTIONS
    for direction in directions:
        assert direction.representative_paper_ids
        assert direction.recommended_key_paper_ids == [p1.paper_id, p2.paper_id]
    assert warnings


def test_loophole_14_cached_artifacts_require_matching_direction_and_evidence():
    p1, p2 = _paper(evidence_level="full_text"), _paper("oa:W2")
    results = {
        p1.paper_id: _acquired(p1.paper_id, [("Method", "Original evidence")]),
        p2.paper_id: s.FullTextAcquisitionResult(paper_id=p2.paper_id, status="unavailable",
                                                evidence_level="abstract_only"),
    }
    bundle = _bundle([p1, p2], results)
    assert engine.get_cached_stage3(bundle, "dir_2") is None
    assert engine.get_cached_stage3(bundle, "dir_1")[0] == bundle.key_paper_ids
    changed = results.copy()
    changed[p2.paper_id] = _acquired(p2.paper_id, [("Method", "New evidence")], s.FullTextOrigin.USER_UPLOAD)
    assert engine.cached_evidence_matches(bundle, "dir_1", bundle.key_paper_ids, results)
    assert not engine.cached_evidence_matches(bundle, "dir_1", bundle.key_paper_ids, changed)


def test_loophole_15_export_redacts_private_pdf_payload():
    p1, p2 = _paper(evidence_level="full_text"), _paper("oa:W2")
    marker = "PRIVATE-LIBRARY-PDF-SENTENCE"
    result = _acquired(p1.paper_id, [("Method", marker)], s.FullTextOrigin.USER_UPLOAD)
    result.parsed_full_text.source_filename = "student-name.pdf"
    evidence = s.EvidenceRef(paper_id=p1.paper_id, paper_title=p1.title, evidence_level="full_text",
                             quote_or_claim=marker, section="Method", page_numbers=[1])
    ideas = [_idea(i) for i in range(1, 5)]
    bundle = _bundle([p1, p2], {p1.paper_id: result}, ideas=ideas,
                     research_plans_by_idea_id={ideas[0].idea_id: _plan(ideas[0], evidence)})
    json_text = export_session_json(bundle)
    assert marker not in json_text and "student-name.pdf" not in json_text
    assert marker not in export_research_plan_markdown(bundle, ideas[0].idea_id)
    sanitized = s.SessionBundle.model_validate_json(json_text)
    assert sanitized.fulltext_results[p1.paper_id].parsed_full_text.page_count == 1
    assert bundle.fulltext_results[p1.paper_id].parsed_full_text.pages[0].text == marker


def test_loophole_16_github_head_is_not_repository_verification(mock_http):
    p = _paper(abstract="A profile https://github.com/account/settings and code https://github.com/lab/tool.")

    def serve(request):
        if request.method == "HEAD":
            return httpx.Response(200)
        if request.url.path == "/repos/lab/tool":
            return httpx.Response(200, json={"full_name": "lab/tool", "html_url": "https://github.com/lab/tool",
                                             "id": 5, "private": False, "stargazers_count": 8})
        return httpx.Response(404)

    mock_http(serve)
    availability = repo_verifier.verify_repositories([p], {}, AppConfig())
    assert [repo.repo_name for repo in availability.verified_repos] == ["lab/tool"]
    assert availability.verified_repos[0].verification_method == "github_api_verified"


def test_loophole_17_vector_index_bounds_and_unique_ids(monkeypatch):
    vector = np.zeros(s.EMBEDDING_DIM, dtype=np.float32)
    vector[0] = 1
    monkeypatch.setattr(rag, "embed_texts", lambda texts: np.stack([vector] * len(texts)))
    index = rag.VectorIndex.build(["a", "b"], ["one", "two"])
    assert index.query("one", 0) == []
    assert index.query("one", 10) == [("a", 1.0), ("b", 1.0)]
    with pytest.raises(ValueError, match="unique"):
        rag.VectorIndex.build(["same", "same"], ["first", "second"])
    with pytest.raises(ValueError, match="length"):
        rag.VectorIndex.build(["one"], ["too", "many"])


def test_loophole_18_bundle_rejects_dangling_fulltext_identity():
    left, right = _paper(), _paper("oa:W2")
    with pytest.raises(ValidationError, match="fulltext result key must match"):
        _bundle([left, right], {left.paper_id: _acquired(right.paper_id, [("Method", "Wrong paper")])})


def test_loophole_19_extracted_text_budget_applies_after_pdf_decode(monkeypatch):
    from services import pdf_parser

    monkeypatch.setattr(pdf_parser, "MAX_EXTRACTED_CHARS", 600)
    with pymupdf.open() as doc:
        page = doc.new_page()
        for y in range(50, 620, 12):
            page.insert_text((40, y), "A compressed text line that occupies little space in the PDF.", fontsize=9)
        data = doc.tobytes(deflate=True)
    with pytest.raises(s.ResearchPilotError) as error:
        parse_pdf_bytes(data, "local:0123456789ab", s.FullTextOrigin.USER_UPLOAD)
    assert error.value.error.code is s.ErrorCode.RP_PDF_TOO_LARGE


def test_loophole_20_redirect_does_not_forward_download_key(mock_http):
    seen = []

    def serve(request):
        seen.append((request.url.host, request.url.params.get("api_key")))
        if request.url.host == "content.openalex.org":
            return httpx.Response(302, headers={"Location": "https://cdn.example/paper.pdf?api_key=dummy-key"})
        return httpx.Response(403)

    mock_http(serve)
    paper = _paper("oa:W20", pdf_candidates=[s.PdfCandidate(
        origin="openalex_content_api", url="https://content.openalex.org/works/W20.pdf", requires_api_key=True,
    )])
    fulltext.acquire_full_text(paper, AppConfig(openalex_api_key="dummy-key"))
    assert seen == [("content.openalex.org", "dummy-key")]


def test_loophole_21_metadata_only_cannot_generate_an_experiment(monkeypatch):
    p1 = _paper()
    p2 = _paper("oa:W2", title="Title without a verified abstract", abstract=None)
    ids = [p1.paper_id, p2.paper_id]
    responses = {
        engine._AnalysisRaw: {
            "core_problem": "Claimed task", "method_summary": "An invented method",
            "experiments_and_datasets": ["An invented experiment"], "key_findings": ["Invented results"],
            "limitations": [], "open_questions": [], "evidence_refs": [],
        },
        engine._SynthesisRaw: {"cross_paper_methods": [], "known_limitations": [],
                               "open_questions": [], "evidence_refs": []},
        engine._PortfolioRaw: {"ideas": [_idea(i).model_dump(mode="json") for i in range(1, 5)]},
    }

    def respond(name, model, config, **kwargs):
        return model.model_validate(responses[model])

    monkeypatch.setattr(engine, "_prompt", respond)
    monkeypatch.setattr(engine, "run_prior_art_check", lambda idea, papers, config: None)
    summary, _ = engine.run_stage4_analyze_and_ideate(
        _directions(ids)[0], ids, {p1.paper_id: p1, p2.paper_id: p2}, {}, AppConfig(llm_api_key="test-key"),
    )
    metadata = summary.paper_analyses[1]
    assert metadata.evidence_level is s.EvidenceLevel.METADATA_ONLY
    assert metadata.experiments_and_datasets == []
    assert metadata.key_findings == [] and metadata.evidence_refs == []


@pytest.mark.parametrize("stage", [4, 5])
def test_loophole_22_live_requires_permission_to_process_uploaded_text(monkeypatch, stage):
    p1 = _paper(evidence_level="full_text")
    p2 = _paper("oa:W2")
    ids = [p1.paper_id, p2.paper_id]
    direction = _directions(ids)[0]
    papers = {p1.paper_id: p1, p2.paper_id: p2}
    uploads = {p1.paper_id: _acquired(p1.paper_id, [("Method", "Private uploaded material")],
                                    s.FullTextOrigin.USER_UPLOAD)}
    config = AppConfig(llm_api_key="test-key")

    def forbidden(*args, **kwargs):
        pytest.fail("Upload evidence reached a provider call without permission")

    monkeypatch.setattr(engine, "_prompt", forbidden)
    with pytest.raises(s.ResearchPilotError) as error:
        if stage == 4:
            engine.run_stage4_analyze_and_ideate(direction, ids, papers, uploads, config)
        else:
            synthesis = s.DirectionSynthesis(
                direction_id=direction.direction_id, direction_name=direction.name,
                reading_mode="mixed_fulltext_and_abstract", analyzed_paper_ids=ids,
                paper_analyses=[], cross_paper_methods=[], known_limitations=[], open_questions=[],
            )
            engine.run_stage5_generate_plan(_idea(), synthesis, papers, uploads, config)
    assert error.value.error.details["requires_upload_consent"] is True


def test_loophole_23_bibliography_only_pdf_could_claim_full_text():
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 50), "References")
        for offset in range(15):
            page.insert_text((40, 70 + 14 * offset), "One long bibliography entry and a journal reference.", fontsize=9)
        data = doc.tobytes()
    result = fulltext.ingest_uploaded_pdf(_paper(), data, "references-only.pdf")
    assert result.status is s.PdfAcquisitionStatus.PARSE_FAILED
    assert result.evidence_level is s.EvidenceLevel.ABSTRACT_ONLY


@pytest.mark.parametrize("invalid_output", ['{"answer":', '{"answer": []}'])
def test_loophole_24_streaming_llm_emits_thinking_and_writing(monkeypatch, invalid_output):
    from services.progress import progress_scope

    class Output(BaseModel):
        answer: str

    def chunk(content=None, *, reasoning=None, finish=None):
        delta = SimpleNamespace(content=content)
        if reasoning is not None:
            delta.reasoning_content = reasoning
        return SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=finish)])

    truncated = '{"answer":"fully formed but truncated"}'
    fence = chr(96) * 3
    pieces = [f"{fence}json\n", '{"ans', 'wer":"', "Évi", 'dence"}', f"\n{fence}"]
    streams = iter([
        [chunk(reasoning="First thought. "), chunk(truncated, finish="length")],
        [chunk(invalid_output), chunk(finish="stop")],
        [chunk(), chunk(reasoning="Final thought.\n"), *(chunk(piece) for piece in pieces),
         chunk(finish="stop"), SimpleNamespace(choices=[])],
    ])
    calls = []
    closed = []

    def create(**kwargs):
        calls.append(kwargs)
        if kwargs.get("stream") is True:
            return iter(next(streams))
        return _completion('{"answer":"ordinary response"}')

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
                           close=lambda: closed.append(True))
    monkeypatch.setattr(llm_client, "OpenAI", lambda **kwargs: fake)
    monkeypatch.setattr(llm_client, "monotonic", lambda: 10.0, raising=False)
    config = AppConfig(llm_api_key="offline-llm-key")
    events = []
    with progress_scope(lambda event, payload: events.append((event, payload))):
        result = llm_client.call_llm_json("Return json", "Try", Output, thinking=True, config=config)
    assert result.answer == "Évidence"
    assert [payload for event, payload in events if event == "thinking"] == [
        {"delta": "First thought. "}, {"delta": "Final thought.\n"},
    ]
    counts = [payload["chars"] for event, payload in events if event == "writing"]
    assert counts == sorted(set(counts))
    assert 1 < len(counts) < 2 + len(pieces), "writing updates should coalesce fast chunks"
    assert counts[-1] == len(truncated + invalid_output + "".join(pieces))
    assert [request["stream"] for request in calls] == [True, True, True]
    assert "finish_reason=length" in calls[1]["messages"][1]["content"]
    assert "Previous response was invalid" in calls[2]["messages"][1]["content"]
    assert calls[0]["extra_body"] == {"thinking": {"type": "enabled"}}
    for retry in calls[1:]:
        assert retry["extra_body"] == {"thinking": {"type": "disabled"}}
        assert "reasoning_effort" not in retry
        assert retry["max_tokens"] == calls[0]["max_tokens"]

    ordinary = llm_client.call_llm_json("Return json", "Try", Output, thinking=False, config=config)
    assert ordinary.answer == "ordinary response"
    assert "stream" not in calls[-1]
    assert calls[-1]["messages"][1]["content"] == "Try"
    assert closed == [True, True]


@pytest.mark.usefixtures("offline_asgi")
def test_loophole_24_progress_scope_isolates_threads_and_async_tasks():
    import asyncio

    from services.progress import emit_progress, progress_scope

    async def run_tasks():
        async def task(label):
            seen = []
            with progress_scope(lambda event, payload: seen.append((event, payload))):
                await asyncio.sleep(0)
                emit_progress("phase", step=label)
            return seen

        return await asyncio.gather(task("left"), task("right"))

    outer = []
    with progress_scope(lambda event, payload: outer.append((event, payload))):
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(emit_progress, "phase", step="other thread").result(timeout=5)
        assert asyncio.run(run_tasks()) == [
            [("phase", {"step": "left"})], [("phase", {"step": "right"})],
        ]
        with pytest.raises(RuntimeError), progress_scope(lambda *_: None):
            raise RuntimeError("restore the outer sink on error")
        emit_progress("phase", step="outer")
    emit_progress("phase", step="outside")
    assert outer == [("phase", {"step": "outer"})]
