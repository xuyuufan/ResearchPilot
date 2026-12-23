import type { SessionSnapshot, WorkflowStage } from "../../types/api";

interface Props {
  snapshot: SessionSnapshot;
  viewStage: WorkflowStage;
  onBackToCanopy: () => void;
  onNavigateStage: (stage: WorkflowStage) => void;
  onSelectIdeaTab: (ideaId: string) => void;
  onOpenAllPapers: () => void;
}

export function BranchSpine({
  snapshot,
  viewStage,
  onBackToCanopy,
  onNavigateStage,
  onSelectIdeaTab,
  onOpenAllPapers,
}: Props) {
  const direction = snapshot.landscape?.directions.find(
    (d) => d.direction_id === snapshot.selected_direction_id
  );
  const fullCount = snapshot.key_paper_ids.filter(
    (pid) => snapshot.fulltext_results[pid]?.status === "acquired"
  ).length;
  const plannedIdeas = snapshot.ideas.filter((idea) => snapshot.research_plans_by_idea_id[idea.idea_id]);
  const hasPlan =
    snapshot.selected_idea_id !== null &&
    Boolean(snapshot.research_plans_by_idea_id[snapshot.selected_idea_id]);

  return (
    <aside
      className="rp-branch-spine w-full md:w-[250px] md:shrink-0 border-b md:border-b-0 md:border-r p-4 sm:p-5 space-y-4 backdrop-blur-md"
      style={{
        backgroundColor: "var(--rp-spine-bg)",
        borderColor: "var(--rp-border)",
      }}
    >
      <button
        type="button"
        onClick={onBackToCanopy}
        className="w-full py-2 px-3 rounded-xl text-xs font-semibold text-left border cursor-pointer transition-colors hover:opacity-85"
        style={{
          backgroundColor: "var(--rp-surface)",
          borderColor: "var(--rp-border)",
          color: "var(--rp-ink)",
        }}
      >
        ← All directions
      </button>

      {/* Miniature Realistic Living Branch Card */}
      <div
        className="rounded-2xl p-4 border space-y-3"
        style={{
          backgroundColor: "var(--rp-surface)",
          borderColor: "var(--rp-border)",
        }}
      >
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="font-serif-editorial text-base font-bold mt-0.5">
              {direction?.name ?? "Selected Direction"}
            </div>
          </div>
        </div>

        {/* Living Vertical Stem Navigation */}
        <div className="pl-4 border-l-2 space-y-2.5" style={{ borderColor: "var(--rp-accent)" }}>
          <button
            type="button"
            onClick={() => onNavigateStage(3)}
            className="w-full text-left px-3 py-2 rounded-xl text-xs font-semibold cursor-pointer transition-all"
            style={{
              backgroundColor: viewStage === 3 ? "var(--rp-accent-soft)" : "transparent",
              color: viewStage === 3 ? "var(--rp-accent)" : "var(--rp-ink)",
            }}
          >
            <div>
              Papers ({fullCount}/{snapshot.key_paper_ids.length} full text)
            </div>
            <div className="flex flex-wrap gap-1.5 mt-1.5">
              {snapshot.key_paper_ids.map((pid) => {
                const isFull = snapshot.fulltext_results[pid]?.status === "acquired";
                return (
                  <span
                    key={pid}
                    className="w-2.5 h-2.5 rounded-full inline-block"
                    style={{
                      backgroundColor: isFull ? "var(--rp-green-fg)" : "var(--rp-amber-fg)",
                    }}
                    title={`${snapshot.papers_by_id[pid]?.title ?? pid} (${isFull ? "Full Text" : "Abstract/Metadata"})`}
                  />
                );
              })}
            </div>
          </button>

          <div>
            <button
              type="button"
              disabled={!snapshot.direction_synthesis}
              onClick={() => onNavigateStage(4)}
              className="w-full text-left px-3 py-2 rounded-xl text-xs font-semibold cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed"
              style={{
                backgroundColor: viewStage === 4 ? "var(--rp-accent-soft)" : "transparent",
                color: viewStage === 4 ? "var(--rp-accent)" : "var(--rp-ink)",
              }}
            >
              Research ideas
            </button>

            {plannedIdeas.length > 0 && (
              <div className="pl-3 mt-1 space-y-1 border-l" style={{ borderColor: "var(--rp-border)" }}>
                {plannedIdeas.map((idea) => {
                  const isActiveIdea = snapshot.selected_idea_id === idea.idea_id && viewStage === 5;
                  return (
                    <button
                      key={idea.idea_id}
                      type="button"
                      onClick={() => onSelectIdeaTab(idea.idea_id)}
                      className="block w-full text-left text-[11px] py-0.5 px-2 rounded truncate cursor-pointer hover:underline"
                      style={{
                        color: isActiveIdea ? "var(--rp-accent)" : "var(--rp-muted)",
                        fontWeight: isActiveIdea ? 700 : 500,
                      }}
                      title={idea.title}
                    >
                      ↳ {idea.source === "user_defined" ? "User-defined" : "AI-generated"} · {idea.title}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <button
            type="button"
            disabled={!hasPlan}
            onClick={() => onNavigateStage(5)}
            className="w-full text-left px-3 py-2 rounded-xl text-xs font-semibold cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed"
            style={{
              backgroundColor: viewStage === 5 ? "var(--rp-accent-soft)" : "transparent",
              color: viewStage === 5 ? "var(--rp-accent)" : "var(--rp-ink)",
            }}
          >
            Research plan
          </button>
        </div>
      </div>

      <button
        type="button"
        onClick={onOpenAllPapers}
        className="w-full py-2 px-3 rounded-xl text-xs font-semibold border cursor-pointer hover:opacity-85"
        style={{
          backgroundColor: "var(--rp-surface-muted)",
          borderColor: "var(--rp-border)",
          color: "var(--rp-muted)",
        }}
      >
        All {snapshot.paper_order.length} papers
      </button>
    </aside>
  );
}
