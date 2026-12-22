"""Run from repository root with python -m evaluation.idea_assessment.run_cases."""
import json
from pathlib import Path
import sys

from models.schemas import Paper
from services.custom_idea_assessment import assess_custom_idea
from services.config import AppConfig, load_config

HERE = Path(__file__).parent
IDEA = "Can a confidence threshold reduce retrieval calls while keeping answer F1 stable? Keep the generator and retriever fixed."
LIMITS = ["Keep the generator fixed", "Keep the retriever fixed", "Track answer F1 and retrieval calls"]
PID = "arxiv:2403.14403"


def fixture(system, prompt, schema, **options):
    return schema.model_validate(dict(
        questions=["How much F1 loss would you accept?"],
        suggestions=["Compare a threshold with fixed retrieval on identical questions."],
        comparisons=[
            dict(paper_id=PID, sentence_index=0, comparison="Both select retrieval routes. The draft asks about a threshold."),
            dict(paper_id=PID, sentence_index=99, comparison="Untraceable claim"),
        ]))


def main(live=False):
    data = json.loads((HERE.parents[1] / "examples/demo_topic.json").read_text())
    paper = next(Paper.model_validate(p) for p in data["papers"] if p["paper_id"] == PID)
    a = data["ideas"][0]
    if not live:
        case = dict(mode="cached", idea=a, plan=data["research_plans_by_idea_id"][a["idea_id"]])
        (HERE / "case_a.json").write_text(json.dumps(case, indent=2))
    options = {} if live else {"generate": fixture}
    review = assess_custom_idea(IDEA, LIMITS, {PID: paper}, load_config() if live else AppConfig(), **options)
    output = dict(mode="live" if live else "offline scripted response", evidence="Cached summary, not verbatim paper text", review=review)
    (HERE / ("case_b_live.json" if live else "case_b.json")).write_text(json.dumps(output, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:] == ["--live"])
