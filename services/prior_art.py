import json

from pydantic import BaseModel, ConfigDict

from models.schemas import (
    PRIOR_ART_CANDIDATE_LIMIT, PRIOR_ART_TOP_K, ClosestWorkItem, IdeaCard, OverlapLevel,
    Paper, PriorArtAssessment, ResearchPilotError,
)
from services.config import AppConfig
from services.llm_client import _SYSTEM, call_llm_json, clean_generated_text, render_prompt
from services.paper_search import _same_paper, search_papers
from services.rag import VectorIndex


class _ClosestWorkRaw(BaseModel):
    model_config = ConfigDict(extra="ignore")

    paper_id: str
    overlap_summary: str
    key_difference: str


class _PriorArtRaw(BaseModel):
    model_config = ConfigDict(extra="ignore")

    overlap_level: OverlapLevel
    closest_works: list[_ClosestWorkRaw]
    remaining_difference: str
    novelty_risk_rationale: str


def _unknown(idea: IdeaCard, queries: list[str], warnings: list[str]) -> PriorArtAssessment:
    return PriorArtAssessment(
        idea_id=idea.idea_id, search_queries_used=queries, overlap_level=OverlapLevel.UNKNOWN,
        remaining_difference="No independent comparison is available from this search.",
        novelty_risk_rationale="The available search evidence is insufficient to assess overlap.",
        warnings=warnings,
    )


def run_prior_art_check(
    idea: IdeaCard,
    existing_papers: dict[str, Paper],
    config: AppConfig,
) -> PriorArtAssessment:
    queries = list(dict.fromkeys(" ".join(text.split())[:300] for text in
                                 (idea.title, idea.research_question) if text.strip()))
    try:
        papers, warnings = search_papers(queries, PRIOR_ART_CANDIDATE_LIMIT, config)
    except ResearchPilotError as exc:
        return _unknown(idea, queries, [exc.error.message])
    seeds = list(existing_papers.values())
    candidates = {paper.paper_id: paper for paper in papers if paper.paper_id not in existing_papers
                  and not any(_same_paper(paper, seed) for seed in seeds)}
    missing = [pid for pid, p in candidates.items() if not (p.abstract or "").strip()]
    if missing:
        warnings.append("Excluded candidates without abstracts: " + ", ".join(missing))
        for pid in missing:
            del candidates[pid]
    if not candidates:
        return _unknown(idea, queries, [*warnings, "Secondary search returned no independent candidates with abstracts."])
    index = VectorIndex.build(list(candidates), [f"{p.title}\n{p.abstract or ''}" for p in candidates.values()])
    ranked = index.query(f"{idea.title}\n{idea.research_question}\n{idea.proposed_approach}", PRIOR_ART_TOP_K)
    if getattr(index, "lexical_fallback", False):
        warnings.append("Semantic embeddings unavailable. Prior-art candidates were ranked by word overlap.")
    papers_by_id = {pid: candidates[pid] for pid, _ in ranked}
    scores = {pid: max(0.0, min(1.0, score)) for pid, score in ranked}
    context = [{"paper_id": p.paper_id, "title": p.title, "abstract": p.abstract} for p in papers_by_id.values()]
    raw = call_llm_json(
        _SYSTEM, render_prompt("prior_art", idea_json=idea.model_dump_json(),
                               candidate_papers_json=json.dumps(context, ensure_ascii=False)),
        _PriorArtRaw, thinking=True, config=config,
    )
    closest = []
    seen = set()
    for item in raw.closest_works:
        paper = papers_by_id.get(item.paper_id)
        if paper is None or item.paper_id in seen:
            warnings.append("Some unverified citations were filtered by the grounding validator.")
            continue
        closest.append(ClosestWorkItem(
            paper_id=paper.paper_id, title=paper.title, authors=paper.authors, year=paper.year,
            paper_url=paper.paper_url, similarity_score=scores[paper.paper_id],
            overlap_summary=clean_generated_text(item.overlap_summary),
            key_difference=clean_generated_text(item.key_difference),
        ))
        seen.add(paper.paper_id)
    if not closest:
        return _unknown(idea, queries, [*dict.fromkeys(warnings), "No verifiable prior-art comparison was returned."])
    return PriorArtAssessment(
        idea_id=idea.idea_id, search_queries_used=queries, overlap_level=raw.overlap_level, closest_works=closest,
        remaining_difference=clean_generated_text(raw.remaining_difference),
        novelty_risk_rationale=clean_generated_text(raw.novelty_risk_rationale),
        warnings=list(dict.fromkeys(warnings)),
    )
