## C / Evidence and intent review
Base 015b96b. From the repository root with project requirements installed:

    python -m pytest -q
    python -m evaluation.idea_assessment.run_cases

A extracts the cached card and plan. B is a constructed draft and scripted response. Sentence positions refer to cached summary text. The CSV paraphrases the published abstracts separately. Do not treat cached text as verbatim quotes. Check each URL and record a human verdict separately. No performance estimates or student observations were collected.

Case B live: case_b_live.json is the recorded deepseek-flash module response for the constructed draft. Four questions, three suggestions, two traceable comparisons to one cached summary (indices 0 and 2). The scripted case_b.json is only a negative-control fixture. Neither case is a user study or a browser session. See evidence_audit.csv for the full-paper check.
To reproduce with your own provider configuration set LLM_API_KEY and LLM_MODEL locally and run python -m evaluation.idea_assessment.run_cases --live in a separate copy. This replaces the live output. Keep the original record. New generations can differ.

Backend handoff: call services.custom_idea_assessment.assess_custom_idea(original, constraints, papers, config) with raw student text, list[str], a permitted dict[str, Paper], and request-scoped AppConfig. Limit papers to the selected evidence. Render questions and suggestions separately. Keep revisions opt-in. The return value is feedback, not an IdeaCard or a plan. The main branch needs B's session/ID integration and A's display before a UI test. Never reuse a cached plan for a new draft.
