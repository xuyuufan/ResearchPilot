import { useState } from "react";
import { X, ExternalLink } from "lucide-react";
import type { Paper } from "../types/api";
import { EvidenceBadge } from "./EvidenceBadge";

interface Props {
  papers: Paper[];
  onClose: () => void;
}

export function AllPapersModal({ papers, onClose }: Props) {
  const [searchQuery, setSearchQuery] = useState("");
  const searchTerm = searchQuery.trim().toLowerCase();
  const visiblePapers = searchTerm
    ? papers.filter((paper) => paper.title.toLowerCase().includes(searchTerm))
    : papers;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
      <div
        className="w-full max-w-4xl max-h-[85vh] rounded-2xl border flex flex-col overflow-hidden"
        style={{
          backgroundColor: "var(--rp-surface-solid)",
          borderColor: "var(--rp-border-strong)",
          boxShadow: "var(--rp-shadow)",
        }}
      >
        <div
          className="px-5 py-3.5 border-b flex shrink-0 items-center justify-between"
          style={{ borderColor: "var(--rp-border)" }}
        >
          <div>
            <h2 className="font-serif-editorial text-lg font-bold">
              All Retrieved Papers ({papers.length})
            </h2>
            <p className="text-xs text-[var(--rp-muted)]">
              Metadata and abstracts sourced from OpenAlex / arXiv / Semantic Scholar
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg border cursor-pointer border-[var(--rp-border)]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="px-5 py-3 shrink-0 border-b border-[var(--rp-border)]">
          <label className="block text-sm font-medium text-[var(--rp-ink)]">
            Search by title
            <input
              type="search"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              className="mt-1.5 block w-full rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface-muted)] px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-[var(--rp-accent)]"
            />
          </label>
          <p role="status" className="mt-2 text-xs text-[var(--rp-muted)] empty:mt-0">
            {searchTerm &&
              (visiblePapers.length > 0
                ? `Showing ${visiblePapers.length} of ${papers.length} papers`
                : "No papers match your search.")}
          </p>
        </div>

        <div className="p-5 overflow-y-auto space-y-3">
          {visiblePapers.map((paper) => (
            <div
              key={paper.paper_id}
              className="p-4 rounded-xl border space-y-2"
              style={{
                backgroundColor: "var(--rp-surface-muted)",
                borderColor: "var(--rp-border)",
              }}
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="font-bold text-sm text-[var(--rp-ink)]">
                  {paper.paper_url ? (
                    <a
                      href={paper.paper_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 hover:underline"
                    >
                      {paper.title}
                      <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                    </a>
                  ) : (
                    paper.title
                  )}
                </div>
                <EvidenceBadge level={paper.evidence_level} />
              </div>

              <div className="text-xs text-[var(--rp-muted)]">
                {paper.authors.slice(0, 5).join(", ")}
                {paper.authors.length > 5 ? ", et al." : ""} · {paper.year ?? "n.d."} ·{" "}
                {paper.citation_count > 0 && <>{paper.citation_count} citations · </>}
                <span className="font-mono-code">{paper.paper_id}</span>
              </div>

              {paper.abstract && (
                <p className="text-xs text-[var(--rp-ink)] leading-relaxed">{paper.abstract}</p>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
