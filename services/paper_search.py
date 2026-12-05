import re
import unicodedata
from urllib.parse import unquote
from xml.etree.ElementTree import ParseError

import httpx

from models.schemas import (
    ErrorCode, EvidenceLevel, FullTextOrigin, Paper, PdfCandidate, ResearchPilotError, ServiceError,
)
from services.arxiv_client import search_arxiv
from services.config import AppConfig
from services.openalex_client import search_openalex
from services.semantic_scholar_client import search_semantic_scholar

PDF_ORIGIN_ORDER = (
    FullTextOrigin.ARXIV_PDF, FullTextOrigin.OPENALEX_OA_PDF,
    FullTextOrigin.S2_OA_PDF, FullTextOrigin.OPENALEX_CONTENT_API,
)


def normalize_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    value = unquote(doi.strip()).casefold()
    value = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", value).strip()
    return value if re.fullmatch(r"10\.\d{4,9}/\S+", value) else None


def normalize_arxiv_id(arxiv_id: str | None) -> str | None:
    if not arxiv_id:
        return None
    value = re.sub(r"^(?:arxiv:\s*|https?://(?:www\.|export\.)?arxiv\.org/(?:abs|pdf|html)/)",
                   "", unquote(arxiv_id.strip()), flags=re.IGNORECASE)
    value = re.sub(r"(v\d+)?(?:\.pdf)?$", "", value.split("?", 1)[0].split("#", 1)[0],
                   flags=re.IGNORECASE)
    return value.casefold() if re.fullmatch(r"(?:\d{4}\.\d{4,5}|[a-zA-Z.-]+/\d{7})", value) else None


def _normalized_title(title: str) -> str:
    value = unicodedata.normalize("NFKC", title).casefold()
    return " ".join("".join(c if c.isalnum() else " " for c in value).split())


def _identifiers(paper: Paper) -> dict[str, str]:
    prefix, _, suffix = paper.paper_id.partition(":")
    doi = normalize_doi(paper.doi or (suffix if prefix == "doi" else None))
    arxiv = normalize_arxiv_id(paper.arxiv_id or (suffix if prefix == "arxiv" else None))
    if not arxiv and doi and doi.startswith("10.48550/arxiv."):
        arxiv = normalize_arxiv_id(doi.removeprefix("10.48550/arxiv."))
    oa = paper.openalex_id or (suffix if prefix == "oa" else None)
    s2 = paper.s2_id or (suffix if prefix == "s2" else None)
    return {key: value for key, value in {
        "arxiv": arxiv, "doi": doi, "oa": oa.rstrip("/").rsplit("/", 1)[-1].upper() if oa else None,
        "s2": s2.lower() if s2 else None,
    }.items() if value}


def _match_quality(left: Paper, right: Paper) -> int:
    if left.paper_id == right.paper_id:
        return 2
    a, b = _identifiers(left), _identifiers(right)
    if a.items() & b.items():
        return 2
    if any(key in a and key in b and a[key] != b[key] for key in ("arxiv", "doi")):
        return 0
    title = _normalized_title(left.title)
    if not title or title != _normalized_title(right.title):
        return 0
    if left.year is not None and right.year is not None and abs(left.year - right.year) <= 1:
        return 1
    return 0


def _same_paper(left: Paper, right: Paper) -> bool:
    return _match_quality(left, right) > 0


def _merge_group(group: list[Paper]) -> Paper:
    first = group[0]
    identities = [_identifiers(p) for p in group]
    doi = next((ids["doi"] for ids in identities if "doi" in ids), None)
    arxiv_id = next((ids["arxiv"] for ids in identities if "arxiv" in ids), None)
    openalex_id = next((ids["oa"] for ids in identities if "oa" in ids), None)
    s2_id = next((ids["s2"] for ids in identities if "s2" in ids), None)
    title = first.title
    authors = max((p.authors for p in group), key=len)
    abstract = max((" ".join(p.abstract.split()) for p in group if p.abstract and p.abstract.strip()),
                   key=len, default=None)
    candidates = [candidate for paper in group for candidate in paper.pdf_candidates]
    if arxiv_id:
        canonical_pdf = PdfCandidate(url=f"https://arxiv.org/pdf/{arxiv_id}.pdf", origin=FullTextOrigin.ARXIV_PDF)
        candidates = [canonical_pdf, *(candidate for candidate in candidates
                                       if candidate.origin is not FullTextOrigin.ARXIV_PDF)]
    candidates = sorted((p for p in candidates if p.origin in PDF_ORIGIN_ORDER),
                        key=lambda candidate: PDF_ORIGIN_ORDER.index(candidate.origin))
    by_url = {}
    for candidate in candidates:
        by_url.setdefault((candidate.url, candidate.requires_api_key), candidate)
    candidates = list(by_url.values())
    canonical = (f"arxiv:{arxiv_id}" if arxiv_id else f"doi:{doi}" if doi else
                 f"oa:{openalex_id}" if openalex_id else f"s2:{s2_id}" if s2_id else first.paper_id)
    return first.model_copy(update={
        "paper_id": canonical, "title": title, "authors": authors, "abstract": abstract,
        "year": next((p.year for p in group if p.year is not None), None),
        "venue": next((p.venue for p in group if p.venue), None),
        "paper_url": next((p.paper_url for p in group if p.paper_url), None),
        "citation_count": max(p.citation_count for p in group),
        "sources": list(dict.fromkeys(source for p in group for source in p.sources)),
        "doi": doi, "arxiv_id": arxiv_id, "openalex_id": openalex_id, "s2_id": s2_id,
        "is_open_access": any(p.is_open_access for p in group) or bool(arxiv_id),
        "pdf_candidates": candidates,
        "pdf_url": candidates[0].url if candidates else next((p.pdf_url for p in group if p.pdf_url), None),
        "evidence_level": EvidenceLevel.ABSTRACT_ONLY if abstract else EvidenceLevel.METADATA_ONLY,
    })


def deduplicate_papers(papers: list[Paper]) -> list[Paper]:
    # Build connected components on exact IDs before attempting weaker title matches.
    groups: list[list[int]] = []
    for index, paper in enumerate(papers):
        matched = [group for group in groups
                   if any(_match_quality(paper, papers[i]) == 2 for i in group)]
        if not matched:
            groups.append([index])
            continue
        groups = [group for group in groups if group not in matched]
        groups.append(sorted([index, *(member for group in matched for member in group)]))

    merged: list[list[int]] = []
    # Prefer strong identities so an ambiguous title-only record cannot bridge them.
    groups.sort(key=lambda group: (
        not any(_identifiers(papers[i]).keys() & {"arxiv", "doi"} for i in group), group[0],
    ))
    for group in groups:
        compatible = [other for other in merged if all(
            _match_quality(papers[i], papers[j]) == 1 for i in group for j in other
        )]
        if len(compatible) == 1:
            compatible[0].extend(group)
        else:
            merged.append(group)
        # A weak match to multiple distinct works cannot establish its identity.
    return [_merge_group([papers[i] for i in sorted(group)]) for group in sorted(merged, key=min)]


def search_papers(queries: list[str], limit: int, config: AppConfig) -> tuple[list[Paper], list[str]]:
    if limit <= 0:
        raise ValueError("Search limit must be positive")
    sources = {"OpenAlex": search_openalex, "arXiv": search_arxiv}
    if config.semantic_scholar_api_key:
        sources["Semantic Scholar"] = search_semantic_scholar
    warnings = []
    success = False
    rate_limited = False
    found = []
    for query in dict.fromkeys(" ".join(q.split()) for q in queries if q.strip()):
        by_source = []
        for name, search in sources.items():
            try:
                by_source.append(search(query, limit, config))
                success = True
            except httpx.HTTPStatusError as error:
                status = error.response.status_code
                rate_limited |= status == 429
                warnings.append(f"{name} search failed (HTTP {status}).")
            except (httpx.RequestError, ValueError, TypeError, KeyError, ParseError):
                warnings.append(f"{name} search failed (unreachable or invalid response).")
        for start in range(0, limit, 2):
            for results in by_source:
                found.extend(results[start:start + 2])
    if found:
        return deduplicate_papers(found)[:limit], list(dict.fromkeys(warnings))
    if success or not warnings:
        code = ErrorCode.RP_SEARCH_EMPTY_RESULT
        message = "No matching CS/AI/ML papers found. Try broadening your topic keywords."
    else:
        code = ErrorCode.RP_SEARCH_ALL_SOURCES_FAILED
        message = "Unable to reach literature APIs. Check your network or try Cached Demo Mode."
    raise ResearchPilotError(ServiceError(code=code, message=message, retryable=True,
                                         details={"rate_limited": rate_limited, "warnings": " ".join(warnings)}))
