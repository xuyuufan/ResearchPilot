import { useState, type FormEvent } from "react";
import { Sparkles, Sprout } from "lucide-react";
import type { SessionSnapshot } from "../types/api";

interface Props {
  snapshot: SessionSnapshot;
  busy: boolean;
  onExplore: (topic: string) => void;
}

const EXAMPLES = [
  "Retrieval-Augmented Generation",
  "Test-Time Compute Scaling",
  "Parameter-Efficient RL Transfer",
];

export function SeedStage({ snapshot, busy, onExplore }: Props) {
  const [topic, setTopic] = useState(snapshot.topic || "Retrieval-Augmented Generation");
  const isCached = snapshot.run_mode === "cached_demo";

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (topic.trim()) onExplore(topic.trim());
  };

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-14 sm:py-20 text-center space-y-6 anim-fade-up">
      <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full text-xs font-semibold border bg-[var(--rp-accent-soft)] text-[var(--rp-accent)] border-[var(--rp-border-strong)]">
        <Sprout className="w-3.5 h-3.5" />
        Explore · Diversify · Validate (CS / AI / ML)
      </div>

      <h1 className="font-serif-editorial text-3xl sm:text-5xl font-bold leading-tight tracking-tight">
        What research topic would you like to explore?
      </h1>

      <p className="text-sm sm:text-base text-[var(--rp-muted)] max-w-xl mx-auto leading-relaxed">
        Plant a broad topic as the trunk. ResearchPilot retrieves real abstracts via OpenAlex & arXiv,
        grows a living canopy of sub-directions, reads key papers in full, diverges into 4 orthogonal ideas,
        and generates an actionable smoke-test plan.
      </p>

      <form
        onSubmit={handleSubmit}
        className="p-2 rounded-2xl border flex flex-col sm:flex-row items-stretch sm:items-center gap-2 backdrop-blur-md"
        style={{
          backgroundColor: "var(--rp-surface)",
          borderColor: "var(--rp-border-strong)",
          boxShadow: "var(--rp-shadow)",
        }}
      >
        <input
          type="text"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="e.g., Retrieval-Augmented Generation"
          className="flex-1 bg-transparent px-4 py-3 text-sm sm:text-base outline-none text-[var(--rp-ink)]"
        />
        <button
          type="submit"
          disabled={busy || !topic.trim()}
          className="inline-flex items-center justify-center gap-2 px-6 py-3 rounded-xl text-sm font-bold cursor-pointer transition-opacity hover:opacity-90 disabled:opacity-50"
          style={{
            backgroundColor: "var(--rp-accent)",
            color: "var(--rp-accent-fg)",
          }}
        >
          <Sparkles className="w-4 h-4" />
          {busy ? "Growing Research Tree…" : "Grow Research Tree →"}
        </button>
      </form>

      <div className="flex flex-wrap justify-center gap-2 text-xs">
        {EXAMPLES.map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => setTopic(item)}
            className="px-3 py-1.5 rounded-full border cursor-pointer transition-colors hover:border-[var(--rp-border-strong)]"
            style={{
              backgroundColor: "var(--rp-surface)",
              borderColor: "var(--rp-border)",
              color: topic === item ? "var(--rp-accent)" : "var(--rp-muted)",
              fontWeight: topic === item ? 700 : 500,
            }}
          >
            {item}
          </button>
        ))}
      </div>

      <div
        className="max-w-xl mx-auto p-3.5 rounded-xl border text-xs text-left leading-relaxed"
        style={{
          backgroundColor: "var(--rp-surface-muted)",
          borderColor: "var(--rp-border)",
          color: "var(--rp-muted)",
        }}
      >
        {isCached ? (
          <>
            <strong className="text-[var(--rp-ink)]">Cached Demo Mode (Offline):</strong> Clicking{" "}
            <strong>Grow Research Tree</strong> loads the curated{" "}
            <code className="font-mono-code">Retrieval-Augmented Generation</code> fixture with 18 real papers, 4
            branches, 3 full-text excerpts + 1 PDF upload fallback, 4 prior-art checked ideas, and 4 complete plans.
          </>
        ) : (
          <>
            <strong className="text-[var(--rp-ink)]">Live Mode Active:</strong> Will query OpenAlex + arXiv + FastEmbed
            RAG and synthesize directions with{" "}
            <code className="font-mono-code">
              {snapshot.api_health.llm_provider}/{snapshot.api_health.llm_model}
            </code>
            .
            {!snapshot.api_health.llm_configured && (
              <span>
                {" "}
                Server-side LLM key is not configured in backend <code className="font-mono-code">.env</code> yet; switch
                to Cached Demo for offline preview.
              </span>
            )}
          </>
        )}
      </div>
    </div>
  );
}
