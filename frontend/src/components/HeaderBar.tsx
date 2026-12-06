import { useState } from "react";
import { Download, KeyRound, Moon, RotateCcw, Sun, Activity, Trees, ChevronDown } from "lucide-react";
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
  snapshot, viewStage, theme, busy, onToggleTheme, onOpenRetrievalKeys,
  onNavigateStage, onChangeMode, onReset, onExportJson, onExportMarkdown,
}: Props) {
  const [healthOpen, setHealthOpen] = useState(false);
  const selectedDir = snapshot?.landscape?.directions.find((d) => d.direction_id === snapshot.selected_direction_id);
  const selectedIdea = snapshot?.ideas.find((i) => i.idea_id === snapshot.selected_idea_id);
  const canExportJson = Boolean(snapshot?.landscape);
  const canExportMd = Boolean(snapshot?.selected_idea_id && snapshot.research_plans_by_idea_id[snapshot.selected_idea_id]);
  const health = snapshot?.api_health;

  return (
    <header className="rp-header sticky top-0 z-30 border-b backdrop-blur-md" style={{ backgroundColor: "var(--rp-surface)", borderColor: "var(--rp-border)" }}>
      <div className="rp-header-inner">
        <button type="button" onClick={() => onNavigateStage(1)} className="rp-brand">
          <Trees className="w-5 h-5" aria-hidden="true" />
          <span className="font-serif-editorial">ResearchPilot</span>
        </button>

        {snapshot && (
          <nav className="rp-breadcrumbs" aria-label="Research progress">
            <button type="button" onClick={() => onNavigateStage(1)} aria-current={viewStage === 1 ? "page" : undefined}>Topic</button>
            {snapshot.landscape && <><span>/</span><button type="button" onClick={() => onNavigateStage(2)} aria-current={viewStage === 2 ? "page" : undefined}>Directions</button></>}
            {selectedDir && snapshot.key_paper_ids.length > 0 && <><span>/</span><button type="button" onClick={() => onNavigateStage(3)} aria-current={viewStage === 3 || viewStage === 4 ? "page" : undefined} title={selectedDir.name}>{selectedDir.name}</button></>}
            {selectedIdea && snapshot.research_plans_by_idea_id[selectedIdea.idea_id] && <><span>/</span><button type="button" onClick={() => onNavigateStage(5)} aria-current={viewStage === 5 ? "page" : undefined}>Plan</button></>}
          </nav>
        )}

        <details className="rp-tools-menu">
          <summary>Tools <ChevronDown className="w-4 h-4" /></summary>
          <div className="rp-tools-panel">
            {snapshot && (
              <>
                <div className="rp-tools-heading">RESEARCH MODE</div>
                <div className="rp-mode-switch" role="group" aria-label="Research mode">
                  {(["cached_demo", "live"] as RunMode[]).map((mode) => (
                    <button key={mode} type="button" disabled={busy} onClick={() => { if (snapshot.run_mode !== mode) onChangeMode(mode); }} aria-pressed={snapshot.run_mode === mode}>
                      {mode === "cached_demo" ? "Demo" : "Live"}
                    </button>
                  ))}
                </div>
                <button type="button" onClick={onOpenRetrievalKeys} className="rp-tool-row"><KeyRound className="w-4 h-4" /> Source keys</button>
              </>
            )}
            <button type="button" onClick={onToggleTheme} className="rp-tool-row">
              {theme === "paper" ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
              {theme === "paper" ? "Dark appearance" : "Light appearance"}
            </button>
            {health && <button type="button" onClick={() => setHealthOpen((prev) => !prev)} className="rp-tool-row"><Activity className="w-4 h-4" /> Connection status</button>}
            {healthOpen && health && (
              <div className="rp-health-summary">
                <div>LLM <strong>{health.llm_configured ? "Ready" : "Not configured"}</strong></div>
                <div>OpenAlex <strong>{health.openalex_has_key ? "Key active" : "Anonymous"}</strong></div>
                <div>arXiv <strong>Ready</strong></div>
                <div>Semantic Scholar <strong>{health.semantic_scholar_has_key ? "Key active" : "Skipped"}</strong></div>
                <div>GitHub <strong>{health.github_token_configured ? "Token active" : "Public API"}</strong></div>
              </div>
            )}
            {canExportJson && <button type="button" onClick={onExportJson} className="rp-tool-row"><Download className="w-4 h-4" /> Export session (.json)</button>}
            {canExportMd && <button type="button" onClick={onExportMarkdown} className="rp-tool-row"><Download className="w-4 h-4" /> Export plan (.md)</button>}
            {snapshot && <button type="button" disabled={busy} onClick={onReset} className="rp-tool-row rp-tool-danger"><RotateCcw className="w-4 h-4" /> Reset session</button>}
          </div>
        </details>
      </div>
    </header>
  );
}
