# ResearchPilot — 开发规格说明（SPEC）

> **角色定位**：本文档为整个项目的 **唯一事实源（Single Source of Truth）**。
> - **Antigravity** 必须严格按照 §4、§5 与 §9 编写 `app.py` 与 `ui/*.py`，不得擅自更改字段名、`rp_*` 会话键或错误码。
> - **Codex** 必须严格按照 §1–§10 实现 `models/schemas.py`、`services/*.py`、`prompts/*.txt`、`examples/demo_topic.json` 与 `tests/*.py`，并严格遵守 §11 的“先红灯测试证明漏洞，再修复全绿，最后由 Antigravity 通读新代码输出通俗说明文档”的闭环流程。
> - **Round 1A 实测补丁**见 §12。冲突处以 §12 为准，原有字段名、错误码和公开服务函数签名继续有效。

---

## §1 Specification Metadata & Global Conventions

- **Spec Version**: `1.0.0`
- **Python Runtime**: `Python 3.12+`
- **Validation Library**: `pydantic >= 2.7`
  - 所有内部数据契约与导出模型均继承 `BaseModel`，并统一使用 `model_config = ConfigDict(extra="forbid")`（在 §7 中针对 LLM 原始输出的解析 DTO 可单独放宽或由转换层剥离多余字段后构造成严格模型）。
- **命名规范**：
  - Python 属性名、JSON 字段名、`st.session_state` 键名：全部使用小写 `snake_case`；
  - 枚举值使用小写 `snake_case` 字符串。`WorkflowStage` 为 `IntEnum` `1..5`，`ErrorCode` 沿用大写 `RP_*` 字符串。
  - 所有 `st.session_state` 键名：统一使用 `rp_` 前缀；
  - 所有时间字段：使用 ISO-8601 UTC 字符串，格式 `YYYY-MM-DDTHH:MM:SSZ`。

### 1.1 全局锁定常量表（建议定义在 `models/schemas.py` 顶部或 `services/config.py` 并全局复用）

| 常量名 | 锁定值 | 说明 |
| :--- | :--- | :--- |
| `SCHEMA_VERSION` | `"1.0.0"` | `SessionBundle` 版本号 |
| `DEFAULT_SEARCH_LIMIT` | `24` | Stage 1 默认检索条数（允许范围 `15..30`） |
| `MIN_DIRECTIONS` | `3` | Stage 2 最少研究方向数 |
| `MAX_DIRECTIONS` | `5` | Stage 2 最多研究方向数 |
| `MIN_KEY_PAPERS` | `2` | Stage 3 最少关键论文数 |
| `MAX_KEY_PAPERS` | `4` | Stage 3 最多关键论文数 |
| `DEFAULT_IDEA_COUNT` | `4` | Stage 4 固定生成的发散 Idea 数 |
| `PRIOR_ART_CANDIDATE_LIMIT` | `8` | 每个 Idea 二次检索候选上限 |
| `PRIOR_ART_TOP_K` | `5` | 送入 `prior_art.txt` 评估的 Top-K 最相似论文数 |
| `MAX_PDF_BYTES` | `25 * 1024 * 1024` | 单篇 PDF 下载/解析体积上限（25 MB） |
| `PDF_DOWNLOAD_TIMEOUT_SEC` | `15` | 单个 PDF 下载 HTTP 超时秒数 |
| `SCANNED_PDF_MIN_TOTAL_CHARS` | `500` | 少于此总字符数判定为扫描件 |
| `SCANNED_PDF_MIN_AVG_CHARS_PER_PAGE` | `150` | 当 `page_count >= 3` 时页均字符低于此值判定为扫描件 |
| `MAX_SINGLE_PAPER_CHARS` | `120_000` | 单篇全文送入 LLM 的最大保留字符数 |
| `FULLTEXT_DIRECT_CHAR_BUDGET` | `240_000` | 直接全文阅读的总字符预算，超出切换 `section_rag_fallback` |
| `LLM_MAX_TOKENS_FAST` | `4096` | `thinking=False` 任务 `max_tokens` 下限 |
| `LLM_MAX_TOKENS_THINKING` | `12000` | `thinking=True` 任务 `max_tokens` 下限 |
| `LLM_MAX_RETRIES` | `2` | JSON 解析或 Schema 校验失败最大重试次数 |
| `EMBEDDING_MODEL_NAME` | `"sentence-transformers/all-MiniLM-L6-v2"` | FastEmbed 默认模型 ID |
| `EMBEDDING_DIM` | `384` | 向量维度 |
| `EMBEDDING_BATCH_SIZE` | `32` | FastEmbed 批大小（控制云端峰值内存） |
| `NOVELTY_DISCLAIMER` | `"Preliminary — further literature checking required."` | Prior-Art 固定免责声明 |
| `NO_VERIFIED_REPO_TEXT` | `"No verified repository found"` | 无已验证代码仓库固定展示文案 |
| `SCANNED_PDF_ERROR_MESSAGE` | `"This appears to be a scanned/image-based PDF. OCR is not supported in the MVP. Please provide a text-readable version."` | 扫描件固定错误提示 |

---

## §2 Canonical Enums（`models/schemas.py`）

以下所有枚举名称、基类及枚举值必须逐字保持一致：

```python
from enum import Enum, IntEnum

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
```

---

## §3 Core Domain Schemas（`models/schemas.py`）

以下 **27 个 Pydantic v2 模型**构成全部模块间与前后端间的数据契约，所有字段名、类型标注、默认值与约束全部写死。

### 3.1 `ServiceError`
```python
class ServiceError(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: ErrorCode
    message: str
    retryable: bool = False
    details: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
```

### 3.2 `PdfCandidate`
```python
class PdfCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    origin: FullTextOrigin
    requires_api_key: bool = False
```

### 3.3 `Paper`
- `paper_id` 必须遵循规范前缀：`arxiv:...` > `doi:...` > `oa:...` > `s2:...` > `local:...`。
```python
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
```

### 3.4 `ParsedPage`
```python
class ParsedPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_number: int = Field(ge=1)
    text: str
    char_count: int = Field(ge=0)
```

### 3.5 `PaperSection`
```python
class PaperSection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section_id: str  # format: "{paper_id}::sec_{idx}"
    paper_id: str
    heading: str
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    text: str
    char_count: int = Field(ge=0)
```

### 3.6 `ParsedFullText`
```python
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
```

### 3.7 `FullTextAcquisitionResult`
```python
class FullTextAcquisitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: str
    status: PdfAcquisitionStatus
    origin: FullTextOrigin = FullTextOrigin.NONE
    evidence_level: EvidenceLevel
    parsed_full_text: ParsedFullText | None = None
    attempted_origins: list[FullTextOrigin] = Field(default_factory=list)
    error: ServiceError | None = None
```

### 3.8 `EvidenceRef`
- 后端 Grounding Validator 强制确保 `paper_id` 在会话中真实存在、`paper_title` 与 `evidence_level` 从真实 `Paper` 覆写，且当 `evidence_level != EvidenceLevel.FULL_TEXT` 时强制 `page_numbers = []`。
```python
class EvidenceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: str
    paper_title: str
    evidence_level: EvidenceLevel
    section: str | None = None
    page_numbers: list[int] = Field(default_factory=list)
    quote_or_claim: str
```

### 3.9 `NormalizedQuery`
```python
class NormalizedQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    raw_topic: str
    canonical_topic: str
    search_queries: list[str] = Field(min_length=1, max_length=3)
    domain_keywords: list[str] = Field(min_length=1, max_length=8)
```

### 3.10 `ResearchDirection`
```python
class ResearchDirection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direction_id: str  # e.g. "dir_1"
    name: str
    summary: str
    rationale: str
    representative_paper_ids: list[str] = Field(min_length=1, max_length=4)
    recommended_key_paper_ids: list[str] = Field(min_length=1, max_length=4)
```

### 3.11 `ResearchLandscape`
```python
class ResearchLandscape(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str
    normalized_query: NormalizedQuery
    overview: str
    directions: list[ResearchDirection] = Field(min_length=MIN_DIRECTIONS, max_length=MAX_DIRECTIONS)
    rag_retrieval_count: int = Field(ge=0)
    warnings: list[str] = Field(default_factory=list)
```

### 3.12 `PaperAnalysis`
```python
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
```

### 3.13 `DirectionSynthesis`
```python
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
```

### 3.14 `ClosestWorkItem`
```python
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
```

### 3.15 `PriorArtAssessment`
```python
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
```

### 3.16 `IdeaScores`
```python
class IdeaScores(BaseModel):
    model_config = ConfigDict(extra="forbid")
    novelty: RatingLevel
    feasibility: RatingLevel
    evidence_strength: RatingLevel
    risk: RatingLevel
```

### 3.17 `IdeaCard`
```python
class IdeaCard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idea_id: str  # e.g. "idea_1"
    direction_id: str
    dimension: InnovationDimension
    dimension_label: str  # e.g. "Method Innovation", "Robustness", "Efficiency", "Cross-Domain"
    title: str
    research_question: str
    research_gap: str
    hypothesis: str
    proposed_approach: str
    why_it_might_work: str
    supporting_evidence: list[EvidenceRef] = Field(default_factory=list)
    scores: IdeaScores
    prior_art: PriorArtAssessment | None = None
```

### 3.18 `BaselineSpec`
```python
class BaselineSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    paper_id: str | None = None
    rationale: str
```

### 3.19 `DatasetSpec`
```python
class DatasetSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    task_or_domain: str
    reason: str
```

### 3.20 `MetricSpec`
```python
class MetricSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    target_property: str
    higher_is_better: bool = True
```

### 3.21 `AblationItem`
```python
class AblationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variant_name: str
    component_modified: str
    expected_effect: str
```

### 3.22 `SmokeTestSpec`
```python
class SmokeTestSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objective: str
    minimal_dataset_slice: str
    estimated_runtime: str
    steps: list[str] = Field(min_length=1)
    success_signal: str
    failure_signal: str
```

### 3.23 `VerifiedRepo`
```python
class VerifiedRepo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repo_name: str  # "owner/repo"
    url: str
    stars: int | None = None
    matched_paper_id: str | None = None
    verification_method: Literal["http_head_200", "github_api_verified"]
```

### 3.24 `CodeAvailability`
```python
class CodeAvailability(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: CodeAvailabilityStatus = CodeAvailabilityStatus.NOT_FOUND
    display_message: str = NO_VERIFIED_REPO_TEXT
    verified_repos: list[VerifiedRepo] = Field(default_factory=list)
```

### 3.25 `ResearchPlan`
```python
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
```

### 3.26 `ApiHealthStatus`
```python
class ApiHealthStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    llm_configured: bool
    llm_provider: str
    llm_model: str
    openalex_has_key: bool
    arxiv_enabled: bool = True
    semantic_scholar_has_key: bool
    github_token_configured: bool
```

### 3.27 `SessionBundle`
- 同时作为 **JSON 导出格式** 与 **`examples/demo_topic.json` 离线演示文件格式**。
```python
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
```

---

## §4 Streamlit `st.session_state` Contract

所有前端状态必须通过统一辅助函数初始化与读取，严格使用以下 **17 个锁定键名**：

| Session Key | Python 类型 | 默认初始值 | 写入阶段 | 读取阶段 |
| :--- | :--- | :--- | :--- | :--- |
| `rp_run_mode` | `RunMode` | 若配置了 LLM Key 则 `RunMode.LIVE`，否则 `RunMode.CACHED_DEMO` | Sidebar | 全局 |
| `rp_current_stage` | `WorkflowStage` | `WorkflowStage.TOPIC_INPUT` | 全局切换 | 全局渲染路由 |
| `rp_topic_input` | `str` | `""` | Stage 1 / Demo Load | Stage 1–5 / Sidebar |
| `rp_papers_by_id` | `dict[str, Paper]` | `{}` | Stage 1→2 / Stage 3 | Stage 2–5 |
| `rp_paper_order` | `list[str]` | `[]` | Stage 1→2 | Stage 2 |
| `rp_landscape` | `ResearchLandscape \| None` | `None` | Stage 1→2 | Stage 2 / Sidebar |
| `rp_selected_direction_id` | `str \| None` | `None` | Stage 2 | Stage 2–5 |
| `rp_key_paper_ids` | `list[str]` | `[]` | Stage 2→3 / Stage 3 | Stage 3–4 |
| `rp_fulltext_results` | `dict[str, FullTextAcquisitionResult]` | `{}` | Stage 3 | Stage 3–5 |
| `rp_direction_synthesis` | `DirectionSynthesis \| None` | `None` | Stage 3→4 | Stage 4–5 |
| `rp_ideas` | `list[IdeaCard]` | `[]` | Stage 3→4 | Stage 4–5 |
| `rp_idea_sort_by` | `Literal["default", "novelty", "feasibility", "evidence_strength", "risk_asc"]` | `"default"` | Stage 4 | Stage 4 |
| `rp_selected_idea_id` | `str \| None` | `None` | Stage 4 | Stage 4–5 |
| `rp_research_plans_by_idea_id` | `dict[str, ResearchPlan]` | `{}` | Stage 4→5 / Demo Load | Stage 5 / Sidebar |
| `rp_active_error` | `ServiceError \| None` | `None` | 任意失败时 | 全局 `ErrorBanner` |
| `rp_warnings` | `list[str]` | `[]` | 任意降级时 | 全局提示栏 |
| `rp_is_loading` | `bool` | `False` | 异步/长耗时操作前后 | 全局禁用重复提交 |

### 4.1 级联重置矩阵（`reset_from_stage(stage: WorkflowStage)`）

当用户回退并修改上游选择（或上传新 PDF、切换 `rp_run_mode`）时，必须按以下规则清理下游脏状态：

| 触发事件 | 必须清空 / 重置的 Key | 目标 `rp_current_stage` |
| :--- | :--- | :--- |
| **Reset Session / 切换 `rp_run_mode`** | 除 `rp_run_mode` 外全部 16 个 Key 重置为默认值 | `WorkflowStage.TOPIC_INPUT` |
| **Stage 1 重新提交 Topic（`reset_from_stage(TOPIC_INPUT)`）** | `rp_papers_by_id`, `rp_paper_order`, `rp_landscape`, `rp_selected_direction_id`, `rp_key_paper_ids`, `rp_fulltext_results`, `rp_direction_synthesis`, `rp_ideas`, `rp_selected_idea_id`, `rp_research_plans_by_idea_id`, `rp_active_error`, `rp_warnings` | 成功则 `LANDSCAPE` |
| **Stage 2 更换 Direction（`reset_from_stage(EVIDENCE)`）** | `rp_key_paper_ids`, `rp_fulltext_results`, `rp_direction_synthesis`, `rp_ideas`, `rp_selected_idea_id`, `rp_research_plans_by_idea_id`, `rp_active_error`, `rp_warnings` | `EVIDENCE` |
| **Stage 3 增删关键论文或新上传 PDF 成功（`reset_from_stage(IDEATION)`）** | `rp_direction_synthesis`, `rp_ideas`, `rp_selected_idea_id`, `rp_research_plans_by_idea_id`（保留 `rp_papers_by_id` 与 `rp_fulltext_results`，并同步更新对应 `Paper.evidence_level`） | 留在 `EVIDENCE` 等待继续 |
| **Stage 4 切换选中 Idea（`reset_from_stage(RESEARCH_PLAN)`）** | 更新 `rp_selected_idea_id`；若 `rp_research_plans_by_idea_id` 中已有该 `idea_id` 缓存则直接复用，否则生成并写入字典 | `RESEARCH_PLAN` |

---

## §5 UI Component-to-Data Binding Matrix

### 5.1 统一状态徽章渲染映射（`ui/components.py`）

- **`EvidenceLevel` 徽章**：
  - `EvidenceLevel.FULL_TEXT` → `🟢 Full text available`
  - `EvidenceLevel.ABSTRACT_ONLY` → `🟡 Abstract only`
  - `EvidenceLevel.METADATA_ONLY` → `⚪ Metadata only`
- **`OverlapLevel` 徽章**：
  - `OverlapLevel.LOW` → 绿色 `"Prior-art overlap: Low"`
  - `OverlapLevel.MEDIUM` → 琥珀色 `"Prior-art overlap: Medium"`
  - `OverlapLevel.HIGH` → 红色 `"Prior-art overlap: High"`
  - `OverlapLevel.UNKNOWN` → 灰色 `"Prior-art overlap: Unknown"`
- **`st.file_uploader` 条件渲染规则（铁律）**：
  - 仅允许在 `rp_current_stage == WorkflowStage.EVIDENCE` 时渲染；
  - 仅针对 `rp_key_paper_ids` 中满足 `rp_fulltext_results[pid].status != PdfAcquisitionStatus.ACQUIRED` 的论文渲染；
  - 控件参数写死：`key=f"rp_uploader_{paper_id}"`, `type=["pdf"]`, `accept_multiple_files=False`。

### 5.2 各阶段组件与数据字段绑定表

| 界面位置 | 组件名称 | 读取的 State / Schema 路径 | 触发动作与调用服务 | 状态变更 / 失败处理 |
| :--- | :--- | :--- | :--- | :--- |
| **Sidebar** | `Run Mode Radio` | `rp_run_mode`, `get_api_health()` | 切换 `Live Mode` / `Cached Demo Mode` | 若选 `cached_demo` 可一键加载 `load_cached_demo()`；切换时触发全量重置 |
| **Sidebar** | `API Health Panel` | `ApiHealthStatus` 全字段 | 只读展示 | 未配 LLM Key 且在 Live 模式时警告并禁止发请求 |
| **Sidebar** | `Workflow Stepper` | `rp_current_stage`, 各阶段产物是否非空 | 点击已解锁阶段导航按钮 | 仅改 `rp_current_stage`（查看），不抹除已有缓存 |
| **Sidebar** | `Quick Export` | `rp_selected_idea_id`, `rp_research_plans_by_idea_id` | 调用 `export_research_plan_markdown` / `export_session_json` | 仅当至少生成 1 份 Plan 或已有 Landscape 时可用 |
| **Stage 1** | `Topic Input Form` | `rp_topic_input` | 点击 `"Explore Literature"`：<br/>Live 调 `run_stage1_explore(topic, config)`；<br/>Cached 调 `load_cached_demo()` 并填充 Stage 1–2 数据 | 成功写入 `rp_papers_by_id`, `rp_paper_order`, `rp_landscape`，切至 `LANDSCAPE`；失败写 `rp_active_error` |
| **Stage 2** | `Landscape Overview & Paper Drawer` | `rp_landscape.overview`, `rp_papers_by_id[pid]` (`title`, `authors`, `year`, `citation_count`, `abstract`, `evidence_level`) | 只读浏览 / 展开检索到的全量论文列表 | 展示 `rp_landscape.warnings` |
| **Stage 2** | `Direction Cards (3–5)` | `rp_landscape.directions[i]` (`direction_id`, `name`, `summary`, `rationale`, `representative_paper_ids`) | 点击 `"Select This Direction & Acquire Key Papers"`：<br/>Live 调 `run_stage3_acquire_key_papers(...)`；<br/>Cached 直接切入预置 `key_paper_ids` 与 `fulltext_results` | 触发 `reset_from_stage(EVIDENCE)`，写入 `rp_selected_direction_id`, `rp_key_paper_ids`, `rp_fulltext_results`，切至 `EVIDENCE` |
| **Stage 3** | `Key Paper Evidence List` | `rp_key_paper_ids`, `rp_papers_by_id[pid]`, `rp_fulltext_results[pid]` (`status`, `origin`, `evidence_level`, `parsed_full_text.page_count`, `parsed_full_text.total_chars`, `error`) | 若 `status != ACQUIRED`，渲染 `st.file_uploader(key=f"rp_uploader_{pid}")`；上传后调 `ingest_uploaded_pdf(paper, file.getvalue(), file.name)` | 解析成功则更新 `rp_fulltext_results[pid]` 与 `rp_papers_by_id[pid].evidence_level = FULL_TEXT`，并调用 `reset_from_stage(IDEATION)`；若 `SCAN_DETECTED` 则在卡片内显示 `SCANNED_PDF_ERROR_MESSAGE` |
| **Stage 3** | `Proceed to Analysis CTA` | `rp_key_paper_ids`, `rp_fulltext_results` | 点击 `"Continue to Deep Analysis & Ideation"`：<br/>Live 调 `run_stage4_analyze_and_ideate(...)`；<br/>Cached 加载预置 `direction_synthesis` 与 `ideas`（若用户刚上传了新 PDF 且配了 LLM Key，则提示或重新跑 Live Stage 4） | 写入 `rp_direction_synthesis`, `rp_ideas`，切至 `IDEATION` |
| **Stage 4** | `Synthesis & ReadingMode Banner` | `rp_direction_synthesis` (`reading_mode`, `cross_paper_methods`, `known_limitations`, `open_questions`, `paper_analyses`, `evidence_refs`) | 展开单篇 `PaperAnalysis` 查看详细方法和局限 | 清晰区分 `full_text`（带章节+页码）与 `abstract_only`（页码为空+摘要标签） |
| **Stage 4** | `Idea Portfolio & Sort Bar` | `rp_idea_sort_by`, `rp_ideas[i]` (`dimension_label`, `title`, `research_question`, `research_gap`, `hypothesis`, `proposed_approach`, `why_it_might_work`, `scores`, `supporting_evidence`, `prior_art`) | 更改排序；点击某张卡 `"Generate Research Plan for This Idea"`：<br/>调 `run_stage5_generate_plan(...)`（或读取缓存） | 写入 `rp_selected_idea_id` 与 `rp_research_plans_by_idea_id[idea_id]`，切至 `RESEARCH_PLAN` |
| **Stage 5** | `Research Plan View & Export` | `rp_research_plans_by_idea_id[rp_selected_idea_id]` 全字段 | 点击 `"Download Research Plan (.md)"` 或 `"Download Full Session (.json)"` | 下载浏览器文件；可点击返回 Stage 4 对比其他 Idea |

---

## §6 Service Module Interface Contracts

### 6.1 统一异常基类（`models/schemas.py` 或 `services/exceptions.py`）
```python
class ResearchPilotError(Exception):
    def __init__(self, error: ServiceError) -> None:
        self.error = error
        super().__init__(f"[{error.code.value}] {error.message}")
```

### 6.2 各模块精确函数签名

1. **`services/config.py`**
   ```python
   class AppConfig(BaseModel):
       model_config = ConfigDict(extra="forbid")
       llm_api_key: str | None = None
       llm_provider: str = "deepseek"
       llm_base_url: str = "https://api.deepseek.com"
       llm_model: str = "deepseek-flash"
       openalex_api_key: str | None = None
       openalex_email: str | None = None
       semantic_scholar_api_key: str | None = None
       github_token: str | None = None
       default_mode: RunMode = RunMode.CACHED_DEMO
       allow_uploaded_text_to_llm: bool = False  # per-call opt-in, never loaded from secrets or env

   def load_config() -> AppConfig: ...
   def get_api_health(config: AppConfig) -> ApiHealthStatus: ...
   ```

2. **`services/openalex_client.py`**
   ```python
   def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str | None: ...
   def search_openalex(query: str, limit: int, config: AppConfig) -> list[Paper]: ...
   ```

3. **`services/arxiv_client.py`**
   ```python
   def search_arxiv(query: str, limit: int, config: AppConfig) -> list[Paper]: ...
   ```

4. **`services/semantic_scholar_client.py`**
   ```python
   def search_semantic_scholar(query: str, limit: int, config: AppConfig) -> list[Paper]: ...
   ```

5. **`services/paper_search.py`**
   ```python
   def normalize_doi(doi: str | None) -> str | None: ...
   def normalize_arxiv_id(arxiv_id: str | None) -> str | None: ...
   def deduplicate_papers(papers: list[Paper]) -> list[Paper]: ...
   def search_papers(queries: list[str], limit: int, config: AppConfig) -> tuple[list[Paper], list[str]]: ...
   ```
   - `search_papers` 返回 `(papers, warnings)`；仅当所有已启用数据源全部失败且 0 命中时才抛出 `ResearchPilotError(ErrorCode.RP_SEARCH_ALL_SOURCES_FAILED)`；成功返回但结果为空抛出 `RP_SEARCH_EMPTY_RESULT`。

6. **`services/embeddings.py`**
   ```python
   def get_embedding_model() -> object: ...  # singleton cached (safe both inside & outside Streamlit)
   def embed_texts(texts: list[str]) -> np.ndarray: ...  # dtype=float32, L2-normalized, shape=(len(texts), 384)
   ```

7. **`services/rag.py`**
   ```python
   class VectorIndex:
       @classmethod
       def build(cls, ids: list[str], texts: list[str]) -> "VectorIndex": ...
       def query(self, query_text: str, top_k: int) -> list[tuple[str, float]]: ...
   ```
   - 使用 `faiss.IndexFlatIP`；若 `faiss` 不可用自动降级纯 `numpy` 矩阵内积；输入空列表时 `build` 返回空索引，`query` 返回 `[]`。

8. **`services/pdf_parser.py`**
   ```python
   def validate_pdf_bytes(pdf_bytes: bytes) -> None: ...  # raises ResearchPilotError on >25MB or missing %PDF-
   def parse_pdf_bytes(
       pdf_bytes: bytes,
       paper_id: str,
       origin: FullTextOrigin,
       filename: str | None = None,
   ) -> ParsedFullText: ...
   ```

9. **`services/fulltext.py`**
   ```python
   def acquire_full_text(paper: Paper, config: AppConfig) -> FullTextAcquisitionResult: ...
   def ingest_uploaded_pdf(paper: Paper, pdf_bytes: bytes, filename: str) -> FullTextAcquisitionResult: ...
   ```
   - 注意：`acquire_full_text` 对单篇下载失败不中断整体流程，而是捕获错误封装进 `FullTextAcquisitionResult.error` 并返回 `status=UNAVAILABLE` 或 `DOWNLOAD_FAILED`；`ingest_uploaded_pdf` 遇到扫描件/损坏件时同样返回带 `status=SCAN_DETECTED / PARSE_FAILED` 与 `error` 的 `FullTextAcquisitionResult`，便于 UI 就地高亮提示。

10. **`services/llm_client.py`**
    ```python
    T = TypeVar("T", bound=BaseModel)

    def call_llm_json(
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        *,
        thinking: bool,
        config: AppConfig,
    ) -> T: ...
    ```
    - 强制在未配置 `config.llm_api_key` 时抛出 `RP_CONFIG_MISSING_LLM_KEY`。

11. **`services/prior_art.py`**
    ```python
    def run_prior_art_check(
        idea: IdeaCard,
        existing_papers: dict[str, Paper],
        config: AppConfig,
    ) -> PriorArtAssessment: ...
    ```

12. **`services/repo_verifier.py`**
    ```python
    def verify_repositories(
        papers: list[Paper],
        fulltexts: dict[str, FullTextAcquisitionResult],
        config: AppConfig,
    ) -> CodeAvailability: ...
    ```

13. **`services/workflow_engine.py`**
    ```python
    def run_stage1_explore(topic: str, config: AppConfig) -> tuple[list[Paper], ResearchLandscape]: ...
    def run_stage3_acquire_key_papers(
        direction: ResearchDirection,
        papers_by_id: dict[str, Paper],
        config: AppConfig,
    ) -> tuple[list[str], dict[str, FullTextAcquisitionResult]]: ...
    def run_stage4_analyze_and_ideate(
        direction: ResearchDirection,
        key_paper_ids: list[str],
        papers_by_id: dict[str, Paper],
        fulltext_results: dict[str, FullTextAcquisitionResult],
        config: AppConfig,
    ) -> tuple[DirectionSynthesis, list[IdeaCard]]: ...
    def run_stage5_generate_plan(
        idea: IdeaCard,
        synthesis: DirectionSynthesis,
        papers_by_id: dict[str, Paper],
        fulltext_results: dict[str, FullTextAcquisitionResult],
        config: AppConfig,
    ) -> ResearchPlan: ...
    def load_cached_demo(path: str = "examples/demo_topic.json") -> SessionBundle: ...
    ```

14. **`services/exporter.py`**
    ```python
    def export_session_json(bundle: SessionBundle) -> str: ...
    def export_research_plan_markdown(bundle: SessionBundle, idea_id: str) -> str: ...
    ```

---

## §7 LLM Prompt JSON Contracts（`prompts/*.txt`）

所有 7 个 Prompt 模板文件 **必须** 满足 DeepSeek JSON Output 官方约束：文本中明确出现 `"json"` 关键字，且附带明确的字段结构示例。后端解析出 Raw DTO 后再执行 **Grounding & Clamping** 填充最终 Schema。

| 编号 | 模板文件 | `thinking` | `max_tokens` | 输入占位符 | 原始 JSON 输出结构（Raw DTO） | 后置清洗规则 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `query_normalize.txt` | `False` | `4096` | `{raw_topic}` | `{"canonical_topic": str, "search_queries": list[str], "domain_keywords": list[str]}` | 截断 `search_queries` 至 1–3 条，`domain_keywords` 至 1–8 条 |
| 2 | `landscape.txt` | `False` | `4096` | `{topic}`, `{papers_context_json}` | `{"overview": str, "directions": [{"direction_id": str, "name": str, "summary": str, "rationale": str, "representative_paper_ids": list[str], "recommended_key_paper_ids": list[str]}]}` | 过滤掉不在检索池中的 `paper_id`；保留 3–5 个方向；若某方向推荐论文不足 2 篇，从高相关摘要中补齐 |
| 3 | `paper_analysis.txt` | `False` | `4096` | `{paper_id}`, `{paper_title}`, `{evidence_level}`, `{paper_content}` | `{"core_problem": str, "method_summary": str, "experiments_and_datasets": list[str], "key_findings": list[str], "limitations": list[str], "open_questions": list[str], "evidence_refs": [{"paper_id": str, "section": str\|null, "page_numbers": list[int], "quote_or_claim": str}]}` | 强制覆写 `paper_id`, `paper_title`, `evidence_level`；若非 `full_text` 强制 `page_numbers = []` |
| 4 | `direction_synthesis.txt` | `True` | `12000` | `{direction_name}`, `{paper_analyses_json}` | `{"cross_paper_methods": list[str], "known_limitations": list[str], "open_questions": list[str], "evidence_refs": [{"paper_id": str, "section": str\|null, "page_numbers": list[int], "quote_or_claim": str}]}` | `EvidenceRef` 白名单校验 + 页码钳位；根据实际输入决定 `reading_mode` |
| 5 | `idea_generation.txt` | `True` | `12000` | `{direction_name}`, `{synthesis_json}` | `{"ideas": [{"idea_id": str, "dimension": InnovationDimension, "dimension_label": str, "title": str, "research_question": str, "research_gap": str, "hypothesis": str, "proposed_approach": str, "why_it_might_work": str, "supporting_evidence": [EvidenceRefRaw], "scores": IdeaScores}]}` | 校验恰好 4 个 Idea 且覆盖 4 个不同 `dimension`；清洗所有 `supporting_evidence` |
| 6 | `prior_art.txt` | `True` | `12000` | `{idea_json}`, `{candidate_papers_json}` | `{"overlap_level": OverlapLevel, "closest_works": [{"paper_id": str, "overlap_summary": str, "key_difference": str}], "remaining_difference": str, "novelty_risk_rationale": str}` | 过滤未在候选池出现的 `paper_id`，从真实 `Paper` 回填 `title`, `authors`, `year`, `paper_url`, `similarity_score`；强制写入 `NOVELTY_DISCLAIMER` |
| 7 | `research_plan.txt` | `True` | `12000` | `{idea_json}`, `{synthesis_json}`, `{prior_art_json}` | `{"recommended_baselines": [BaselineSpec], "datasets": [DatasetSpec], "metrics": [MetricSpec], "comparison_experiment": str, "ablations": [AblationItem], "smoke_test": SmokeTestSpec, "failure_signals": list[str], "estimated_difficulty": DifficultyLevel, "difficulty_rationale": str, "supporting_evidence": [EvidenceRefRaw]}` | 校验 `BaselineSpec.paper_id` 白名单（非法置 `None`）；注入由 `repo_verifier.py` 独立生成的 `code_availability` |

---

## §8 Cached Demo Fixture Contract（`examples/demo_topic.json`）

离线演示文件必须能直接通过 `SessionBundle.model_validate_json(...)` 校验，并满足以下黄金演示路径要求：
1. `schema_version = "1.0.0"`, `run_mode = "cached_demo"`, `topic = "Retrieval-Augmented Generation"`；
2. `papers` 包含 **18–24 篇** 真实 CS/AI/ML 论文（真实 title、authors、year、abstract、arxiv_id/doi/openalex_id）；
3. `landscape.directions` 包含 **4 个方向**，且其中之一明确命名为 `"Adaptive Retrieval"`；
4. `selected_direction_id` 对应 `"Adaptive Retrieval"`，`key_paper_ids` 含 **4 篇**关键论文：
   - 其中 **3 篇** `fulltext_results[pid].status == "acquired"`（`evidence_level == "full_text"`，附带真实节选 `pages` 与 `sections`）；
   - **1 篇** `fulltext_results[pid].status == "unavailable"`（`evidence_level == "abstract_only"`），用于在演示时真实触发 `"Full text unavailable — please upload the PDF for deeper analysis."` UI 卡片；
5. `direction_synthesis` 完整有效（`reading_mode == "mixed_fulltext_and_abstract"`）；
6. `ideas` 包含 **4 张互异 `IdeaCard`**（分别对应 `method_innovation`、`robustness`、`efficiency`、`cross_domain`），每张均已填充真实可追溯的 `prior_art`（包含 `overlap_level` 与 `NOVELTY_DISCLAIMER`）；
7. `research_plans_by_idea_id` **必须为全部 4 个 `idea_id` 预置完整 `ResearchPlan`**，确保演示者点击任意 Idea 都能离线展示完整实验计划与 Smoke Test，且至少 1 个计划体现 `CodeAvailability(status="not_found", display_message="No verified repository found")` 或已验证开源仓库。

---

## §9 Error Handling & Graceful Degradation Matrix

| `ErrorCode` | 触发条件 | 用户可见英文提示 | 是否阻塞流程 | UI 恢复动作 |
| :--- | :--- | :--- | :--- | :--- |
| `RP_CONFIG_MISSING_LLM_KEY` | Live Mode 下未配置 `LLM_API_KEY` / `DEEPSEEK_API_KEY` | `"LLM API key is not configured for Live Mode. Switch to Cached Demo Mode or add LLM_API_KEY."` | 阻塞 Live 生成 | 提供一键切换 `Cached Demo Mode` 按钮 |
| `RP_SEARCH_ALL_SOURCES_FAILED` | 所有启用文献源均网络异常/超时 | `"Unable to reach literature APIs. Check your network or try Cached Demo Mode."` | 阻塞 Stage 1→2 | 重试按钮 + 切换 `Cached Demo Mode` |
| `RP_SEARCH_EMPTY_RESULT` | API 正常但 0 篇命中 | `"No matching CS/AI/ML papers found. Try broadening your topic keywords."` | 停留在 Stage 1 | 引导修改关键词重搜 |
| `RP_SEARCH_RATE_LIMITED` | 某检索源返回 429 且无其他源兜底 | `"Literature API rate limit reached. Please wait a few seconds and retry."` | 仅当全源失败时阻塞 | 提示退避重试；若仅 S2 429 则降级为 warning |
| `RP_FULLTEXT_UNAVAILABLE` | 所有候选 PDF URL 均无法获取 | `"Full text unavailable — please upload the PDF for deeper analysis."` | **不阻塞** | 显示单篇 `st.file_uploader` 或允许按摘要降级继续 |
| `RP_PDF_INVALID_CONTENT` | 下载内容非 `b"%PDF-"`（如 Cloudflare HTML） | `"Automatic download returned non-PDF content. Please upload the PDF manually."` | **不阻塞** | 回退为未获取状态并显示上传控件 |
| `RP_PDF_TOO_LARGE` | PDF 体积 `> 25 MB` | `"PDF exceeds the 25 MB MVP limit. Proceeding with abstract-level evidence."` | **不阻塞** | 拒绝解析该文件，保持原证据级别 |
| `RP_PDF_CORRUPTED_OR_ENCRYPTED` | PyMuPDF 无法打开或 PDF 加密 | `"Could not read this PDF (corrupted or password-protected). Please upload an unlocked text PDF."` | 拒绝本次上传 | 保持 `st.file_uploader` 供重新上传 |
| `RP_PDF_SCANNED_UNSUPPORTED` | 满足扫描件阈值 | `"This appears to be a scanned/image-based PDF. OCR is not supported in the MVP. Please provide a text-readable version."` | 拒绝本次上传 | 保持 `st.file_uploader` 供重新上传 |
| `RP_LLM_API_ERROR` | LLM 接口 HTTP 4xx/5xx 失败 | `"LLM request failed. Please verify your API key, model name, and quota."` | 阻塞当前步骤 | 保留当前上游数据，允许原地重试 |
| `RP_LLM_TIMEOUT` | LLM 请求超时 | `"LLM request timed out. Please retry this step."` | 阻塞当前步骤 | 保留已有状态，提供重试按钮 |
| `RP_LLM_INVALID_JSON` | 重试 `LLM_MAX_RETRIES` 次后仍非合法 Schema | `"Model returned an invalid structured output after retries. Please retry."` | 阻塞当前步骤 | 记录错误详情供调试，允许重试 |
| `RP_GROUNDING_VALIDATION_WARNING` | Grounding 清洗移除了幻觉 ID 或异常页码 | `"Some unverified citations were filtered by the grounding validator."` | **不阻塞** | 以 `st.warning` 展示在 `rp_warnings` |
| `RP_CACHE_LOAD_FAILED` | `examples/demo_topic.json` 缺失或损坏 | `"Failed to load Cached Demo fixture."` | 阻塞 Demo 加载 | 提示检查文件完整性 |

---

## §10 Acceptance Test Plan（`tests/`）

所有测试必须在 **完全离线、无需任何真实 API Key**（通过 `monkeypatch` / mock HTTP 与 mock LLM 响应）的条件下通过 `pytest` 独立运行：

1. `tests/test_schemas.py`：校验 27 个模型与 13 个 Enum 实例化、非法 `extra` 字段拒绝、`examples/demo_topic.json` 完整通过 `SessionBundle.model_validate_json`、Golden Path 4 个 Idea 均有 Plan。
2. `tests/test_search.py`：校验 OpenAlex `abstract_inverted_index` 还原、arXiv XML 解析与去重（同篇 DOI/arXiv v1 vs v2/大小写标题合并）、S2 缺失 Key 自动跳过且不报错。
3. `tests/test_pdf.py`：校验合法内存 PDF 提取页码与章节、扫描件 PDF（多页低字符）准确触发 `RP_PDF_SCANNED_UNSUPPORTED`、超 25 MB 触发 `RP_PDF_TOO_LARGE`、伪装成 `.pdf` 的 HTML 返回被拒绝。
4. `tests/test_rag.py`：校验 `VectorIndex.build` & `query` 排序正确性、FAISS 路径与纯 NumPy fallback 路径结果一致性、空语料安全返回。
5. `tests/test_pipeline.py`：Mock LLM + Mock 学术 API 跑通 Stage 1 → 5 全流程、验证 Grounding Validator 禁止 `abstract_only` 论文产出页码、验证 Markdown 与 JSON 导出往返无损。
6. `tests/test_edge_cases.py`：**Codex 死角实证与回归测试专用文件**，专门承载 §11 每一条已发现死角的复现与回归测试。

---

## §11 Codex Reverse-Review & Round-End Closure Protocol

### 11.1 Codex 反向审视硬规则（Proof-by-Test Mandate）

> **硬性流程**：Codex 在审视本 `SPEC.md`、架构设计或 Antigravity/自身实现代码时，**每指出一条死角或潜在漏洞，禁止仅停留在口头分析，必须执行“先红后绿”四步实证**：
> 1. **写测试（Red）**：在 `tests/test_edge_cases.py` 新增一个明确命名的测试用例 `test_loophole_XX_<slug>`，精准构造该边界条件或竞态/解析异常；
> 2. **跑出失败（Prove Vulnerability）**：在修补代码或规格之前运行 `pytest tests/test_edge_cases.py -k test_loophole_XX`，记录真实失败日志，证明该漏洞确实能触发；
> 3. **打补丁（Fix & Sync Spec）**：修改对应 `services/*.py` / `models/schemas.py`（若涉及接口/规则补充，同步更新 `SPEC.md`）；
> 4. **全量跑绿（Green Closure）**：运行完整 `pytest`，确保全部测试 100% 通过。

#### 死角交付报告固定模板（每条必须填写）
- `Loophole ID & Title`: e.g. `L-01: OpenAlex inverted index duplicate positions`
- `Repro Test`: `tests/test_edge_cases.py::test_loophole_01_...`
- `Red Failure Proof`: 修复前的断言失败 / 未捕获异常摘要
- `Fix & Spec Patch`: 修改文件与同步的 Spec 条款
- `Green Verification`: 全量 `pytest` 通过数与耗时

### 11.2 首轮重点猎杀的 10 个高危死角清单

Codex 在第一轮反向审视时，优先针对以下 10 个高危区域逐一深挖（并按需补充额外发现）：
1. **OpenAlex `abstract_inverted_index` 异常数据**：空字典、缺失位置索引跳跃、同一位置挂多个词、非 ASCII 字符与多余标点。
2. **arXiv Atom XML 解析边界**：多行换行标题、缺少 `doi` 字段、版本后缀 `v1/v2` 去重、含旧格式 ID（如 `cs/0601001`）的正则匹配。
3. **PDF 下载伪装与重定向陷阱**：HTTP 200 返回 HTML Cloudflare 页面（`Content-Type: text/html` 或正文非 `%PDF-`）、多跳重定向、超大文件流式截断。
4. **双栏顶会 PDF 的 PyMuPDF 章节切分误判**：NeurIPS/ICLR/ACL 双栏排版阅读顺序错乱、标题正则误匹配正文行、References 截断误伤 Appendix 中重要实验设置。
5. **`FULLTEXT_DIRECT_CHAR_BUDGET` 溢出与 `section_rag_fallback`**：超预算降级时如何保证每篇的 `Abstract`、`Introduction` 与 `Limitations/Conclusion` 绝对不被 RAG Top-k 丢弃。
6. **DeepSeek `json_object` + `thinking` 模式兼容性**：空串/纯空格响应、`finish_reason == "length"` 截断、非 DeepSeek 兼容接口误传 `extra_body={"thinking": ...}` 报 400。
7. **Post-LLM Grounding Validator 严密性**：LLM 编造不存在的 `paper_id`、为 `abstract_only` 论文幻觉页码、或把 `PriorArtAssessment` 写成近似绝对创新时清洗逻辑是否滴水不漏。
8. **Prior-Art 二次检索去重与零结果边界**：二次检索召回的结果恰好全部是 Stage 3 已读种子论文时如何过滤、以及二次检索返回 0 篇新论文时如何降级为 `OverlapLevel.UNKNOWN` 而不崩溃。
9. **Streamlit Community Cloud 1 GB RAM 与冷启动**：`@st.cache_resource` 在 FastEmbed 首次下载模型权重时的并发/锁行为、缓存目录权限及峰值内存控制。
10. **Streamlit Rerun 下的 `st.session_state` 级联失效**：用户切换 `RunMode`、更换 Topic、重选 Direction、或在已经进入 Stage 4 后回到 Stage 3 补传图书馆 PDF 时，上游与下游状态是否彻底同步且不留脏数据。

### 11.3 一轮开发收尾硬规则（Antigravity Code-Read & Plain-Language Guide）

> **闭环终点**：只有当 Codex 提交的全部测试（含 `test_edge_cases.py` 所有回归测试）**100% 运行通过**后，本轮开发才进入收尾步骤：
> 1. **Antigravity 通读工作区新增/变更代码**（`models/`, `services/`, `prompts/`, `ui/`, `app.py`, `tests/`）；
> 2. **生成通俗易懂的项目说明文档 `docs/PROJECT_GUIDE.md`**，内容必须用大白话+清晰图解讲清楚：
>    - 每个文件实际负责什么、整条链路数据怎么流；
>    - 本轮 Codex 挖出了哪些真实死角、怎么被测试证明并修掉的；
>    - 本地与 Demo 怎么跑、组员后续各自改哪个文件互不打架。
> 3. 完成 `docs/PROJECT_GUIDE.md` 后，**本轮才算正式结束**。

---

## §12 Round 1A Codex Audit Patches

实测 RED 日志见 `tests/round1a_red.log`，回归用例在 `tests/test_edge_cases.py`。每个 L 编号对应同号的 `test_loophole_XX_*`。本节细化 §1–§10 的执行契约。

### 12.1 文献来源、去重与 RAG

- **L-01（§6.2 OpenAlex）** 只接受非负整数位置，忽略布尔值、字符串位置、空 token 和损坏的倒排条目。排序允许缺号。同一位置保留 API 提供的 token 顺序，保留 Unicode 和原有标点。
- **L-02（§6.2 arXiv）** 从完整 Atom ID 提取现代或旧式编号，保留旧编号的分类前缀，去掉版本与 PDF 后缀。标题和摘要折叠空白。DOI 可缺失。arXiv API 同进程单请求，起始间隔至少三秒。
- **L-12（§3.3、§6.2 Paper Search）** 先连接共享的规范标识，再用规范化标题及已知年份的 ±1 年容差补充匹配。标题匹配不能跨冲突的 DOI/arXiv ID 或合并多个可能对象。合并后按 §3.3 的 canonical ID 优先级输出。
- **L-13（§7 Landscape、§9 Search）** 方向引用限于实际送入模型的检索上下文。过滤无效、重复 ID 后，为空的代表论文列表和少于两篇的推荐列表使用真实相关论文补齐。方向 ID 由后端生成。低于 15 篇时允许降级并提示，低于两篇时 Stage 1 返回 `RP_SEARCH_EMPTY_RESULT`。若所有来源均失败，维持 `RP_SEARCH_ALL_SOURCES_FAILED`。UI 可用 `details["rate_limited"]` 提示退避。
- **L-09、L-17（§6.2 Embeddings / RAG）** FastEmbed 在 Live 首次使用时加载，同进程加锁初始化和推理。ONNX 使用 CPU、单线程、单进程及 32 条批大小。`FASTEMBED_CACHE_PATH` 不可写时使用系统临时目录。FAISS 不可用时使用 NumPy 向量内积，本地向量模型不可用时使用词频余弦排序并在适用阶段提示。索引 ID 必须唯一且与文本等长。空索引或 `top_k <= 0` 返回空，过大的 `top_k` 按语料大小处理。同分按原输入顺序返回。

### 12.2 全文获取、阅读预算与证据引用

- **L-03、L-20（§6.2 PDF / Fulltext、§9）** 下载使用带 15 秒预算的 HTTPS 流。接收到 HTML 或非 `%PDF-` 内容即结束该候选。声明长度或流式累计大小超过 25 MB 时停止读取。逐跳校验目的 URL，最多五次重定向，拒绝明文 URL、用户信息、明显的本地地址和向其他主机转发 OpenAlex 密钥。OpenAlex 密钥只用于 `content.openalex.org` 的默认 HTTPS 端口。允许无密钥外泄的 HTTPS CDN 重定向。单篇失败继续按摘要或元数据运行。
- **L-04（§6.2 PDF Parser）** 按文本坐标处理常见双栏版式，识别完整章节标题行，引用格式使用从 1 开始的 PDF 物理页码。跳过 References 或 Bibliography 正文，继续识别后面的 Appendix。
- **L-19、L-23（§6.2 PDF Parser、§9）** 提取限制为 500 页及 2,000,000 个解码文本字符，超限返回 `RP_PDF_TOO_LARGE`。引用列表单独成文、且没有可用于分析的正文时，返回 `RP_PDF_INVALID_CONTENT` 并维持原摘要或元数据证据级别。扫描件固定阈值及文案继续适用。
- **L-05（§7 Paper Analysis / Direction Synthesis）** 先按正文、页码标题和摘要占用计算读取预算。正文整体超过 240,000 字符时使用 `section_rag_fallback`。每篇保留已有的 Abstract、Introduction、Limitations、Conclusion 段落，并在剩余空间内按相关性选取其他章节。单篇不超过 120,000 字符，所有论文上下文合计不超过 240,000 字符。被裁剪的章节只为可定位的保留范围提供页码。
- **L-07、L-21（§3.8、§7、§9）** 论文分析只引用该篇输入，跨论文结果只能沿用已验证的 ID 和位置。后端覆盖标题及等级。摘要和元数据引用的 `section` 为 `null`，`page_numbers` 为 `[]`。全文页码必须位于提供给模型的对应章节，异常页码去重或移除。对仅有元数据的论文生成固定说明，保持实验、结果和证据清单为空。若选中论文均为元数据，方法综述也保持为空。

### 12.3 生成、碰撞检查与导出

- **L-06（§6.2 LLM、§7）** 结构化输出最多请求三次（首试加两次重试）。拒绝空白、输出截断和结构错误，允许移除包裹完整 JSON 的 Markdown 代码围栏。重试提示只带校验摘要。`thinking` 和 `reasoning_effort` 由 DeepSeek provider 独占，其他 OpenAI-compatible provider 只接收通用参数。
- **L-08、L-11（§7 Prior-Art）** 使用规范标识和标题年份核对 Stage 3 种子论文的别名。只有发送给模型的候选可以成为 `closest_works`，标题、作者、年份和链接由后端回填。没有独立候选或有效对比时使用 `OverlapLevel.UNKNOWN`，并保留固定免责声明。移除生成内容中常见的绝对新颖断言。Prior-art 候选可来自会话主论文池之外，UI 直接使用 `ClosestWorkItem` 自带的元数据和链接。
- **L-16（§6.2 Repo Verifier）** 对论文证据中的 GitHub 候选使用 GitHub REST repository API 核验资源、身份和公开状态。无 token 时仍走 API。限流、重定向、通用网页及身份不匹配均不产生已验证仓库。保留 `http_head_200` 序列化枚举项供兼容，Live 输出 `github_api_verified`。生成的仓库链接不作为核验来源。
- **L-15（§3.27、§6.2 Exporter、§10）** 公共来源的 SessionBundle 导出保持往返一致。用户上传 PDF 的 JSON 导出保留来源、统计量、章节与页码位置，省略文件名、逐页文本、章节正文、全文 Markdown 和上传来源的 `quote_or_claim` 文本。研究计划 Markdown 对上传来源的 `quote_or_claim` 应用相同规则。生成的分析和计划仍可导出。
- **L-18（§3.27、§6.2 Cached Demo）** SessionBundle 允许按阶段导出，校验已存在 artefact 之间的关联。Paper/Direction/Idea 的 ID 必须唯一，选择项、关键论文、结果字典和计划字典必须指向会话内对应且同步的对象。证据引用的论文元数据、等级和页码必须与 bundle 相符。`load_cached_demo` 将损坏、不完整或版本不支持的 fixture 包装为 `RP_CACHE_LOAD_FAILED`。
- **L-22（§5.2 上传、§6.2 AppConfig）** 上传与本地解析不触发外部处理。Live Stage 4、5 涉及上传材料时，Round 1B 在动作旁说明选定的论文文本或从中生成的分析会发给当前 LLM provider。用户选择继续后，仅为该次调用设 `config.model_copy(update={"allow_uploaded_text_to_llm": True})`。默认请求遇到上传证据会在提供商调用之前返回 `RP_FULLTEXT_UNAVAILABLE`，并携带 `details["requires_upload_consent"] = True`。用户可移除上传证据并从原摘要继续。原始 PDF 字节和上传文件名不会进入模型上下文。

### 12.4 Round 1B 状态接线（§4–§5）

- **L-10** `initialize_session_state(state, config)` 初始化 17 个键。重置会话或切换模式时先写入选定 `rp_run_mode`，再调用 `reset_from_stage(state)`。新 Topic 使用 `reset_from_stage(state, WorkflowStage.TOPIC_INPUT)`，保留新输入。重新选择方向用 `reset_from_stage(state, WorkflowStage.EVIDENCE)`，完成当前方向的获取后再一次性写入方向、关键论文和结果。
- Stage 3 写入新的获取结果后，用 `sync_paper_evidence(papers_by_id, fulltext_results)` 更新展示和导出的 Paper 证据状态。变更关键论文时先写新 ID，再调用 `reset_from_stage(state, WorkflowStage.IDEATION)`。服务保留仍在选择中的结果，清理移除论文的结果、徽章、已上传来源、失效的 uploader 键和 Stage 4–5 产物。保留项若缺少结果，应先获取或显示为待获取。控件键清理应在新一轮控件实例化前完成。
- 上传调用 `ingest_uploaded_pdf`。成功结果用 `apply_uploaded_full_text(state, result)` 提交并留在 EVIDENCE。失败结果在论文卡片上显示错误，保留有效证据与下游状态。阶段导航用于查看时只更新 `rp_current_stage`。切换 Idea 可按 `idea_id` 复用仍属于当前证据的计划。
- **L-14** Cached Stage 1 使用 `sync_paper_evidence(papers_by_id, {})` 展示摘要级检索结果。Stage 2 的四个方向都可浏览。调用 `get_cached_stage3(bundle, direction_id)`，只有已准备的 Adaptive Retrieval 方向有离线深读数据，其他方向返回 `None`。加载缓存分析、Ideas 或任何 Plan 前，用 `cached_evidence_matches(bundle, direction_id, key_paper_ids, fulltext_results)` 确认当前证据与 fixture 相同。若成功补传或变更了证据，可显式选择 Live 重新分析，或还原预置证据继续离线。前端应提示用户每次选择产生的当前状态。
- Cached fixture 的论文条目取自真实出版或预印本记录，摘要字段是原摘要概述。三篇 PDF 保留页码可查的短节选，未获取项是预设场景。Prior-art 比较为整理好的离线案例，四张计划描述拟议实验。

---

## §13 Round 2 FastAPI Web Layer Contract

> **冻结说明**：原有 Streamlit 前端（`app.py`、`ui/*`、`.streamlit/*`）保持冻结不动，所有既有 53 条离线测试必须继续保持 100% 通过。Round 2 新增独立现代 Web 应用架构：**FastAPI (`api/`) + React/TypeScript/Tailwind (`frontend/`)**，严格复用现有 `models/schemas.py` 与 `services/*`，严禁复制业务逻辑。

### 13.1 新增目录与模块边界

- `api/__init__.py`
- `api/session_store.py`：线程安全内存会话存储（`max_sessions = 64`，`ttl_seconds = 3600` LRU/TTL 淘汰 + 单会话互斥锁 `threading.RLock`，避免并发覆盖或云端 1 GB 内存泄漏）。
- `api/server.py`：FastAPI 应用工厂/实例（`app`），挂载全部 `/api/*` REST 路由、CORS 中间件（仅允许 `http://localhost:5173` 与 `http://127.0.0.1:5173`，禁用通配符 `*` + credentials），并在 `frontend/dist` 存在时托管静态资源与非 `/api/*` SPA `index.html` 回退（**未知 `/api/*` 路径必须返回 JSON `404`，绝不可回退到 `index.html`**）。
- `api/transport.py`：流式 multipart 读取和静态文件路径校验。

### 13.2 `SessionSnapshot` 与响应模型契约

所有会话读写端点统一返回权威状态对象 `SessionSnapshot`（可定义于 `api/schemas.py` 或 `api/server.py`，严格与 `models/schemas.py` 对齐）：

```json
{
  "session_id": "uuid-string",
  "run_mode": "cached_demo | live",
  "current_stage": 1,
  "topic": "string",
  "papers_by_id": { "<paper_id>": "Paper" },
  "paper_order": ["<paper_id>"],
  "landscape": "ResearchLandscape | null",
  "selected_direction_id": "string | null",
  "key_paper_ids": ["<paper_id>"],
  "fulltext_results": { "<paper_id>": "FullTextAcquisitionResult" },
  "direction_synthesis": "DirectionSynthesis | null",
  "ideas": ["IdeaCard"],
  "selected_idea_id": "string | null",
  "research_plans_by_idea_id": { "<idea_id>": "ResearchPlan" },
  "warnings": ["string"],
  "cached_prepared_direction_id": "dir_2 | null",
  "cached_evidence_matches": true,
  "has_uploaded_evidence": false,
  "api_health": "ApiHealthStatus"
}
```

补充响应包装模型：
- `DirectionSelectResponse`: `{"snapshot": SessionSnapshot, "prepared_offline": bool, "notice": str | None}`
- `UploadPdfResponse`: `{"snapshot": SessionSnapshot, "result": FullTextAcquisitionResult}`
- **隐私与脱敏规则（对齐 L-15）**：HTTP 会话快照中的 `USER_UPLOAD` 论文可保留当前浏览器标签页展示所需的节段摘要/页码信息（原始 PDF 字节绝不入库）；而 `GET /api/sessions/{session_id}/export/json` 与 `GET /api/sessions/{session_id}/export/markdown` **必须**直接调用 `services/exporter.py`（`export_session_json`、`export_research_plan_markdown`），确保导出的文件严格剥离私有上传 PDF 文本、文件名与上传引文文本。

### 13.3 全部 REST 端点契约（15 个端点）

| # | Method & Path | Request Body / Query | Response (`2xx`) | 核心语义与边界约束 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `GET /api/health` | — | `200`: `{"status": "ok", "default_mode": RunMode, "api_health": ApiHealthStatus}` | 健康检查与密钥配置可见性 |
| 2 | `POST /api/sessions` | 可选 `{"run_mode"?: RunMode}` | `201`: `SessionSnapshot` | 创建会话，调用 `initialize_session_state` |
| 3 | `GET /api/sessions/{session_id}` | — | `200`: `SessionSnapshot` | 读取会话；不存在/过期返回 `404` |
| 4 | `POST /api/sessions/{session_id}/mode` | `{"run_mode": RunMode}` | `200`: `SessionSnapshot` | 切换模式并调用 `reset_from_stage(state)` 全量级联重置 |
| 5 | `POST /api/sessions/{session_id}/reset` | `{"stage"?: int \| null}` | `200`: `SessionSnapshot` | 校验合法 `WorkflowStage`（或 `null` 全重置），调用 `reset_from_stage` |
| 6 | `POST /api/sessions/{session_id}/explore` | `{"topic": str}` | `200`: `SessionSnapshot` | Stage 1→2；Live 调 `run_stage1_explore`，Cached 调 `load_cached_demo` + `sync_paper_evidence(..., {})` |
| 7 | `POST /api/sessions/{session_id}/directions/select` | `{"direction_id": str, "force_live"?: bool}` | `200`: `DirectionSelectResponse` | Stage 2→3；Cached 下 `get_cached_stage3` 为 `None` 时返回 `200` 且 `prepared_offline=false` + `notice`（不改写当前已准备分支，供树状图优雅预览）；Live 或 `force_live=true` 调 `run_stage3_acquire_key_papers` |
| 8 | `PUT /api/sessions/{session_id}/key-papers` | `{"key_paper_ids": list[str]}` | `200`: `SessionSnapshot` | 校验去重后 `2..4` 篇且均存在于 `papers_by_id`；写新 ID 并 `reset_from_stage(..., WorkflowStage.IDEATION)`；Live 下自动补抓新增篇全文 |
| 9 | `POST /api/sessions/{session_id}/uploads` | `multipart/form-data`: `paper_id: str` + `file: UploadFile` | `200`: `UploadPdfResponse` | `paper_id` 放 form-data 防止含 `/` 的 DOI/arXiv ID 破坏路由；**流式读取并提前拦截 `> MAX_PDF_BYTES`（返回 `413`）**；调 `ingest_uploaded_pdf`：成功则备份 pre-upload 结果并调 `apply_uploaded_full_text`；若 `SCAN_DETECTED`/`PARSE_FAILED` 仍返回 `200`（带 `result.error` 且**绝不破坏**既有证据与下游产物） |
| 10 | `POST /api/sessions/{session_id}/uploads/revert` | `{"paper_id": str}` | `200`: `SessionSnapshot` | 恢复上传前结果（或构造 `UNAVAILABLE` + `abstract_or_metadata`），调用 `reset_from_stage(..., WorkflowStage.IDEATION)` |
| 11 | `POST /api/sessions/{session_id}/restore-cached-evidence` | — | `200`: `SessionSnapshot` | Cached 模式下恢复预置关键论文与全文证据 |
| 12 | `POST /api/sessions/{session_id}/ideate` | `{"allow_uploaded_text_to_llm"?: bool, "force_live"?: bool}` | `200`: `SessionSnapshot` | Stage 3→4；Cached 核对 `cached_evidence_matches`；Live/forced-live 调 `run_stage4_analyze_and_ideate` 并严格遵守 L-22 上传授权门禁（未授权返回 `409`） |
| 13 | `POST /api/sessions/{session_id}/plan` | `{"idea_id": str, "allow_uploaded_text_to_llm"?: bool}` | `200`: `SessionSnapshot` | Stage 4→5；已缓存或 Cached 匹配则直接复用，否则调 `run_stage5_generate_plan`（遵守 L-22 返回 `409`） |
| 14 | `GET /api/sessions/{session_id}/export/json` | — | `200` (`application/json`) | 构造合法 `SessionBundle` 并调用 `export_session_json` 下载（L-15 严格脱敏） |
| 15 | `GET /api/sessions/{session_id}/export/markdown` | Query `idea_id: str` | `200` (`text/markdown; charset=utf-8`) | 校验 `idea_id` 已存在对应计划后调用 `export_research_plan_markdown` 下载（L-15 严格脱敏） |

### 13.4 统一错误信封与 HTTP 状态码映射

所有非 2xx 错误统一返回 JSON：`{"error": ServiceError.model_dump(mode="json")}`：
- `400 Bad Request`：空白输入、非法 `stage` / `key_paper_ids` 数量、未知 `direction_id` / `idea_id` 等请求参数错误；
- `404 Not Found`：未知/已过期 `session_id`、未知 `paper_id`、未知 `/api/*` 路由；
- `409 Conflict`：`L-22` 上传证据未授权（`RP_FULLTEXT_UNAVAILABLE` 且 `details["requires_upload_consent"] == True`）、或当前阶段前置数据未就绪、或 Cached 模式证据不匹配；
- `413 Content Too Large`：上传文件流式读取超出 `MAX_PDF_BYTES`（`RP_PDF_TOO_LARGE`）；
- `422 Unprocessable Entity`：FastAPI/Pydantic 请求体格式校验错误（由全局异常处理转为统一 `{"error": ServiceError}` 信封）；
- `429 Too Many Requests`：上游限流导致检索失败（`RP_SEARCH_RATE_LIMITED` 或 `details["rate_limited"]`）；
- `502 Bad Gateway` / `504 Gateway Timeout`：`RP_SEARCH_ALL_SOURCES_FAILED`、`RP_LLM_API_ERROR`、`RP_LLM_INVALID_JSON`（`502`），`RP_LLM_TIMEOUT`（`504`）。

### 13.5 Round 2A 实测补丁

| 审视编号 | 生效契约 |
| :--- | :--- |
| 01、15 | 上传只接受完整的 multipart 表单，其中恰好一项文本 `paper_id` 和一项文件 `file`。读取并解析 ASGI 请求流时同步检查文件部分的 25 MiB 限额，并将整个请求体限制为 25 MiB 加 64 KiB。声明大小超过请求体限额时可直接拒绝。超限返回 `413/RP_PDF_TOO_LARGE`，格式错误返回 `422`。成功通过传输校验后交由原 PDF 服务处理。 |
| 02 | DOI 和旧式 arXiv ID 可包含斜线。服务端按原始 ID 查找会话中的论文。上传用表单传入 ID，关键论文变更与撤回用 JSON。 |
| 03、04、13 | 单进程存储最多保留 64 个会话。会话读写在同一把锁下完成，等待锁和正在执行的操作均使会话保持有效。创建或访问时清除空闲满 3600 秒的会话。超容量时淘汰最近最少使用的空闲会话。全部会话忙时返回可重试的 `503`。被淘汰或已过期的 ID 返回 `404`。 |
| 05、06 | 存在 `frontend/dist` 时，静态文件和 SPA 回退只处理正常路由未匹配的安全 GET/HEAD 路径。`/api` 命名空间始终由 API 处理。拒绝路径越界，包括点路径、Windows 路径分隔符和解析后超出 dist 的文件或链接。 |
| 07、20 | 每次 Live 或 forced-live 生成都单独判断 L-22 授权。只有该请求的 JSON 布尔值 `true` 授权使用上传证据。授权配置仅用于本次调用。重用已生成计划时无外部调用。字符串或数字布尔值、以及非整数 `stage`，返回 `422`。 |
| 08 | `cached_evidence_matches` 要求当前为 Cached Demo 模式，并且方向 ID、关键论文 ID 顺序、获取结果内容都与 fixture 一致。已变更的证据可显式还原。失败上传保留结果和已有下游状态。 |
| 09 | Stage 2 仅显示当前存在的摘要或元数据证据，Stage 3 同步全文徽章与实际获取结果。会话在 Stage 2 或 Stage 3 即可下载有效 JSON。L-15 导出剥离上传文件名、逐页文本、章节正文、全文 Markdown 和上传来源引文，保留章节定位、统计量及生成的分析与计划。 |
| 10 | Cached Demo 未预置方向返回 `prepared_offline=false`、`notice` 和原快照。强制选择方向在获取成功后进入 Live，强制构思在生成成功后进入 Live。服务失败时保留此前分支和模式。 |
| 11、12、19 | API 请求验证、HTTP 错误、服务异常和拒绝的 CORS 预检使用 `{"error": ServiceError}`。服务错误保留其业务码，Web 层在现有枚举内使用 `RP_FULLTEXT_UNAVAILABLE` 和 `error.details.reason` 描述 Web 错误。验证错误省略请求输入值，意外异常和 fixture 读取失败用 `500`，缺少 live LLM 配置用 `409`。 |
| 16 | 首次成功上传保存原有结果，连续替换同一论文的上传保留同一个撤回基准。撤回恢复该基准，缺失基准时回到摘要或元数据。对当前无上传的关键论文重复撤回返回当前快照。 |
| 17 | 请求完成、格式错误或上传中断时都关闭 multipart 解析器持有的临时文件，包括未进入 FormData 的未完成文件部分。 |
| 18 | 会话响应和导出下载包含 `Cache-Control: no-store`。原始 PDF 字节只在单次上传处理期间使用，解析结果保留于会话。 |
| 21 | 重置只能对当前阶段或较早阶段应用 §4.1 的级联规则，指定较晚阶段时返回 `409`。合法 JSON 整数超出 1–5 时返回 `400`。`null` 和省略请求体都进行全量重置。 |

### 13.6 Round 2B React 接线交接

- **目标与结果**。Round 2A 的 15 个端点由 `api.server:app` 提供，契约见 §13.2–§13.5。使用现有虚拟环境执行 `.\.venv\Scripts\python.exe -m uvicorn api.server:app` 可启动单进程开发服务。会话 ID 只在当前服务进程内有效。
- **前端状态**。收到每次成功响应后用 `SessionSnapshot` 更新状态。方向预览使用 `notice`，成功的 forced-live 以返回的 `run_mode` 为准。解析失败的 PDF 上传仍返回 HTTP `200`，论文卡片提示读取 `result.error`。
- **授权与下载**。当 `409` 携带 `error.details.requires_upload_consent=true`，在用户确认后重发同一次操作并附带 `allow_uploaded_text_to_llm: true`。后续生成重新询问。显示阶段或方向时以快照为准，下载时调用对应 export 端点。会话 `404` 时重新创建。
- **验证与交接边界**。离线流程见 `tests/test_api.py`，逆向复现和修复前的输出见 `tests/test_api_edge_cases.py` 与 `tests/round2a_red.log`。真实外部服务调用和 React 集成留待后续验证。Round 1B Streamlit 文件、`docs/PROJECT_GUIDE.md`、业务服务与共享模型保持冻结，`frontend/` 由 Antigravity 在 Round 2B 创建。


### 13.8 检索源凭据（不含 LLM）与实时流式进度契约（Round 4）

- **检索源凭据边界（严禁浏览器配置 LLM Key）**：
  - LLM 分析由服务端配置（`.env`）统一提供；arXiv 检索与 PDF 下载免费内置且无需 API Key（可选填 `openalex_email` 作为 Polite User-Agent 标识）。
  - 仅允许用户按当前会话在内存中配置以下 4 个文学检索 / 仓库核验字段：
    1. `POST /api/sessions/{session_id}/retrieval-keys`
       - 请求体（`extra="forbid"`，`hide_input_in_errors=True`）：`openalex_api_key`、`openalex_email`、`semantic_scholar_api_key`、`github_token`（均为 `str | None = None`）。
       - 任何 `llm_*`（如 `llm_api_key`、`llm_provider`、`llm_model`、`llm_base_url`）或未知字段均**必须拒绝**（HTTP `422` 统一 `{"error": ServiceError}` 信封），且响应与日志严禁回显传入值。
       - 缺省或 `null` 表示保留该字段现有会话覆盖；空字符串 `""`（strip 后为空）表示清除该字段覆盖；非空字符串（strip 后）写入 `session.retrieval_overrides`。
       - 返回：`200 OK`，`SessionSnapshot`（基于仅覆盖上述 4 字段的 `_effective_config(session, base_config)` 计算 `api_health`）。
    2. `DELETE /api/sessions/{session_id}/retrieval-keys`
       - 清空当前会话全部 4 项检索覆盖，回退至服务端默认检索配置。
       - 返回：`200 OK`，`SessionSnapshot`。
  - `_ApiCORS` 允许 `["GET", "POST", "PUT", "DELETE"]`；`/api/sessions/*` 全路径继续强制 `Cache-Control: no-store`。
  - 严禁在任何 HTTP 响应、SSE 帧、导出 JSON/Markdown 或日志中回显凭据明文。

- **实时流式进度与 DeepSeek 思考流（SSE）**：
  - 核心服务层通过 `services/progress.py`（基于 `contextvars` 作用域的回调接收器）对外报告实时进度，保持既有函数签名与非流式路径完全向后兼容：
    - 当存在活跃 `progress` 作用域时，`services/llm_client.py` 启用 `stream=True` 解析 `delta.reasoning_content` 并发射 `thinking` 增量、统计输出字符并周期发射 `writing`，同时在流结束后完整拼接文本按原 Pydantic v2 + 重试规则校验；无作用域时保持非流式调用。
    - `services/workflow_engine.py` 在关键阶段切换与逐篇/逐条处理时发射 `phase` 事件。
  - 新增 4 个同参数 SSE 流式端点（响应头 `Content-Type: text/event-stream; charset=utf-8`、`Cache-Control: no-store`、`X-Accel-Buffering: no`）：
    1. `POST /api/sessions/{session_id}/explore/stream`（请求体 `Explore`，终态 `done` 负载 `SessionSnapshot`）
    2. `POST /api/sessions/{session_id}/directions/select/stream`（请求体 `SelectDirection`，终态 `done` 负载 `DirectionSelectResponse`）
    3. `POST /api/sessions/{session_id}/ideate/stream`（请求体 `Ideate = Ideate()`，终态 `done` 负载 `SessionSnapshot`）
    4. `POST /api/sessions/{session_id}/plan/stream`（请求体 `Plan`，终态 `done` 负载 `SessionSnapshot`）
  - **标准 SSE 帧格式**（`event: <type>\ndata: <single-line json>\n\n`）：
    - `phase`：`{"step": str, "message": str, "detail": str | null}`
    - `thinking`：`{"delta": str}`
    - `writing`：`{"chars": int}`
    - `heartbeat`：`{"elapsed_sec": float}`
    - `done`：`SessionSnapshot` 或 `DirectionSelectResponse` JSON
    - `error`：`{"status": int, "error": <ServiceError JSON>}`（当业务层抛出 `ResearchPilotError`、HTTPException 或会话 `404` 时发送，流结束）
