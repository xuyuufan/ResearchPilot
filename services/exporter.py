from models.schemas import FullTextOrigin, SessionBundle

_PRIVATE_CLAIM = "Upload-derived evidence text omitted from the export."


def _upload_ids(bundle: SessionBundle) -> set[str]:
    return {pid for pid, result in bundle.fulltext_results.items() if result.origin is FullTextOrigin.USER_UPLOAD}


def export_session_json(bundle: SessionBundle) -> str:
    document = bundle.model_dump(mode="json")
    uploads = _upload_ids(bundle)
    for pid in uploads:
        parsed = document["fulltext_results"][pid]["parsed_full_text"]
        parsed.update(source_filename=None, pages=[], full_markdown="")
        for section in parsed["sections"]:
            section.update(text="", char_count=0)

    synthesis = document["direction_synthesis"]
    reference_lists = [item["supporting_evidence"] for item in document["ideas"]]
    reference_lists.extend(plan["supporting_evidence"] for plan in document["research_plans_by_idea_id"].values())
    if synthesis:
        reference_lists.append(synthesis["evidence_refs"])
        reference_lists.extend(analysis["evidence_refs"] for analysis in synthesis["paper_analyses"])
    for refs in reference_lists:
        for ref in refs:
            if ref["paper_id"] in uploads:
                ref["quote_or_claim"] = _PRIVATE_CLAIM
    return SessionBundle.model_validate(document).model_dump_json(indent=2)


def export_research_plan_markdown(bundle: SessionBundle, idea_id: str) -> str:
    plan = bundle.research_plans_by_idea_id[idea_id]
    idea = next((item for item in bundle.ideas if item.idea_id == idea_id), None)
    lines = [
        f"# {plan.idea_title}", "", "Suggested plan. No experiments have been run.",
        "", "## Idea source", "", "User-defined" if idea and idea.source == "user_defined" else "AI-generated",
        "", "## Research question", "", plan.research_question, "",
    ]
    if idea and idea.source == "user_defined" and idea.original_idea["constraints"]:
        lines.extend(["## Original constraints", "", idea.original_idea["constraints"], ""])
    if idea and idea.source == "user_defined" and idea.prior_art:
        check = idea.prior_art
        lines.extend(["## Prior-art comparison", "", f"Overlap: {check.overlap_level.value}",
                      check.novelty_confidence_note, "", check.novelty_risk_rationale,
                      check.remaining_difference, ""])
        for work in check.closest_works:
            lines.append(f"- {work.title} ({work.paper_id}) — {work.overlap_summary} / {work.key_difference}")
        lines.extend(f"- {warning}" for warning in check.warnings)
        lines.append("")
    lines.extend(["## Hypothesis", "", plan.hypothesis, "", "## Recommended baselines", ""])
    for baseline in plan.recommended_baselines:
        reference = f" ({baseline.paper_id})" if baseline.paper_id else ""
        lines.append(f"- **{baseline.name}**{reference} — {baseline.rationale}")
    lines.extend(["", "## Datasets", ""])
    lines.extend(f"- **{item.name}** ({item.task_or_domain}) — {item.reason}" for item in plan.datasets)
    lines.extend(["", "## Metrics", ""])
    for metric in plan.metrics:
        direction = "higher is better" if metric.higher_is_better else "lower is better"
        lines.append(f"- **{metric.name}** ({direction}) — {metric.target_property}")
    lines.extend(["", "## Comparison experiment", "", plan.comparison_experiment, "", "## Ablations", ""])
    lines.extend(f"- **{item.variant_name}** ({item.component_modified}) — {item.expected_effect}"
                 for item in plan.ablations)
    smoke = plan.smoke_test
    lines.extend([
        "", "## Smoke test", "", smoke.objective, "", f"- **Data slice** — {smoke.minimal_dataset_slice}",
        f"- **Estimated runtime** — {smoke.estimated_runtime}", f"- **Success signal** — {smoke.success_signal}",
        f"- **Failure signal** — {smoke.failure_signal}", "",
    ])
    lines.extend(f"{i}. {step}" for i, step in enumerate(smoke.steps, start=1))
    lines.extend(["", "## Failure signals", ""])
    lines.extend(f"- {signal}" for signal in plan.failure_signals)
    lines.extend(["", "## Estimated difficulty", "",
                  f"**{plan.estimated_difficulty.value.capitalize()}** — {plan.difficulty_rationale}",
                  "", "## Code availability", "", plan.code_availability.display_message])
    if plan.code_availability.verified_repos:
        lines.append("")
        lines.extend(f"- [{repo.repo_name}]({repo.url})" for repo in plan.code_availability.verified_repos)
    if plan.supporting_evidence:
        uploads = _upload_ids(bundle)
        lines.extend(["", "## Supporting evidence", ""])
        for evidence in plan.supporting_evidence:
            details = [evidence.paper_id, evidence.evidence_level.value.replace("_", " ")]
            if evidence.section:
                details.append(evidence.section)
            if evidence.page_numbers:
                details.append("pages " + ", ".join(map(str, evidence.page_numbers)))
            claim = _PRIVATE_CLAIM if evidence.paper_id in uploads else evidence.quote_or_claim
            lines.append(f"- **{evidence.paper_title}** ({', '.join(details)}) — {claim}")
    if plan.warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in plan.warnings)
    return "\n".join(lines) + "\n"
