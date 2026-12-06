import { useMemo, useState } from "react";
import { ArrowRight, ExternalLink, ShieldCheck } from "lucide-react";
import type { IdeaCard, IdeaSortBy, RatingLevel, ReadingMode, SessionSnapshot } from "../types/api";
import { EvidenceBadge, EvidenceRefsList, OverlapBadge, RatingBadge } from "./EvidenceBadge";

interface Props {
  snapshot: SessionSnapshot;
  busy: boolean;
  onSelectIdea: (ideaId: string, allowUploadedTextToLlm: boolean) => void;
}

const RATING_RANK: Record<RatingLevel, number> = { low: 1, medium: 2, high: 3 };

const READING_LABELS: Record<ReadingMode, string> = {
  direct_fulltext: "Direct Full-Text Reading",
  mixed_fulltext_and_abstract: "Mixed Full-Text & Abstract Reading",
  section_rag_fallback: "Section-Level RAG Fallback",
  abstract_only: "Abstract-Only Reading",
};

function sortIdeas(ideas: IdeaCard[], sortBy: IdeaSortBy): IdeaCard[] {
  const copy = [...ideas];
  if (sortBy === "novelty") {
    return copy.sort((a, b) => RATING_RANK[b.scores.novelty] - RATING_RANK[a.scores.novelty]);
  }
  if (sortBy === "feasibility") {
    return copy.sort((a, b) => RATING_RANK[b.scores.feasibility] - RATING_RANK[a.scores.feasibility]);
  }
  if (sortBy === "evidence_strength") {
    return copy.sort(
      (a, b) => RATING_RANK[b.scores.evidence_strength] - RATING_RANK[a.scores.evidence_strength]
    );
  }
  if (sortBy === "risk_asc") {
    return copy.sort((a, b) => RATING_RANK[a.scores.risk] - RATING_RANK[b.scores.risk]);
  }
  return copy;
}

export function IdeationStage({ snapshot, busy, onSelectIdea }: Props) {
  const [sortBy, setSortBy] = useState<IdeaSortBy>("default");
  const [consentChecked, setConsentChecked] = useState(false);

  const synthesis = snapshot.direction_synthesis;
  const sortedIdeas = useMemo(() => sortIdeas(snapshot.ideas, sortBy), [snapshot.ideas, sortBy]);

  if (!synthesis || !snapshot.ideas.length) {
    return (
      <div className="p-6 rounded-2xl border bg-[var(--rp-surface)] border-[var(--rp-border)] text-sm text-[var(--rp-muted)]">
        Complete Stage 3 evidence acquisition to view synthesis and ideas.
      </div>
    );
  }

  const needsLiveConsent =
    snapshot.run_mode === "live" &&
    snapshot.has_uploaded_evidence &&
    snapshot.ideas.some((idea) => !snapshot.research_plans_by_idea_id[idea.idea_id]);

  return (
    <div className="space-y-6 anim-slide-right">
      {/* Header + Reading Mode Pills */}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-widest text-[var(--rp-accent)]">
            Evidence summary
          </div>
          <h1 className="font-serif-editorial text-2xl sm:text-3xl font-bold mt-0.5">
            {synthesis.direction_name}
          </h1>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <span className="px-3 py-1 rounded-full border font-semibold bg-[var(--rp-accent-soft)] text-[var(--rp-accent)] border-[var(--rp-border-strong)]">
            {READING_LABELS[synthesis.reading_mode]}
          </span>
          <span
            className="px-3 py-1 rounded-full border font-semibold"
            style={{
              backgroundColor: "var(--rp-green-bg)",
              color: "var(--rp-green-fg)",
              borderColor: "var(--rp-green-bd)",
            }}
          >
            Full-Text: {synthesis.full_text_paper_ids.length}
          </span>
          <span
            className="px-3 py-1 rounded-full border font-semibold"
            style={{
              backgroundColor: "var(--rp-amber-bg)",
              color: "var(--rp-amber-fg)",
              borderColor: "var(--rp-amber-bd)",
            }}
          >
            Abstract-Only: {synthesis.abstract_only_paper_ids.length}
          </span>
        </div>
      </div>

      {/* 3-Column Synthesis Summary */}
      <div className="rp-synthesis-grid grid grid-cols-1 md:grid-cols-3 gap-3.5">
        {[
          { title: "Existing Methods", items: synthesis.cross_paper_methods, empty: "No cross-paper methods (metadata-only)." },
          { title: "Known Limitations", items: synthesis.known_limitations, empty: "No limitations extracted." },
          { title: "Open Questions", items: synthesis.open_questions, empty: "No open questions extracted." },
        ].map((col) => (
          <div
            key={col.title}
            className="rounded-2xl p-4 border space-y-2"
            style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}
          >
            <h2 className="font-serif-editorial text-base font-bold">{col.title}</h2>
            {col.items.length ? (
              <ul className="space-y-1.5 text-xs leading-relaxed text-[var(--rp-ink)]">
                {col.items.map((item, idx) => (
                  <li key={idx}>• {item}</li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-[var(--rp-muted)]">{col.empty}</p>
            )}
          </div>
        ))}
      </div>

      {/* Expandable Grounded Synthesis Citations & Per-Paper Deep Analysis */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5 text-xs">
        <details
          className="rounded-2xl p-4 border"
          style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}
        >
          <summary className="cursor-pointer font-bold text-sm">
            Grounded Synthesis Citations ({synthesis.evidence_refs.length})
          </summary>
          <div className="mt-3">
            <EvidenceRefsList refs={synthesis.evidence_refs} />
          </div>
        </details>

        <details
          className="rounded-2xl p-4 border"
          style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}
        >
          <summary className="cursor-pointer font-bold text-sm">
            Per-Paper Deep Analysis ({synthesis.paper_analyses.length} papers)
          </summary>
          <div className="mt-3 space-y-3">
            {synthesis.paper_analyses.map((pa) => (
              <div
                key={pa.paper_id}
                className="p-3 rounded-xl border space-y-1.5"
                style={{ backgroundColor: "var(--rp-surface-muted)", borderColor: "var(--rp-border)" }}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong>{pa.paper_title}</strong>
                  <EvidenceBadge level={pa.evidence_level} />
                </div>
                <p><strong>Core Problem:</strong> {pa.core_problem}</p>
                <p><strong>Method:</strong> {pa.method_summary}</p>
                {pa.limitations.length > 0 && (
                  <p><strong>Limitations:</strong> {pa.limitations.join("; ")}</p>
                )}
              </div>
            ))}
          </div>
        </details>
      </div>

      {/* Idea Portfolio Header & Sort */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[var(--rp-border)]">
        <div>
          <h2 className="font-serif-editorial text-xl font-bold">Research directions to consider</h2>
          <p className="text-xs text-[var(--rp-muted)]">Four approaches grounded in the selected papers.</p>
        </div>

        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as IdeaSortBy)}
          className="px-3 py-2 rounded-xl border text-xs font-semibold cursor-pointer"
          style={{
            backgroundColor: "var(--rp-surface-solid)",
            borderColor: "var(--rp-border-strong)",
            color: "var(--rp-ink)",
          }}
        >
          <option value="default">Sort: Default (4 Orthogonal Dimensions)</option>
          <option value="novelty">Sort: Highest Novelty</option>
          <option value="feasibility">Sort: Highest Feasibility</option>
          <option value="evidence_strength">Sort: Strongest Evidence</option>
          <option value="risk_asc">Sort: Lowest Risk First</option>
        </select>
      </div>

      {needsLiveConsent && (
        <label
          className="flex items-start gap-2.5 p-3.5 rounded-xl border text-xs cursor-pointer"
          style={{
            backgroundColor: "var(--rp-surface)",
            borderColor: "var(--rp-border-strong)",
          }}
        >
          <input
            type="checkbox"
            checked={consentChecked}
            onChange={(e) => setConsentChecked(e.target.checked)}
            className="mt-0.5"
          />
          <span>
            <strong className="inline-flex items-center gap-1">
              <ShieldCheck className="w-3.5 h-3.5 text-[var(--rp-accent)]" />
              Live Stage 5 Consent (L-22):
            </strong>{" "}
            Allow sending upload-derived analysis/text to{" "}
            <code className="font-mono-code">
              {snapshot.api_health.llm_provider}/{snapshot.api_health.llm_model}
            </code>{" "}
            when generating a new research plan.
          </span>
        </label>
      )}

      {/* 2x2 Idea Cards */}
      <div className="rp-ideas-grid grid grid-cols-1 xl:grid-cols-2 gap-4">
        {sortedIdeas.map((idea) => {
          const hasPlan = Boolean(snapshot.research_plans_by_idea_id[idea.idea_id]);
          const pa = idea.prior_art;
          const blockNewLive = needsLiveConsent && !hasPlan && !consentChecked;

          return (
            <div
              key={idea.idea_id}
              className="rounded-2xl p-5 border flex flex-col gap-3.5"
              style={{
                backgroundColor: "var(--rp-surface)",
                borderColor: hasPlan ? "var(--rp-border-strong)" : "var(--rp-border)",
                boxShadow: "var(--rp-shadow)",
              }}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-[var(--rp-accent-soft)] text-[var(--rp-accent)] border border-[var(--rp-border-strong)]">
                  {idea.dimension_label}
                </span>
              </div>

              <h3 className="font-serif-editorial text-lg font-bold leading-snug">{idea.title}</h3>

              <div className="space-y-2 text-xs leading-relaxed">
                <p><strong>Research Question:</strong> {idea.research_question}</p>
                <p><strong>Proposed Approach:</strong> {idea.proposed_approach}</p>
              </div>

              <details className="rp-idea-details text-xs">
                <summary>Assessment and reasoning</summary>
                <div className="flex flex-wrap gap-1.5 mt-3">
                  <RatingBadge label="Novelty" value={idea.scores.novelty} />
                  <RatingBadge label="Feasibility" value={idea.scores.feasibility} />
                  <RatingBadge label="Evidence" value={idea.scores.evidence_strength} />
                  <RatingBadge label="Risk" value={idea.scores.risk} invertGood />
                </div>
                <div className="space-y-2 mt-3 text-[var(--rp-muted)] leading-relaxed">
                  <p><strong className="text-[var(--rp-ink)]">Research Gap:</strong> {idea.research_gap}</p>
                  <p><strong className="text-[var(--rp-ink)]">Hypothesis:</strong> {idea.hypothesis}</p>
                  <p><strong className="text-[var(--rp-ink)]">Why It Might Work:</strong> {idea.why_it_might_work}</p>
                </div>
              </details>

              <details className="text-xs">
                <summary className="cursor-pointer font-semibold text-[var(--rp-accent)]">
                  Supporting Evidence ({idea.supporting_evidence.length})
                </summary>
                <div className="mt-2">
                  <EvidenceRefsList refs={idea.supporting_evidence} />
                </div>
              </details>

              {/* Prior-Art Collision Box */}
              <details
                className="rp-idea-details p-3.5 rounded-xl border space-y-2 text-xs mt-auto"
                style={{
                  backgroundColor: "var(--rp-surface-muted)",
                  borderColor: "var(--rp-border)",
                }}
              >
                <summary className="flex flex-wrap items-center justify-between gap-2 cursor-pointer">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--rp-muted)]">Prior-art check</span>
                  <OverlapBadge level={pa?.overlap_level ?? "unknown"} />
                </summary>

                {pa ? (
                  <>
                    <p><strong>Remaining Difference:</strong> {pa.remaining_difference}</p>
                    <p className="text-[var(--rp-muted)]">{pa.novelty_risk_rationale}</p>

                    {pa.closest_works.length > 0 ? (
                      <div className="space-y-2 pt-1">
                        {pa.closest_works.map((cw) => (
                          <div
                            key={cw.paper_id}
                            className="p-2.5 rounded-lg border space-y-1"
                            style={{
                              backgroundColor: "var(--rp-surface-solid)",
                              borderColor: "var(--rp-border)",
                            }}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2 font-semibold">
                              {cw.paper_url ? (
                                <a
                                  href={cw.paper_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-1 hover:underline text-[var(--rp-accent)]"
                                >
                                  {cw.title}
                                  <ExternalLink className="w-3 h-3 shrink-0" />
                                </a>
                              ) : (
                                <span>{cw.title}</span>
                              )}
                              {cw.similarity_score !== null && (
                                <span className="font-mono-code text-[11px]">
                                  sim {cw.similarity_score.toFixed(2)}
                                </span>
                              )}
                            </div>
                            {cw.similarity_score !== null && (
                              <div className="w-full h-1.5 rounded-full overflow-hidden bg-[var(--rp-border)]">
                                <div
                                  className="h-full"
                                  style={{
                                    width: `${Math.round(cw.similarity_score * 100)}%`,
                                    backgroundColor: "var(--rp-accent)",
                                  }}
                                />
                              </div>
                            )}
                            <div className="text-[var(--rp-muted)]">
                              <strong>Overlap:</strong> {cw.overlap_summary} · <strong>Difference:</strong>{" "}
                              {cw.key_difference}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-[var(--rp-muted)]">No independent closest work matched.</p>
                    )}

                    <div className="pt-1 font-semibold text-[11px]" style={{ color: "var(--rp-amber-fg)" }}>
                      {pa.novelty_confidence_note}
                    </div>
                  </>
                ) : (
                  <p className="text-[var(--rp-amber-fg)]">Preliminary — further literature checking required.</p>
                )}
              </details>

              <button
                type="button"
                disabled={busy || blockNewLive}
                onClick={() => onSelectIdea(idea.idea_id, consentChecked)}
                className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl text-xs font-bold cursor-pointer transition-opacity hover:opacity-90 disabled:opacity-50"
                style={{ backgroundColor: "var(--rp-accent)", color: "var(--rp-accent-fg)" }}
              >
                {hasPlan ? "View Generated Research Plan" : "Generate Research Plan for This Idea"}
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}
