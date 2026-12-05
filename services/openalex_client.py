import httpx

from models.schemas import EvidenceLevel, FullTextOrigin, Paper, PaperSource, PdfCandidate
from services.config import AppConfig


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str | None:
    if not isinstance(inverted_index, dict):
        return None
    positions = []
    for token, offsets in inverted_index.items():
        if not isinstance(token, str) or not token.strip() or not isinstance(offsets, list):
            continue
        token = " ".join(token.split())
        positions.extend((pos, token) for pos in offsets if type(pos) is int and pos >= 0)
    positions.sort(key=lambda entry: entry[0])
    return " ".join(token for _, token in positions) or None


def search_openalex(query: str, limit: int, config: AppConfig) -> list[Paper]:
    from services.paper_search import normalize_arxiv_id, normalize_doi

    if limit <= 0:
        return []
    params = {"search": query, "per-page": min(200, limit)}
    if config.openalex_api_key:
        params["api_key"] = config.openalex_api_key
    if config.openalex_email:
        params["mailto"] = config.openalex_email
    with httpx.Client(timeout=12) as client:
        response = client.get("https://api.openalex.org/works", params=params)
        response.raise_for_status()
        works = response.json()["results"]

    papers = []
    for work in works[:limit]:
        title = work.get("display_name") or work.get("title")
        raw_id = work.get("id")
        if not isinstance(title, str) or not title.strip() or not isinstance(raw_id, str):
            continue
        short_id = raw_id.rstrip("/").rsplit("/", 1)[-1]
        if not short_id:
            continue
        external = work.get("ids") or {}
        doi = normalize_doi(work.get("doi") or external.get("doi"))
        primary = work.get("primary_location") or {}
        locations = [work.get("best_oa_location") or {}]
        locations.extend(location for location in work.get("locations") or [] if location.get("is_oa"))
        arxiv_id = normalize_arxiv_id(external.get("arxiv"))
        if not arxiv_id and doi and doi.startswith("10.48550/arxiv."):
            arxiv_id = normalize_arxiv_id(doi.removeprefix("10.48550/arxiv."))
        if not arxiv_id:
            for location in [primary, *locations]:
                arxiv_id = normalize_arxiv_id(location.get("landing_page_url") or location.get("pdf_url"))
                if arxiv_id:
                    break
        pdfs = [PdfCandidate(url=location["pdf_url"], origin=FullTextOrigin.OPENALEX_OA_PDF)
                for location in locations if location.get("pdf_url")]
        content_url = work.get("content_url")
        if content_url:
            pdfs.append(PdfCandidate(url=content_url, origin=FullTextOrigin.OPENALEX_CONTENT_API,
                                     requires_api_key=True))
        abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
        authors = [name for authorship in work.get("authorships") or []
                   if (name := (authorship.get("author") or {}).get("display_name"))]
        papers.append(Paper(
            paper_id=f"arxiv:{arxiv_id}" if arxiv_id else f"doi:{doi}" if doi else f"oa:{short_id}",
            title=" ".join(title.split()), authors=authors, year=work.get("publication_year"),
            venue=(primary.get("source") or {}).get("display_name"), abstract=abstract,
            citation_count=work.get("cited_by_count") or 0, doi=doi, arxiv_id=arxiv_id,
            openalex_id=short_id, paper_url=primary.get("landing_page_url") or raw_id,
            is_open_access=bool((work.get("open_access") or {}).get("is_oa") or pdfs or arxiv_id),
            pdf_url=pdfs[0].url if pdfs else None, pdf_candidates=pdfs, sources=[PaperSource.OPENALEX],
            evidence_level=EvidenceLevel.ABSTRACT_ONLY if abstract else EvidenceLevel.METADATA_ONLY,
        ))
    return papers
