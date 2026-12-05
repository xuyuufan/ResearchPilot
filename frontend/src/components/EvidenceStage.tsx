import { useState, type DragEvent } from "react";
import { FileUp, RotateCcw, SlidersHorizontal, ArrowRight, ShieldCheck } from "lucide-react";
import type {
  FullTextAcquisitionResult,
  Paper,
  ServiceError,
  SessionSnapshot,
} from "../types/api";
import { EvidenceBadge } from "./EvidenceBadge";

interface Props {
  snapshot: SessionSnapshot;
  busy: boolean;
  uploadErrors: Record<string, ServiceError>;
  onUploadPdf: (paperId: string, file: File) => void;
  onRevertUpload: (paperId: string) => void;
  onUpdateKeyPapers: (keyPaperIds: string[]) => void;
  onRestoreCachedEvidence: () => void;
  onProceedToIdeation: (allowUploadedTextToLlm: boolean, forceLive: boolean) => void;
  onOpenRetrievalKeys: () => void;
}

export function EvidenceStage({
  snapshot,
  busy,
  uploadErrors,
  onUploadPdf,
  onRevertUpload,
  onUpdateKeyPapers,
  onRestoreCachedEvidence,
  onProceedToIdeation,
  onOpenRetrievalKeys,
}: Props) {
  const [selectorOpen, setSelectorOpen] = useState(false);
  const [draftKeyIds, setDraftKeyIds] = useState<string[]>(snapshot.key_paper_ids);
  const [dragPaperId, setDragPaperId] = useState<string | null>(null);
  const [consentChecked, setConsentChecked] = useState(false);

  const direction = snapshot.landscape?.directions.find(
    (d) => d.direction_id === snapshot.selected_direction_id
  );
  const fullCount = snapshot.key_paper_ids.filter(
    (pid) => snapshot.fulltext_results[pid]?.status === "acquired"
  ).length;
  const missingCount = snapshot.key_paper_ids.length - fullCount;
  const isCached = snapshot.run_mode === "cached_demo";
  const needsConsent = snapshot.has_uploaded_evidence && (!isCached || !snapshot.cached_evidence_matches);

  const handleTogglePaper = (pid: string) => {
    setDraftKeyIds((prev) =>
      prev.includes(pid) ? prev.filter((item) => item !== pid) : [...prev, pid]
    );
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>, pid: string) => {
    event.preventDefault();
    setDragPaperId(null);
    const file = event.dataTransfer.files?.[0];
    if (file) onUploadPdf(pid, file);
  };

  return (
    <div className="space-y-5 anim-slide-right">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-widest text-[var(--rp-accent)]">
            Stage 3 · Key Papers & Evidence Acquisition
          </div>
          <h1 className="font-serif-editorial text-2xl sm:text-3xl font-bold mt-0.5">
            {direction?.name ?? "Selected Direction"} — Key Evidence
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="px-3 py-1 rounded-full border bg-[var(--rp-surface)] border-[var(--rp-border)] font-semibold">
            {snapshot.key_paper_ids.length} Key Papers
          </span>
          <span
            className="px-3 py-1 rounded-full border font-semibold"
            style={{
              backgroundColor: "var(--rp-green-bg)",
              color: "var(--rp-green-fg)",
              borderColor: "var(--rp-green-bd)",
            }}
          >
            {fullCount} Full Text Ready
          </span>
          {missingCount > 0 && (
            <span
              className="px-3 py-1 rounded-full border font-semibold"
              style={{
                backgroundColor: "var(--rp-amber-bg)",
                color: "var(--rp-amber-fg)",
                borderColor: "var(--rp-amber-bd)",
              }}
            >
              {missingCount} Abstract / Metadata Only
            </span>
          )}
          <button
            type="button"
            onClick={() => {
              setDraftKeyIds(snapshot.key_paper_ids);
              setSelectorOpen((v) => !v);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full border font-semibold cursor-pointer bg-[var(--rp-surface)] border-[var(--rp-border)]"
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            Adjust Key Papers
          </button>
        </div>
      </div>

      {/* Optional Key Paper Selector */}
      {selectorOpen && (
        <div
          className="rounded-2xl p-4 border space-y-3"
          style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border-strong)" }}
        >
          <div className="flex items-center justify-between text-xs">
            <strong>Select 2 to 4 key papers for deep reading:</strong>
            <span className="text-[var(--rp-muted)]">Selected: {draftKeyIds.length} / 4</span>
          </div>
          <div className="max-h-56 overflow-y-auto space-y-1.5 pr-1">
            {snapshot.paper_order.map((pid) => {
              const paper = snapshot.papers_by_id[pid];
              if (!paper) return null;
              const checked = draftKeyIds.includes(pid);
              return (
                <label
                  key={pid}
                  className="flex items-start gap-2.5 p-2 rounded-lg border text-xs cursor-pointer"
                  style={{
                    backgroundColor: checked ? "var(--rp-accent-soft)" : "var(--rp-surface-muted)",
                    borderColor: checked ? "var(--rp-border-strong)" : "var(--rp-border)",
                  }}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={!checked && draftKeyIds.length >= 4}
                    onChange={() => handleTogglePaper(pid)}
                    className="mt-0.5"
                  />
                  <span className="flex-1">
                    <strong>{paper.title}</strong> ({paper.year ?? "n.d."})
                  </span>
                </label>
              );
            })}
          </div>
          <div className="flex justify-end gap-2 text-xs">
            <button
              type="button"
              onClick={() => setSelectorOpen(false)}
              className="px-3 py-1.5 rounded-lg border cursor-pointer border-[var(--rp-border)]"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={busy || draftKeyIds.length < 2 || draftKeyIds.length > 4}
              onClick={() => {
                onUpdateKeyPapers(draftKeyIds);
                setSelectorOpen(false);
              }}
              className="px-4 py-1.5 rounded-lg font-bold cursor-pointer disabled:opacity-50"
              style={{ backgroundColor: "var(--rp-accent)", color: "var(--rp-accent-fg)" }}
            >
              Apply Selection
            </button>
          </div>
        </div>
      )}

      {/* Key Paper Cards */}
      <div className="space-y-3.5">
        {snapshot.key_paper_ids.map((pid) => {
          const paper: Paper | undefined = snapshot.papers_by_id[pid];
          if (!paper) return null;
          const result: FullTextAcquisitionResult | undefined = snapshot.fulltext_results[pid];
          const isAcquired = result?.status === "acquired" && result.parsed_full_text !== null;
          const inlineError = uploadErrors[pid] ?? (!isAcquired ? result?.error : null);

          return (
            <div
              key={pid}
              className="rounded-2xl p-4 sm:p-5 border space-y-3"
              style={{
                backgroundColor: "var(--rp-surface)",
                borderColor: isAcquired ? "var(--rp-border)" : "var(--rp-amber-bd)",
                boxShadow: "var(--rp-shadow)",
              }}
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="space-y-1">
                  <h2 className="font-bold text-sm sm:text-base text-[var(--rp-ink)]">
                    {paper.paper_url ? (
                      <a href={paper.paper_url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                        {paper.title}
                      </a>
                    ) : (
                      paper.title
                    )}
                  </h2>
                  <div className="text-xs text-[var(--rp-muted)]">
                    {paper.authors.slice(0, 5).join(", ")}
                    {paper.authors.length > 5 ? ", et al." : ""} · {paper.year ?? "n.d."} ·{" "}
                    {paper.citation_count > 0 && <>{paper.citation_count} citations · </>}
                    <span className="font-mono-code">{paper.paper_id}</span>
                  </div>
                </div>
                <EvidenceBadge level={paper.evidence_level} />
              </div>

              {isAcquired && result?.parsed_full_text ? (
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--rp-muted)]">
                    <span>
                      Acquired via <strong className="text-[var(--rp-ink)]">{result.origin}</strong> ·{" "}
                      {result.parsed_full_text.page_count} pages ·{" "}
                      {result.parsed_full_text.total_chars.toLocaleString()} chars ·{" "}
                      {result.parsed_full_text.sections.length} sections
                    </span>
                    {result.origin === "user_upload" && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onRevertUpload(pid)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border font-semibold cursor-pointer bg-[var(--rp-surface-solid)] border-[var(--rp-border)] text-[var(--rp-ink)]"
                      >
                        <RotateCcw className="w-3 h-3" />
                        Remove Uploaded PDF (Revert to Abstract)
                      </button>
                    )}
                  </div>

                  {paper.abstract && (
                    <details className="text-xs rounded-xl p-3 bg-[var(--rp-surface-muted)] border border-[var(--rp-border)]">
                      <summary className="cursor-pointer font-semibold text-[var(--rp-ink)]">
                        Abstract & Parsed Sections ({result.parsed_full_text.sections.length})
                      </summary>
                      <p className="mt-2 leading-relaxed text-[var(--rp-muted)]">{paper.abstract}</p>
                      <ul className="mt-2 space-y-1 text-[var(--rp-ink)]">
                        {result.parsed_full_text.sections.slice(0, 6).map((sec) => (
                          <li key={sec.section_id}>
                            • <strong>{sec.heading}</strong> (pages {sec.page_start}–{sec.page_end},{" "}
                            {sec.char_count.toLocaleString()} chars)
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>
              ) : (
                <div className="space-y-2.5">
                  {paper.abstract && (
                    <p className="text-xs text-[var(--rp-muted)] leading-relaxed p-3 rounded-xl bg-[var(--rp-surface-muted)] border border-[var(--rp-border)]">
                      {paper.abstract}
                    </p>
                  )}

                  {/* Strict Conditional Drag-and-Drop PDF Uploader */}
                  <div
                    onDragOver={(e) => {
                      e.preventDefault();
                      setDragPaperId(pid);
                    }}
                    onDragLeave={() => setDragPaperId(null)}
                    onDrop={(e) => handleDrop(e, pid)}
                    className="rounded-xl p-4 border-2 border-dashed transition-colors flex flex-wrap items-center justify-between gap-3"
                    style={{
                      backgroundColor: dragPaperId === pid ? "var(--rp-accent-soft)" : "var(--rp-amber-bg)",
                      borderColor: dragPaperId === pid ? "var(--rp-accent)" : "var(--rp-amber-bd)",
                    }}
                  >
                    <div className="space-y-1 text-xs">
                      <div className="font-bold" style={{ color: "var(--rp-amber-fg)" }}>
                        Full text unavailable — please upload the PDF for deeper analysis.
                      </div>
                      <p className="text-[var(--rp-muted)]">
                        Have university library access? Drag & drop a text-readable PDF here (max 25 MB, parsed strictly in memory).
                      </p>
                    </div>

                    <label
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold cursor-pointer border shadow-xs"
                      style={{
                        backgroundColor: "var(--rp-surface-solid)",
                        borderColor: "var(--rp-border-strong)",
                        color: "var(--rp-ink)",
                      }}
                    >
                      <FileUp className="w-3.5 h-3.5" />
                      Browse Library PDF
                      <input
                        type="file"
                        accept=".pdf,application/pdf"
                        className="hidden"
                        disabled={busy}
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          e.target.value = "";
                          if (file) onUploadPdf(pid, file);
                        }}
                      />
                    </label>
                  </div>

                  {inlineError && result?.status !== "unavailable" && (
                    <div
                      className="p-2.5 rounded-lg border text-xs font-medium"
                      style={{
                        backgroundColor: "var(--rp-red-bg)",
                        color: "var(--rp-red-fg)",
                        borderColor: "var(--rp-red-bd)",
                      }}
                    >
                      [{inlineError.code}] {inlineError.message}
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Non-blocking Guidance + Upload Consent + CTA */}
      <div
        className="rounded-2xl p-4 border space-y-3"
        style={{
          backgroundColor: "var(--rp-surface-muted)",
          borderColor: "var(--rp-border)",
        }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--rp-muted)]">
          <p>
            Uploading institutional/library PDFs is recommended for deeper method &amp; limitation analysis, or you can
            continue with abstract-level evidence.
          </p>
          <button
            type="button"
            onClick={onOpenRetrievalKeys}
            className="px-2.5 py-1 rounded-lg font-semibold border cursor-pointer bg-[var(--rp-surface-solid)] text-[var(--rp-accent)] border-[var(--rp-border-strong)] shrink-0"
          >
            Add OpenAlex / S2 Key (Auto-PDF) →
          </button>
        </div>

        {needsConsent && (
          <label
            className="flex items-start gap-2.5 p-3 rounded-xl border text-xs cursor-pointer"
            style={{
              backgroundColor: "var(--rp-surface-solid)",
              borderColor: "var(--rp-border-strong)",
            }}
          >
            <input
              type="checkbox"
              checked={consentChecked}
              onChange={(e) => setConsentChecked(e.target.checked)}
              className="mt-0.5"
            />
            <span className="leading-relaxed">
              <strong className="inline-flex items-center gap-1 text-[var(--rp-ink)]">
                <ShieldCheck className="w-3.5 h-3.5 text-[var(--rp-accent)]" />
                Live Provider Consent (L-22):
              </strong>{" "}
              Allow sending extracted text from uploaded PDF(s) to{" "}
              <code className="font-mono-code">
                {snapshot.api_health.llm_provider}/{snapshot.api_health.llm_model}
              </code>{" "}
              for Stage 4 analysis. Raw PDF bytes and filenames are never sent or exported.
            </span>
          </label>
        )}

        {isCached && !snapshot.cached_evidence_matches ? (
          <div className="flex flex-wrap gap-2.5">
            <button
              type="button"
              disabled={busy}
              onClick={onRestoreCachedEvidence}
              className="px-4 py-2.5 rounded-xl text-xs font-bold border cursor-pointer bg-[var(--rp-surface-solid)] border-[var(--rp-border-strong)]"
            >
              Restore Cached Evidence & Continue Offline
            </button>
            {snapshot.api_health.llm_configured ? (
              <button
                type="button"
                disabled={busy || (needsConsent && !consentChecked)}
                onClick={() => onProceedToIdeation(consentChecked, true)}
                className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl text-xs font-bold cursor-pointer disabled:opacity-50"
                style={{ backgroundColor: "var(--rp-accent)", color: "var(--rp-accent-fg)" }}
              >
                Analyze Updated Evidence Live
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            ) : (
              <span className="text-xs text-[var(--rp-muted)] self-center">
                Configure <code className="font-mono-code">LLM_API_KEY</code> to analyze newly uploaded PDFs live.
              </span>
            )}
          </div>
        ) : (
          <div className="flex justify-end">
            <button
              type="button"
              disabled={busy || (needsConsent && !consentChecked)}
              onClick={() => onProceedToIdeation(consentChecked, false)}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-xs sm:text-sm font-bold cursor-pointer transition-opacity hover:opacity-90 disabled:opacity-50"
              style={{ backgroundColor: "var(--rp-accent)", color: "var(--rp-accent-fg)" }}
            >
              {busy ? "Analyzing & Generating 4 Ideas…" : "Continue to Deep Analysis & 4 Ideas"}
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
