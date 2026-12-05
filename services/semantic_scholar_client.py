import httpx

from models.schemas import EvidenceLevel, FullTextOrigin, Paper, PaperSource, PdfCandidate
from services.config import AppConfig


def search_semantic_scholar(query: str, limit: int, config: AppConfig) -> list[Paper]:
    from services.paper_search import normalize_arxiv_id, normalize_doi

    if not config.semantic_scholar_api_key or limit <= 0:
        return []
    with httpx.Client(timeout=12, headers={"x-api-key": config.semantic_scholar_api_key}) as client:
        response = client.get("https://api.semanticscholar.org/graph/v1/paper/search", params={
            "query": query, "limit": min(limit, 100),
            "fields": "title,abstract,authors,year,venue,citationCount,externalIds,url,isOpenAccess,openAccessPdf",
        })
        response.raise_for_status()
        works = response.json()["data"]
    papers = []
    for work in works[:limit]:
        title, s2_id = work.get("title"), work.get("paperId")
        if not title or not s2_id:
            continue
        external = work.get("externalIds") or {}
        arxiv_id = normalize_arxiv_id(external.get("ArXiv"))
        doi = normalize_doi(external.get("DOI"))
        abstract = " ".join((work.get("abstract") or "").split()) or None
        pdf_url = (work.get("openAccessPdf") or {}).get("url") or None
        papers.append(Paper(
            paper_id=f"arxiv:{arxiv_id}" if arxiv_id else f"doi:{doi}" if doi else f"s2:{s2_id}",
            title=" ".join(title.split()), authors=[author["name"] for author in work.get("authors") or []
                                                    if author.get("name")],
            year=work.get("year"), venue=work.get("venue"), abstract=abstract,
            citation_count=work.get("citationCount") or 0, doi=doi, arxiv_id=arxiv_id, s2_id=s2_id,
            paper_url=work.get("url"), is_open_access=bool(work.get("isOpenAccess") or pdf_url or arxiv_id),
            pdf_url=pdf_url, pdf_candidates=[PdfCandidate(url=pdf_url, origin=FullTextOrigin.S2_OA_PDF)]
            if pdf_url else [], sources=[PaperSource.SEMANTIC_SCHOLAR],
            evidence_level=EvidenceLevel.ABSTRACT_ONLY if abstract else EvidenceLevel.METADATA_ONLY,
        ))
    return papers
