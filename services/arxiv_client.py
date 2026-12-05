from threading import Lock
from time import monotonic, sleep
from xml.etree import ElementTree

import httpx

from models.schemas import EvidenceLevel, FullTextOrigin, Paper, PaperSource, PdfCandidate
from services.config import AppConfig

_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
_REQUEST_LOCK = Lock()
_last_request_start: float | None = None


def _wait_for_slot() -> None:
    global _last_request_start
    if _last_request_start is not None:
        delay = 3.0 - (monotonic() - _last_request_start)
        if delay > 0:
            sleep(delay)
    _last_request_start = monotonic()


def search_arxiv(query: str, limit: int, config: AppConfig) -> list[Paper]:
    from services.paper_search import normalize_arxiv_id, normalize_doi

    if limit <= 0:
        return []
    headers = {"User-Agent": "ResearchPilot/1.0 literature explorer"}
    if config.openalex_email:
        headers["User-Agent"] += f" ({config.openalex_email})"
    plain_query = " ".join(query.replace('"', " ").split())
    with _REQUEST_LOCK:
        _wait_for_slot()
        with httpx.Client(timeout=12, headers=headers) as client:
            response = client.get("https://export.arxiv.org/api/query", params={
                "search_query": f'all:"{plain_query}"', "start": 0, "max_results": limit,
            })
            response.raise_for_status()
            root = ElementTree.fromstring(response.content)

    papers = []
    for entry in root.findall("atom:entry", _NS)[:limit]:
        raw_id = entry.findtext("atom:id", namespaces=_NS) or ""
        arxiv_id = normalize_arxiv_id(raw_id)
        title = " ".join(entry.findtext("atom:title", default="", namespaces=_NS).split())
        if not arxiv_id or not title:
            continue
        abstract = " ".join(entry.findtext("atom:summary", default="", namespaces=_NS).split()) or None
        published = entry.findtext("atom:published", default="", namespaces=_NS)[:4]
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
        papers.append(Paper(
            paper_id=f"arxiv:{arxiv_id}", title=title, arxiv_id=arxiv_id,
            authors=[name.strip() for author in entry.findall("atom:author", _NS)
                     if (name := author.findtext("atom:name", namespaces=_NS)) and name.strip()],
            year=int(published) if published.isdigit() else None, venue="arXiv", abstract=abstract,
            doi=normalize_doi(entry.findtext("arxiv:doi", namespaces=_NS)),
            paper_url=f"https://arxiv.org/abs/{arxiv_id}", is_open_access=True,
            pdf_url=pdf_url, pdf_candidates=[PdfCandidate(url=pdf_url, origin=FullTextOrigin.ARXIV_PDF)],
            sources=[PaperSource.ARXIV],
            evidence_level=EvidenceLevel.ABSTRACT_ONLY if abstract else EvidenceLevel.METADATA_ONLY,
        ))
    return papers
