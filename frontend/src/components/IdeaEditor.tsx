import { useState } from "react";
import { PenLine } from "lucide-react";
import type { ReviewDraft, ReviewResult } from "../types/api";
import { PlanAction, type PlanProps } from "./PlanAction";
import { ReviewFeedback } from "./ReviewFeedback";

interface LocalDraft extends ReviewDraft {
  title: string;
}

export interface DraftState {
  current: LocalDraft;
  original?: LocalDraft;
  saved?: LocalDraft;
  feedback?: { input: LocalDraft; result: ReviewResult; hidden: boolean };
}

export interface EditorProps extends PlanProps {
  draft?: DraftState;
  onDraftChange: (value: DraftState) => void;
  onAssess: (draft: ReviewDraft) => Promise<ReviewResult>;
  onConfirmDraft: (idea: { title: string; description: string; constraints: string }) => Promise<void> | void;
}

function sameDraft(a: LocalDraft, b: LocalDraft) {
  return a.title === b.title && a.original === b.original &&
    a.constraints === b.constraints && a.keywords === b.keywords;
}

function downloadDraft(input: LocalDraft) {
  const lines = [input.title, input.original, input.constraints && "Constraints\n" + input.constraints,
    input.keywords && "Search keywords\n" + input.keywords];
  const url = URL.createObjectURL(new Blob([lines.filter(Boolean).join("\n\n")], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "researchpilot-draft.txt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function IdeaEditor({ draft, onDraftChange, onAssess, onConfirmDraft, ...planProps }: EditorProps) {
  const { snapshot, busy } = planProps;
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const live = snapshot.run_mode === "live";
  const current = draft?.current ?? {
    title: "", original: "", constraints: "",
    keywords: (snapshot.direction_synthesis?.direction_name ?? "").slice(0, 160),
  };
  const first = draft?.original;
  const saved = draft?.saved;
  const feedback = draft?.feedback && sameDraft(draft.feedback.input, current) ? draft.feedback : undefined;
  const hasText = Boolean(current.original.trim());
  const canReview = live && snapshot.api_health.llm_configured && hasText && Boolean(current.keywords.trim());
  // Standalone reviews never create a session ID for the idea. Only use an exact server match.
  const registered = snapshot.ideas.find(idea => idea.source === "user_defined" &&
    idea.direction_id === snapshot.selected_direction_id && idea.idea_id &&
    idea.original_idea.title === current.title && idea.original_idea.description === current.original &&
    idea.original_idea.constraints === current.constraints);

  function edit(value: LocalDraft) {
    setError("");
    setConfirming(false);
    onDraftChange({ ...draft, current: value });
  }

  function save() {
    onDraftChange({ ...draft, current, original: first ?? current, saved: current });
  }

  async function assess() {
    if (!canReview || busy || pending) return;
    save();
    setPending(true);
    setError("");
    try {
      const result = await onAssess(current);
      onDraftChange({ current, original: first ?? current, saved: current,
        feedback: { input: current, result, hidden: false } });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Feedback unavailable. Your draft is unchanged.");
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="rp-editor space-y-4" aria-labelledby="own-title">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h2 className="font-serif-editorial text-2xl flex items-center gap-2" id="own-title">
          <PenLine size={19} aria-hidden /> Add Your Own Idea
        </h2>
        <span className="rp-origin">User-defined</span>
      </div>
      <p className="text-sm">Write your own question in any category. Only you can change the wording.</p>
      <fieldset disabled={busy} className="space-y-3">
        <label>Title (optional)
          <input value={current.title} onChange={(e) => edit({ ...current, title: e.target.value })} />
        </label>
        <label>Research question or idea
          <textarea rows={3} maxLength={3000} value={current.original}
            onChange={(e) => edit({ ...current, original: e.target.value })} />
        </label>
        <label>Constraints (optional, one per line)
          <textarea rows={2} placeholder="What should stay fixed?" value={current.constraints}
            onChange={(e) => edit({ ...current, constraints: e.target.value })} />
        </label>
        {live && (
          <label>Literature search keywords
            <input maxLength={160} value={current.keywords}
              onChange={(e) => edit({ ...current, keywords: e.target.value })} />
          </label>
        )}
      </fieldset>
      {first && !sameDraft(first, current) && (
        <details className="text-sm">
          <summary className="cursor-pointer">Compare with my first draft</summary>
          <div className="my-2 whitespace-pre-wrap">
            <strong>{first.title}</strong>
            <p>{first.original}</p>
            {first.constraints && <p>Constraints: {first.constraints}</p>}
            {live && <p>Search keywords: {first.keywords}</p>}
          </div>
          <button type="button" className="rp-idea-action" disabled={busy} onClick={() => edit(first)}>
            Restore first draft
          </button>
        </details>
      )}
      <div className="space-y-3 text-xs leading-relaxed">
        <p>Drafts stay in this tab until reload, reset or mode change. Download a copy to keep it.</p>
        <div className="flex items-center flex-wrap gap-2">
          <button className="rp-idea-action" type="button" disabled={busy || !hasText || Boolean(saved && sameDraft(saved, current))} onClick={save}>
            {saved && sameDraft(saved, current) ? "Draft saved locally" : "Keep draft locally"}
          </button>
          {saved && !sameDraft(saved, current) && (
            <button type="button" disabled={busy} className="rp-idea-action" onClick={() => edit(saved)}>
              Undo edits
            </button>
          )}
          <button className="rp-idea-action" type="button" disabled={busy || !hasText} onClick={() => downloadDraft(current)}>
            Download draft (.txt)
          </button>
        </div>
      </div>
      <div className="border-t border-[var(--rp-border)] pt-4 space-y-3 text-sm leading-relaxed">
        <h3 className="font-semibold">Optional AI feedback</h3>
        {!live ? (
          <p>Cached Demo supports local drafts. Reviewing your own question requires Live Mode.</p>
        ) : !snapshot.api_health.llm_configured ? (
          <p>Live feedback needs a configured model.</p>
        ) : (
          <>
            <p>Requesting feedback starts a new abstract search using your keywords.
              The model receives your question, constraints and the retrieved abstracts.
              This review does not use your selected papers or uploaded PDFs.</p>
            {draft?.feedback && !feedback && (
              <p>Previous feedback belongs to an earlier draft. Request feedback again to assess this version.</p>
            )}
            {feedback ? (
              <>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="rp-idea-action" onClick={() => onDraftChange({
                    ...draft, current, feedback: { ...feedback, hidden: !feedback.hidden },
                  })}>{feedback.hidden ? "Show feedback" : "Ignore feedback"}</button>
                </div>
                {!feedback.hidden && <ReviewFeedback result={feedback.result} />}
              </>
            ) : (
              <button className="rp-idea-action" type="button" disabled={busy || !canReview} onClick={assess}>
                {pending ? "Requesting feedback…" : "Request AI feedback"}
              </button>
            )}
          </>
        )}
        {error && <p role="alert" className="text-[var(--rp-red-fg)]">{error}</p>}
      </div>
      <div className="border-t border-[var(--rp-border)] pt-4 space-y-3 text-sm leading-relaxed">
        <h3 className="font-semibold">Your decision</h3>
        {!live ? (
          <p>Keep or download your draft. Confirming it for a research plan requires Live Mode.</p>
        ) : registered && snapshot.selected_idea_id === registered.idea_id ? (
          <PlanAction {...planProps} idea={registered} />
        ) : confirming ? (
          <div className="space-y-3" role="group" aria-label="Confirm research idea">
            <strong>Is this the idea you want to explore?</strong>
            <p className="whitespace-pre-wrap">{current.original}</p>
            {current.constraints && <p className="whitespace-pre-wrap">Constraints: {current.constraints}</p>}
            <p className="text-xs">Confirming this exact version will save it in this session. It will not generate a plan.</p>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="rp-idea-action" disabled={busy}
                onClick={() => setConfirming(false)}>Cancel</button>
              <button type="button" className="rp-idea-action rp-confirm" disabled={busy}
                onClick={() => { save(); void onConfirmDraft({ title: current.title,
                  description: current.original, constraints: current.constraints }); }}>
                Confirm this idea
              </button>
            </div>
          </div>
        ) : (
          <button type="button" className="rp-idea-action" disabled={busy || !hasText}
            onClick={() => setConfirming(true)}>Choose this idea</button>
        )}
      </div>
    </section>
  );
}
