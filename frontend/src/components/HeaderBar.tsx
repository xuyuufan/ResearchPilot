import { useState } from "react";
import { Download, KeyRound, Moon, RotateCcw, Sun, Activity, Trees } from "lucide-react";
import type { RunMode, SessionSnapshot, WorkflowStage } from "../types/api";

interface Props {
  snapshot: SessionSnapshot | null;
  viewStage: WorkflowStage;
  theme: "paper" | "midnight";
  busy: boolean;
  onToggleTheme: () => void;
  onOpenRetrievalKeys: () => void;
  onNavigateStage: (stage: WorkflowStage) => void;
  onChangeMode: (mode: RunMode) => void;
  onReset: () => void;
  onExportJson: () => void;
  onExportMarkdown: () => void;
}

export function HeaderBar({
  snapshot,
  viewStage,
  theme,
  busy,
  onToggleTheme,
  onOpenRetrievalKeys,
  onNavigateStage,
  onChangeMode,
  onReset,
  onExportJson,
  onExportMarkdown,
}: Props) {
  const [healthOpen, setHealthOpen] = useState(false);

  const selectedDir = snapshot?.landscape?.directions.find(
    (d) => d.direction_id === snapshot.selected_direction_id
  );
  const selectedIdea = snapshot?.ideas.find((i) => i.idea_id === snapshot.selected_idea_id);
  const canExportJson = Boolean(snapshot?.landscape);
  const canExportMd = Boolean(
    snapshot?.selected_idea_id && snapshot.research_plans_by_idea_id[snapshot.selected_idea_id]
  );
  const health = snapshot?.api_health;

  return (
    <header
      className="sticky top-0 z-30 border-b backdrop-blur-md px-4 sm:px-6 py-2.5"
      style={{
        backgroundColor: "var(--rp-surface)",
        borderColor: "var(--rp-border)",
      }}
    >
      <div className="max-w-[1400px] mx-auto flex flex-wrap items-center justify-between gap-3">
        {/* Left: Brand + Interactive Breadcrumbs */}
        <div className="flex flex-wrap items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => onNavigateStage(1)}
            className="flex items-center gap-2 cursor-pointer"
          >
            <span
              className="w-8 h-8 rounded-xl flex items-center justify-center shadow-sm"
              style={{ backgroundColor: "var(--rp-accent)", color: "var(--rp-accent-fg)" }}
            >
              <Trees className="w-4 h-4" />
            </span>
            <span className="font-serif-editorial font-bold text-base tracking-tight">
              ResearchPilot
            </span>
          </button>

          {snapshot && (
            <nav
              className="flex flex-wrap items-center gap-1.5 text-xs pl-3 border-l"
              style={{ borderColor: "var(--rp-border)" }}
            >
              <button
                type="button"
                onClick={() => onNavigateStage(1)}
                className="cursor-pointer hover:underline"
                style={{
                  color: viewStage === 1 ? "var(--rp-ink)" : "var(--rp-muted)",
                  fontWeight: viewStage === 1 ? 700 : 500,
                }}
              >
                {snapshot.topic ? `Seed: ${snapshot.topic}` : "1. Seed"}
              </button>

              {snapshot.landscape && (
                <>
                  <span className="text-[var(--rp-muted)]">/</span>
                  <button
                    type="button"
                    onClick={() => onNavigateStage(2)}
                    className="cursor-pointer hover:underline"
                    style={{
                      color: viewStage === 2 ? "var(--rp-accent)" : "var(--rp-muted)",
                      fontWeight: viewStage === 2 ? 700 : 500,
                    }}
                  >
                    Canopy ({snapshot.landscape.directions.length})
                  </button>
                </>
              )}

              {selectedDir && snapshot.key_paper_ids.length > 0 && (
                <>
                  <span className="text-[var(--rp-muted)]">/</span>
                  <button
                    type="button"
                    onClick={() => onNavigateStage(3)}
                    className="cursor-pointer hover:underline"
                    style={{
                      color: viewStage === 3 || viewStage === 4 ? "var(--rp-accent)" : "var(--rp-muted)",
                      fontWeight: viewStage === 3 || viewStage === 4 ? 700 : 500,
                    }}
                  >
                    {selectedDir.name}
                  </button>
                </>
              )}

              {selectedIdea && snapshot.research_plans_by_idea_id[selectedIdea.idea_id] && (
                <>
                  <span className="text-[var(--rp-muted)]">/</span>
                  <button
                    type="button"
                    onClick={() => onNavigateStage(5)}
                    className="cursor-pointer hover:underline truncate max-w-[200px]"
                    style={{
                      color: viewStage === 5 ? "var(--rp-ink)" : "var(--rp-muted)",
                      fontWeight: viewStage === 5 ? 700 : 500,
                    }}
                  >
                    Plan: {selectedIdea.dimension_label}
                  </button>
                </>
              )}
            </nav>
          )}
        </div>

        {/* Right: Mode Toggle, Source Keys, Theme, API Health, Exports, Reset */}
        <div className="flex flex-wrap items-center gap-2 text-xs relative">
          {snapshot && (
            <button
              type="button"
              onClick={onOpenRetrievalKeys}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border font-semibold cursor-pointer hover:opacity-85 bg-[var(--rp-surface-solid)] border-[var(--rp-border)]"
              title="Optional OpenAlex, Semantic Scholar & GitHub keys (arXiv needs no key)"
            >
              {(health?.openalex_has_key || health?.semantic_scholar_has_key || health?.github_token_configured) && (
                <span className="w-2 h-2 rounded-full" style={{ backgroundColor: "#16A34A" }} />
              )}
              <KeyRound className="w-3.5 h-3.5" />
              <span>Source Keys</span>
            </button>
          )}

          {snapshot && (
            <div
              className="inline-flex rounded-lg border p-0.5"
              style={{ backgroundColor: "var(--rp-surface-muted)", borderColor: "var(--rp-border)" }}
            >
              {(["cached_demo", "live"] as RunMode[]).map((mode) => {
                const active = snapshot.run_mode === mode;
                return (
                  <button
                    key={mode}
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      if (!active) onChangeMode(mode);
                    }}
                    className="px-2.5 py-1 rounded-md font-semibold cursor-pointer transition-colors disabled:opacity-60"
                    style={
                      active
                        ? { backgroundColor: "var(--rp-accent)", color: "var(--rp-accent-fg)" }
                        : { color: "var(--rp-muted)" }
                    }
                  >
                    {mode === "cached_demo" ? "Cached Demo" : "Live Mode"}
                  </button>
                );
              })}
            </div>
          )}

          <button
            type="button"
            onClick={onToggleTheme}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border font-semibold cursor-pointer bg-[var(--rp-surface-solid)] border-[var(--rp-border)]"
            title="Switch Botanical Paper Light / Midnight Canopy Dark"
          >
            {theme === "paper" ? <Moon className="w-3.5 h-3.5" /> : <Sun className="w-3.5 h-3.5" />}
            <span className="hidden sm:inline">{theme === "paper" ? "Midnight" : "Paper"}</span>
          </button>

          {health && (
            <div className="relative">
              <button
                type="button"
                onClick={() => setHealthOpen((prev) => !prev)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border font-semibold cursor-pointer bg-[var(--rp-surface-solid)] border-[var(--rp-border)]"
              >
                <Activity className="w-3.5 h-3.5" />
                <span className="hidden md:inline">API</span>
              </button>
              {healthOpen && (
                <div
                  className="absolute right-0 mt-2 w-72 rounded-xl border p-3.5 space-y-1.5 z-50 shadow-xl text-xs"
                  style={{
                    backgroundColor: "var(--rp-surface-solid)",
                    borderColor: "var(--rp-border-strong)",
                  }}
                >
                  <div className="font-bold pb-1 border-b border-[var(--rp-border)]">API Readiness</div>
                  <div className="flex justify-between">
                    <span className="text-[var(--rp-muted)]">LLM ({health.llm_provider}/{health.llm_model})</span>
                    <strong>{health.llm_configured ? "Ready" : "Server .env not set"}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--rp-muted)]">OpenAlex</span>
                    <strong>{health.openalex_has_key ? "Free Key" : "Anon ($0.10/d)"}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--rp-muted)]">arXiv PDF</span>
                    <strong>Ready (No Key)</strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--rp-muted)]">Semantic Scholar</span>
                    <strong>{health.semantic_scholar_has_key ? "Key Active" : "Skipped"}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--rp-muted)]">GitHub Verify</span>
                    <strong>{health.github_token_configured ? "Token" : "Public API"}</strong>
                  </div>
                  <div className="pt-2 border-t border-[var(--rp-border)]">
                    <button
                      type="button"
                      onClick={() => {
                        setHealthOpen(false);
                        onOpenRetrievalKeys();
                      }}
                      className="w-full py-1.5 rounded-lg font-semibold cursor-pointer text-center"
                      style={{
                        backgroundColor: "var(--rp-accent-soft)",
                        color: "var(--rp-accent)",
                      }}
                    >
                      Configure Source Keys (OpenAlex / S2) →
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {canExportJson && (
            <button
              type="button"
              onClick={onExportJson}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border font-semibold cursor-pointer bg-[var(--rp-surface-solid)] border-[var(--rp-border)]"
            >
              <Download className="w-3.5 h-3.5" />
              .json
            </button>
          )}
          {canExportMd && (
            <button
              type="button"
              onClick={onExportMarkdown}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg font-semibold cursor-pointer"
              style={{ backgroundColor: "var(--rp-accent)", color: "var(--rp-accent-fg)" }}
            >
              <Download className="w-3.5 h-3.5" />
              .md
            </button>
          )}

          {snapshot && (
            <button
              type="button"
              disabled={busy}
              onClick={onReset}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border font-semibold cursor-pointer bg-[var(--rp-surface-solid)] border-[var(--rp-border)] disabled:opacity-50"
              title="Reset Session"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
