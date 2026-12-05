import httpx
import pymupdf
import pytest

from models.schemas import ErrorCode, FullTextOrigin, Paper, PdfCandidate, PdfAcquisitionStatus, ResearchPilotError
from services.config import AppConfig
from services.fulltext import acquire_full_text, ingest_uploaded_pdf
from services.pdf_parser import parse_pdf_bytes, validate_pdf_bytes


def make_pdf() -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 50), "1. Introduction", fontsize=13)
        for i in range(12):
            page.insert_text((40, 70 + 15 * i), "Retrieval cost is measured for each paired query.", fontsize=10)
        page = doc.new_page()
        page.insert_text((40, 50), "2. Limitations", fontsize=13)
        page.insert_text((40, 70), "Evaluation uses a single corpus.", fontsize=10)
        return doc.tobytes()


def test_text_pdf_page_and_section_locations():
    parsed = parse_pdf_bytes(make_pdf(), "oa:W42", FullTextOrigin.USER_UPLOAD, r"C:\anon\source.pdf")
    assert parsed.source_filename == "source.pdf"
    assert [page.page_number for page in parsed.pages] == [1, 2]
    assert [(section.heading, section.page_start, section.page_end) for section in parsed.sections] == [
        ("Introduction", 1, 1), ("Limitations", 2, 2),
    ]
    assert parsed.total_chars == sum(len(page.text) for page in parsed.pages)


def test_scan_and_invalid_uploads_keep_original_evidence():
    with pymupdf.open() as doc:
        for _ in range(5):
            doc.new_page().insert_text((50, 50), "A short footer" * 8, fontsize=6)
        scanned = doc.tobytes()
    paper = Paper(paper_id="oa:W3", title="A paper", abstract="A real abstract.", evidence_level="abstract_only")
    scan = ingest_uploaded_pdf(paper, scanned, "scan.pdf")
    assert scan.status is PdfAcquisitionStatus.SCAN_DETECTED
    assert scan.error.code is ErrorCode.RP_PDF_SCANNED_UNSUPPORTED
    assert scan.evidence_level.value == "abstract_only"
    assert ingest_uploaded_pdf(paper, b"%PDF-1.6\nBroken", "bad.pdf").error.code is ErrorCode.RP_PDF_CORRUPTED_OR_ENCRYPTED


def test_pdf_byte_limit_and_html(mock_http):
    with pytest.raises(ResearchPilotError) as oversized:
        validate_pdf_bytes(b"%PDF-" + bytes(25 * 1024 * 1024))
    assert oversized.value.error.code is ErrorCode.RP_PDF_TOO_LARGE
    mock_http(lambda request: httpx.Response(200, text="<html>Login</html>", headers={"Content-Type": "application/pdf"}))
    paper = Paper(paper_id="oa:W4", title="Paper", pdf_candidates=[
        PdfCandidate(url="https://publisher.example/article.pdf", origin="openalex_oa_pdf")
    ])
    result = acquire_full_text(paper, AppConfig())
    assert result.status is PdfAcquisitionStatus.DOWNLOAD_FAILED
    assert result.error.code is ErrorCode.RP_PDF_INVALID_CONTENT


def test_key_free_redirect_to_signed_pdf_cdn(mock_http):
    requests = []
    pdf = make_pdf()

    def serve(request):
        requests.append(request)
        if request.url.host == "content.openalex.org":
            return httpx.Response(302, headers={"Location": "https://cdn.example/paper.pdf?signature=test"})
        return httpx.Response(200, content=pdf, headers={"Content-Type": "application/pdf"})

    mock_http(serve)
    paper = Paper(paper_id="oa:W4", title="Paper", pdf_candidates=[
        PdfCandidate(url="https://content.openalex.org/works/W4.pdf", origin="openalex_content_api",
                     requires_api_key=True)
    ])
    result = acquire_full_text(paper, AppConfig(openalex_api_key="test-key"))
    assert result.status is PdfAcquisitionStatus.ACQUIRED
    assert requests[0].url.params["api_key"] == "test-key"
    assert "api_key" not in requests[1].url.params
