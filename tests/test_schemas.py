import json
from enum import Enum
from inspect import isclass
from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from models import schemas as s
from services import prior_art, workflow_engine as engine
from services.exporter import export_research_plan_markdown, export_session_json

ROOT = Path(__file__).resolve().parents[1]


def test_frozen_model_and_enum_inventory():
    definitions = [value for value in vars(s).values() if isclass(value) and value.__module__ == s.__name__]
    models = [cls for cls in definitions if issubclass(cls, BaseModel)]
    enums = [cls for cls in definitions if issubclass(cls, Enum)]
    assert len(models) == 27 and len(enums) == 13
    for model in models:
        assert model.model_config["extra"] == "forbid"
        with pytest.raises(ValidationError) as trapped:
            model.model_validate({"unexpected_field": True})
        assert any(error["type"] == "extra_forbidden" for error in trapped.value.errors())
    for enum in enums:
        assert all(enum(value.value) is value for value in enum)
    assert [stage.value for stage in s.WorkflowStage] == [1, 2, 3, 4, 5]
    error = s.ResearchPilotError(s.ServiceError(code=s.ErrorCode.RP_CACHE_LOAD_FAILED, message="Failure"))
    assert str(error) == "[RP_CACHE_LOAD_FAILED] Failure"


def test_minimal_roundtrip_and_schema_constraints():
    bundle = s.SessionBundle(run_mode="cached_demo", topic="RAG", exported_at="2026-12-05T00:00:00Z")
    assert s.SessionBundle.model_validate_json(export_session_json(bundle)) == bundle
    with pytest.raises(ValidationError):
        s.Paper(paper_id="unknown", title="Example")
    with pytest.raises(ValidationError):
        s.Paper(paper_id="oa:W12", title="Example", relevance_score=1.1)
    with pytest.raises(ValidationError):
        s.ParsedPage(page_number=0, text="", char_count=0)
    with pytest.raises(ValidationError):
        s.SessionBundle(run_mode="live", topic="RAG", exported_at="2026-12-05")


def test_cached_demo_golden_path(monkeypatch, tmp_path):
    direct = s.SessionBundle.model_validate_json((ROOT / "examples/demo_topic.json").read_bytes())
    monkeypatch.chdir(tmp_path)
    demo = engine.load_cached_demo()
    assert direct == demo
    assert demo.topic == "Retrieval-Augmented Generation" and demo.run_mode is s.RunMode.CACHED_DEMO
    assert 18 <= len(demo.papers) <= 24
    assert all(paper.authors and paper.year and paper.abstract and paper.paper_url for paper in demo.papers)
    assert len(demo.landscape.directions) == 4
    chosen = next(direction for direction in demo.landscape.directions
                  if direction.direction_id == demo.selected_direction_id)
    assert chosen.name == "Adaptive Retrieval"
    assert len(demo.key_paper_ids) == 4
    assert sorted(result.status.value for result in demo.fulltext_results.values()) == [
        "acquired", "acquired", "acquired", "unavailable",
    ]
    assert demo.direction_synthesis.reading_mode is s.ReadingMode.MIXED_FULLTEXT_AND_ABSTRACT
    assert len(demo.ideas) == 4
    assert {idea.dimension for idea in demo.ideas} == set(list(s.InnovationDimension)[:4])
    assert set(demo.research_plans_by_idea_id) == {idea.idea_id for idea in demo.ideas}
    for idea in demo.ideas:
        assert idea.prior_art.novelty_confidence_note == s.NOVELTY_DISCLAIMER
        assert idea.prior_art.closest_works and idea.prior_art.closest_works[0].paper_url
        assert "## Smoke test" in export_research_plan_markdown(demo, idea.idea_id)
    assert s.SessionBundle.model_validate_json(export_session_json(demo)) == demo


@pytest.mark.parametrize(("name", "model"), [
    ("query_normalize", engine._QueryRaw), ("landscape", engine._LandscapeRaw),
    ("paper_analysis", engine._AnalysisRaw), ("direction_synthesis", engine._SynthesisRaw),
    ("idea_generation", engine._PortfolioRaw), ("prior_art", prior_art._PriorArtRaw),
    ("research_plan", engine._PlanRaw),
])
def test_prompt_examples_validate_as_raw_dtos(name, model):
    template = (ROOT / "prompts" / f"{name}.txt").read_text(encoding="utf-8")
    assert "json" in template
    example = json.loads(template.split("Example json output\n", 1)[1])
    model.model_validate(example)
