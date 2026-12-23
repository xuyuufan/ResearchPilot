import pytest
from pydantic import ValidationError
from models.schemas import Paper, IdeaCard
from services.custom_idea_assessment import assess_custom_idea, Review
from services import prior_art
from evaluation.idea_assessment.run_cases import fixture, IDEA, LIMITS, PID
import json
from pathlib import Path


def run(abstract, key=PID):
    return assess_custom_idea(IDEA, LIMITS, {key: Paper(paper_id=key, title="Example", abstract=abstract)},
                              None, generate=fixture)


def test_draft_and_evidence():
    result = run("First sentence. Second sentence.")
    assert result["original"] == IDEA and result["constraints"] == LIMITS
    assert [c["source_sentence"] for c in result["comparisons"]] == ["First sentence."]
    assert result["warnings"] and result["evidence_status"] == "needs_human_review"


@pytest.mark.parametrize("abstract,key", [(None, PID), (" ", PID), ("Evidence.", "oa:W98")])
def test_untraceable(abstract, key):
    result = run(abstract, key)
    assert not result["comparisons"] and result["evidence_status"] == "unknown"


def test_rewrite_rejected():
    with pytest.raises(ValidationError):
        Review(original="New goal", questions=[], suggestions=[], comparisons=[])


def test_empty():
    with pytest.raises(ValueError):
        assess_custom_idea(" ", [], {}, None, generate=fixture)


def test_title_alone(monkeypatch):
    draft = json.loads((Path(__file__).parents[1] / "examples/demo_topic.json").read_text(encoding="utf-8"))["ideas"][0]
    candidate = Paper(paper_id="oa:W99", title="Perfect match", abstract=" ")
    monkeypatch.setattr(prior_art, "search_papers", lambda *args: ([candidate], []))
    result = prior_art.run_prior_art_check(IdeaCard.model_validate(draft), {}, None)
    assert result.overlap_level.value == "unknown" and not result.closest_works
    assert "without abstracts" in result.warnings[0]
