import { useState } from "react";
import type { SessionSnapshot } from "../types/api";

export interface PlanProps {
  snapshot: SessionSnapshot;
  busy: boolean;
  onSelectIdea: (ideaId: string, allowUploadedTextToLlm: boolean) => void;
}

export function PlanAction({ snapshot, busy, onSelectIdea, idea }: PlanProps & {
  idea: SessionSnapshot["ideas"][number];
}) {
  const [confirming, setConfirming] = useState(false);
  const [consent, setConsent] = useState(false);
  const existing = snapshot.research_plans_by_idea_id[idea.idea_id];
  const cached = snapshot.run_mode === "cached_demo";
  const needsConsent = !cached && snapshot.has_uploaded_evidence;
  const custom = idea.source === "user_defined";

  if (cached && custom) return null;
  if (existing || !confirming) {
    return (
      <button type="button" className="rp-idea-action" disabled={busy}
        onClick={() => existing ? onSelectIdea(idea.idea_id, false) : setConfirming(true)}>
        {existing ? "View saved plan" : "Consider a plan"}
      </button>
    );
  }

  return (
    <div className="text-sm space-y-3 border-t border-[var(--rp-border)] pt-3" role="group" aria-label="Confirm plan">
      <p>{cached ? "Open the cached example" : "Generate a suggested experiment"} for <strong>{idea.title}</strong>?</p>
      {custom && <p className="whitespace-pre-wrap">{idea.original_idea.description}</p>}
      {needsConsent && (
        <label className="flex items-start gap-2 text-xs leading-relaxed">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          Allow {snapshot.api_health.llm_provider}/{snapshot.api_health.llm_model} to use text or analysis from my uploaded papers for this plan.
        </label>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={busy} className="rp-idea-action" onClick={() => {
          setConfirming(false);
          setConsent(false);
        }}>Cancel</button>
        <button type="button" disabled={busy || (needsConsent && !consent)} className="rp-idea-action rp-confirm"
          onClick={() => onSelectIdea(idea.idea_id, consent)}>
          {cached ? "Open example plan" : "Generate plan"}
        </button>
      </div>
    </div>
  );
}
