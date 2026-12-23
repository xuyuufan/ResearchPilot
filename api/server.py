"""ResearchPilot's FastAPI adapter for the existing workflow services."""

import json
import logging
import re
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from time import monotonic
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, Field, StringConstraints
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api.session_store import Session, SessionCapacityError, SessionNotFoundError, SessionStore
from api.transport import UPLOAD_OPENAPI, mount_frontend, read_pdf_upload
from models.schemas import (
    MAX_KEY_PAPERS, MIN_KEY_PAPERS, ApiHealthStatus, DirectionSynthesis, ErrorCode,
    FullTextAcquisitionResult, FullTextOrigin, IdeaCard, Paper, PdfAcquisitionStatus,
    ResearchDirection, ResearchLandscape, ResearchPilotError, ResearchPlan, RunMode,
    ServiceError, SessionBundle, WorkflowStage,
)
from services.prior_art import run_prior_art_check
from services.config import AppConfig, get_api_health, load_config
from services.custom_idea_assessment import assess_custom_idea
from services.paper_search import search_papers
from services.exporter import export_research_plan_markdown, export_session_json
from services.fulltext import abstract_or_metadata, acquire_full_text, ingest_uploaded_pdf
from services.progress import progress_scope
from services.workflow_engine import (
    _require_upload_consent, apply_uploaded_full_text, cached_evidence_matches, get_cached_stage3,
    initialize_session_state, load_cached_demo, reset_from_stage, run_stage1_explore, run_stage3_acquire_key_papers,
    run_stage4_analyze_and_ideate, run_stage5_generate_plan, sync_paper_evidence,
)

_DIST_DIR = Path(__file__).resolve().parents[1] / "frontend" / "dist"
_SSE_HEARTBEAT_SECONDS = 10.0
_PRIVATE_QUERY_VALUE = re.compile(r"([?&](?:api_key|mailto)=)[^&\s#\"']+", re.IGNORECASE)
_SERVICE_STATUSES = {
    ErrorCode.RP_CONFIG_MISSING_LLM_KEY: 409,
    ErrorCode.RP_SEARCH_ALL_SOURCES_FAILED: 502,
    ErrorCode.RP_SEARCH_EMPTY_RESULT: 400,
    ErrorCode.RP_SEARCH_RATE_LIMITED: 429,
    ErrorCode.RP_FULLTEXT_UNAVAILABLE: 409,
    ErrorCode.RP_PDF_TOO_LARGE: 413,
    ErrorCode.RP_PDF_INVALID_CONTENT: 400,
    ErrorCode.RP_PDF_CORRUPTED_OR_ENCRYPTED: 400,
    ErrorCode.RP_PDF_SCANNED_UNSUPPORTED: 400,
    ErrorCode.RP_LLM_API_ERROR: 502,
    ErrorCode.RP_LLM_TIMEOUT: 504,
    ErrorCode.RP_LLM_INVALID_JSON: 502,
    ErrorCode.RP_CACHE_LOAD_FAILED: 500,
}


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateSession(_Body):
    run_mode: RunMode | None = None


class SetMode(_Body):
    run_mode: RunMode


class RetrievalKeys(_Body):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    openalex_api_key: str | None = None
    openalex_email: str | None = None
    semantic_scholar_api_key: str | None = None
    github_token: str | None = None


class ResetSession(_Body):
    stage: StrictInt | None = None


class DraftReview(_Body):
    original: str = Field(min_length=1, max_length=3000)
    keywords: str = Field(min_length=1, max_length=160)
    constraints: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]] = Field(
        default_factory=list, max_length=10,
    )


class Explore(_Body):
    topic: str


class SelectDirection(_Body):
    direction_id: str
    force_live: StrictBool = False


class KeyPapers(_Body):
    key_paper_ids: list[str]


class RevertUpload(_Body):
    paper_id: str


class Ideate(_Body):
    allow_uploaded_text_to_llm: StrictBool = False
    force_live: StrictBool = False


class Plan(_Body):
    check_prior_art: StrictBool = False
    idea_id: str
    allow_uploaded_text_to_llm: StrictBool = False


class ConfirmIdea(_Body):
    idea_id: str


class CustomIdeaInput(_Body):
    title: str = Field(default="", max_length=160)
    description: str = Field(min_length=1, max_length=3000)
    constraints: str = Field(default="", max_length=3000)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    default_mode: RunMode
    api_health: ApiHealthStatus


class SessionSnapshot(BaseModel):
    session_id: str
    run_mode: RunMode
    current_stage: WorkflowStage
    topic: str
    papers_by_id: dict[str, Paper]
    paper_order: list[str]
    landscape: ResearchLandscape | None
    selected_direction_id: str | None
    key_paper_ids: list[str]
    fulltext_results: dict[str, FullTextAcquisitionResult]
    direction_synthesis: DirectionSynthesis | None
    ideas: list[IdeaCard]
    selected_idea_id: str | None
    research_plans_by_idea_id: dict[str, ResearchPlan]
    warnings: list[str]
    cached_prepared_direction_id: str | None
    cached_evidence_matches: bool
    has_uploaded_evidence: bool
    api_health: ApiHealthStatus


class DirectionSelectResponse(BaseModel):
    snapshot: SessionSnapshot
    prepared_offline: bool
    notice: str | None = None


class UploadPdfResponse(BaseModel):
    snapshot: SessionSnapshot
    result: FullTextAcquisitionResult


class ErrorResponse(BaseModel):
    error: ServiceError


def _web_error(reason: str, message: str, *, retryable: bool = False) -> ServiceError:
    return ServiceError(code=ErrorCode.RP_FULLTEXT_UNAVAILABLE, message=message,
                        retryable=retryable, details={"reason": reason})


def _http_error(status: int, reason: str, message: str) -> HTTPException:
    return HTTPException(status, detail=_web_error(reason, message))


def _error_response(status: int, error: ServiceError, headers=None) -> JSONResponse:
    return JSONResponse(ErrorResponse(error=error).model_dump(mode="json"), status, headers=headers)


def _operation_error(exc: Exception) -> tuple[int, ServiceError]:
    if isinstance(exc, HTTPException):
        error = exc.detail if isinstance(exc.detail, ServiceError) else _web_error(
            "not_found" if exc.status_code == 404 else "http_error", str(exc.detail),
        )
        return exc.status_code, error
    if isinstance(exc, ResearchPilotError):
        error = exc.error
        status = 429 if error.details.get("rate_limited") is True else _SERVICE_STATUSES.get(error.code, 500)
        return status, error
    if isinstance(exc, SessionNotFoundError):
        return 404, _web_error("session_not_found", "The session was not found or has expired.")
    if isinstance(exc, SessionCapacityError):
        return 503, _web_error("session_capacity", "All session slots are busy. Retry shortly.", retryable=True)
    return 500, _web_error("internal_error", "An unexpected server error occurred.")


def _stream_response(run: Callable[[], BaseModel]) -> StreamingResponse:
    def frames() -> Iterator[str]:
        events: Queue[tuple[str, dict[str, object]]] = Queue()

        def publish(event: str, payload: dict[str, object]) -> None:
            events.put((event, payload))

        def worker() -> None:
            try:
                # The handler enters and exits SessionStore.access in this worker.
                with progress_scope(publish):
                    payload = run().model_dump(mode="json")
            except Exception as exc:
                status, error = _operation_error(exc)
                publish("error", {"status": status, "error": error.model_dump(mode="json")})
            else:
                publish("done", payload)

        started = monotonic()
        Thread(target=worker, daemon=True).start()
        while True:
            try:
                event, payload = events.get(timeout=_SSE_HEARTBEAT_SECONDS)
            except Empty:
                event, payload = "heartbeat", {"elapsed_sec": monotonic() - started}
            yield f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            if event in {"done", "error"}:
                break

    return StreamingResponse(frames(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


def _redact_httpx_credentials(record: logging.LogRecord) -> bool:
    # HTTPX logs OpenAlex query parameters even when the response itself is private.
    message = record.getMessage()
    redacted = _PRIVATE_QUERY_VALUE.sub(r"\1[redacted]", message)
    if redacted != message:
        record.msg, record.args = redacted, ()
    return True


logging.getLogger("httpx").addFilter(_redact_httpx_credentials)


class _ApiCORS(CORSMiddleware):
    def preflight_response(self, request_headers: Headers) -> Response:
        response = super().preflight_response(request_headers)
        if response.status_code == 200:
            return response
        headers = {k: v for k, v in response.headers.items() if k not in {"content-length", "content-type"}}
        return _error_response(400, _web_error("cors_rejected", response.body.decode()), headers)


class _PrivateSessionResponses:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if scope["type"] != "http" or not (path == "/api/sessions" or path.startswith("/api/sessions/")):
            await self.app(scope, receive, send)
            return

        async def private_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, private_send)


def _has_uploads(state: dict) -> bool:
    return any(result.origin is FullTextOrigin.USER_UPLOAD for result in state["rp_fulltext_results"].values())


def _cached_match(session: Session) -> bool:
    state, demo = session.state, session.cached_demo
    return bool(demo and state["rp_run_mode"] is RunMode.CACHED_DEMO and cached_evidence_matches(
        demo, state["rp_selected_direction_id"], state["rp_key_paper_ids"], state["rp_fulltext_results"],
    ))


def _effective_config(session: Session, base_config: AppConfig) -> AppConfig:
    overrides = {field: value for field, value in session.retrieval_overrides.items()
                 if field in RetrievalKeys.model_fields}
    return base_config.model_copy(update=overrides) if overrides else base_config


def _request_llm_config(config: AppConfig, state: dict, allow_upload: bool) -> AppConfig:
    request_config = config.model_copy(update={"allow_uploaded_text_to_llm": allow_upload})
    _require_upload_consent(state["rp_key_paper_ids"], state["rp_fulltext_results"], request_config)
    return request_config


def _direction(state: dict, direction_id: str | None) -> ResearchDirection:
    landscape = state["rp_landscape"]
    if landscape is None or direction_id is None:
        raise _http_error(409, "stage_not_ready", "Explore a topic and select a direction first.")
    for direction in landscape.directions:
        if direction.direction_id == direction_id:
            return direction
    raise _http_error(400, "unknown_direction", "The direction is not in this session's landscape.")


def _check_paper(state: dict, paper_id: str) -> None:
    if paper_id not in state["rp_papers_by_id"]:
        raise _http_error(404, "unknown_paper", "The paper is not in this session.")


def _install_evidence(
    session: Session, direction_id: str, key_ids: list[str], results: dict[str, FullTextAcquisitionResult],
) -> None:
    state = session.state
    papers = sync_paper_evidence(state["rp_papers_by_id"], results)
    reset_from_stage(state, WorkflowStage.EVIDENCE)
    session.pre_upload.clear()
    state.update(
        rp_selected_direction_id=direction_id, rp_key_paper_ids=key_ids, rp_fulltext_results=results,
        rp_papers_by_id=papers,
    )


def _snapshot(session: Session, config: AppConfig) -> SessionSnapshot:
    state = session.state
    landscape = state["rp_landscape"]
    synthesis = state["rp_direction_synthesis"]
    warnings = [
        *(landscape.warnings if landscape else []), *state["rp_warnings"],
        *(synthesis.warnings if synthesis else []),
    ]
    demo = session.cached_demo if state["rp_run_mode"] is RunMode.CACHED_DEMO else None
    return SessionSnapshot(
        session_id=session.session_id, run_mode=state["rp_run_mode"], current_stage=state["rp_current_stage"],
        topic=state["rp_topic_input"], papers_by_id=state["rp_papers_by_id"], paper_order=state["rp_paper_order"],
        landscape=landscape, selected_direction_id=state["rp_selected_direction_id"],
        key_paper_ids=state["rp_key_paper_ids"], fulltext_results=state["rp_fulltext_results"],
        direction_synthesis=synthesis, ideas=state["rp_ideas"], selected_idea_id=state["rp_selected_idea_id"],
        research_plans_by_idea_id=state["rp_research_plans_by_idea_id"], warnings=list(dict.fromkeys(warnings)),
        cached_prepared_direction_id=demo.selected_direction_id if demo else None,
        cached_evidence_matches=_cached_match(session), has_uploaded_evidence=_has_uploads(state),
        api_health=get_api_health(_effective_config(session, config)),
    )


def _bundle(state: dict) -> SessionBundle:
    return SessionBundle(
        exported_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        run_mode=state["rp_run_mode"], topic=state["rp_topic_input"],
        papers=[state["rp_papers_by_id"][pid] for pid in state["rp_paper_order"]],
        landscape=state["rp_landscape"], selected_direction_id=state["rp_selected_direction_id"],
        key_paper_ids=state["rp_key_paper_ids"], fulltext_results=state["rp_fulltext_results"],
        direction_synthesis=state["rp_direction_synthesis"], ideas=state["rp_ideas"],
        selected_idea_id=state["rp_selected_idea_id"], research_plans_by_idea_id=state["rp_research_plans_by_idea_id"],
    )


def create_app(
    *, config: AppConfig | None = None, store: SessionStore | None = None, dist_dir: Path | None = None,
) -> FastAPI:
    config = config if config is not None else load_config()
    store = store if store is not None else SessionStore()
    app = FastAPI(title="ResearchPilot API", responses={
        status: {"model": ErrorResponse} for status in (400, 404, 405, 409, 413, 422, 429, 500, 502, 503, 504)
    })
    app.add_middleware(
        _ApiCORS, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"],
    )
    app.add_middleware(_PrivateSessionResponses)

    @app.exception_handler(HTTPException)
    @app.exception_handler(ResearchPilotError)
    @app.exception_handler(SessionNotFoundError)
    @app.exception_handler(SessionCapacityError)
    async def operation_error(_request: Request, exc: Exception) -> JSONResponse:
        status, error = _operation_error(exc)
        return _error_response(status, error, exc.headers if isinstance(exc, HTTPException) else None)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return _error_response(422, _web_error("invalid_request", "The request does not match the API schema."))

    @app.exception_handler(Exception)
    async def internal_error(_request: Request, exc: Exception) -> JSONResponse:
        status, error = _operation_error(exc)
        return _error_response(status, error, headers={"Cache-Control": "no-store"})

    @app.get("/api/health")
    def health() -> HealthResponse:
        return HealthResponse(default_mode=config.default_mode, api_health=get_api_health(config))

    @app.post("/api/sessions", status_code=201)
    def create_session(body: CreateSession | None = None) -> SessionSnapshot:
        state = {}
        initialize_session_state(state, config)
        if body and body.run_mode is not None:
            state["rp_run_mode"] = body.run_mode
        session = store.create(state)
        return _snapshot(session, config)

    @app.get("/api/sessions/{session_id}")
    def read_session(session_id: str) -> SessionSnapshot:
        with store.access(session_id) as session:
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/retrieval-keys")
    def set_retrieval_keys(session_id: str, body: RetrievalKeys) -> SessionSnapshot:
        with store.access(session_id) as session:
            for field, value in body.model_dump(exclude_none=True).items():
                trimmed = value.strip()
                if trimmed:
                    session.retrieval_overrides[field] = trimmed
                else:
                    session.retrieval_overrides.pop(field, None)
            return _snapshot(session, config)

    @app.delete("/api/sessions/{session_id}/retrieval-keys")
    def clear_retrieval_keys(session_id: str) -> SessionSnapshot:
        with store.access(session_id) as session:
            session.retrieval_overrides.clear()
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/mode")
    def change_mode(session_id: str, body: SetMode) -> SessionSnapshot:
        with store.access(session_id) as session:
            session.state["rp_run_mode"] = body.run_mode
            reset_from_stage(session.state)
            session.pre_upload.clear()
            session.cached_demo = None
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/reset")
    def reset(session_id: str, body: ResetSession | None = None) -> SessionSnapshot:
        try:
            stage = WorkflowStage(body.stage) if body and body.stage is not None else None
        except ValueError:
            raise _http_error(400, "invalid_stage", "The stage must be an integer from 1 through 5.") from None
        with store.access(session_id) as session:
            if stage is not None and stage > session.state["rp_current_stage"]:
                raise _http_error(409, "stage_not_ready", "Reset cannot advance the workflow to a later stage.")
            reset_from_stage(session.state, stage)
            if stage is None or stage <= WorkflowStage.EVIDENCE:
                session.pre_upload.clear()
            if stage is None or stage <= WorkflowStage.LANDSCAPE:
                session.cached_demo = None
            return _snapshot(session, config)

    @app.get("/api/idea-review/example")
    def review_example():
        path = Path(__file__).resolve().parents[1] / "evaluation/idea_assessment/case_b_live.json"
        return {"review": json.loads(path.read_text(encoding="utf-8"))["review"],
                "titles": {"arxiv:2403.14403": "Adaptive-RAG"}}

    @app.post("/api/sessions/{session_id}/idea-review")
    def review_draft(session_id: str, body: DraftReview):
        if not body.original.strip() or not body.keywords.strip():
            raise _http_error(400, "empty_draft", "Provide a question and search keywords.")
        with store.access(session_id) as session:
            if session.state["rp_run_mode"] != RunMode.LIVE:
                raise _http_error(409, "live_required", "Switch to Live mode to review your own idea.")
            effective = _effective_config(session, config)
            if not get_api_health(effective).llm_configured:
                raise _http_error(409, "missing_key", "Configure the server LLM key before reviewing.")
            results, warnings = search_papers([body.keywords.strip()], 8, effective)
            papers = {p.paper_id: p for p in results if (p.abstract or "").strip()}
            if not papers:
                raise _http_error(422, "missing_evidence", "No abstracts found. Try broader keywords.")
            review = assess_custom_idea(body.original, body.constraints, papers, effective)
            review["warnings"].extend(warnings)
            return {"review": review, "titles": {pid: p.title for pid, p in papers.items()}}

    @app.post("/api/sessions/{session_id}/explore")
    def explore(session_id: str, body: Explore) -> SessionSnapshot:
        topic = body.topic.strip()
        if not topic:
            raise _http_error(400, "blank_topic", "Enter a research topic before exploring.")
        with store.access(session_id) as session:
            state = session.state
            demo = None
            warnings = []
            if state["rp_run_mode"] is RunMode.CACHED_DEMO:
                demo = load_cached_demo()
                papers, landscape = demo.papers, demo.landscape
                if topic.casefold() != demo.topic.casefold():
                    warnings.append(f"Cached Demo loaded the prepared topic '{demo.topic}'.")
                topic = demo.topic
            else:
                papers, landscape = run_stage1_explore(topic, _effective_config(session, config))
            papers_by_id = sync_paper_evidence({paper.paper_id: paper for paper in papers}, {})
            reset_from_stage(state, WorkflowStage.TOPIC_INPUT)
            session.cached_demo = demo
            session.pre_upload.clear()
            state.update(
                rp_topic_input=topic, rp_papers_by_id=papers_by_id,
                rp_paper_order=[paper.paper_id for paper in papers], rp_landscape=landscape,
                rp_current_stage=WorkflowStage.LANDSCAPE, rp_warnings=warnings,
            )
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/explore/stream", response_class=StreamingResponse)
    async def explore_stream(session_id: str, body: Explore) -> StreamingResponse:
        return _stream_response(lambda: explore(session_id, body))

    @app.post("/api/sessions/{session_id}/directions/select")
    def select_direction(session_id: str, body: SelectDirection) -> DirectionSelectResponse:
        with store.access(session_id) as session:
            state = session.state
            direction = _direction(state, body.direction_id)
            demo = session.cached_demo
            if state["rp_run_mode"] is RunMode.CACHED_DEMO and not body.force_live:
                cached = get_cached_stage3(demo, direction.direction_id)
                if cached is None:
                    return DirectionSelectResponse(
                        snapshot=_snapshot(session, config), prepared_offline=False,
                        notice="This direction can be previewed offline. Use Live Mode to acquire its evidence.",
                    )
                key_ids, results = cached
                prepared = True
            else:
                key_ids, results = run_stage3_acquire_key_papers(
                    direction, state["rp_papers_by_id"], _effective_config(session, config),
                )
                prepared = False
            _install_evidence(session, direction.direction_id, key_ids, results)
            if not prepared:
                state["rp_run_mode"] = RunMode.LIVE
                session.cached_demo = None
            return DirectionSelectResponse(snapshot=_snapshot(session, config), prepared_offline=prepared)

    @app.post("/api/sessions/{session_id}/directions/select/stream", response_class=StreamingResponse)
    async def select_direction_stream(session_id: str, body: SelectDirection) -> StreamingResponse:
        return _stream_response(lambda: select_direction(session_id, body))

    @app.put("/api/sessions/{session_id}/key-papers")
    def set_key_papers(session_id: str, body: KeyPapers) -> SessionSnapshot:
        key_ids = list(dict.fromkeys(body.key_paper_ids))
        if not MIN_KEY_PAPERS <= len(key_ids) <= MAX_KEY_PAPERS:
            raise _http_error(400, "invalid_key_papers", "Select two to four distinct key papers.")
        with store.access(session_id) as session:
            state = session.state
            for pid in key_ids:
                _check_paper(state, pid)
            _direction(state, state["rp_selected_direction_id"])
            if key_ids != state["rp_key_paper_ids"]:
                results = {pid: state["rp_fulltext_results"][pid] for pid in key_ids if pid in state["rp_fulltext_results"]}
                if state["rp_run_mode"] is RunMode.LIVE:
                    effective = _effective_config(session, config)
                    for pid in key_ids:
                        if pid not in results:
                            results[pid] = acquire_full_text(state["rp_papers_by_id"][pid], effective)
                state.update(rp_key_paper_ids=key_ids, rp_fulltext_results=results)
                reset_from_stage(state, WorkflowStage.IDEATION)
                session.pre_upload = {pid: result for pid, result in session.pre_upload.items() if pid in key_ids}
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/uploads", openapi_extra=UPLOAD_OPENAPI)
    def upload_pdf(
        session_id: str, upload: Annotated[tuple[str, bytes, str], Depends(read_pdf_upload)],
    ) -> UploadPdfResponse:
        paper_id, content, filename = upload
        with store.access(session_id) as session:
            state = session.state
            _check_paper(state, paper_id)
            if paper_id not in state["rp_key_paper_ids"]:
                raise _http_error(409, "paper_not_selected", "Select this paper as a key paper before uploading.")
            previous = state["rp_fulltext_results"].get(paper_id)
            result = ingest_uploaded_pdf(state["rp_papers_by_id"][paper_id], content, filename)
            if apply_uploaded_full_text(state, result):
                session.pre_upload.setdefault(paper_id, previous)
            return UploadPdfResponse(snapshot=_snapshot(session, config), result=result)

    @app.post("/api/sessions/{session_id}/uploads/revert")
    def revert_pdf(session_id: str, body: RevertUpload) -> SessionSnapshot:
        with store.access(session_id) as session:
            state, pid = session.state, body.paper_id
            _check_paper(state, pid)
            if pid not in state["rp_key_paper_ids"]:
                raise _http_error(409, "paper_not_selected", "The paper is not a selected key paper.")
            current = state["rp_fulltext_results"].get(pid)
            if current is None or current.origin is not FullTextOrigin.USER_UPLOAD:
                return _snapshot(session, config)
            state["rp_fulltext_results"] = {
                **state["rp_fulltext_results"],
                pid: session.pre_upload.pop(pid, None) or FullTextAcquisitionResult(
                    paper_id=pid, status=PdfAcquisitionStatus.UNAVAILABLE,
                    evidence_level=abstract_or_metadata(state["rp_papers_by_id"][pid]),
                    error=ServiceError(code=ErrorCode.RP_FULLTEXT_UNAVAILABLE, message="Full text is unavailable."),
                ),
            }
            reset_from_stage(state, WorkflowStage.IDEATION)
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/restore-cached-evidence")
    def restore_cached(session_id: str) -> SessionSnapshot:
        with store.access(session_id) as session:
            demo = session.cached_demo
            if session.state["rp_run_mode"] is not RunMode.CACHED_DEMO or not demo:
                raise _http_error(409, "cached_demo_required", "Explore the prepared topic in Cached Demo Mode first.")
            direction_id = demo.selected_direction_id
            key_ids, results = get_cached_stage3(demo, direction_id)
            _install_evidence(session, direction_id, key_ids, results)
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/ideate")
    def ideate(session_id: str, body: Ideate = Ideate()) -> SessionSnapshot:
        with store.access(session_id) as session:
            state = session.state
            direction = _direction(state, state["rp_selected_direction_id"])
            if not state["rp_key_paper_ids"]:
                raise _http_error(409, "stage_not_ready", "Select key papers before generating ideas.")
            if state["rp_run_mode"] is RunMode.CACHED_DEMO and not body.force_live:
                if not _cached_match(session):
                    raise _http_error(409, "cached_evidence_mismatch", "Restore the prepared evidence or switch to Live Mode.")
                synthesis = session.cached_demo.direction_synthesis
                ideas = session.cached_demo.ideas
            else:
                request_config = _request_llm_config(
                    _effective_config(session, config), state, body.allow_uploaded_text_to_llm,
                )
                synthesis, ideas = run_stage4_analyze_and_ideate(
                    direction, state["rp_key_paper_ids"], state["rp_papers_by_id"], state["rp_fulltext_results"],
                    request_config,
                )
                state["rp_run_mode"] = RunMode.LIVE
                session.cached_demo = None
            reset_from_stage(state, WorkflowStage.IDEATION)
            state.update(rp_direction_synthesis=synthesis, rp_ideas=ideas, rp_current_stage=WorkflowStage.IDEATION)
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/ideate/stream", response_class=StreamingResponse)
    async def ideate_stream(session_id: str, body: Ideate = Ideate()) -> StreamingResponse:
        return _stream_response(lambda: ideate(session_id, body))

    @app.post("/api/sessions/{session_id}/ideas/confirm")
    def confirm_idea(session_id: str, body: ConfirmIdea) -> SessionSnapshot:
        with store.access(session_id) as session:
            state = session.state
            if state["rp_direction_synthesis"] is None:
                raise _http_error(409, "stage_not_ready", "Analyze the selected papers before confirming an idea.")
            if not any(idea.idea_id == body.idea_id for idea in state["rp_ideas"]):
                raise _http_error(400, "unknown_idea", "The idea is not in this session.")
            state["rp_selected_idea_id"] = body.idea_id
            state["rp_current_stage"] = WorkflowStage.IDEATION
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/ideas/custom")
    def confirm_custom_idea(session_id: str, body: CustomIdeaInput) -> SessionSnapshot:
        if not body.description.strip():
            raise _http_error(400, "blank_idea", "Enter your research question before confirming it.")
        with store.access(session_id) as session:
            state = session.state
            synthesis = state["rp_direction_synthesis"]
            if synthesis is None or state["rp_selected_direction_id"] != synthesis.direction_id:
                raise _http_error(409, "stage_not_ready", "Analyze the selected papers before confirming an idea.")
            if state["rp_run_mode"] is not RunMode.LIVE:
                raise _http_error(409, "live_required", "Switch to Live Mode to plan a user-defined idea.")
            original = {"title": body.title, "description": body.description, "constraints": body.constraints}
            existing = next((idea for idea in state["rp_ideas"] if idea.source == "user_defined"
                             and idea.original_idea == original), None)
            idea = existing or IdeaCard(
                idea_id=f"custom_{uuid4().hex}", direction_id=synthesis.direction_id,
                dimension="user_defined", dimension_label="User-defined", source="user_defined",
                original_idea=original, title=body.title.strip() or body.description.strip().splitlines()[0][:80],
                research_question=body.description, research_gap="", hypothesis="",
                proposed_approach="", why_it_might_work="", supporting_evidence=[], scores=None,
            )
            if existing is None:
                state["rp_ideas"] = [*state["rp_ideas"], idea]
            state["rp_selected_idea_id"] = idea.idea_id
            state["rp_current_stage"] = WorkflowStage.IDEATION
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/plan")
    def plan(session_id: str, body: Plan) -> SessionSnapshot:
        with store.access(session_id) as session:
            state = session.state
            synthesis = state["rp_direction_synthesis"]
            if synthesis is None or not state["rp_ideas"]:
                raise _http_error(409, "stage_not_ready", "Generate ideas before requesting a research plan.")
            idea = next((idea for idea in state["rp_ideas"] if idea.idea_id == body.idea_id), None)
            if idea is None:
                raise _http_error(400, "unknown_idea", "The idea is not in this session.")
            result = state["rp_research_plans_by_idea_id"].get(body.idea_id)
            if result is None:
                if state["rp_run_mode"] is RunMode.CACHED_DEMO:
                    if not _cached_match(session):
                        raise _http_error(409, "cached_evidence_mismatch",
                                          "Restore the prepared evidence or switch to Live Mode.")
                    result = session.cached_demo.research_plans_by_idea_id[body.idea_id]
                else:
                    request_config = _request_llm_config(
                        _effective_config(session, config), state, body.allow_uploaded_text_to_llm,
                    )
                    if body.check_prior_art and idea.source == "user_defined" and idea.prior_art is None:
                        seeds = {pid: state["rp_papers_by_id"][pid] for pid in synthesis.analyzed_paper_ids
                                 if pid in state["rp_papers_by_id"]}
                        assessment = run_prior_art_check(idea, seeds, request_config)
                        idea = idea.model_copy(update={"prior_art": assessment})
                    result = run_stage5_generate_plan(
                        idea, synthesis, state["rp_papers_by_id"], state["rp_fulltext_results"], request_config,
                    )
            state.update(
                rp_ideas=[idea if item.idea_id == idea.idea_id else item for item in state["rp_ideas"]],
                rp_selected_idea_id=body.idea_id, rp_current_stage=WorkflowStage.RESEARCH_PLAN,
                rp_research_plans_by_idea_id={**state["rp_research_plans_by_idea_id"], body.idea_id: result},
            )
            return _snapshot(session, config)

    @app.post("/api/sessions/{session_id}/plan/stream", response_class=StreamingResponse)
    async def plan_stream(session_id: str, body: Plan) -> StreamingResponse:
        return _stream_response(lambda: plan(session_id, body))

    @app.get("/api/sessions/{session_id}/export/json", response_class=JSONResponse, response_model=SessionBundle)
    def export_json(session_id: str) -> Response:
        with store.access(session_id) as session:
            return Response(
                export_session_json(_bundle(session.state)), media_type="application/json",
                headers={"Content-Disposition": 'attachment; filename="researchpilot-session.json"'},
            )

    @app.get("/api/sessions/{session_id}/export/markdown", response_class=Response,
             responses={200: {"content": {"text/markdown": {}}}})
    def export_markdown(session_id: str, idea_id: Annotated[str, Query()]) -> Response:
        with store.access(session_id) as session:
            if idea_id not in session.state["rp_research_plans_by_idea_id"]:
                raise _http_error(400, "unknown_plan", "Generate the requested idea's plan before exporting it.")
            return Response(
                export_research_plan_markdown(_bundle(session.state), idea_id), media_type="text/markdown",
                headers={"Content-Disposition": 'attachment; filename="researchpilot-plan.md"'},
            )

    mount_frontend(app, dist_dir if dist_dir is not None else _DIST_DIR)
    return app


app = create_app()
