import { useState } from "react";
import { ExternalLink } from "lucide-react";
import type { DirectionSynthesis, IdeaCard, IdeaSortBy, RatingLevel, ReadingMode } from "../types/api";
import { EvidenceBadge, EvidenceRefsList, OverlapBadge, RatingBadge } from "./EvidenceBadge";
import { IdeaEditor, type EditorProps } from "./IdeaEditor";
import { PlanAction, type PlanProps } from "./PlanAction";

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

type IdeaPath = "draft" | "suggestions" | null;

export function IdeationStage({ path, onChoosePath, onBack, ...props }: EditorProps & {
  path: IdeaPath;
  onChoosePath: (path: IdeaPath) => void;
  onBack: () => void;
}) {
  const { snapshot, busy, onSelectIdea, onConfirmIdea } = props;
  const [sortBy, setSortBy] = useState<IdeaSortBy>("default");
  const [dismissed, setDismissed] = useState<string[]>([]);
  const synthesis = snapshot.direction_synthesis;
  if (!synthesis) return null;

  return (
    <div className="space-y-6 anim-slide-right">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1 className="font-serif-editorial">{synthesis.direction_name}</h1>
        <button type="button" className="rp-idea-action" disabled={busy} onClick={onBack}>Back to papers</button>
      </div>
      <div className="space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h2 className="font-serif-editorial text-xl">How would you like to develop your idea?</h2>
          {path && (
            <button type="button" className="text-sm text-[var(--rp-accent)] underline cursor-pointer"
              disabled={busy} onClick={() => onChoosePath(null)}>View evidence summary</button>
          )}
        </div>
        <div className="grid gap-3 sm:grid-cols-2" role="group" aria-label="Research idea options">
          <button type="button" className="rp-idea-action" aria-pressed={path === "draft"}
            disabled={busy} onClick={() => onChoosePath("draft")}>Draft my idea</button>
          <button type="button" className="rp-idea-action" aria-pressed={path === "suggestions"}
            disabled={busy} onClick={() => onChoosePath("suggestions")}>Explore AI suggestions</button>
        </div>
      </div>
      {!path && <EvidenceSummary synthesis={synthesis} />}
      {path === "draft" && <IdeaEditor {...props} />}
      {path === "suggestions" && (
        <Suggestions snapshot={snapshot} busy={busy} onSelectIdea={onSelectIdea} onConfirmIdea={onConfirmIdea}
          sortBy={sortBy} setSortBy={setSortBy} dismissed={dismissed} setDismissed={setDismissed} />
      )}
    </div>
  );
}

function EvidenceSummary({ synthesis }: { synthesis: DirectionSynthesis }) {
  return (
    <>
      {/* Header + Reading Mode Pills */}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-widest text-[var(--rp-accent)]">
            Evidence summary
          </div>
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
    </>
  );
}

function Suggestions({ snapshot, busy, onSelectIdea, onConfirmIdea, sortBy, setSortBy, dismissed, setDismissed }: PlanProps & {
  sortBy: IdeaSortBy;
  setSortBy: (sort: IdeaSortBy) => void;
  dismissed: string[];
  setDismissed: (ids: string[]) => void;
}) {
  const sortedIdeas = sortIdeas(snapshot.ideas.filter((idea) => idea.source !== "user_defined"), sortBy);
  if (!sortedIdeas.length) return <p>No AI suggestions are available for this analysis.</p>;
  return (
    <section className="border-y border-[var(--rp-border)] py-4" aria-label="AI suggestions">
      <div className="flex flex-wrap items-center justify-between gap-3 py-4">
        <p className="text-xs text-[var(--rp-muted)]">Use any ideas you like or skip them all. Ratings are preliminary estimates.</p>
        <select
          aria-label="Sort AI suggestions by estimate"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as IdeaSortBy)}
          className="px-3 py-2 rounded-xl border text-xs font-semibold cursor-pointer"
          style={{
            backgroundColor: "var(--rp-surface-solid)",
            borderColor: "var(--rp-border-strong)",
            color: "var(--rp-ink)",
          }}
        >
          <option value="default">Original order</option>
          <option value="novelty">Estimated novelty</option>
          <option value="feasibility">Estimated feasibility</option>
          <option value="evidence_strength">Estimated evidence strength</option>
          <option value="risk_asc">Estimated risk (lowest first)</option>
        </select>
      </div>

      {dismissed.length > 0 && (
        <button type="button" className="rp-idea-action mb-3" onClick={() => setDismissed([])}>
          Restore dismissed suggestions ({dismissed.length})
        </button>
      )}
      <div className="rp-ideas-grid grid grid-cols-1 xl:grid-cols-2 gap-4">
        {sortedIdeas.map((idea) => {
          if (dismissed.includes(idea.idea_id)) return null;
          const hasPlan = Boolean(snapshot.research_plans_by_idea_id[idea.idea_id]);
          const pa = idea.prior_art;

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
                <span className="rp-origin">AI-generated</span>
              </div>

              <h3 className="font-serif-editorial text-lg font-bold leading-snug">{idea.title}</h3>

              <div className="space-y-2 text-xs leading-relaxed">
                <p><strong>Research Question:</strong> {idea.research_question}</p>
                <p><strong>Proposed Approach:</strong> {idea.proposed_approach}</p>
              </div>

              <details className="rp-idea-details text-xs">
                <summary>AI estimates and reasoning</summary>
                <div className="flex flex-wrap gap-1.5 mt-3">
                  <RatingBadge label="Novelty" value={idea.scores.novelty} />
                  <RatingBadge label="Feasibility" value={idea.scores.feasibility} />
                  <RatingBadge label="Evidence" value={idea.scores.evidence_strength} />
                  <RatingBadge label="Risk" value={idea.scores.risk} />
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
                  Compare methods
                </summary>

                {pa ? (
                  <>
                    <OverlapBadge level={pa.overlap_level} />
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

              <div className="flex flex-wrap items-center gap-2">
                <button type="button" className="rp-idea-action" disabled={busy}
                  onClick={() => setDismissed([...dismissed, idea.idea_id])}>
                  Dismiss suggestion
                </button>
                <PlanAction snapshot={snapshot} busy={busy} onConfirmIdea={onConfirmIdea}
                  onSelectIdea={onSelectIdea} idea={idea} />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
