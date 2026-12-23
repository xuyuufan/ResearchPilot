export type RunMode = "live" | "cached_demo";

export type WorkflowStage = 1 | 2 | 3 | 4 | 5;

export type PaperSource = "openalex" | "arxiv" | "semantic_scholar" | "user_upload";

export type EvidenceLevel = "full_text" | "abstract_only" | "metadata_only";

export type FullTextOrigin =
  | "arxiv_pdf"
  | "openalex_oa_pdf"
  | "s2_oa_pdf"
  | "openalex_content_api"
  | "user_upload"
  | "none";

export type PdfAcquisitionStatus =
  | "acquired"
  | "unavailable"
  | "download_failed"
  | "scan_detected"
  | "parse_failed";

export type ReadingMode =
  | "direct_fulltext"
  | "mixed_fulltext_and_abstract"
  | "section_rag_fallback"
  | "abstract_only";

export type InnovationDimension =
  | "method_innovation"
  | "robustness"
  | "efficiency"
  | "cross_domain"
  | "evaluation_or_data";

export type OverlapLevel = "low" | "medium" | "high" | "unknown";

export type RatingLevel = "low" | "medium" | "high";

export type DifficultyLevel = "low" | "medium" | "high";

export type CodeAvailabilityStatus = "verified" | "not_found" | "unverified_skipped";

export type IdeaSortBy = "default" | "novelty" | "feasibility" | "evidence_strength" | "risk_asc";

export interface ServiceError {
  code: string;
  message: string;
  retryable: boolean;
  details: Record<string, string | number | boolean | null>;
}

export interface PdfCandidate {
  url: string;
  origin: FullTextOrigin;
  requires_api_key: boolean;
}

export interface Paper {
  paper_id: string;
  title: string;
  authors: string[];
  year: number | null;
  venue: string | null;
  abstract: string | null;
  citation_count: number;
  doi: string | null;
  arxiv_id: string | null;
  openalex_id: string | null;
  s2_id: string | null;
  paper_url: string | null;
  is_open_access: boolean;
  pdf_url: string | null;
  pdf_candidates: PdfCandidate[];
  sources: PaperSource[];
  evidence_level: EvidenceLevel;
  relevance_score: number | null;
}

export interface ParsedPage {
  page_number: number;
  text: string;
  char_count: number;
}

export interface PaperSection {
  section_id: string;
  paper_id: string;
  heading: string;
  page_start: number;
  page_end: number;
  text: string;
  char_count: number;
}

export interface ParsedFullText {
  paper_id: string;
  origin: FullTextOrigin;
  source_filename: string | null;
  page_count: number;
  total_chars: number;
  avg_chars_per_page: number;
  pages: ParsedPage[];
  sections: PaperSection[];
  full_markdown: string;
  truncated_for_llm: boolean;
}

export interface FullTextAcquisitionResult {
  paper_id: string;
  status: PdfAcquisitionStatus;
  origin: FullTextOrigin;
  evidence_level: EvidenceLevel;
  parsed_full_text: ParsedFullText | null;
  attempted_origins: FullTextOrigin[];
  error: ServiceError | null;
}

export interface EvidenceRef {
  paper_id: string;
  paper_title: string;
  evidence_level: EvidenceLevel;
  section: string | null;
  page_numbers: number[];
  quote_or_claim: string;
}

export interface NormalizedQuery {
  raw_topic: string;
  canonical_topic: string;
  search_queries: string[];
  domain_keywords: string[];
}

export interface ResearchDirection {
  direction_id: string;
  name: string;
  summary: string;
  rationale: string;
  representative_paper_ids: string[];
  recommended_key_paper_ids: string[];
}

export interface ResearchLandscape {
  topic: string;
  normalized_query: NormalizedQuery;
  overview: string;
  directions: ResearchDirection[];
  rag_retrieval_count: number;
  warnings: string[];
}

export interface PaperAnalysis {
  paper_id: string;
  paper_title: string;
  evidence_level: EvidenceLevel;
  core_problem: string;
  method_summary: string;
  experiments_and_datasets: string[];
  key_findings: string[];
  limitations: string[];
  open_questions: string[];
  evidence_refs: EvidenceRef[];
}

export interface DirectionSynthesis {
  direction_id: string;
  direction_name: string;
  reading_mode: ReadingMode;
  analyzed_paper_ids: string[];
  full_text_paper_ids: string[];
  abstract_only_paper_ids: string[];
  paper_analyses: PaperAnalysis[];
  cross_paper_methods: string[];
  known_limitations: string[];
  open_questions: string[];
  evidence_refs: EvidenceRef[];
  warnings: string[];
}

export interface ClosestWorkItem {
  paper_id: string;
  title: string;
  authors: string[];
  year: number | null;
  paper_url: string | null;
  similarity_score: number | null;
  overlap_summary: string;
  key_difference: string;
}

export interface PriorArtAssessment {
  idea_id: string;
  search_queries_used: string[];
  overlap_level: OverlapLevel;
  closest_works: ClosestWorkItem[];
  remaining_difference: string;
  novelty_risk_rationale: string;
  novelty_confidence_note: string;
  warnings: string[];
}

export interface IdeaScores {
  novelty: RatingLevel;
  feasibility: RatingLevel;
  evidence_strength: RatingLevel;
  risk: RatingLevel;
}

export interface ReviewDraft {
  original: string;
  keywords: string;
  constraints: string;
}

export interface ReviewResult {
  titles: Record<string, string>;
  review: {
    original: string;
    constraints: string[];
    questions: string[];
    suggestions: string[];
    feasibility?: string[];
    risks?: string[];
    warnings: string[];
    evidence_status: "needs_human_review" | "unknown";
    comparisons: {
      paper_id: string;
      sentence_index: number;
      source_sentence: string;
      comparison: string;
    }[];
  };
}

// Only a server-registered idea can be planned. A ReviewResult has no idea ID.
export interface CustomIdea {
  source: "user_defined";
  prior_art?: PriorArtAssessment | null;
  idea_id: string;
  direction_id: string;
  title: string;
  original_idea: { title: string; description: string; constraints: string };
  research_question: string;
}

export interface IdeaCard {
  // Cached sessions predate source labels.
  source?: "ai_generated";
  idea_id: string;
  direction_id: string;
  dimension: InnovationDimension;
  dimension_label: string;
  title: string;
  research_question: string;
  research_gap: string;
  hypothesis: string;
  proposed_approach: string;
  why_it_might_work: string;
  supporting_evidence: EvidenceRef[];
  scores: IdeaScores;
  prior_art: PriorArtAssessment | null;
}

export interface BaselineSpec {
  name: string;
  paper_id: string | null;
  rationale: string;
}

export interface DatasetSpec {
  name: string;
  task_or_domain: string;
  reason: string;
}

export interface MetricSpec {
  name: string;
  target_property: string;
  higher_is_better: boolean;
}

export interface AblationItem {
  variant_name: string;
  component_modified: string;
  expected_effect: string;
}

export interface SmokeTestSpec {
  objective: string;
  minimal_dataset_slice: string;
  estimated_runtime: string;
  steps: string[];
  success_signal: string;
  failure_signal: string;
}

export interface VerifiedRepo {
  repo_name: string;
  url: string;
  stars: number | null;
  matched_paper_id: string | null;
  verification_method: "http_head_200" | "github_api_verified";
}

export interface CodeAvailability {
  status: CodeAvailabilityStatus;
  display_message: string;
  verified_repos: VerifiedRepo[];
}

export interface ResearchPlan {
  idea_id: string;
  idea_title: string;
  research_question: string;
  hypothesis: string;
  recommended_baselines: BaselineSpec[];
  datasets: DatasetSpec[];
  metrics: MetricSpec[];
  comparison_experiment: string;
  ablations: AblationItem[];
  smoke_test: SmokeTestSpec;
  failure_signals: string[];
  estimated_difficulty: DifficultyLevel;
  difficulty_rationale: string;
  code_availability: CodeAvailability;
  supporting_evidence: EvidenceRef[];
  warnings: string[];
}

export interface ApiHealthStatus {
  llm_configured: boolean;
  llm_provider: string;
  llm_model: string;
  openalex_has_key: boolean;
  arxiv_enabled: boolean;
  semantic_scholar_has_key: boolean;
  github_token_configured: boolean;
}

export interface HealthResponse {
  status: "ok";
  default_mode: RunMode;
  api_health: ApiHealthStatus;
}

export interface SessionSnapshot {
  session_id: string;
  run_mode: RunMode;
  current_stage: WorkflowStage;
  topic: string;
  papers_by_id: Record<string, Paper>;
  paper_order: string[];
  landscape: ResearchLandscape | null;
  selected_direction_id: string | null;
  key_paper_ids: string[];
  fulltext_results: Record<string, FullTextAcquisitionResult>;
  direction_synthesis: DirectionSynthesis | null;
  ideas: (IdeaCard | CustomIdea)[];
  selected_idea_id: string | null;
  research_plans_by_idea_id: Record<string, ResearchPlan>;
  warnings: string[];
  cached_prepared_direction_id: string | null;
  cached_evidence_matches: boolean;
  has_uploaded_evidence: boolean;
  api_health: ApiHealthStatus;
}

export interface DirectionSelectResponse {
  snapshot: SessionSnapshot;
  prepared_offline: boolean;
  notice: string | null;
}

export interface UploadPdfResponse {
  snapshot: SessionSnapshot;
  result: FullTextAcquisitionResult;
}
