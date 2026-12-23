import { useCallback, useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import {
  ApiError,
  confirmCustomIdea,
  confirmIdea,
  reviewDraft,
  clearRetrievalKeys,
  createSession,
  downloadPlanMarkdown,
  downloadSessionJson,
  exploreTopic,
  exploreTopicStream,
  getSession,
  resetSession,
  restoreCachedEvidence,
  revertUpload,
  runIdeate,
  runIdeateStream,
  runPlan,
  runPlanStream,
  selectDirection,
  selectDirectionStream,
  setKeyPapers,
  setMode,
  updateRetrievalKeys,
  uploadPdf,
  type RetrievalKeysPayload,
  type StreamEvent,
} from "./api/client";
import type {
  ResearchDirection,
  ReviewDraft,
  RunMode,
  ServiceError,
  SessionSnapshot,
  WorkflowStage,
} from "./types/api";
import { HeaderBar } from "./components/HeaderBar";
import { SeedStage } from "./components/SeedStage";
import { RealisticLivingTree } from "./components/tree/RealisticLivingTree";
import { BranchSpine } from "./components/tree/BranchSpine";
import { EvidenceStage } from "./components/EvidenceStage";
import { IdeationStage } from "./components/IdeationStage";
import type { DraftState } from "./components/IdeaEditor";
import { PlanStage } from "./components/PlanStage";
import { AllPapersModal } from "./components/AllPapersModal";
import { RetrievalKeysModal } from "./components/RetrievalKeysModal";
import { LiveProgressOverlay, type LiveProgressState } from "./components/LiveProgressOverlay";

const SESSION_KEY = "rp_web_session_id";
const THEME_KEY = "rp_web_theme";

export default function App() {
  const [theme, setTheme] = useState<"paper" | "midnight">(
    () => (localStorage.getItem(THEME_KEY) === "midnight" ? "midnight" : "paper")
  );
  const [snapshot, setSnapshot] = useState<SessionSnapshot | null>(null);
  const [view, setViewStage] = useState<WorkflowStage | "draft" | "suggestions">(1);
  const requestedStage = typeof view === "number" ? view : 4;
  const viewStage = requestedStage === 4 && !snapshot?.direction_synthesis ? 3 : requestedStage;
  // Keep unsent text in memory across stage changes, scoped to this research branch.
  const [drafts, setDrafts] = useState<Record<string, DraftState>>({});
  const draftKey = JSON.stringify([snapshot?.session_id, snapshot?.topic, snapshot?.selected_direction_id]);
  const [growthKey, setGrowthKey] = useState(1);
  const [busy, setBusy] = useState(false);
  const [activeError, setActiveError] = useState<ServiceError | null>(null);
  const [uploadErrors, setUploadErrors] = useState<Record<string, ServiceError>>({});
  const [previewNotice, setPreviewNotice] = useState<{
    direction: ResearchDirection;
    message: string;
  } | null>(null);
  const [allPapersOpen, setAllPapersOpen] = useState(false);
  const [retrievalKeysOpen, setRetrievalKeysOpen] = useState(false);
  const [liveProgress, setLiveProgress] = useState<LiveProgressState | null>(null);

  // Start each stage at the top of the page instead of keeping the previous scroll position.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [view]);

  const toggleTheme = () => {
    setTheme((prev) => {
      const next = prev === "paper" ? "midnight" : "paper";
      localStorage.setItem(THEME_KEY, next);
      return next;
    });
  };

  const ensureSession = useCallback(async (): Promise<SessionSnapshot> => {
    const savedId = sessionStorage.getItem(SESSION_KEY);
    if (savedId) {
      try {
        const existing = await getSession(savedId);
        setSnapshot(existing);
        setViewStage(existing.current_stage);
        return existing;
      } catch (err) {
        if (!(err instanceof ApiError && err.status === 404)) {
          throw err;
        }
      }
    }
    const fresh = await createSession();
    sessionStorage.setItem(SESSION_KEY, fresh.session_id);
    setSnapshot(fresh);
    setViewStage(fresh.current_stage);
    return fresh;
  }, []);

  useEffect(() => {
    let active = true;
    ensureSession().catch((err) => {
      if (!active) return;
      if (err instanceof ApiError) {
        setActiveError(err.serviceError);
      } else {
        setActiveError({
          code: "RP_LLM_API_ERROR",
          message: "Unable to connect to the ResearchPilot FastAPI server.",
          retryable: true,
          details: {},
        });
      }
    });
    return () => {
      active = false;
    };
  }, [ensureSession]);

  const handleApiError = useCallback(
    async (err: unknown): Promise<void> => {
      if (err instanceof ApiError) {
        if (err.status === 404 && err.serviceError.details?.reason === "session_not_found") {
          sessionStorage.removeItem(SESSION_KEY);
          const fresh = await createSession(snapshot?.run_mode);
          setDrafts({});
          sessionStorage.setItem(SESSION_KEY, fresh.session_id);
          setSnapshot(fresh);
          setViewStage(fresh.current_stage);
          setActiveError({
            code: err.serviceError.code,
            message: "Your previous server session expired and a fresh session was created.",
            retryable: false,
            details: {},
          });
          return;
        }
        setActiveError(err.serviceError);
      } else {
        setActiveError({
          code: "RP_LLM_API_ERROR",
          message: err instanceof Error ? err.message : "Unexpected error",
          retryable: true,
          details: {},
        });
      }
    },
    [snapshot?.run_mode]
  );

  const runAction = async (fn: (sid: string) => Promise<void>) => {
    setBusy(true);
    setActiveError(null);
    try {
      const sid = snapshot?.session_id ?? (await ensureSession()).session_id;
      await fn(sid);
    } catch (err) {
      await handleApiError(err);
    } finally {
      setBusy(false);
    }
  };

  const runStreamAction = async (
    title: string,
    initialMessage: string,
    action: (sessionId: string, onEvent: (ev: StreamEvent) => void) => Promise<void>
  ) => {
    setBusy(true);
    setActiveError(null);
    setLiveProgress({
      title,
      steps: [{ step: "start", message: initialMessage, detail: null }],
      thinkingText: "",
      writingChars: 0,
      startedAt: Date.now(),
    });
    const onEvent = (ev: StreamEvent) => {
      setLiveProgress((prev) => {
        if (!prev) return prev;
        if (ev.type === "phase") {
          const last = prev.steps[prev.steps.length - 1];
          const nextSteps =
            last && last.step === ev.step && last.message === ev.message
              ? [...prev.steps.slice(0, -1), { step: ev.step, message: ev.message, detail: ev.detail }]
              : [...prev.steps, { step: ev.step, message: ev.message, detail: ev.detail }];
          return { ...prev, steps: nextSteps };
        }
        if (ev.type === "thinking") {
          const combined = prev.thinkingText + ev.delta;
          const clipped = combined.length > 16000 ? combined.slice(-16000) : combined;
          return { ...prev, thinkingText: clipped };
        }
        if (ev.type === "writing") {
          return { ...prev, writingChars: ev.chars };
        }
        return prev;
      });
    };
    try {
      const current = snapshot ?? (await ensureSession());
      await action(current.session_id, onEvent);
    } catch (err) {
      await handleApiError(err);
    } finally {
      setLiveProgress(null);
      setBusy(false);
    }
  };

  const handleExplore = (topic: string) => {
    if (snapshot?.run_mode === "live") {
      return runStreamAction(
        `Exploring "${topic}"`,
        "Normalizing topic & searching literature",
        async (sid, onEvent) => {
          const next = await exploreTopicStream(sid, topic, onEvent);
          setSnapshot(next);
          setViewStage(2);
          setGrowthKey((k) => k + 1);
          setPreviewNotice(null);
          setUploadErrors({});
        }
      );
    }
    return runAction(async (sid) => {
      const next = await exploreTopic(sid, topic);
      setSnapshot(next);
      setViewStage(2);
      setGrowthKey((k) => k + 1);
      setPreviewNotice(null);
      setUploadErrors({});
    });
  };

  const handleSelectDirection = (direction: ResearchDirection, forceLive = false) => {
    if (snapshot?.run_mode === "live" || forceLive) {
      return runStreamAction(
        direction.name,
        "Fetching open-access PDFs & key papers",
        async (sid, onEvent) => {
          const res = await selectDirectionStream(sid, direction.direction_id, forceLive, onEvent);
          setSnapshot(res.snapshot);
          setPreviewNotice(null);
          setUploadErrors({});
          setViewStage(3);
        }
      );
    }
    return runAction(async (sid) => {
      const res = await selectDirection(sid, direction.direction_id, forceLive);
      setSnapshot(res.snapshot);
      if (res.prepared_offline || res.snapshot.run_mode === "live" || forceLive) {
        setPreviewNotice(null);
        setUploadErrors({});
        setViewStage(3);
      } else if (res.notice) {
        setPreviewNotice({ direction, message: res.notice });
      }
    });
  };

  // Switching mode or resetting clears the whole session on the server,
  // so ask the user first if they have already gone past Stage 1.
  const confirmDiscardProgress = (): boolean => {
    if (!snapshot || snapshot.current_stage <= 1) return true;
    return window.confirm("This will clear your current progress and start over. Continue?");
  };

  const handleChangeMode = (mode: RunMode) => {
    if (!confirmDiscardProgress()) return;
    runAction(async (sid) => {
      const next = await setMode(sid, mode);
      setDrafts({});
      setSnapshot(next);
      setViewStage(next.current_stage);
      setPreviewNotice(null);
      setUploadErrors({});
    });
  };

  const handleReset = () => {
    if (!confirmDiscardProgress()) return;
    runAction(async (sid) => {
      const next = await resetSession(sid, null);
      setDrafts({});
      setSnapshot(next);
      setViewStage(1);
      setPreviewNotice(null);
      setUploadErrors({});
    });
  };

  const handleUploadPdf = async (paperId: string, file: File) => {
    if (!snapshot) return;
    setBusy(true);
    setActiveError(null);
    try {
      const res = await uploadPdf(snapshot.session_id, paperId, file);
      setSnapshot(res.snapshot);
      if (res.result.status === "acquired") {
        setUploadErrors((prev) => {
          const copy = { ...prev };
          delete copy[paperId];
          return copy;
        });
      } else if (res.result.error) {
        const err = res.result.error;
        setUploadErrors((prev) => ({ ...prev, [paperId]: err }));
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 413) {
        setUploadErrors((prev) => ({ ...prev, [paperId]: err.serviceError }));
      } else {
        await handleApiError(err);
      }
    } finally {
      setBusy(false);
    }
  };

  const handleRevertUpload = (paperId: string) =>
    runAction(async (sid) => {
      const next = await revertUpload(sid, paperId);
      setSnapshot(next);
      setUploadErrors((prev) => {
        const copy = { ...prev };
        delete copy[paperId];
        return copy;
      });
    });

  const handleUpdateKeyPapers = (keyPaperIds: string[]) =>
    runAction(async (sid) => {
      const next = await setKeyPapers(sid, keyPaperIds);
      setSnapshot(next);
      setUploadErrors({});
    });

  const handleRestoreCached = () =>
    runAction(async (sid) => {
      const next = await restoreCachedEvidence(sid);
      setSnapshot(next);
      setUploadErrors({});
    });

  const handleSaveRetrievalKeys = async (payload: RetrievalKeysPayload): Promise<void> => {
    if (!snapshot) return;
    setBusy(true);
    setActiveError(null);
    try {
      const next = await updateRetrievalKeys(snapshot.session_id, payload);
      setSnapshot(next);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        await handleApiError(err);
      }
      throw err;
    } finally {
      setBusy(false);
    }
  };

  const handleClearRetrievalKeys = async (): Promise<void> => {
    if (!snapshot) return;
    setBusy(true);
    setActiveError(null);
    try {
      const next = await clearRetrievalKeys(snapshot.session_id);
      setSnapshot(next);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        await handleApiError(err);
      }
      throw err;
    } finally {
      setBusy(false);
    }
  };

  const handleProceedIdeation = (allowConsent: boolean, forceLive: boolean) => {
    // Returning from the same papers must not rerun analysis and reset saved plans.
    if (snapshot?.direction_synthesis && !forceLive) {
      setViewStage(4);
      return;
    }
    if (snapshot?.run_mode === "live" || forceLive) {
      return runStreamAction(
        "Paper analysis and optional suggestions",
        "Reading papers & synthesizing cross-paper evidence",
        async (sid, onEvent) => {
          const next = await runIdeateStream(sid, allowConsent, forceLive, (event) => {
            // The combined analysis stream can reveal suggestions before the user chooses a path.
            if (event.type === "thinking") return;
            onEvent(event.type === "phase" && event.step === "check_prior_art"
              ? { ...event, detail: null }
              : event);
          });
          setSnapshot(next);
          setViewStage(4);
        }
      );
    }
    return runAction(async (sid) => {
      const next = await runIdeate(sid, allowConsent, forceLive);
      setSnapshot(next);
      setViewStage(4);
    });
  };

  const handleAssess = async (draft: ReviewDraft) => {
    if (!snapshot || snapshot.run_mode !== "live" || !snapshot.direction_synthesis) {
      throw new Error("Complete the paper analysis in Live Mode first.");
    }
    setBusy(true);
    setActiveError(null);
    try {
      return await reviewDraft(snapshot.session_id, draft);
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmIdea = (ideaId: string) => runAction(async (sid) => {
    const next = await confirmIdea(sid, ideaId);
    setSnapshot(next);
  });

  const handleConfirmCustomIdea = (draft: { title: string; description: string; constraints: string }) =>
    runAction(async (sid) => {
      const next = await confirmCustomIdea(sid, draft);
      const confirmed = next.ideas.find((idea) => idea.source === "user_defined" &&
        idea.idea_id === next.selected_idea_id && idea.original_idea.title === draft.title &&
        idea.original_idea.description === draft.description &&
        idea.original_idea.constraints === draft.constraints);
      if (!confirmed) throw new Error("The confirmed idea did not match your draft. Your text is unchanged.");
      setSnapshot(next);
    });

  const handleSelectIdea = (ideaId: string, allowConsent: boolean, checkPriorArt = false) => {
    const existing = snapshot?.research_plans_by_idea_id[ideaId];
    if (snapshot?.run_mode === "live" && !existing) {
      const ideaObj = snapshot.ideas.find((item) => item.idea_id === ideaId);
      return runStreamAction(
        ideaObj?.source === "user_defined" ? "Drafting a plan for your idea" : "Drafting a research plan",
        "Designing baselines, ablations & smoke test",
        async (sid, onEvent) => {
          const next = await runPlanStream(sid, ideaId, allowConsent, onEvent, checkPriorArt);
          setSnapshot(next);
          setViewStage(5);
        }
      );
    }
    return runAction(async (sid) => {
      if (existing && snapshot) {
        const next = await runPlan(sid, ideaId, false);
        setSnapshot(next);
        setViewStage(5);
        return;
      }
      const next = await runPlan(sid, ideaId, allowConsent);
      setSnapshot(next);
      setViewStage(5);
    });
  };

  const handleSelectIdeaFromSpine = (ideaId: string) => {
    if (snapshot?.research_plans_by_idea_id[ideaId]) {
      void handleSelectIdea(ideaId, false);
    } else {
      setViewStage(4);
    }
  };

  const orderedPapers = snapshot
    ? snapshot.paper_order
        .map((pid) => snapshot.papers_by_id[pid])
        .filter((p): p is NonNullable<typeof p> => Boolean(p))
    : [];

  return (
    <div data-theme={theme} className="rp-atmosphere flex flex-col">
      <HeaderBar
        snapshot={snapshot}
        viewStage={viewStage}
        theme={theme}
        busy={busy}
        onToggleTheme={toggleTheme}
        onOpenRetrievalKeys={() => setRetrievalKeysOpen(true)}
        onNavigateStage={(stage) => {
          if (busy) return;
          setActiveError(null);
          setViewStage(stage);
        }}
        onChangeMode={handleChangeMode}
        onReset={handleReset}
        onExportJson={() => {
          if (snapshot) void downloadSessionJson(snapshot.session_id).catch(handleApiError);
        }}
        onExportMarkdown={() => {
          if (snapshot?.selected_idea_id) {
            void downloadPlanMarkdown(snapshot.session_id, snapshot.selected_idea_id).catch(handleApiError);
          }
        }}
      />

      {/* Global Error & Warning Strip */}
      {(activeError || (snapshot && viewStage !== 1 && snapshot.warnings.length > 0)) && (
        <div className="max-w-[1380px] w-full mx-auto px-4 sm:px-6 pt-3 space-y-2">
          {activeError && (
            <div
              className="p-3.5 rounded-xl border text-xs flex flex-wrap items-center justify-between gap-3"
              style={{
                backgroundColor: "var(--rp-red-bg)",
                borderColor: "var(--rp-red-bd)",
                color: "var(--rp-red-fg)",
              }}
            >
              <div className="flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <div>
                  <strong>[{activeError.code}]</strong> {activeError.message}
                </div>
              </div>
              {(activeError.code === "RP_CONFIG_MISSING_LLM_KEY" ||
                activeError.code === "RP_SEARCH_ALL_SOURCES_FAILED") &&
                snapshot?.run_mode === "live" && (
                  <button
                    type="button"
                    onClick={() => handleChangeMode("cached_demo")}
                    className="px-3 py-1 rounded-lg font-bold border cursor-pointer bg-[var(--rp-surface-solid)] text-[var(--rp-ink)] border-[var(--rp-border)]"
                  >
                    Switch to Cached Demo Mode
                  </button>
                )}
            </div>
          )}

          {viewStage !== 1 && snapshot && snapshot.warnings.length > 0 && (
            <details className="rp-data-notes text-xs">
              <summary>Data notes ({snapshot.warnings.length})</summary>
              <ul>{snapshot.warnings.map((warn, idx) => <li key={idx}>{warn}</li>)}</ul>
            </details>
          )}
        </div>
      )}

      {/* Main Unified Atmospheric Stage Router */}
      <main className="flex-1">
        {!snapshot ? (
          <div className="max-w-xl mx-auto py-24 text-center text-sm text-[var(--rp-muted)]">
            Initializing ResearchPilot workspace…
          </div>
        ) : viewStage === 1 ? (
          <SeedStage snapshot={snapshot} busy={busy} onExplore={handleExplore} />
        ) : viewStage === 2 && snapshot.landscape ? (
          <RealisticLivingTree
            landscape={snapshot.landscape}
            papersById={snapshot.papers_by_id}
            selectedDirectionId={snapshot.selected_direction_id}
            preparedDirectionId={snapshot.cached_prepared_direction_id}
            isCachedDemo={snapshot.run_mode === "cached_demo"}
            growthKey={growthKey}
            theme={theme}
            onSelectDirection={(dir) => handleSelectDirection(dir, false)}
            previewNotice={previewNotice}
            onDismissPreviewNotice={() => setPreviewNotice(null)}
            onForceLiveDirection={(dir) => handleSelectDirection(dir, true)}
            llmConfigured={snapshot.api_health.llm_configured}
          />
        ) : (
          <div className="max-w-[1400px] mx-auto flex flex-col md:flex-row min-h-[calc(100vh-70px)]">
            <BranchSpine
              snapshot={snapshot}
              viewStage={viewStage}
              onBackToCanopy={() => !busy && setViewStage(2)}
              onNavigateStage={(stage) => !busy && setViewStage(stage)}
              onSelectIdeaTab={(id) => !busy && handleSelectIdeaFromSpine(id)}
              onOpenAllPapers={() => setAllPapersOpen(true)}
            />
            <div className="flex-1 min-w-0 p-4 sm:p-7">
              {viewStage === 3 && (
                <EvidenceStage
                  snapshot={snapshot}
                  busy={busy}
                  uploadErrors={uploadErrors}
                  onUploadPdf={handleUploadPdf}
                  onRevertUpload={handleRevertUpload}
                  onUpdateKeyPapers={handleUpdateKeyPapers}
                  onRestoreCachedEvidence={handleRestoreCached}
                  onProceedToIdeation={handleProceedIdeation}
                  onOpenRetrievalKeys={() => setRetrievalKeysOpen(true)}
                />
              )}
              {viewStage === 4 && (
                <IdeationStage
                  snapshot={snapshot}
                  busy={busy}
                  path={typeof view === "string" ? view : null}
                  onChoosePath={(path) => setViewStage(path ?? 4)}
                  draft={drafts[draftKey]}
                  onDraftChange={(value) => setDrafts((prev) => ({ ...prev, [draftKey]: value }))}
                  onAssess={handleAssess}
                  onConfirmIdea={handleConfirmIdea}
                  onConfirmDraft={handleConfirmCustomIdea}
                  onBack={() => setViewStage(3)}
                  onSelectIdea={handleSelectIdea}
                />
              )}
              {viewStage === 5 && (
                <PlanStage
                  key={snapshot.selected_idea_id}
                  snapshot={snapshot}
                  onBackToIdeas={() => {
                    const selected = snapshot.ideas.find((idea) => idea.idea_id === snapshot.selected_idea_id);
                    setViewStage(selected?.source === "user_defined" ? "draft" : "suggestions");
                  }}
                  onExportJson={() => void downloadSessionJson(snapshot.session_id).catch(handleApiError)}
                  onExportMarkdown={() => {
                    if (snapshot.selected_idea_id) {
                      void downloadPlanMarkdown(snapshot.session_id, snapshot.selected_idea_id).catch(
                        handleApiError
                      );
                    }
                  }}
                />
              )}
            </div>
          </div>
        )}
      </main>

      {allPapersOpen && (
        <AllPapersModal papers={orderedPapers} onClose={() => setAllPapersOpen(false)} />
      )}

      {snapshot && (
        <RetrievalKeysModal
          open={retrievalKeysOpen}
          health={snapshot.api_health}
          busy={busy}
          onClose={() => setRetrievalKeysOpen(false)}
          onSave={handleSaveRetrievalKeys}
          onClear={handleClearRetrievalKeys}
        />
      )}

      <LiveProgressOverlay progress={liveProgress} />
    </div>
  );
}
