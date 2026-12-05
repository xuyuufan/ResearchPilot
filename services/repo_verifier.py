import re

import httpx

from models.schemas import CodeAvailability, CodeAvailabilityStatus, FullTextAcquisitionResult, Paper, VerifiedRepo
from services.config import AppConfig

_REPO = re.compile(
    r"(?<![\w./@-])(?:https?://)?(?:www\.)?github\.com/([a-z0-9][a-z0-9-]{0,38})/([\w.-]{1,100})(?![\w.-])",
    re.I | re.ASCII,
)


def verify_repositories(
    papers: list[Paper],
    fulltexts: dict[str, FullTextAcquisitionResult],
    config: AppConfig,
) -> CodeAvailability:
    candidates = {}
    for paper in papers:
        result = fulltexts.get(paper.paper_id)
        parsed = result.parsed_full_text if result and result.paper_id == paper.paper_id else None
        text = f"{paper.abstract or ''}\n{parsed.full_markdown if parsed else ''}"
        for owner, name in _REPO.findall(text):
            name = name.rstrip(".").removesuffix(".git")
            if name and name not in {".", ".."}:
                candidates.setdefault(f"{owner}/{name}".lower(), paper.paper_id)

    if not candidates:
        return CodeAvailability()
    headers = {"Accept": "application/vnd.github+json"}
    if config.github_token:
        headers["Authorization"] = f"Bearer {config.github_token}"
    verified = []
    with httpx.Client(timeout=8, follow_redirects=False, headers=headers) as client:
        for name, pid in list(candidates.items())[:10]:
            url = f"https://github.com/{name}"
            try:
                response = client.get(f"https://api.github.com/repos/{name}")
                if response.status_code != 200:
                    continue
                payload = response.json()
                if (not isinstance(payload, dict) or str(payload.get("full_name")).casefold() != name
                        or str(payload.get("html_url")).casefold() != url or payload.get("private") is not False
                        or type(payload.get("id")) is not int or payload["id"] <= 0):
                    continue
                stars = payload.get("stargazers_count")
                repo = VerifiedRepo(repo_name=name, url=url, stars=stars if type(stars) is int and stars >= 0 else None,
                                    matched_paper_id=pid, verification_method="github_api_verified")
            except (httpx.HTTPError, ValueError, TypeError):
                continue
            verified.append(repo)
    if not verified:
        return CodeAvailability()
    return CodeAvailability(status=CodeAvailabilityStatus.VERIFIED, display_message="Verified repositories found",
                            verified_repos=verified)
