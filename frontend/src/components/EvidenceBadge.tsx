import type { EvidenceLevel, EvidenceRef, OverlapLevel, RatingLevel, DifficultyLevel } from "../types/api";

export function EvidenceBadge({ level }: { level: EvidenceLevel }) {
  if (level === "full_text") {
    return (
      <span
        className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border"
        style={{
          backgroundColor: "var(--rp-green-bg)",
          color: "var(--rp-green-fg)",
          borderColor: "var(--rp-green-bd)",
        }}
      >
        <span className="w-2 h-2 rounded-full" style={{ backgroundColor: "var(--rp-green-fg)" }} />
        Full text available
      </span>
    );
  }
  if (level === "abstract_only") {
    return (
      <span
        className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border"
        style={{
          backgroundColor: "var(--rp-amber-bg)",
          color: "var(--rp-amber-fg)",
          borderColor: "var(--rp-amber-bd)",
        }}
      >
        <span className="w-2 h-2 rounded-full" style={{ backgroundColor: "var(--rp-amber-fg)" }} />
        Abstract only
      </span>
    );
  }
  return (
    <span
      className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border"
      style={{
        backgroundColor: "var(--rp-surface-muted)",
        color: "var(--rp-muted)",
        borderColor: "var(--rp-border)",
      }}
    >
      <span className="w-2 h-2 rounded-full bg-slate-400" />
      Metadata only
    </span>
  );
}

export function OverlapBadge({ level }: { level: OverlapLevel }) {
  return <span className="rp-origin">Preliminary overlap: {level}</span>;
}

export function RatingBadge({ label, value }: {
  label: string;
  value: RatingLevel | DifficultyLevel;
}) {
  return <span className="rp-origin">{label}: {value}</span>;
}

export function EvidenceRefsList({
  refs,
  emptyText = "No grounded citations available.",
}: {
  refs: EvidenceRef[];
  emptyText?: string;
}) {
  if (!refs.length) {
    return <p className="text-xs text-[var(--rp-muted)]">{emptyText}</p>;
  }
  return (
    <div className="space-y-2">
      {refs.map((ref, idx) => {
        const loc =
          ref.evidence_level === "full_text"
            ? [
                ref.section ? `Section: ${ref.section}` : null,
                ref.page_numbers.length ? `Pages: ${ref.page_numbers.join(", ")}` : null,
              ]
                .filter(Boolean)
                .join(" · ") || "Full-text grounded"
            : ref.evidence_level === "abstract_only"
            ? "Abstract-level evidence (no page numbers)"
            : "Metadata-only evidence (no page numbers)";

        return (
          <div
            key={`${ref.paper_id}-${idx}`}
            className="p-3 rounded-xl border text-xs space-y-1"
            style={{
              backgroundColor: "var(--rp-surface-muted)",
              borderColor: "var(--rp-border)",
            }}
          >
            <div className="flex flex-wrap items-center gap-2">
              <EvidenceBadge level={ref.evidence_level} />
              <strong className="text-[var(--rp-ink)]">{ref.paper_title}</strong>
              <span className="font-mono-code text-[11px] text-[var(--rp-muted)]">({ref.paper_id})</span>
            </div>
            <div className="text-[11px] text-[var(--rp-muted)]">{loc}</div>
            <p className="text-[var(--rp-ink)] leading-relaxed">{ref.quote_or_claim}</p>
          </div>
        );
      })}
    </div>
  );
}
