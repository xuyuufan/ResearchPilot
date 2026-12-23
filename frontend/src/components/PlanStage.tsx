import { useState } from "react";
import { ArrowLeft, CheckCircle2, Download, ExternalLink, FlaskConical } from "lucide-react";
import type { SessionSnapshot } from "../types/api";
import { EvidenceRefsList, RatingBadge } from "./EvidenceBadge";

interface Props {
  snapshot: SessionSnapshot;
  onBackToIdeas: () => void;
  onExportJson: () => void;
  onExportMarkdown: () => void;
}

export function PlanStage({
  snapshot,
  onBackToIdeas,
  onExportJson,
  onExportMarkdown,
}: Props) {
  const [checkedSteps, setCheckedSteps] = useState<Record<number, boolean>>({});

  const plan = snapshot.selected_idea_id
    ? snapshot.research_plans_by_idea_id[snapshot.selected_idea_id]
    : undefined;

  if (!plan) {
    return (
      <div className="p-6 rounded-2xl border bg-[var(--rp-surface)] border-[var(--rp-border)] text-sm text-[var(--rp-muted)]">
        Select an idea in Stage 4 to generate its actionable research plan.
      </div>
    );
  }

  const idea = snapshot.ideas.find((item) => item.idea_id === plan.idea_id);
  const toggleStep = (idx: number) => {
    setCheckedSteps((prev) => ({ ...prev, [idx]: !prev[idx] }));
  };

  return (
    <div className="rp-plan-report space-y-5 anim-slide-right">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBackToIdeas}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-semibold cursor-pointer bg-[var(--rp-surface)] border-[var(--rp-border)]"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to ideas and draft
        </button>

        <div className="flex flex-wrap gap-2 text-xs">
          <button
            type="button"
            onClick={onExportMarkdown}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl font-bold cursor-pointer"
            style={{ backgroundColor: "var(--rp-accent)", color: "var(--rp-accent-fg)" }}
          >
            <Download className="w-3.5 h-3.5" />
            Download Plan (.md)
          </button>
          <button
            type="button"
            onClick={onExportJson}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border font-bold cursor-pointer bg-[var(--rp-surface)] border-[var(--rp-border-strong)]"
          >
            <Download className="w-3.5 h-3.5" />
            Download Session (.json)
          </button>
        </div>
      </div>

      {/* Title & Difficulty */}
      <div
        className="rp-plan-cover rounded-2xl p-5 border space-y-3"
        style={{
          backgroundColor: "var(--rp-surface)",
          borderColor: "var(--rp-border)",
          boxShadow: "var(--rp-shadow)",
        }}
      >
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="text-[11px] font-bold uppercase tracking-widest text-[var(--rp-accent)]">
              {snapshot.run_mode === "cached_demo" ? "Example plan" : "Suggested plan"} &middot; {idea?.source === "user_defined" ? "User-defined" : "AI-generated"} idea
            </div>
            <h1 className="font-serif-editorial text-2xl sm:text-3xl font-bold mt-0.5">
              {plan.idea_title}
            </h1>
          </div>
          <RatingBadge label="Estimated difficulty" value={plan.estimated_difficulty} />
        </div>
        {idea?.source === "user_defined" && (
          <div className="text-sm whitespace-pre-wrap [overflow-wrap:anywhere]">
            <strong>Your submitted idea</strong>
            <p>{idea.original_idea.description}</p>
            {idea.original_idea.constraints && <p>Constraints: {idea.original_idea.constraints}</p>}
          </div>
        )}
        {idea?.source === "user_defined" && idea.prior_art && (
          <section className="space-y-2 text-sm">
            <h3>Prior-art overlap: {idea.prior_art.overlap_level}</h3>
            <p>{idea.prior_art.novelty_confidence_note}</p>
            <p>{idea.prior_art.novelty_risk_rationale}</p>
            <p>{idea.prior_art.remaining_difference}</p>
            {idea.prior_art.closest_works.map(work => (
              <p key={work.paper_id}>{work.title} ({work.paper_id}) — {work.overlap_summary} / {work.key_difference}</p>
            ))}
            {idea.prior_art.warnings.map((warning, i) => <p key={i}>{warning}</p>)}
          </section>
        )}
        <p className="text-sm">Review the proposed steps against your question. No experiments have been run here.</p>
        <p className="text-xs text-[var(--rp-muted)]">{plan.difficulty_rationale}</p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1 text-xs">
          <div className="p-3.5 rounded-xl bg-[var(--rp-surface-muted)] border border-[var(--rp-border)]">
            <strong className="block mb-1">Research Question</strong>
            {plan.research_question}
          </div>
          <div className="p-3.5 rounded-xl bg-[var(--rp-surface-muted)] border border-[var(--rp-border)]">
            <strong className="block mb-1">Hypothesis</strong>
            {plan.hypothesis}
          </div>
        </div>
      </div>

      {/* Highlighted Smoke Test Box */}
      <div
        className="rp-smoke-test rounded-2xl p-5 border space-y-3"
        style={{
          backgroundColor: "var(--rp-green-bg)",
          borderColor: "var(--rp-green-bd)",
          borderLeftWidth: "5px",
          borderLeftColor: "var(--rp-accent)",
        }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex items-center gap-2 font-bold text-base" style={{ color: "var(--rp-green-fg)" }}>
            <FlaskConical className="w-4 h-4" />
            First test
          </div>
          <span
            className="px-3 py-1 rounded-full text-xs font-semibold border"
            style={{
              backgroundColor: "var(--rp-surface-solid)",
              borderColor: "var(--rp-border)",
              color: "var(--rp-ink)",
            }}
          >
            Est. Runtime: {plan.smoke_test.estimated_runtime}
          </span>
        </div>

        <p className="text-xs sm:text-sm font-medium text-[var(--rp-ink)]">
          <strong>Objective:</strong> {plan.smoke_test.objective}
        </p>
        <p className="text-xs text-[var(--rp-ink)]">
          <strong>Minimal Dataset Slice:</strong> {plan.smoke_test.minimal_dataset_slice}
        </p>

        <div className="space-y-1.5 pt-1">
          {plan.smoke_test.steps.map((step, idx) => (
            <label key={idx} className="flex items-start gap-2.5 text-xs cursor-pointer text-[var(--rp-ink)]">
              <input
                type="checkbox"
                checked={Boolean(checkedSteps[idx])}
                onChange={() => toggleStep(idx)}
                className="mt-0.5"
              />
              <span className={checkedSteps[idx] ? "line-through opacity-65" : ""}>
                {idx + 1}. {step}
              </span>
            </label>
          ))}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2 text-xs">
          <div
            className="p-3 rounded-xl border"
            style={{
              backgroundColor: "var(--rp-surface-solid)",
              borderColor: "var(--rp-green-bd)",
              color: "var(--rp-green-fg)",
            }}
          >
            <strong>Success Signal:</strong> {plan.smoke_test.success_signal}
          </div>
          <div
            className="p-3 rounded-xl border"
            style={{
              backgroundColor: "var(--rp-red-bg)",
              borderColor: "var(--rp-red-bd)",
              color: "var(--rp-red-fg)",
            }}
          >
            <strong>Failure Signal:</strong> {plan.smoke_test.failure_signal}
          </div>
        </div>
      </div>

      {/* Baselines, Datasets, Metrics, Ablations */}
      <div className="rp-plan-sections grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <div
          className="rounded-2xl p-4 border space-y-2.5"
          style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}
        >
          <h2 className="font-serif-editorial text-base font-bold">Possible baselines</h2>
          <ul className="space-y-2">
            {plan.recommended_baselines.map((b, idx) => (
              <li key={idx} className="leading-relaxed">
                • <strong>{b.name}</strong>{" "}
                {b.paper_id && <span className="font-mono-code text-[var(--rp-muted)]">({b.paper_id})</span>} —{" "}
                <span className="text-[var(--rp-muted)]">{b.rationale}</span>
              </li>
            ))}
          </ul>
        </div>

        <div
          className="rounded-2xl p-4 border space-y-2.5"
          style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}
        >
          <h2 className="font-serif-editorial text-base font-bold">Comparison Experiment</h2>
          <p className="leading-relaxed text-[var(--rp-ink)]">{plan.comparison_experiment}</p>
        </div>

        <div
          className="rounded-2xl p-4 border space-y-2.5"
          style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}
        >
          <h2 className="font-serif-editorial text-base font-bold">Datasets</h2>
          <ul className="space-y-2">
            {plan.datasets.map((ds, idx) => (
              <li key={idx}>
                • <strong>{ds.name}</strong> (<em>{ds.task_or_domain}</em>) —{" "}
                <span className="text-[var(--rp-muted)]">{ds.reason}</span>
              </li>
            ))}
          </ul>
        </div>

        <div
          className="rounded-2xl p-4 border space-y-2.5"
          style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}
        >
          <h2 className="font-serif-editorial text-base font-bold">Evaluation Metrics</h2>
          <ul className="space-y-2">
            {plan.metrics.map((m, idx) => (
              <li key={idx}>
                • <strong>{m.name}</strong> ({m.higher_is_better ? "↑ Higher is better" : "↓ Lower is better"}) —{" "}
                <span className="text-[var(--rp-muted)]">{m.target_property}</span>
              </li>
            ))}
          </ul>
        </div>

        <div
          className="rounded-2xl p-4 border space-y-2.5"
          style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}
        >
          <h2 className="font-serif-editorial text-base font-bold">Ablation Study</h2>
          <ul className="space-y-2">
            {plan.ablations.map((abl, idx) => (
              <li key={idx}>
                • <strong>{abl.variant_name}</strong> (<code className="font-mono-code">{abl.component_modified}</code>)
                — <span className="text-[var(--rp-muted)]">{abl.expected_effect}</span>
              </li>
            ))}
          </ul>
        </div>

        <div
          className="rounded-2xl p-4 border space-y-2.5"
          style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}
        >
          <h2 className="font-serif-editorial text-base font-bold">Verified Code Availability & Failure Signals</h2>
          <div className="p-2.5 rounded-xl bg-[var(--rp-surface-muted)] border border-[var(--rp-border)]">
            {plan.code_availability.status === "verified" && plan.code_availability.verified_repos.length > 0 ? (
              <div className="space-y-1.5">
                <div className="font-semibold inline-flex items-center gap-1" style={{ color: "var(--rp-green-fg)" }}>
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  {plan.code_availability.display_message}
                </div>
                {plan.code_availability.verified_repos.map((repo) => (
                  <div key={repo.url}>
                    <a
                      href={repo.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-semibold hover:underline text-[var(--rp-accent)]"
                    >
                      {repo.repo_name}
                      <ExternalLink className="w-3 h-3" />
                    </a>
                    {repo.stars !== null && ` · ★ ${repo.stars.toLocaleString()}`} ({repo.verification_method})
                  </div>
                ))}
              </div>
            ) : (
              <span className="text-[var(--rp-muted)] font-semibold">
                {plan.code_availability.display_message}
              </span>
            )}
          </div>

          <ul className="space-y-1 pt-1">
            {plan.failure_signals.map((sig, idx) => (
              <li key={idx} className="text-[var(--rp-muted)]">
                • {sig}
              </li>
            ))}
          </ul>
        </div>
      </div>

      <details
        className="rounded-2xl p-4 border text-xs"
        style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}
      >
        <summary className="cursor-pointer font-bold text-sm">
          Supporting Evidence ({plan.supporting_evidence.length})
        </summary>
        <div className="mt-3">
          <EvidenceRefsList refs={plan.supporting_evidence} />
        </div>
      </details>
    </div>
  );
}
