"""Review a draft without giving the model write access to the student's text."""
import json
import re

from pydantic import BaseModel, ConfigDict, Field

from services.llm_client import _SYSTEM, call_llm_json, render_prompt


class Comparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: str
    sentence_index: int = Field(strict=True, ge=0)
    comparison: str = Field(min_length=1)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questions: list[str]
    suggestions: list[str]
    feasibility: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    comparisons: list[Comparison]


def assess_custom_idea(original, constraints, papers, config, *, generate=call_llm_json):
    """papers maps IDs to Paper objects. The caller chooses which papers may be shared."""
    if not isinstance(original, str) or not original.strip():
        raise ValueError("Provide a research idea.")
    if not isinstance(constraints, list) or any(
        not isinstance(c, str) or not c.strip() for c in constraints
    ):
        raise ValueError("Provide a list of explicit constraints.")
    evidence = {}
    for pid, paper in papers.items():
        if pid != paper.paper_id:
            raise ValueError("Paper ID mismatch")
        if paper.abstract and paper.abstract.strip():
            evidence[pid] = dict(enumerate(re.split(r"(?<=[.!?])\s+", paper.abstract.strip())))
    data = dict(original=original, constraints=constraints, evidence=evidence)
    prompt = render_prompt("custom_idea_assessment", input_json=json.dumps(data, ensure_ascii=False))
    review = generate(_SYSTEM, prompt, Review, thinking=True, config=config)
    links, warnings = [], []
    for item in review.comparisons:
        sentence = evidence.get(item.paper_id, {}).get(item.sentence_index)
        if not sentence:
            warnings.append("Dropped a reference outside the supplied evidence.")
            continue
        links.append(dict(**item.model_dump(), source_sentence=sentence))
    if not links:
        warnings.append("Insufficient evidence for a comparison.")
    return dict(original=original, constraints=list(constraints), questions=review.questions,
                suggestions=review.suggestions, feasibility=review.feasibility, risks=review.risks,
                comparisons=links, warnings=warnings,
                evidence_status="needs_human_review" if links else "unknown")
