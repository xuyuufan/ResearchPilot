from ipaddress import ip_address
from time import monotonic
from urllib.parse import unquote

import httpx

from models.schemas import (
    MAX_PDF_BYTES, PDF_DOWNLOAD_TIMEOUT_SEC, ErrorCode, EvidenceLevel, FullTextAcquisitionResult,
    FullTextOrigin, Paper, PdfAcquisitionStatus, PdfCandidate, ResearchPilotError, ServiceError,
)
from services.config import AppConfig
from services.paper_search import PDF_ORIGIN_ORDER, normalize_arxiv_id
from services.pdf_parser import parse_pdf_bytes, validate_pdf_bytes

_UNAVAILABLE = "Full text unavailable — please upload the PDF for deeper analysis."
_CONTENT_HOST = "content.openalex.org"
_MAX_REDIRECTS = 5
_OVERSIZE = "PDF exceeds the 25 MB MVP limit. Proceeding with abstract-level evidence."
_NOT_PDF = "Automatic download returned non-PDF content. Please upload the PDF manually."


def abstract_or_metadata(paper: Paper) -> EvidenceLevel:
    return EvidenceLevel.ABSTRACT_ONLY if paper.abstract and paper.abstract.strip() else EvidenceLevel.METADATA_ONLY


def _validate_target(url: httpx.URL) -> None:
    host = url.host.rstrip(".").casefold()
    if url.scheme != "https" or not host or url.userinfo:
        raise ValueError("PDF URL must be an HTTPS URL without user information")
    try:
        address = ip_address(host)
    except ValueError:
        if "." not in host or host.endswith((".localhost", ".local", ".internal")):
            raise ValueError("PDF host must be a public hostname") from None
    else:
        if not address.is_global:
            raise ValueError("PDF address must be public")


def _read_pdf(response: httpx.Response, deadline: float) -> bytes:
    media_type = response.headers.get("content-type", "").partition(";")[0].strip().lower()
    encoding = response.headers.get("content-encoding", "identity").strip().lower()
    if media_type in {"text/html", "application/xhtml+xml"} or encoding not in {"identity", ""}:
        raise ResearchPilotError(ServiceError(code=ErrorCode.RP_PDF_INVALID_CONTENT, message=_NOT_PDF))
    declared = response.headers.get("content-length", "").strip()
    if declared.isascii() and declared.isdecimal():
        digits = declared.lstrip("0") or "0"
        if len(digits) > len(str(MAX_PDF_BYTES)) or int(digits) > MAX_PDF_BYTES:
            raise ResearchPilotError(ServiceError(code=ErrorCode.RP_PDF_TOO_LARGE, message=_OVERSIZE))
    data = bytearray()
    for chunk in response.iter_bytes():
        if monotonic() > deadline:
            raise httpx.ReadTimeout("PDF download exceeded its time budget")
        if len(data) + len(chunk) > MAX_PDF_BYTES:
            raise ResearchPilotError(ServiceError(code=ErrorCode.RP_PDF_TOO_LARGE, message=_OVERSIZE))
        data.extend(chunk)
        if len(data) >= 5 and not data.startswith(b"%PDF-"):
            raise ResearchPilotError(ServiceError(code=ErrorCode.RP_PDF_INVALID_CONTENT, message=_NOT_PDF))
    content = bytes(data)
    validate_pdf_bytes(content)
    return content


def _download(client: httpx.Client, candidate: PdfCandidate, config: AppConfig) -> bytes:
    url = httpx.URL(candidate.url)
    deadline = monotonic() + PDF_DOWNLOAD_TIMEOUT_SEC
    authenticated = candidate.origin is FullTextOrigin.OPENALEX_CONTENT_API
    key = config.openalex_api_key if authenticated else None
    if (candidate.requires_api_key or authenticated) and (not key or url.host != _CONTENT_HOST or url.port is not None):
        raise ValueError("OpenAlex credentials require the canonical content host")
    if key:
        url = url.copy_set_param("api_key", key)
    for hop in range(_MAX_REDIRECTS + 1):
        _validate_target(url)
        sent_to_content = authenticated and url.host == _CONTENT_HOST and url.port is None
        if not sent_to_content and ("api_key" in url.params or (key and key in unquote(str(url)))):
            raise ValueError("Blocked a PDF URL carrying OpenAlex credentials")
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise httpx.ReadTimeout("PDF download exceeded its time budget")
        with client.stream("GET", url, headers={"Accept-Encoding": "identity"}, timeout=remaining) as response:
            if response.has_redirect_location:
                if hop >= _MAX_REDIRECTS:
                    raise httpx.TooManyRedirects("PDF redirect limit exceeded")
                url = response.url.join(response.headers["location"])
                if sent_to_content and url.host == _CONTENT_HOST and url.port is None:
                    url = url.copy_set_param("api_key", key)
                continue
            response.raise_for_status()
            return _read_pdf(response, deadline)
    raise httpx.TooManyRedirects("PDF redirect limit exceeded")


def _candidate_pdfs(paper: Paper) -> list[PdfCandidate]:
    candidates = paper.pdf_candidates.copy()
    arxiv_id = normalize_arxiv_id(paper.arxiv_id or paper.paper_id.removeprefix("arxiv:"))
    if arxiv_id:
        candidates.insert(0, PdfCandidate(url=f"https://arxiv.org/pdf/{arxiv_id}.pdf",
                                         origin=FullTextOrigin.ARXIV_PDF))
    if paper.pdf_url and not candidates:
        candidates.append(PdfCandidate(url=paper.pdf_url, origin=FullTextOrigin.OPENALEX_OA_PDF))
    valid = sorted((candidate for candidate in candidates if candidate.origin in PDF_ORIGIN_ORDER),
                   key=lambda candidate: PDF_ORIGIN_ORDER.index(candidate.origin))
    ordered = {}
    for candidate in valid:
        keyed = candidate.requires_api_key or candidate.origin is FullTextOrigin.OPENALEX_CONTENT_API
        ordered.setdefault((candidate.url, keyed), candidate)
    return list(ordered.values())


def acquire_full_text(paper: Paper, config: AppConfig) -> FullTextAcquisitionResult:
    attempts = []
    error = None
    with httpx.Client(timeout=PDF_DOWNLOAD_TIMEOUT_SEC) as client:
        for candidate in _candidate_pdfs(paper):
            if (candidate.requires_api_key or candidate.origin is FullTextOrigin.OPENALEX_CONTENT_API) \
                    and not config.openalex_api_key:
                continue
            attempts.append(candidate.origin)
            try:
                content = _download(client, candidate, config)
                parsed = parse_pdf_bytes(content, paper.paper_id, candidate.origin)
            except ResearchPilotError as exc:
                error = exc.error
            except (httpx.HTTPError, httpx.InvalidURL, ValueError):
                if error is None:
                    error = ServiceError(code=ErrorCode.RP_FULLTEXT_UNAVAILABLE, message=_UNAVAILABLE, retryable=True)
            else:
                return FullTextAcquisitionResult(
                    paper_id=paper.paper_id, status=PdfAcquisitionStatus.ACQUIRED, origin=candidate.origin,
                    evidence_level=EvidenceLevel.FULL_TEXT, parsed_full_text=parsed, attempted_origins=attempts,
                )
    return FullTextAcquisitionResult(
        paper_id=paper.paper_id,
        status=PdfAcquisitionStatus.DOWNLOAD_FAILED if attempts else PdfAcquisitionStatus.UNAVAILABLE,
        evidence_level=abstract_or_metadata(paper), attempted_origins=attempts,
        error=error or ServiceError(code=ErrorCode.RP_FULLTEXT_UNAVAILABLE, message=_UNAVAILABLE),
    )


def ingest_uploaded_pdf(paper: Paper, pdf_bytes: bytes, filename: str) -> FullTextAcquisitionResult:
    try:
        parsed = parse_pdf_bytes(pdf_bytes, paper.paper_id, FullTextOrigin.USER_UPLOAD, filename)
    except ResearchPilotError as exc:
        status = (PdfAcquisitionStatus.SCAN_DETECTED if exc.error.code is ErrorCode.RP_PDF_SCANNED_UNSUPPORTED
                  else PdfAcquisitionStatus.PARSE_FAILED)
        return FullTextAcquisitionResult(
            paper_id=paper.paper_id, status=status, evidence_level=abstract_or_metadata(paper),
            attempted_origins=[FullTextOrigin.USER_UPLOAD], error=exc.error,
        )
    return FullTextAcquisitionResult(
        paper_id=paper.paper_id, status=PdfAcquisitionStatus.ACQUIRED, origin=FullTextOrigin.USER_UPLOAD,
        evidence_level=EvidenceLevel.FULL_TEXT, parsed_full_text=parsed, attempted_origins=[FullTextOrigin.USER_UPLOAD],
    )
