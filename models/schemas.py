"""ResearchPilot data contracts for services, web API, and exports."""

from datetime import datetime
from enum import Enum, IntEnum
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SCHEMA_VERSION = "1.0.0"
DEFAULT_SEARCH_LIMIT = 24
MIN_DIRECTIONS = 3
MAX_DIRECTIONS = 5
MIN_KEY_PAPERS = 2
MAX_KEY_PAPERS = 4
DEFAULT_IDEA_COUNT = 4
PRIOR_ART_CANDIDATE_LIMIT = 8
PRIOR_ART_TOP_K = 5
MAX_PDF_BYTES = 25 * 1024 * 1024
PDF_DOWNLOAD_TIMEOUT_SEC = 15
SCANNED_PDF_MIN_TOTAL_CHARS = 500
SCANNED_PDF_MIN_AVG_CHARS_PER_PAGE = 150
MAX_SINGLE_PAPER_CHARS = 120_000
FULLTEXT_DIRECT_CHAR_BUDGET = 240_000
LLM_MAX_TOKENS_FAST = 4096
LLM_MAX_TOKENS_THINKING = 12000
LLM_MAX_RETRIES = 2
EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIM = 384
EMBEDDING_BATCH_SIZE = 32
NOVELTY_DISCLAIMER = "Preliminary — further literature checking required."
NO_VERIFIED_REPO_TEXT = "No verified repository found"
SCANNED_PDF_ERROR_MESSAGE = "This appears to be a scanned/image-based PDF. OCR is not supported in the MVP. Please provide a text-readable version."


class RunMode(str, Enum):
    LIVE = "live"
    CACHED_DEMO = "cached_demo"

class WorkflowStage(IntEnum):
    TOPIC_INPUT = 1
    LANDSCAPE = 2
    EVIDENCE = 3
    IDEATION = 4
    RESEARCH_PLAN = 5

class PaperSource(str, Enum):
    OPENALEX = "openalex"
    ARXIV = "arxiv"
    SEMANTIC_SCHOLAR = "semantic_scholar"
    USER_UPLOAD = "user_upload"

class EvidenceLevel(str, Enum):
    FULL_TEXT = "full_text"
    ABSTRACT_ONLY = "abstract_only"
    METADATA_ONLY = "metadata_only"

class FullTextOrigin(str, Enum):
    ARXIV_PDF = "arxiv_pdf"
    OPENALEX_OA_PDF = "openalex_oa_pdf"
    S2_OA_PDF = "s2_oa_pdf"
    OPENALEX_CONTENT_API = "openalex_content_api"
    USER_UPLOAD = "user_upload"
    NONE = "none"

class PdfAcquisitionStatus(str, Enum):
    ACQUIRED = "acquired"
    UNAVAILABLE = "unavailable"
    DOWNLOAD_FAILED = "download_failed"
    SCAN_DETECTED = "scan_detected"
    PARSE_FAILED = "parse_failed"

class ReadingMode(str, Enum):
    DIRECT_FULLTEXT = "direct_fulltext"
    MIXED_FULLTEXT_AND_ABSTRACT = "mixed_fulltext_and_abstract"
    SECTION_RAG_FALLBACK = "section_rag_fallback"
    ABSTRACT_ONLY = "abstract_only"

class InnovationDimension(str, Enum):
    METHOD_INNOVATION = "method_innovation"
    ROBUSTNESS = "robustness"
    EFFICIENCY = "efficiency"
    CROSS_DOMAIN = "cross_domain"
    EVALUATION_OR_DATA = "evaluation_or_data"

class OverlapLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    UNKNOWN = "unknown"

class RatingLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

class DifficultyLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

class CodeAvailabilityStatus(str, Enum):
    VERIFIED = "verified"
    NOT_FOUND = "not_found"
    UNVERIFIED_SKIPPED = "unverified_skipped"

class ErrorCode(str, Enum):
    RP_CONFIG_MISSING_LLM_KEY = "RP_CONFIG_MISSING_LLM_KEY"
    RP_SEARCH_ALL_SOURCES_FAILED = "RP_SEARCH_ALL_SOURCES_FAILED"
    RP_SEARCH_EMPTY_RESULT = "RP_SEARCH_EMPTY_RESULT"
    RP_SEARCH_RATE_LIMITED = "RP_SEARCH_RATE_LIMITED"
    RP_FULLTEXT_UNAVAILABLE = "RP_FULLTEXT_UNAVAILABLE"
    RP_PDF_INVALID_CONTENT = "RP_PDF_INVALID_CONTENT"
    RP_PDF_TOO_LARGE = "RP_PDF_TOO_LARGE"
    RP_PDF_CORRUPTED_OR_ENCRYPTED = "RP_PDF_CORRUPTED_OR_ENCRYPTED"
    RP_PDF_SCANNED_UNSUPPORTED = "RP_PDF_SCANNED_UNSUPPORTED"
    RP_LLM_API_ERROR = "RP_LLM_API_ERROR"
    RP_LLM_TIMEOUT = "RP_LLM_TIMEOUT"
    RP_LLM_INVALID_JSON = "RP_LLM_INVALID_JSON"
    RP_GROUNDING_VALIDATION_WARNING = "RP_GROUNDING_VALIDATION_WARNING"
    RP_CACHE_LOAD_FAILED = "RP_CACHE_LOAD_FAILED"


class ServiceError(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: ErrorCode
    message: str
    retryable: bool = False
    details: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class PdfCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    origin: FullTextOrigin
    requires_api_key: bool = False


class Paper(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    abstract: str | None = None
    citation_count: int = 0
    doi: str | None = None
    arxiv_id: str | None = None
    openalex_id: str | None = None
    s2_id: str | None = None
    paper_url: str | None = None
    is_open_access: bool = False
    pdf_url: str | None = None
    pdf_candidates: list[PdfCandidate] = Field(default_factory=list)
    sources: list[PaperSource] = Field(default_factory=list)
    evidence_level: EvidenceLevel = EvidenceLevel.METADATA_ONLY
    relevance_score: float | None = Field(default=None, ge=0.0, le=1.0)

    @field_validator("paper_id")
    @classmethod
    def canonical_prefix(cls, value: str) -> str:
        if not re.fullmatch(r"(?:arxiv|doi|oa|s2|local):\S+", value):
            raise ValueError("paper_id must have a canonical namespace and a nonempty identifier")
        return value


class ParsedPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_number: int = Field(ge=1)
    text: str
    char_count: int = Field(ge=0)


class PaperSection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section_id: str  # format: "{paper_id}::sec_{idx}"
    paper_id: str
    heading: str
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    text: str
    char_count: int = Field(ge=0)

    @model_validator(mode="after")
    def valid_page_range(self) -> "PaperSection":
        if self.page_end < self.page_start:
            raise ValueError("section page_end must be at least page_start")
        return self


class ParsedFullText(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: str
    origin: FullTextOrigin
    source_filename: str | None = None
    page_count: int = Field(ge=1)
    total_chars: int = Field(ge=0)
    avg_chars_per_page: float = Field(ge=0.0)
    pages: list[ParsedPage]
    sections: list[PaperSection]
    full_markdown: str
    truncated_for_llm: bool = False

    @model_validator(mode="after")
    def valid_locations(self) -> "ParsedFullText":
        numbers = [page.page_number for page in self.pages]
        if numbers != sorted(set(numbers)) or any(number > self.page_count for number in numbers):
            raise ValueError("parsed pages must be unique, ordered, and within page_count")
        section_ids = set()
        for section in self.sections:
            if (section.paper_id != self.paper_id or section.page_end > self.page_count
                    or section.section_id in section_ids or not section.section_id.startswith(f"{self.paper_id}::sec_")):
                raise ValueError("parsed sections must belong to this paper and its page range")
            section_ids.add(section.section_id)
        return self


class FullTextAcquisitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: str
    status: PdfAcquisitionStatus
    origin: FullTextOrigin = FullTextOrigin.NONE
    evidence_level: EvidenceLevel
    parsed_full_text: ParsedFullText | None = None
    attempted_origins: list[FullTextOrigin] = Field(default_factory=list)
    error: ServiceError | None = None

    @model_validator(mode="after")
    def valid_acquisition(self) -> "FullTextAcquisitionResult":
        parsed = self.parsed_full_text
        if self.status is PdfAcquisitionStatus.ACQUIRED:
            if (self.evidence_level is not EvidenceLevel.FULL_TEXT or parsed is None
                    or self.origin is FullTextOrigin.NONE or self.error is not None
                    or parsed.paper_id != self.paper_id or parsed.origin is not self.origin):
                raise ValueError("acquired full text must match its paper ID, source, and evidence level")
        elif parsed is not None or self.evidence_level is EvidenceLevel.FULL_TEXT or self.origin is not FullTextOrigin.NONE:
            raise ValueError("failed acquisition cannot carry parsed text or a full-text badge")
        return self


class EvidenceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: str
    paper_title: str
    evidence_level: EvidenceLevel
    section: str | None = None
    page_numbers: list[int] = Field(default_factory=list)
    quote_or_claim: str


class NormalizedQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    raw_topic: str
    canonical_topic: str
    search_queries: list[str] = Field(min_length=1, max_length=3)
    domain_keywords: list[str] = Field(min_length=1, max_length=8)


class ResearchDirection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direction_id: str  # e.g. "dir_1"
    name: str
    summary: str
    rationale: str
    representative_paper_ids: list[str] = Field(min_length=1, max_length=4)
    recommended_key_paper_ids: list[str] = Field(min_length=1, max_length=4)


class ResearchLandscape(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str
    normalized_query: NormalizedQuery
    overview: str
    directions: list[ResearchDirection] = Field(min_length=MIN_DIRECTIONS, max_length=MAX_DIRECTIONS)
    rag_retrieval_count: int = Field(ge=0)
    warnings: list[str] = Field(default_factory=list)


class PaperAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: str
    paper_title: str
    evidence_level: EvidenceLevel
    core_problem: str
    method_summary: str
    experiments_and_datasets: list[str] = Field(default_factory=list)
    key_findings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)


class DirectionSynthesis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direction_id: str
    direction_name: str
    reading_mode: ReadingMode
    analyzed_paper_ids: list[str]
    full_text_paper_ids: list[str] = Field(default_factory=list)
    abstract_only_paper_ids: list[str] = Field(default_factory=list)
    paper_analyses: list[PaperAnalysis]
    cross_paper_methods: list[str]
    known_limitations: list[str]
    open_questions: list[str]
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ClosestWorkItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    paper_url: str | None = None
    similarity_score: float | None = Field(default=None, ge=0.0, le=1.0)
    overlap_summary: str
    key_difference: str


class PriorArtAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idea_id: str
    search_queries_used: list[str]
    overlap_level: OverlapLevel
    closest_works: list[ClosestWorkItem] = Field(default_factory=list)
    remaining_difference: str
    novelty_risk_rationale: str
    novelty_confidence_note: str = NOVELTY_DISCLAIMER
    warnings: list[str] = Field(default_factory=list)


class IdeaScores(BaseModel):
    model_config = ConfigDict(extra="forbid")
    novelty: RatingLevel
    feasibility: RatingLevel
    evidence_strength: RatingLevel
    risk: RatingLevel


class IdeaCard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idea_id: str  # e.g. "idea_1"
    direction_id: str
    dimension: InnovationDimension | Literal["user_defined"]
    dimension_label: str  # e.g. "Method Innovation", "Robustness", "Efficiency", "Cross-Domain"
    source: Literal["ai_generated", "user_defined"] = "ai_generated"
    original_idea: dict[str, str] | None = None
    title: str
    research_question: str
    research_gap: str
    hypothesis: str
    proposed_approach: str
    why_it_might_work: str
    supporting_evidence: list[EvidenceRef] = Field(default_factory=list)
    scores: IdeaScores | None = None
    prior_art: PriorArtAssessment | None = None

    @model_validator(mode="after")
    def valid_source(self) -> "IdeaCard":
        if self.source == "user_defined":
            if (self.dimension != "user_defined" or self.original_idea is None
                    or set(self.original_idea) != {"title", "description", "constraints"}):
                raise ValueError("a user-defined idea must preserve its original text")
            if self.research_question != self.original_idea["description"]:
                raise ValueError("a user-defined research question must match its original text")
        elif self.original_idea is not None or self.scores is None:
            raise ValueError("an AI-generated idea needs scores and no original user text")
        return self


class BaselineSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    paper_id: str | None = None
    rationale: str


class DatasetSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    task_or_domain: str
    reason: str


class MetricSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    target_property: str
    higher_is_better: bool = True


class AblationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variant_name: str
    component_modified: str
    expected_effect: str


class SmokeTestSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objective: str
    minimal_dataset_slice: str
    estimated_runtime: str
    steps: list[str] = Field(min_length=1)
    success_signal: str
    failure_signal: str


class VerifiedRepo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repo_name: str  # "owner/repo"
    url: str
    stars: int | None = None
    matched_paper_id: str | None = None
    verification_method: Literal["http_head_200", "github_api_verified"]


class CodeAvailability(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: CodeAvailabilityStatus = CodeAvailabilityStatus.NOT_FOUND
    display_message: str = NO_VERIFIED_REPO_TEXT
    verified_repos: list[VerifiedRepo] = Field(default_factory=list)


class ResearchPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idea_id: str
    idea_title: str
    research_question: str
    hypothesis: str
    recommended_baselines: list[BaselineSpec] = Field(min_length=1)
    datasets: list[DatasetSpec] = Field(min_length=1)
    metrics: list[MetricSpec] = Field(min_length=1)
    comparison_experiment: str
    ablations: list[AblationItem] = Field(min_length=1)
    smoke_test: SmokeTestSpec
    failure_signals: list[str] = Field(min_length=1)
    estimated_difficulty: DifficultyLevel
    difficulty_rationale: str
    code_availability: CodeAvailability
    supporting_evidence: list[EvidenceRef] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ApiHealthStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    llm_configured: bool
    llm_provider: str
    llm_model: str
    openalex_has_key: bool
    arxiv_enabled: bool = True
    semantic_scholar_has_key: bool
    github_token_configured: bool


class SessionBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = SCHEMA_VERSION
    exported_at: str  # ISO-8601 UTC
    run_mode: RunMode
    topic: str
    papers: list[Paper] = Field(default_factory=list)
    landscape: ResearchLandscape | None = None
    selected_direction_id: str | None = None
    key_paper_ids: list[str] = Field(default_factory=list)
    fulltext_results: dict[str, FullTextAcquisitionResult] = Field(default_factory=dict)
    direction_synthesis: DirectionSynthesis | None = None
    ideas: list[IdeaCard] = Field(default_factory=list)
    selected_idea_id: str | None = None
    research_plans_by_idea_id: dict[str, ResearchPlan] = Field(default_factory=dict)

    @field_validator("schema_version")
    @classmethod
    def supported_schema_version(cls, value: str) -> str:
        if value != SCHEMA_VERSION:
            raise ValueError(f"schema_version must equal {SCHEMA_VERSION}")
        return value

    @field_validator("exported_at")
    @classmethod
    def iso_timestamp(cls, value: str) -> str:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value):
            raise ValueError("exported_at must be a UTC timestamp with second precision")
        datetime.fromisoformat(value)
        return value

    @model_validator(mode="after")
    def valid_links(self) -> "SessionBundle":
        papers = {paper.paper_id: paper for paper in self.papers}
        if len(papers) != len(self.papers):
            raise ValueError("bundle paper IDs must be unique")
        directions = {}
        if self.landscape:
            for direction in self.landscape.directions:
                if direction.direction_id in directions:
                    raise ValueError("bundle direction IDs must be unique")
                directions[direction.direction_id] = direction
                if not papers.keys() >= set(direction.representative_paper_ids + direction.recommended_key_paper_ids):
                    raise ValueError("landscape refers to a paper outside the bundle")
        if self.selected_direction_id is not None and self.selected_direction_id not in directions:
            raise ValueError("selected direction must be present in the landscape")
        keys = set(self.key_paper_ids)
        if len(keys) != len(self.key_paper_ids) or not papers.keys() >= keys:
            raise ValueError("key papers must be unique papers in the bundle")
        if keys and (self.selected_direction_id is None or not MIN_KEY_PAPERS <= len(keys) <= MAX_KEY_PAPERS):
            raise ValueError("key papers require a selected direction and two to four paper IDs")
        for pid, result in self.fulltext_results.items():
            if pid != result.paper_id:
                raise ValueError("fulltext result key must match its paper ID")
            if pid not in keys or result.evidence_level is not papers[pid].evidence_level:
                raise ValueError("fulltext results must be for key papers with synchronized evidence badges")
        for pid, paper in papers.items():
            if paper.evidence_level is EvidenceLevel.FULL_TEXT and pid not in self.fulltext_results:
                raise ValueError("full-text badges require an acquired result in the bundle")
        reference_lists = []
        synthesis = self.direction_synthesis
        if synthesis:
            if (synthesis.direction_id != self.selected_direction_id or synthesis.analyzed_paper_ids != self.key_paper_ids
                    or [item.paper_id for item in synthesis.paper_analyses] != self.key_paper_ids):
                raise ValueError("synthesis must match the selected direction and ordered key papers")
            expected_full = [pid for pid in self.key_paper_ids if papers[pid].evidence_level is EvidenceLevel.FULL_TEXT]
            expected_abstract = [pid for pid in self.key_paper_ids if papers[pid].evidence_level is EvidenceLevel.ABSTRACT_ONLY]
            if synthesis.full_text_paper_ids != expected_full or synthesis.abstract_only_paper_ids != expected_abstract:
                raise ValueError("synthesis evidence levels must match the key-paper evidence")
            for analysis in synthesis.paper_analyses:
                paper = papers[analysis.paper_id]
                if analysis.evidence_level is not paper.evidence_level or analysis.paper_title != paper.title:
                    raise ValueError("paper analysis must match its source metadata")
                if any(ref.paper_id != paper.paper_id for ref in analysis.evidence_refs):
                    raise ValueError("paper analysis references must belong to that paper")
                reference_lists.append(analysis.evidence_refs)
            reference_lists.append(synthesis.evidence_refs)
        ideas = {idea.idea_id: idea for idea in self.ideas}
        if len(ideas) != len(self.ideas):
            raise ValueError("bundle idea IDs must be unique")
        if self.selected_idea_id is not None and self.selected_idea_id not in ideas:
            raise ValueError("selected idea must be present in the bundle")
        for idea in self.ideas:
            if idea.direction_id != self.selected_direction_id or (idea.prior_art and idea.prior_art.idea_id != idea.idea_id):
                raise ValueError("ideas and prior-art records must belong to the selected direction and idea")
            reference_lists.append(idea.supporting_evidence)
        for iid, plan in self.research_plans_by_idea_id.items():
            if iid != plan.idea_id or iid not in ideas or plan.idea_title != ideas[iid].title:
                raise ValueError("plan key and title must refer to a current idea")
            if any(item.paper_id is not None and item.paper_id not in papers for item in plan.recommended_baselines):
                raise ValueError("baseline paper IDs must be present in the bundle")
            reference_lists.append(plan.supporting_evidence)
        for refs in reference_lists:
            for ref in refs:
                paper = papers.get(ref.paper_id)
                if (paper is None or ref.paper_id not in keys or ref.paper_title != paper.title
                        or ref.evidence_level is not paper.evidence_level):
                    raise ValueError("evidence references must match a key paper and its evidence level")
                if ref.evidence_level is not EvidenceLevel.FULL_TEXT:
                    if ref.page_numbers or ref.section is not None:
                        raise ValueError("abstract and metadata evidence cannot cite a page or section")
                    continue
                parsed = self.fulltext_results[ref.paper_id].parsed_full_text
                sections = [section for section in parsed.sections if ref.section is None or section.heading == ref.section]
                if ref.section is not None and not sections:
                    raise ValueError("full text citation section must be present in its parsed paper")
                if any(not any(section.page_start <= page <= section.page_end for section in sections)
                       for page in ref.page_numbers):
                    raise ValueError("full text citation pages must be within its parsed sections")
        return self


class ResearchPilotError(Exception):
    def __init__(self, error: ServiceError) -> None:
        self.error = error
        super().__init__(f"[{error.code.value}] {error.message}")
