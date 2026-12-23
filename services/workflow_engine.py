import json
from collections.abc import MutableMapping
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from models.schemas import (
    DEFAULT_IDEA_COUNT, DEFAULT_SEARCH_LIMIT, FULLTEXT_DIRECT_CHAR_BUDGET, MAX_DIRECTIONS, MAX_KEY_PAPERS,
    MAX_SINGLE_PAPER_CHARS, MIN_DIRECTIONS, MIN_KEY_PAPERS, AblationItem, BaselineSpec, DatasetSpec,
    DifficultyLevel, DirectionSynthesis, ErrorCode, EvidenceLevel, EvidenceRef, FullTextAcquisitionResult,
    FullTextOrigin, IdeaCard, IdeaScores, InnovationDimension, MetricSpec, NormalizedQuery, Paper, PaperAnalysis,
    PaperSection, PaperSource, PdfAcquisitionStatus, RatingLevel, ReadingMode, ResearchDirection, ResearchLandscape,
    ResearchPilotError, ResearchPlan, RunMode, ServiceError, SessionBundle, SmokeTestSpec, WorkflowStage,
)
from services.config import AppConfig
from services.fulltext import abstract_or_metadata, acquire_full_text
from services.llm_client import _SYSTEM, call_llm_json, clean_generated_text, render_prompt
from services.paper_search import search_papers
from services.prior_art import run_prior_art_check
from services.progress import emit_progress
from services.rag import VectorIndex
from services.repo_verifier import verify_repositories

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_DEMO_PATH = "examples/demo_topic.json"
_CITATION_WARNING = "Some unverified citations were filtered by the grounding validator."
T = TypeVar("T", bound=BaseModel)


class _Raw(BaseModel):
    model_config = ConfigDict(extra="ignore")


class _QueryRaw(_Raw):
    canonical_topic: str = Field(min_length=1)
    search_queries: list[str] = Field(min_length=1)
    domain_keywords: list[str] = Field(min_length=1)

    @field_validator("search_queries", "domain_keywords", mode="before")
    @classmethod
    def remove_blank_and_duplicate_terms(cls, value: object) -> object:
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return list(dict.fromkeys(" ".join(term.split()) for term in value if term.strip()))
        return value


class _DirectionRaw(_Raw):
    direction_id: str
    name: str
    summary: str
    rationale: str
    representative_paper_ids: list[str]
    recommended_key_paper_ids: list[str]


class _LandscapeRaw(_Raw):
    overview: str
    directions: list[_DirectionRaw] = Field(min_length=MIN_DIRECTIONS)

    @model_validator(mode="after")
    def distinct_names(self) -> "_LandscapeRaw":
        if len({" ".join(item.name.casefold().split()) for item in self.directions if item.name.strip()}) < MIN_DIRECTIONS:
            raise ValueError("Provide at least three distinct research directions")
        return self


class EvidenceRefRaw(_Raw):
    paper_id: str
    section: str | None = None
    page_numbers: list[int] = Field(default_factory=list)
    quote_or_claim: str


class _AnalysisRaw(_Raw):
    core_problem: str
    method_summary: str
    experiments_and_datasets: list[str]
    key_findings: list[str]
    limitations: list[str]
    open_questions: list[str]
    evidence_refs: list[EvidenceRefRaw]


class _SynthesisRaw(_Raw):
    cross_paper_methods: list[str]
    known_limitations: list[str]
    open_questions: list[str]
    evidence_refs: list[EvidenceRefRaw]


class _IdeaRaw(_Raw):
    idea_id: str
    dimension: InnovationDimension
    dimension_label: str
    title: str
    research_question: str
    research_gap: str
    hypothesis: str
    proposed_approach: str
    why_it_might_work: str
    supporting_evidence: list[EvidenceRefRaw]
    scores: IdeaScores


class _PortfolioRaw(_Raw):
    ideas: list[_IdeaRaw] = Field(min_length=DEFAULT_IDEA_COUNT, max_length=DEFAULT_IDEA_COUNT)

    @model_validator(mode="after")
    def diverse(self) -> "_PortfolioRaw":
        required = {InnovationDimension.METHOD_INNOVATION, InnovationDimension.ROBUSTNESS,
                    InnovationDimension.EFFICIENCY, InnovationDimension.CROSS_DOMAIN}
        if {idea.dimension for idea in self.ideas} != required:
            raise ValueError("Use the four required innovation dimensions once each")
        if len({" ".join(idea.title.casefold().split()) for idea in self.ideas if idea.title.strip()}) != DEFAULT_IDEA_COUNT:
            raise ValueError("Each of the four ideas must have a distinct nonempty title")
        return self


class _PlanRaw(_Raw):
    hypothesis: str | None = None
    recommended_baselines: list[BaselineSpec] = Field(min_length=1)
    datasets: list[DatasetSpec] = Field(min_length=1)
    metrics: list[MetricSpec] = Field(min_length=1)
    comparison_experiment: str
    ablations: list[AblationItem] = Field(min_length=1)
    smoke_test: SmokeTestSpec
    failure_signals: list[str] = Field(min_length=1)
    estimated_difficulty: DifficultyLevel
    difficulty_rationale: str
    supporting_evidence: list[EvidenceRefRaw]


def _prompt(name: str, model: type[T], config: AppConfig, *, thinking: bool = False, **values: str) -> T:
    result = call_llm_json(_SYSTEM, render_prompt(name, **values), model, thinking=thinking, config=config)
    return model.model_validate(_clean_prose(result.model_dump(mode="json")))


def _clean_prose(value):
    if isinstance(value, dict):
        return {key: item if key.endswith("_id") else _clean_prose(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_clean_prose(item) for item in value]
    return clean_generated_text(value) if isinstance(value, str) else value


def _warn_grounding(warnings: list[str]) -> None:
    if _CITATION_WARNING not in warnings:
        warnings.append(_CITATION_WARNING)


def _ground_directions(raw: list[dict], papers: list[Paper], warnings: list[str]) -> list[ResearchDirection]:
    ids = list(dict.fromkeys(paper.paper_id for paper in papers))
    allowed = set(ids)
    seen = set()
    directions = []
    for direction in raw:
        name = " ".join(direction["name"].casefold().split())
        if not name or name in seen:
            continue
        seen.add(name)
        representative = list(dict.fromkeys(pid for pid in direction["representative_paper_ids"] if pid in allowed))
        recommended = list(dict.fromkeys(pid for pid in direction["recommended_key_paper_ids"] if pid in allowed))
        if len(representative) != len(direction["representative_paper_ids"]) or len(
            recommended
        ) != len(direction["recommended_key_paper_ids"]):
            _warn_grounding(warnings)
        fallback = list(dict.fromkeys([*representative, *recommended, *ids]))
        if not representative:
            representative = fallback[:MIN_KEY_PAPERS]
        if len(recommended) < MIN_KEY_PAPERS:
            recommended = list(dict.fromkeys([*recommended, *fallback]))[:MIN_KEY_PAPERS]
        directions.append(ResearchDirection.model_validate({
            **direction, "direction_id": f"dir_{len(directions) + 1}",
            "representative_paper_ids": representative[:MAX_KEY_PAPERS],
            "recommended_key_paper_ids": recommended[:MAX_KEY_PAPERS],
        }))
        if len(directions) == MAX_DIRECTIONS:
            break
    return directions


def run_stage1_explore(topic: str, config: AppConfig) -> tuple[list[Paper], ResearchLandscape]:
    topic = topic.strip()
    if not topic:
        raise ResearchPilotError(ServiceError(
            code=ErrorCode.RP_SEARCH_EMPTY_RESULT, message="Enter a research topic before searching.",
        ))
    emit_progress("phase", step="normalize_topic", message="Preparing search queries", detail=None)
    raw = _prompt("query_normalize", _QueryRaw, config, raw_topic=topic)
    normalized = NormalizedQuery(raw_topic=topic, canonical_topic=raw.canonical_topic,
                                 search_queries=raw.search_queries[:3], domain_keywords=raw.domain_keywords[:8])
    emit_progress("phase", step="search_papers", message="Searching for papers", detail=None)
    papers, warnings = search_papers(normalized.search_queries, DEFAULT_SEARCH_LIMIT, config)
    if len(papers) < MIN_KEY_PAPERS:
        raise ResearchPilotError(ServiceError(
            code=ErrorCode.RP_SEARCH_EMPTY_RESULT,
            message="Fewer than two distinct papers were found. Try broadening your topic keywords.",
            details={"paper_count": len(papers)},
        ))
    if len(papers) < 15:
        warnings.append(f"Only {len(papers)} distinct papers were found for this topic.")
    emit_progress("phase", step="rank_papers", message="Ranking papers by relevance", detail=None)
    index = VectorIndex.build([p.paper_id for p in papers], [f"{p.title}\n{p.abstract or ''}" for p in papers])
    ranks: dict[str, float] = {}
    for keyword_query in normalized.search_queries:
        for pid, score in index.query(keyword_query, 8):
            ranks[pid] = max(score, ranks.get(pid, -1.0))
    if getattr(index, "lexical_fallback", False):
        warnings.append("Semantic embeddings unavailable. Landscape context was ranked by word overlap.")
    papers = [paper.model_copy(update={"relevance_score": max(0.0, min(1.0, ranks[paper.paper_id]))})
              if paper.paper_id in ranks else paper for paper in papers]
    selected = sorted(papers, key=lambda paper: ranks.get(paper.paper_id, -2.0), reverse=True)
    context_count = min(len(papers), max(MIN_KEY_PAPERS, len(ranks)))
    selected = selected[:context_count]
    context = [{"paper_id": p.paper_id, "title": p.title, "year": p.year, "abstract": p.abstract}
               for p in selected]
    emit_progress("phase", step="build_landscape", message="Synthesizing research directions", detail=None)
    landscape = _prompt("landscape", _LandscapeRaw, config, topic=normalized.canonical_topic,
                        papers_context_json=json.dumps(context, ensure_ascii=False))
    directions = _ground_directions([item.model_dump() for item in landscape.directions], selected, warnings)
    return papers, ResearchLandscape(
        topic=topic, normalized_query=normalized, overview=landscape.overview,
        directions=directions, rag_retrieval_count=len(selected), warnings=warnings,
    )


def run_stage3_acquire_key_papers(
    direction: ResearchDirection,
    papers_by_id: dict[str, Paper],
    config: AppConfig,
) -> tuple[list[str], dict[str, FullTextAcquisitionResult]]:
    ids = [pid for pid in dict.fromkeys(direction.recommended_key_paper_ids) if pid in papers_by_id]
    if len(ids) < MIN_KEY_PAPERS:
        ids = [pid for pid in dict.fromkeys([*ids, *direction.representative_paper_ids])
               if pid in papers_by_id][:MIN_KEY_PAPERS]
    if len(ids) < MIN_KEY_PAPERS:
        raise ResearchPilotError(ServiceError(code=ErrorCode.RP_SEARCH_EMPTY_RESULT,
                                             message="This direction needs at least two available papers."))
    ids = ids[:MAX_KEY_PAPERS]
    results = {}
    for pid in ids:
        paper = papers_by_id[pid]
        emit_progress("phase", step="acquire_full_text", message="Retrieving paper evidence", detail=paper.title)
        results[pid] = acquire_full_text(paper, config)
    return ids, results


def _active_fulltext(paper_id: str, results: dict[str, FullTextAcquisitionResult]) -> list[PaperSection]:
    result = results.get(paper_id)
    if (result and result.status is PdfAcquisitionStatus.ACQUIRED and result.paper_id == paper_id
            and result.parsed_full_text and result.parsed_full_text.paper_id == paper_id):
        return [section for section in result.parsed_full_text.sections
                if section.paper_id == paper_id and section.text.strip()]
    return []


def _require_upload_consent(
    paper_ids: list[str], fulltext_results: dict[str, FullTextAcquisitionResult], config: AppConfig,
) -> None:
    if config.allow_uploaded_text_to_llm:
        return
    for pid in paper_ids:
        result = fulltext_results.get(pid)
        if result and result.paper_id == pid and result.origin is FullTextOrigin.USER_UPLOAD:
            raise ResearchPilotError(ServiceError(
                code=ErrorCode.RP_FULLTEXT_UNAVAILABLE,
                message="Live analysis of uploaded evidence requires permission to process it with the configured LLM provider.",
                details={"requires_upload_consent": True},
            ))


def _section_text(section: PaperSection) -> str:
    return f"## {section.heading} [pages {section.page_start}–{section.page_end}]\n{section.text}"


def _anchor(section: PaperSection) -> bool:
    return section.heading.casefold().startswith(("abstract", "introduction", "limitations", "conclusion"))


def _pack_sections(
    sections: list[PaperSection], ordered_optional: list[PaperSection], budget: int,
) -> list[PaperSection]:
    required = [section for section in sections if _anchor(section)] or sections[:1]
    kept = {}

    def add(section: PaperSection, limit: int) -> int:
        if section.section_id in kept:
            return 0
        overhead = len(_section_text(section)) - len(section.text) + 2
        if limit <= overhead:
            return 0
        text = section.text[:limit - overhead].rstrip()
        if not text:
            return 0
        item = section
        if len(text) < len(section.text):
            item = section.model_copy(update={"text": text, "char_count": len(text), "page_end": section.page_start})
        kept[section.section_id] = item
        return len(_section_text(item)) + 2

    shared = budget // (len(required) + bool(ordered_optional))
    remaining = budget
    for section in required:
        remaining -= add(section, shared)
    for section in ordered_optional:
        remaining -= add(section, remaining)
    return [kept[section.section_id] for section in sections if section.section_id in kept]


def _reading_contexts(
    papers: list[Paper], fulltext_results: dict[str, FullTextAcquisitionResult], query: str,
    warnings: list[str] | None = None,
) -> tuple[ReadingMode, dict[str, str], dict[str, list[PaperSection]]]:
    by_paper = {paper.paper_id: _active_fulltext(paper.paper_id, fulltext_results) for paper in papers}
    count = sum(bool(sections) for sections in by_paper.values())
    abstracts = {p.paper_id: (p.abstract or "No abstract or full text available.")[:4096]
                 for p in papers if not by_paper[p.paper_id]}
    full_budget = FULLTEXT_DIRECT_CHAR_BUDGET - sum(map(len, abstracts.values()))
    sizes = {pid: sum(len(_section_text(section)) + 2 for section in sections)
             for pid, sections in by_paper.items()}
    if count and sum(sizes.values()) > full_budget:
        mode = ReadingMode.SECTION_RAG_FALLBACK
        optional = {section.section_id: section for group in by_paper.values() for section in group
                    if not _anchor(section) and not section.heading.casefold().startswith("appendix")}
        index = VectorIndex.build(list(optional), [_section_text(section)[:4096] for section in optional.values()])
        ranked = [optional[sid] for sid, _ in index.query(query, 6) if sid in optional]
        quota = min(MAX_SINGLE_PAPER_CHARS, full_budget // count)
        for pid, group in by_paper.items():
            if group:
                preferred = [section for section in ranked if section.paper_id == pid]
                by_paper[pid] = _pack_sections(group, preferred, quota)
        if warnings is not None and getattr(index, "lexical_fallback", False):
            warnings.append("Semantic embeddings unavailable. Sections were ranked by word overlap.")
    elif not count:
        mode = ReadingMode.ABSTRACT_ONLY
    elif count == len(papers):
        mode = ReadingMode.DIRECT_FULLTEXT
    else:
        mode = ReadingMode.MIXED_FULLTEXT_AND_ABSTRACT
    if mode is not ReadingMode.SECTION_RAG_FALLBACK:
        for pid, group in by_paper.items():
            if sizes[pid] > MAX_SINGLE_PAPER_CHARS:
                optional = sorted(group, key=lambda section: section.heading.casefold().startswith("appendix"))
                by_paper[pid] = _pack_sections(group, optional, MAX_SINGLE_PAPER_CHARS)
    contexts = {
        paper.paper_id: abstracts[paper.paper_id] if paper.paper_id in abstracts
        else "\n\n".join(map(_section_text, by_paper[paper.paper_id]))
        for paper in papers
    }
    return mode, contexts, by_paper


def _ground_refs(
    refs: list[EvidenceRefRaw], papers: dict[str, Paper],
    sections_by_paper: dict[str, list[PaperSection]], warnings: list[str],
    *, inherited_refs: list[EvidenceRef] | None = None,
) -> list[EvidenceRef]:
    result = []
    for raw in refs:
        paper = papers.get(raw.paper_id)
        inherited = [ref for ref in inherited_refs or [] if ref.paper_id == raw.paper_id]
        if paper is None or raw.paper_id not in sections_by_paper or (inherited_refs is not None and not inherited):
            _warn_grounding(warnings)
            continue
        section_name = None
        pages = []
        if paper.evidence_level is EvidenceLevel.FULL_TEXT:
            sections = sections_by_paper[raw.paper_id]
            if raw.section:
                key = " ".join(raw.section.casefold().split())
                sections = [section for section in sections if " ".join(section.heading.casefold().split()) == key]
                inherited_names = {ref.section for ref in inherited}
                if sections and (inherited_refs is None or sections[0].heading in inherited_names):
                    section_name = sections[0].heading
                else:
                    sections = []
            inherited_pages = {page for ref in inherited if raw.section is None or ref.section == section_name
                               for page in ref.page_numbers}
            pages = sorted({page for page in raw.page_numbers
                            if any(section.page_start <= page <= section.page_end for section in sections)
                            and (inherited_refs is None or page in inherited_pages)})
        if pages != raw.page_numbers or section_name != raw.section:
            _warn_grounding(warnings)
        result.append(EvidenceRef(
            paper_id=paper.paper_id, paper_title=paper.title, evidence_level=paper.evidence_level,
            section=section_name, page_numbers=pages, quote_or_claim=raw.quote_or_claim,
        ))
    return result


def run_stage4_analyze_and_ideate(
    direction: ResearchDirection,
    key_paper_ids: list[str],
    papers_by_id: dict[str, Paper],
    fulltext_results: dict[str, FullTextAcquisitionResult],
    config: AppConfig,
) -> tuple[DirectionSynthesis, list[IdeaCard]]:
    ids = list(dict.fromkeys(key_paper_ids))
    if not MIN_KEY_PAPERS <= len(ids) <= MAX_KEY_PAPERS or any(pid not in papers_by_id for pid in ids):
        raise ResearchPilotError(ServiceError(code=ErrorCode.RP_SEARCH_EMPTY_RESULT,
                                             message="Select two to four available key papers."))
    _require_upload_consent(ids, fulltext_results, config)
    emit_progress("phase", step="prepare_evidence", message="Preparing evidence for analysis", detail=None)
    papers = [papers_by_id[pid] for pid in ids]
    warnings: list[str] = []
    mode, contexts, sections = _reading_contexts(papers, fulltext_results, f"{direction.name}\n{direction.summary}",
                                                 warnings)
    effective = {
        paper.paper_id: paper.model_copy(update={"evidence_level": EvidenceLevel.FULL_TEXT
                                                if sections[paper.paper_id] else abstract_or_metadata(paper)})
        for paper in papers
    }
    analyses = []
    for pid, paper in effective.items():
        emit_progress("phase", step="analyze_paper", message="Analyzing paper evidence", detail=paper.title)
        if paper.evidence_level is EvidenceLevel.METADATA_ONLY:
            analyses.append(PaperAnalysis(
                paper_id=pid, paper_title=paper.title, evidence_level=paper.evidence_level,
                core_problem="An abstract or full text is required to assess the research problem.",
                method_summary="Method details are unavailable from the current metadata.",
                limitations=["Evidence is limited to bibliographic metadata."],
            ))
            continue
        raw = _prompt("paper_analysis", _AnalysisRaw, config, paper_id=pid, paper_title=paper.title,
                      evidence_level=paper.evidence_level.value, paper_content=contexts[pid])
        analyses.append(PaperAnalysis(
            paper_id=pid, paper_title=paper.title, evidence_level=paper.evidence_level,
            evidence_refs=_ground_refs(raw.evidence_refs, {pid: paper}, {pid: sections[pid]}, warnings),
            **raw.model_dump(exclude={"evidence_refs"}),
        ))
    if any(paper.evidence_level is not EvidenceLevel.METADATA_ONLY for paper in effective.values()):
        emit_progress("phase", step="synthesize_direction", message="Synthesizing evidence across papers", detail=None)
        raw_summary = _prompt(
            "direction_synthesis", _SynthesisRaw, config, thinking=True, direction_name=direction.name,
            paper_analyses_json=json.dumps([item.model_dump(mode="json") for item in analyses], ensure_ascii=False),
        )
    else:
        raw_summary = _SynthesisRaw(
            cross_paper_methods=[], known_limitations=["The selected papers only provide bibliographic metadata."],
            open_questions=[], evidence_refs=[],
        )
    analysis_refs = [ref for analysis in analyses for ref in analysis.evidence_refs]
    synthesis = DirectionSynthesis(
        direction_id=direction.direction_id, direction_name=direction.name, reading_mode=mode,
        analyzed_paper_ids=ids, full_text_paper_ids=[pid for pid, p in effective.items()
                                                   if p.evidence_level is EvidenceLevel.FULL_TEXT],
        abstract_only_paper_ids=[pid for pid, p in effective.items() if p.evidence_level is EvidenceLevel.ABSTRACT_ONLY],
        paper_analyses=analyses, evidence_refs=_ground_refs(raw_summary.evidence_refs, effective, sections, warnings,
                                                           inherited_refs=analysis_refs),
        **raw_summary.model_dump(exclude={"evidence_refs"}),
    )
    emit_progress("phase", step="generate_ideas", message="Generating research ideas", detail=None)
    portfolio = _prompt("idea_generation", _PortfolioRaw, config, thinking=True,
                        direction_name=direction.name, synthesis_json=synthesis.model_dump_json())
    ideas = []
    for index, raw in enumerate(portfolio.ideas, 1):
        idea = IdeaCard(
            idea_id=f"idea_{index}", direction_id=direction.direction_id,
            dimension_label=raw.dimension.value.replace("_", " ").title().replace("Cross Domain", "Cross-Domain"),
            supporting_evidence=_ground_refs(raw.supporting_evidence, effective, sections, warnings,
                                              inherited_refs=[*analysis_refs, *synthesis.evidence_refs]),
            **raw.model_dump(exclude={"idea_id", "dimension_label", "supporting_evidence"}),
        )
        if not idea.supporting_evidence:
            idea = idea.model_copy(update={"scores": idea.scores.model_copy(update={"evidence_strength": RatingLevel.LOW})})
        emit_progress("phase", step="check_prior_art", message="Checking prior art", detail=idea.title)
        ideas.append(idea.model_copy(update={"prior_art": run_prior_art_check(idea, effective, config)}))
    return synthesis.model_copy(update={"warnings": warnings}), ideas


def run_stage5_generate_plan(
    idea: IdeaCard,
    synthesis: DirectionSynthesis,
    papers_by_id: dict[str, Paper],
    fulltext_results: dict[str, FullTextAcquisitionResult],
    config: AppConfig,
) -> ResearchPlan:
    if idea.direction_id != synthesis.direction_id:
        raise ValueError("The chosen idea must belong to the supplied synthesis")
    _require_upload_consent(synthesis.analyzed_paper_ids, fulltext_results, config)
    emit_progress("phase", step="generate_plan", message="Drafting the research plan", detail=idea.title)
    raw = _prompt("research_plan", _PlanRaw, config, thinking=True, idea_json=idea.model_dump_json(),
                  synthesis_json=synthesis.model_dump_json(),
                  prior_art_json=idea.prior_art.model_dump_json() if idea.prior_art else "null")
    effective = {pid: papers_by_id[pid] for pid in synthesis.analyzed_paper_ids if pid in papers_by_id}
    sections = {pid: _active_fulltext(pid, fulltext_results) for pid in effective}
    effective = {pid: paper.model_copy(update={"evidence_level": EvidenceLevel.FULL_TEXT if sections[pid]
                                              else abstract_or_metadata(paper)}) for pid, paper in effective.items()}
    warnings: list[str] = []
    baselines = []
    for baseline in raw.recommended_baselines:
        if baseline.paper_id is not None and baseline.paper_id not in effective:
            baseline = baseline.model_copy(update={"paper_id": None})
            _warn_grounding(warnings)
        baselines.append(baseline)
    inherited = [*idea.supporting_evidence, *synthesis.evidence_refs]
    inherited.extend(ref for analysis in synthesis.paper_analyses for ref in analysis.evidence_refs)
    refs = _ground_refs(raw.supporting_evidence, effective, sections, warnings, inherited_refs=inherited)
    emit_progress("phase", step="verify_repositories", message="Verifying code repositories", detail=None)
    hypothesis = (raw.hypothesis or "The user has not specified a testable hypothesis yet") \
        if idea.source == "user_defined" else idea.hypothesis
    return ResearchPlan(
        idea_id=idea.idea_id, idea_title=idea.title, research_question=idea.research_question, hypothesis=hypothesis,
        recommended_baselines=baselines, supporting_evidence=refs, warnings=warnings,
        code_availability=verify_repositories(list(effective.values()), fulltext_results, config),
        **raw.model_dump(exclude={"hypothesis", "recommended_baselines", "supporting_evidence"}),
    )


def load_cached_demo(path: str = "examples/demo_topic.json") -> SessionBundle:
    fixture = _PROJECT_ROOT / path if path == _DEMO_PATH else Path(path)
    try:
        bundle = SessionBundle.model_validate_json(fixture.read_bytes())
        if (bundle.run_mode is not RunMode.CACHED_DEMO or bundle.landscape is None
                or bundle.selected_direction_id is None or not bundle.key_paper_ids
                or set(bundle.fulltext_results) != set(bundle.key_paper_ids)
                or bundle.direction_synthesis is None or len(bundle.ideas) != DEFAULT_IDEA_COUNT
                or any(idea.prior_art is None for idea in bundle.ideas)
                or bundle.research_plans_by_idea_id.keys() != {idea.idea_id for idea in bundle.ideas}):
            raise ValueError("the cached fixture must contain every artifact needed for its prepared direction")
        for result in bundle.fulltext_results.values():
            if result.status is PdfAcquisitionStatus.ACQUIRED and not result.parsed_full_text.full_markdown.strip():
                raise ValueError("acquired cached evidence must contain readable excerpts")
        return bundle
    except (OSError, ValueError):
        raise ResearchPilotError(ServiceError(
            code=ErrorCode.RP_CACHE_LOAD_FAILED, message="Failed to load Cached Demo fixture.",
        )) from None


def _session_defaults(mode: RunMode) -> dict[str, object]:
    return {
        "rp_run_mode": mode, "rp_current_stage": WorkflowStage.TOPIC_INPUT, "rp_topic_input": "",
        "rp_papers_by_id": {}, "rp_paper_order": [], "rp_landscape": None, "rp_selected_direction_id": None,
        "rp_key_paper_ids": [], "rp_fulltext_results": {}, "rp_direction_synthesis": None, "rp_ideas": [],
        "rp_idea_sort_by": "default", "rp_selected_idea_id": None, "rp_research_plans_by_idea_id": {},
        "rp_active_error": None, "rp_warnings": [], "rp_is_loading": False,
    }


def initialize_session_state(state: MutableMapping[str, object], config: AppConfig) -> None:
    for key, value in _session_defaults(config.default_mode).items():
        state.setdefault(key, value)


def sync_paper_evidence(
    papers_by_id: dict[str, Paper], fulltext_results: dict[str, FullTextAcquisitionResult],
) -> dict[str, Paper]:
    synchronized = {}
    for pid, paper in papers_by_id.items():
        result = fulltext_results.get(pid)
        if result is not None and result.paper_id != pid:
            raise ValueError("fulltext result key must match its paper ID")
        level = abstract_or_metadata(paper) if result is None else result.evidence_level
        sources = [source for source in paper.sources if source is not PaperSource.USER_UPLOAD]
        if result and result.origin is FullTextOrigin.USER_UPLOAD and result.status is PdfAcquisitionStatus.ACQUIRED:
            sources.append(PaperSource.USER_UPLOAD)
        synchronized[pid] = paper.model_copy(update={"evidence_level": level, "sources": sources})
    return synchronized


def apply_uploaded_full_text(state: MutableMapping[str, object], result: FullTextAcquisitionResult) -> bool:
    if result.status is not PdfAcquisitionStatus.ACQUIRED or result.origin is not FullTextOrigin.USER_UPLOAD:
        return False
    pid = result.paper_id
    if pid not in state["rp_key_paper_ids"] or pid not in state["rp_papers_by_id"]:
        return False
    results = dict(state["rp_fulltext_results"])
    if results.get(pid) == result:
        return False
    results[pid] = result
    state["rp_fulltext_results"] = results
    reset_from_stage(state, WorkflowStage.IDEATION, clear_uploader_keys=False)
    return True


def reset_from_stage(
    state: MutableMapping[str, object], stage: WorkflowStage | None = None, *, clear_uploader_keys: bool = True,
) -> None:
    defaults = _session_defaults(state.get("rp_run_mode", RunMode.CACHED_DEMO))
    if clear_uploader_keys and (stage is None or stage <= WorkflowStage.IDEATION):
        keep = {f"rp_uploader_{pid}" for pid in state.get("rp_key_paper_ids", [])} \
            if stage is WorkflowStage.IDEATION else set()
        for key in list(state):
            if key.startswith("rp_uploader_") and key not in keep:
                del state[key]
    if stage is None:
        state.update(defaults)
        return
    keys = []
    if stage <= WorkflowStage.LANDSCAPE:
        keys += ["rp_papers_by_id", "rp_paper_order", "rp_landscape"]
    if stage <= WorkflowStage.EVIDENCE:
        keys += ["rp_selected_direction_id", "rp_key_paper_ids", "rp_fulltext_results"]
    if stage <= WorkflowStage.IDEATION:
        keys += ["rp_direction_synthesis", "rp_ideas", "rp_selected_idea_id", "rp_research_plans_by_idea_id",
                 "rp_idea_sort_by", "rp_active_error", "rp_warnings"]
    for key in keys:
        state[key] = defaults[key]
    if stage in {WorkflowStage.EVIDENCE, WorkflowStage.IDEATION}:
        results = state["rp_fulltext_results"]
        keys = state["rp_key_paper_ids"]
        state["rp_fulltext_results"] = {pid: results[pid] for pid in keys if pid in results}
        state["rp_papers_by_id"] = sync_paper_evidence(state["rp_papers_by_id"], state["rp_fulltext_results"])
    state["rp_current_stage"] = WorkflowStage.EVIDENCE if stage is WorkflowStage.IDEATION else stage


def get_cached_stage3(
    bundle: SessionBundle, direction_id: str,
) -> tuple[list[str], dict[str, FullTextAcquisitionResult]] | None:
    if direction_id != bundle.selected_direction_id:
        return None
    return bundle.key_paper_ids.copy(), {
        pid: result.model_copy(deep=True) for pid, result in bundle.fulltext_results.items()
    }


def cached_evidence_matches(
    bundle: SessionBundle, direction_id: str, key_paper_ids: list[str],
    fulltext_results: dict[str, FullTextAcquisitionResult],
) -> bool:
    return (direction_id == bundle.selected_direction_id and key_paper_ids == bundle.key_paper_ids
            and fulltext_results == bundle.fulltext_results)
