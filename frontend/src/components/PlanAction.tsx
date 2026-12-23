import { useState } from "react";
import type { SessionSnapshot } from "../types/api";

export interface PlanProps {
  snapshot: SessionSnapshot;
  busy: boolean;
  onConfirmIdea: (ideaId: string) => Promise<void> | void;
  onSelectIdea: (ideaId: string, allowUploadedTextToLlm: boolean, checkPriorArt?: boolean) => void;
}

export function PlanAction({ snapshot, busy, onConfirmIdea, onSelectIdea, idea }: PlanProps & {
  idea: SessionSnapshot["ideas"][number];
}) {
  const [step, setStep] = useState<"idle" | "idea" | "plan">("idle");
  const [checkPriorArt, setCheckPriorArt] = useState(false);
  const [consent, setConsent] = useState(false);
  const selected = snapshot.selected_idea_id === idea.idea_id;
  const existing = snapshot.research_plans_by_idea_id[idea.idea_id];
  const cached = snapshot.run_mode === "cached_demo";
  const needsConsent = !cached && snapshot.has_uploaded_evidence;
  const question = idea.source === "user_defined" ? idea.original_idea.description : idea.research_question;
  const constraints = idea.source === "user_defined" ? idea.original_idea.constraints : "";
  const activeStep = step === "plan" && !selected ? "idle" : step;

  if (existing) return (
    <button type="button" className="rp-idea-action" disabled={busy}
      onClick={() => onSelectIdea(idea.idea_id, false)}>View saved plan</button>
  );

  if (activeStep === "idle") return (
    <div className="space-y-2">
      {selected && <p className="text-xs text-[var(--rp-accent)]">This idea is confirmed. No plan has been generated.</p>}
      <button type="button" className="rp-idea-action" disabled={busy}
        onClick={() => setStep(selected ? "plan" : "idea")}>
        {selected ? "Consider a plan" : "Choose this idea"}
      </button>
    </div>
  );

  if (activeStep === "idea") return (
    <div className="space-y-3 border-t border-[var(--rp-border)] pt-3 text-sm" role="group" aria-label="Confirm research idea">
      <strong>Is this the idea you want to explore?</strong>
      <p className="whitespace-pre-wrap">{question}</p>
      {constraints && <p className="whitespace-pre-wrap">Constraints: {constraints}</p>}
      <p className="text-xs">{idea.source === "user_defined" ? "User-defined" : "AI-generated"} idea. Confirming it will not generate a plan.</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="rp-idea-action" disabled={busy} onClick={() => setStep("idle")}>Cancel</button>
        <button type="button" className="rp-idea-action rp-confirm" disabled={busy}
          onClick={async () => { await onConfirmIdea(idea.idea_id); setStep("idle"); }}>
          Confirm this idea
        </button>
      </div>
    </div>
  );

  return (
    <div className="space-y-3 border-t border-[var(--rp-border)] pt-3 text-sm" role="group" aria-label="Confirm plan">
      <strong>{cached ? "Open the cached example plan" : "Generate a suggested experiment plan"}?</strong>
      <p className="whitespace-pre-wrap">{question}</p>
      {constraints && <p className="whitespace-pre-wrap">Constraints: {constraints}</p>}
      <p className="text-xs">You can keep this idea without generating a plan.</p>
      {!cached && idea.source === "user_defined" && (
        <label className="block text-sm">
          <input type="checkbox" checked={checkPriorArt}
            onChange={(e) => setCheckPriorArt(e.target.checked)} /> Check prior art before planning.
          This sends your title and question to literature search providers and may use an extra model call.
        </label>
      )}
      {needsConsent && (
        <label className="flex items-start gap-2 text-xs leading-relaxed">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          Allow {snapshot.api_health.llm_provider}/{snapshot.api_health.llm_model} to use text or analysis from my uploaded papers for this plan.
        </label>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={busy} className="rp-idea-action" onClick={() => {
          setStep("idle");
          setConsent(false);
          setCheckPriorArt(false);
        }}>Cancel</button>
        <button type="button" disabled={busy || (needsConsent && !consent)} className="rp-idea-action rp-confirm"
          onClick={() => onSelectIdea(idea.idea_id, consent, checkPriorArt)}>
          {cached ? "Open example plan" : "Generate plan"}
        </button>
      </div>
    </div>
  );
}
