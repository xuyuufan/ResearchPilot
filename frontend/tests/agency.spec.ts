import { test, expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import example from "../../evaluation/idea_assessment/case_b_live.json" with { type: "json" };
import demo from "../../examples/demo_topic.json" with { type: "json" };

const draft = {
  title: "My retrieval budget",
  description: " Can we reduce calls?\nKeep F1 stable. ",
  constraints: "One GPU",
};

async function open(page: Page, { live = false, uploads = false, before = false, home = false } = {}) {
  const calls: { path: string; body: Record<string, unknown> }[] = [];
  let snapshot: any = {
    ...demo, session_id: "test", run_mode: live ? "live" : "cached_demo",
    current_stage: home ? 1 : 4, cached_evidence_matches: true,
    papers_by_id: Object.fromEntries(demo.papers.map((p) => [p.paper_id, p])),
    paper_order: demo.papers.map((p) => p.paper_id), has_uploaded_evidence: uploads,
    warnings: [], selected_idea_id: null, research_plans_by_idea_id: {},
    api_health: { llm_configured: live, llm_provider: "test", llm_model: "stub" },
  };
  const review = {
    original: draft.description, constraints: [draft.constraints], questions: ["Which split?"],
    suggestions: ["Freeze the retriever"], warnings: ["Verify the comparison."],
    comparisons: [{ paper_id: "paper1", sentence_index: 0, source_sentence: "Evidence sentence.", comparison: "The methods differ." }],
    evidence_status: "needs_human_review",
  };
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (path === "/api/sessions") {
      return route.fulfill({ json: before ? { ...snapshot, current_stage: 3, ideas: [], direction_synthesis: null } : snapshot });
    }
    if (path === "/api/idea-review/example") {
      calls.push({ path, body: {} });
      return route.fulfill({ json: { review: example.review, titles: { "arxiv:2403.14403": "Adaptive-RAG" } } });
    }
    const body = req.postDataJSON();
    calls.push({ path, body });
    if (path.endsWith("/ideate")) return route.fulfill({ json: snapshot });
    if (path.endsWith("/ideate/stream")) {
      return route.fulfill({ contentType: "text/event-stream", body: "event: done\ndata: " + JSON.stringify(snapshot) + "\n\n" });
    }
    if (path === "/api/sessions/test/idea-review") {
      return route.fulfill({ json: { review, titles: { paper1: "A new search result" } } });
    }
    if (path.endsWith("/ideas/confirm")) {
      snapshot = { ...snapshot, selected_idea_id: String(body.idea_id) };
      return route.fulfill({ json: snapshot });
    }
    if (path.endsWith("/ideas/custom")) {
      snapshot = { ...snapshot, selected_idea_id: "custom-1", ideas: [...snapshot.ideas, {
        source: "user_defined", idea_id: "custom-1", direction_id: demo.selected_direction_id,
        title: String(body.title), research_question: String(body.description),
        original_idea: { title: body.title, description: body.description, constraints: body.constraints },
      }] };
      return route.fulfill({ json: snapshot });
    }
    if (path.endsWith("/plan") || path.endsWith("/plan/stream")) {
      const id = body.idea_id;
      const result = {
        ...snapshot, current_stage: 5, selected_idea_id: id,
        ideas: snapshot.ideas.map((item) => item.idea_id === id && body.check_prior_art
          ? { ...item, prior_art: { ...demo.ideas[0].prior_art, idea_id: id, overlap_level: "unknown",
              warnings: ["No independent abstracts found."] } }
          : item),
        research_plans_by_idea_id: { [id]: { ...demo.research_plans_by_idea_id.idea_1,
          idea_id: id, idea_title: snapshot.ideas.find((item) => item.idea_id === id)?.title ?? demo.ideas[0].title } },
      };
      return live ? route.fulfill({ contentType: "text/event-stream", body: "event: done\ndata: " + JSON.stringify(result) + "\n\n" })
        : route.fulfill({ json: result });
    }
    return route.fulfill({ status: 404 });
  });
  await page.goto("/");
  return calls;
}

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const description = (page: Page) => page.getByLabel("Research question or idea");
async function write(page: Page) {
  await page.getByLabel("Title (optional)", { exact: true }).fill(draft.title);
  await description(page).fill(draft.description);
  await page.getByLabel("Constraints (optional, one per line)").fill(draft.constraints);
}

test("analyze once, draft without viewing suggestions and return without reanalysis", async ({ page }) => {
  const calls = await open(page, { before: true });
  await expect(button(page, "Research ideas")).toBeDisabled();
  await expect(page.getByRole("button", { name: /Draft my idea/ })).toHaveCount(0);
  await button(page, "Open example analysis").click();
  await expect(button(page, "Research ideas")).toBeEnabled();
  await expect(button(page, "Draft my idea")).toBeVisible();
  await expect(button(page, "Explore AI suggestions")).toBeVisible();
  await expect(description(page)).toHaveCount(0);
  await expect(page.getByText(demo.ideas[0].title)).toHaveCount(0);
  await button(page, "Draft my idea").click();
  await expect(page.getByText(demo.ideas[0].title)).toHaveCount(0);
  await expect(button(page, "Keep draft locally")).toBeDisabled();
  await write(page);
  await button(page, "Keep draft locally").click();
  await description(page).fill("An alternate question");
  await button(page, "Back to papers").click();
  await button(page, "Return to research ideas").click();
  await expect(page.getByText("Evidence summary")).toBeInViewport();
  await expect(description(page)).toHaveCount(0);
  await button(page, "Draft my idea").click();
  await expect(page.getByText("Evidence summary", { exact: true })).toHaveCount(0);
  await expect(description(page)).toHaveValue("An alternate question");
  await page.getByText("Compare with my first draft").click();
  await button(page, "Restore first draft").click();
  await expect(description(page)).toHaveValue(draft.description);
  await expect(button(page, "Request AI feedback")).toHaveCount(0);
  expect(calls).toEqual([{ path: "/api/sessions/test/ideate", body: { allow_uploaded_text_to_llm: false, force_live: false } }]);
});

test("live analysis requires consent and allows a direct draft without sending it", async ({ page }) => {
  const calls = await open(page, { before: true, live: true, uploads: true });
  const analyze = button(page, "Analyze papers and continue");
  await expect(analyze).toBeDisabled();
  await page.getByLabel(/for paper analysis and idea generation/).check();
  await analyze.click();
  await button(page, "Draft my idea").click();
  await write(page);
  await expect(button(page, "Request AI feedback")).toBeEnabled();
  await button(page, "View evidence summary").click();
  await expect(page.getByText("Evidence summary", { exact: true })).toBeVisible();
  await button(page, "Draft my idea").click();
  await expect(description(page)).toHaveValue(draft.description);
  expect(calls).toEqual([{ path: "/api/sessions/test/ideate/stream", body: { allow_uploaded_text_to_llm: true, force_live: false } }]);
});

test("failed analysis keeps both idea paths locked until retry succeeds", async ({ page }) => {
  await open(page, { before: true });
  await page.route("**/ideate", (route) => route.fulfill({ status: 503 }), { times: 1 });
  await button(page, "Open example analysis").click();
  await expect(page.getByText(/HTTP 503/)).toBeVisible();
  await expect(button(page, "Research ideas")).toBeDisabled();
  await button(page, "Open example analysis").click();
  await expect(button(page, "Draft my idea")).toBeVisible();
  await expect(button(page, "Explore AI suggestions")).toBeVisible();
});

test("dismiss and restore suggestions without affecting my question", async ({ page }) => {
  const calls = await open(page);
  await button(page, "Draft my idea").click();
  await write(page);
  await button(page, "Explore AI suggestions").click();
  await button(page, "Dismiss suggestion").first().click();
  await expect(page.getByText(demo.ideas[0].title)).toHaveCount(0);
  await page.getByLabel("Sort AI suggestions by estimate").selectOption("risk_asc");
  await button(page, "Draft my idea").click();
  await button(page, "Explore AI suggestions").click();
  await expect(page.getByText(demo.ideas[0].title)).toHaveCount(0);
  await expect(page.getByLabel("Sort AI suggestions by estimate")).toHaveValue("risk_asc");
  await button(page, "Restore dismissed suggestions (1)").click();
  await expect(page.getByText(demo.ideas[0].title)).toBeVisible();
  await button(page, "Draft my idea").click();
  await expect(description(page)).toHaveValue(draft.description);
  expect(calls).toHaveLength(0);
});

test("cached suggestions are optional and only an explicit confirmation opens an example", async ({ page }) => {
  const calls = await open(page, { before: true });
  await button(page, "Open example analysis").click();
  await expect(page.getByRole("heading", { name: "Existing Methods" })).toBeVisible();
  await expect(description(page)).toHaveCount(0);
  await expect(page.getByText(demo.ideas[0].title)).toBeHidden();
  await button(page, "Explore AI suggestions").click();
  await expect(page.getByText("AI-generated", { exact: true })).toHaveCount(4);
  await expect(page.getByText(/Preliminary overlap/).first()).toBeHidden();
  await page.getByText("Compare methods").first().click();
  await expect(page.getByText(/Preliminary overlap/).first()).toBeVisible();
  await button(page, "Choose this idea").first().click();
  await button(page, "Cancel").click();
  expect(calls.map((call) => call.path)).toEqual(["/api/sessions/test/ideate"]);
  await button(page, "Choose this idea").first().click();
  await expect(page.getByText(demo.ideas[0].research_question, { exact: true }).last()).toBeVisible();
  await button(page, "Confirm this idea").click();
  expect(calls.map((call) => call.path)).toEqual(["/api/sessions/test/ideate", "/api/sessions/test/ideas/confirm"]);
  await button(page, "Consider a plan").first().click();
  await button(page, "Open example plan").click();
  await expect(page.getByText("Example plan · AI-generated idea")).toBeVisible();
  await expect(page.getByRole("checkbox").first()).not.toBeChecked();
  await button(page, "Back to ideas and draft").click();
  await expect(page.getByText(demo.ideas[0].title, { exact: true })).toBeVisible();
  await expect(description(page)).toHaveCount(0);
  expect(calls[2].body.idea_id).toBe("idea_1");
});

test("live draft uses the review endpoint, stays separate from plans and survives switching", async ({ page }) => {
  const calls = await open(page, { live: true, uploads: true });
  await button(page, "Draft my idea").click();
  await write(page);
  const keywords = page.getByLabel("Literature search keywords");
  await expect(keywords).toHaveValue("Adaptive Retrieval");
  await keywords.fill("adaptive RAG");
  await page.getByLabel(/Constraints \(optional/).fill(" One GPU \n\n");
  await expect(page.getByText(/new abstract search/)).toBeVisible();
  expect(calls).toHaveLength(0);
  await button(page, "Request AI feedback").click();
  await expect(page.getByText("Freeze the retriever")).toBeVisible();
  await expect(page.getByText("Which split?")).toBeVisible();
  await expect(page.getByText("Evidence sentence.")).toBeVisible();
  await expect(page.getByText("Verify the comparison.")).toBeVisible();
  await expect(page.getByText("A new search result")).toBeVisible();
  await expect(description(page)).toHaveValue(draft.description);
  await expect(button(page, "Consider a plan")).toHaveCount(0);
  await button(page, "Ignore feedback").click();
  await button(page, "Explore AI suggestions").click();
  await button(page, "Draft my idea").click();
  await expect(page.getByText("Freeze the retriever")).toBeHidden();
  await button(page, "Show feedback").click();
  await description(page).fill("A different question");
  await expect(page.getByText("Freeze the retriever")).toBeHidden();
  await button(page, "Undo edits").click();
  await expect(description(page)).toHaveValue(draft.description);
  await expect(page.getByText("Freeze the retriever")).toBeVisible();
  expect(calls).toEqual([{ path: "/api/sessions/test/idea-review",
    body: { original: draft.description, constraints: ["One GPU"], keywords: "adaptive RAG" } }]);
});

test("plan generation needs its own upload consent and explicit confirmation", async ({ page }) => {
  const calls = await open(page, { live: true, uploads: true });
  await button(page, "Explore AI suggestions").click();
  await button(page, "Choose this idea").first().click();
  await button(page, "Confirm this idea").click();
  await button(page, "Consider a plan").first().click();
  await expect(button(page, "Generate plan")).toBeDisabled();
  await page.getByLabel(/for this plan/).check();
  await button(page, "Cancel").click();
  expect(calls).toEqual([{ path: "/api/sessions/test/ideas/confirm", body: { idea_id: "idea_1" } }]);
  await button(page, "Consider a plan").first().click();
  await expect(button(page, "Generate plan")).toBeDisabled();
  await page.getByLabel(/for this plan/).check();
  await button(page, "Generate plan").click();
  await expect(page.getByText("Suggested plan · AI-generated idea")).toBeVisible();
  expect(calls).toEqual([
    { path: "/api/sessions/test/ideas/confirm", body: { idea_id: "idea_1" } },
    { path: "/api/sessions/test/plan/stream", body: { idea_id: "idea_1", allow_uploaded_text_to_llm: true } },
  ]);
});

test("prior-art search requires explicit consent and shows the returned assessment", async ({ page }) => {
  const calls = await open(page, { live: true });
  await button(page, "Draft my idea").click();
  await write(page);
  await button(page, "Choose this idea").click();
  await button(page, "Confirm this idea").click();
  await button(page, "Consider a plan").click();
  const check = page.getByRole("checkbox", { name: /Check prior art before planning/ });
  await expect(check).not.toBeChecked();
  await check.check();
  await button(page, "Cancel").click();
  await button(page, "Consider a plan").click();
  await expect(check).not.toBeChecked();
  await check.check();
  await button(page, "Generate plan").click();
  await expect(page.getByText("Prior-art overlap: unknown")).toBeVisible();
  await expect(page.getByText("No independent abstracts found.")).toBeVisible();
  expect(calls[1]).toEqual({ path: "/api/sessions/test/plan/stream",
    body: { idea_id: "custom-1", allow_uploaded_text_to_llm: false, check_prior_art: true } });
});

test("a confirmed user draft keeps its exact wording and may remain without a plan", async ({ page }) => {
  const calls = await open(page, { live: true });
  await button(page, "Draft my idea").click();
  await write(page);
  await button(page, "Choose this idea").click();
  await expect(page.getByText(draft.description, { exact: true }).last()).toBeVisible();
  await button(page, "Confirm this idea").click();
  await expect(page.getByText("This idea is confirmed. No plan has been generated.")).toBeVisible();
  expect(calls).toEqual([{ path: "/api/sessions/test/ideas/custom", body: draft }]);
  await button(page, "Consider a plan").click();
  await button(page, "Cancel").click();
  expect(calls).toHaveLength(1);
  await button(page, "Consider a plan").click();
  await button(page, "Generate plan").click();
  await expect(page.getByText("Suggested plan · User-defined idea")).toBeVisible();
  await expect(page.getByText("Your submitted idea")).toBeVisible();
  expect(calls[1].body).toEqual({ idea_id: "custom-1", allow_uploaded_text_to_llm: false });
});

test("missing evidence leaves a downloadable draft on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, { live: true });
  await page.route("**/idea-review", (route) => route.fulfill({ status: 422, json: {
    error: { code: "missing_evidence", message: "No abstracts found. Try broader keywords." },
  } }));
  await button(page, "Draft my idea").click();
  await write(page);
  await button(page, "Request AI feedback").click();
  await expect(page.getByRole("alert")).toContainText("No abstracts found");
  await expect(description(page)).toHaveValue(draft.description);
  const pending = page.waitForEvent("download");
  await button(page, "Download draft (.txt)").click();
  const file = await pending;
  expect(await readFile(await file.path(), "utf8")).toContain(draft.description);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("feedback for a different version is rejected", async ({ page }) => {
  await open(page, { live: true });
  await button(page, "Draft my idea").click();
  await write(page);
  await description(page).fill("A newer draft");
  await button(page, "Request AI feedback").click();
  await expect(page.getByRole("alert")).toContainText("did not match");
  await expect(description(page)).toHaveValue("A newer draft");
  await expect(page.getByText("Freeze the retriever")).toHaveCount(0);
});

test("feedback validates keywords and constraints without blocking local work", async ({ page }) => {
  const calls = await open(page, { live: true });
  await button(page, "Draft my idea").click();
  await description(page).fill(draft.description);
  await page.getByLabel("Literature search keywords").fill(" ");
  await expect(button(page, "Request AI feedback")).toBeDisabled();
  await button(page, "Keep draft locally").click();
  await page.getByLabel("Literature search keywords").fill("adaptive RAG");
  await page.getByLabel(/Constraints \(optional/).fill("Only one GPU\n".repeat(11));
  await button(page, "Request AI feedback").click();
  await expect(page.getByRole("alert")).toContainText("10 constraints");
  expect(calls).toHaveLength(0);
});

test("home preview uses the recorded example without reviewing a user's draft", async ({ page }) => {
  const calls = await open(page, { home: true });
  await button(page, "Review my own idea · Preview").click();
  await expect(page.getByText(example.review.original)).toBeVisible();
  await expect(page.getByText(example.review.comparisons[0].source_sentence)).toBeVisible();
  await button(page, "Close review").click();
  await expect(button(page, "Explore topic")).toBeVisible();
  expect(calls).toEqual([{ path: "/api/idea-review/example", body: {} }]);
});

test("home live review retains the original when editing and accepts multiple constraints", async ({ page }) => {
  const calls = await open(page, { home: true, live: true });
  await page.route("**/idea-review", route => {
    const { original, constraints } = route.request().postDataJSON();
    expect(constraints).toEqual(["One GPU", "Keep F1"]);
    return route.fulfill({ json: { titles: {}, review: { original, constraints, questions: ["Which split?"],
      suggestions: [], comparisons: [], warnings: [], evidence_status: "unknown" } } });
  });
  await button(page, "Review my own idea").click();
  await page.getByLabel("Your research question").fill(draft.description);
  await page.getByLabel(/What should stay fixed/).fill("One GPU\n  Keep F1 ");
  await page.getByLabel("Literature search keywords").fill("adaptive RAG");
  await button(page, "Get feedback").click();
  await expect(page.getByText(/Novelty remains uncertain/)).toBeVisible();
  await button(page, "Edit my draft").click();
  await expect(page.getByLabel("Your research question")).toHaveValue(draft.description);
  expect(calls).toHaveLength(0);
});
