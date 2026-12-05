import re
from dataclasses import dataclass
from pathlib import PureWindowsPath

import pymupdf

from models.schemas import (
    MAX_PDF_BYTES, MAX_SINGLE_PAPER_CHARS, SCANNED_PDF_ERROR_MESSAGE, SCANNED_PDF_MIN_AVG_CHARS_PER_PAGE,
    SCANNED_PDF_MIN_TOTAL_CHARS, ErrorCode, FullTextOrigin, PaperSection, ParsedFullText,
    ParsedPage, ResearchPilotError, ServiceError,
)

MAX_EXTRACTED_CHARS = 2_000_000
MAX_PDF_PAGES = 500
_CORRUPTED = "Could not read this PDF (corrupted or password-protected). Please upload an unlocked text PDF."
_TEXT_FLAGS = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
_HEADING = re.compile(
    r"(?:(?:\d+(?:\.\d+)*\.?|[IVX]+\.)\s+)?"
    r"(Abstract|Introduction|Background|Related Work|(?:Materials and )?Methods?|Methodology|"
    r"Approach|Our (?:Approach|Method)|Experimental (?:Setup|Results)|Experiments?|Evaluation|Results|"
    r"Results and Discussion|Discussion|Limitations(?: and Future Work)?|"
    r"Conclusions?(?: and Future Work)?|References|Bibliography|Appendix(?:\s+[\w][\w .:/-]{0,62})?)",
    re.I,
)


@dataclass(frozen=True)
class _Line:
    text: str
    left: float
    top: float
    right: float


def _ordered_text(page: pymupdf.Page) -> str:
    lines = []
    for block in page.get_text("dict", flags=_TEXT_FLAGS)["blocks"]:
        for line in block.get("lines", []):
            content = "".join(span["text"] for span in line["spans"]).strip()
            if content:
                left, top, right, _ = line["bbox"]
                lines.append(_Line(content, left, top, right))
    lines.sort(key=lambda line: (line.top, line.left))
    middle = (page.rect.x0 + page.rect.x1) / 2
    left = [line for line in lines if line.left < middle - 20 and line.right <= middle + 8]
    right = [line for line in lines if line.left >= middle - 20]
    if (len(left) < 2 or len(right) < 2
            or min(left[-1].top, right[-1].top) - max(left[0].top, right[0].top) < 12):
        return "\n".join(line.text for line in lines)
    spanning = [line for line in lines if line.left < middle - 20 and line.right > middle + 8]
    ordered = []
    start = float("-inf")
    for delimiter in spanning:
        ordered.extend(line.text for column in (left, right) for line in column if start <= line.top < delimiter.top)
        ordered.append(delimiter.text)
        start = delimiter.top
    ordered.extend(line.text for column in (left, right) for line in column if line.top >= start)
    return "\n".join(ordered)


def validate_pdf_bytes(pdf_bytes: bytes) -> None:
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise ResearchPilotError(ServiceError(
            code=ErrorCode.RP_PDF_TOO_LARGE,
            message="PDF exceeds the 25 MB MVP limit. Proceeding with abstract-level evidence.",
        ))
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ResearchPilotError(ServiceError(
            code=ErrorCode.RP_PDF_INVALID_CONTENT,
            message="Automatic download returned non-PDF content. Please upload the PDF manually.",
        ))


def _sections(pages: list[ParsedPage], paper_id: str) -> list[PaperSection]:
    sections = []
    heading = "Body"
    parts = []
    page_start = last_page = 1
    bibliography = False

    def save() -> None:
        if parts:
            text = "\n".join(parts)
            sections.append(PaperSection(
                section_id=f"{paper_id}::sec_{len(sections) + 1}", paper_id=paper_id,
                heading=heading, page_start=page_start, page_end=last_page, text=text, char_count=len(text),
            ))

    for page in pages:
        for line in page.text.splitlines():
            line = line.strip()
            if not line:
                continue
            match = _HEADING.fullmatch(" ".join(line.rstrip(":").split()))
            if match:
                name = match[1]
                if bibliography and not name.casefold().startswith("appendix"):
                    continue
                save()
                parts.clear()
                heading = name if name.casefold().startswith("appendix") else name.title()
                bibliography = name.casefold() in {"references", "bibliography"}
            elif not bibliography:
                if not parts:
                    page_start = page.page_number
                parts.append(line)
                last_page = page.page_number
    save()
    return sections


def parse_pdf_bytes(
    pdf_bytes: bytes,
    paper_id: str,
    origin: FullTextOrigin,
    filename: str | None = None,
) -> ParsedFullText:
    validate_pdf_bytes(pdf_bytes)
    pages = []
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            if document.needs_pass or not document.is_pdf:
                raise ValueError(_CORRUPTED)
            if document.page_count > MAX_PDF_PAGES:
                raise ResearchPilotError(ServiceError(
                    code=ErrorCode.RP_PDF_TOO_LARGE, message="PDF exceeds the 500-page extraction limit.",
                ))
            total = 0
            for number, page in enumerate(document, start=1):
                text = _ordered_text(page)
                total += len(text)
                if total > MAX_EXTRACTED_CHARS:
                    raise ResearchPilotError(ServiceError(
                        code=ErrorCode.RP_PDF_TOO_LARGE, message="PDF exceeds the decoded text extraction limit.",
                    ))
                pages.append(ParsedPage(page_number=number, text=text, char_count=len(text)))
    except (RuntimeError, ValueError, OSError) as exc:
        raise ResearchPilotError(ServiceError(code=ErrorCode.RP_PDF_CORRUPTED_OR_ENCRYPTED,
                                             message=_CORRUPTED)) from exc
    average = total / len(pages) if pages else 0
    if not pages or total < SCANNED_PDF_MIN_TOTAL_CHARS or (
        len(pages) >= 3 and average < SCANNED_PDF_MIN_AVG_CHARS_PER_PAGE
    ):
        raise ResearchPilotError(ServiceError(code=ErrorCode.RP_PDF_SCANNED_UNSUPPORTED,
                                             message=SCANNED_PDF_ERROR_MESSAGE))
    sections = _sections(pages, paper_id)
    if not sections:
        raise ResearchPilotError(ServiceError(
            code=ErrorCode.RP_PDF_INVALID_CONTENT,
            message="This PDF has no analyzable paper body. Please upload the full article.",
        ))
    markdown = "\n\n".join(f"## {section.heading}\n{section.text}" for section in sections)
    return ParsedFullText(
        paper_id=paper_id, origin=origin, source_filename=PureWindowsPath(filename).name if filename else None,
        page_count=len(pages), truncated_for_llm=len(markdown) > MAX_SINGLE_PAPER_CHARS,
        total_chars=total, avg_chars_per_page=average, pages=pages, sections=sections, full_markdown=markdown,
    )
