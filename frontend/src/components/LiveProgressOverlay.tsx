import { useEffect, useRef, useState } from "react";
import { Check, Loader2, Sparkles } from "lucide-react";

export interface LiveProgressStep {
  step: string;
  message: string;
  detail: string | null;
}

export interface LiveProgressState {
  title: string;
  steps: LiveProgressStep[];
  thinkingText: string;
  writingChars: number;
  startedAt: number;
}

interface Props {
  progress: LiveProgressState | null;
}

function formatElapsed(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function LiveProgressOverlay({ progress }: Props) {
  const [elapsedMs, setElapsedMs] = useState(0);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!progress) {
      setElapsedMs(0);
      return;
    }
    setElapsedMs(Date.now() - progress.startedAt);
    const id = window.setInterval(() => {
      setElapsedMs(Date.now() - progress.startedAt);
    }, 250);
    return () => window.clearInterval(id);
  }, [progress]);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [progress?.thinkingText]);

  if (!progress) return null;

  const currentStep = progress.steps[progress.steps.length - 1];
  const hasThinking = progress.thinkingText.trim().length > 0;

  return (
    <div className="fixed inset-0 z-50 bg-black/45 backdrop-blur-xs flex items-center justify-center p-4">
      <div
        className="w-full max-w-2xl rounded-2xl border overflow-hidden shadow-2xl anim-fade-up"
        style={{
          backgroundColor: "var(--rp-surface-solid)",
          borderColor: "var(--rp-border-strong)",
        }}
      >
        {/* Top Live Status Banner */}
        <div
          className="px-5 py-4 border-b border-[var(--rp-border)] flex items-center justify-between gap-3"
          style={{ backgroundColor: "var(--rp-surface-muted)" }}
        >
          <div className="flex items-center gap-3 min-w-0">
            <span
              className="w-9 h-9 rounded-xl flex items-center justify-center shrink-0"
              style={{ backgroundColor: "var(--rp-accent-soft)", color: "var(--rp-accent)" }}
            >
              <Loader2 className="w-5 h-5 animate-spin" />
            </span>
            <div className="min-w-0">
              <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--rp-accent)]">
                Live AI Analysis Running
              </div>
              <h3 className="font-serif-editorial text-lg font-bold truncate">{progress.title}</h3>
            </div>
          </div>

          <span className="px-3 py-1 rounded-full border text-xs font-mono-code font-bold shrink-0 bg-[var(--rp-surface-solid)] border-[var(--rp-border)]">
            {formatElapsed(elapsedMs)}
          </span>
        </div>

        <div className="p-5 space-y-4 text-xs">
          {/* Dynamic Step Timeline */}
          <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
            {progress.steps.map((item, idx) => {
              const isCurrent = idx === progress.steps.length - 1;
              return (
                <div
                  key={`${item.step}-${idx}`}
                  className="flex items-start gap-2.5 p-2.5 rounded-xl border transition-colors"
                  style={{
                    backgroundColor: isCurrent ? "var(--rp-accent-soft)" : "var(--rp-surface-muted)",
                    borderColor: isCurrent ? "var(--rp-border-strong)" : "var(--rp-border)",
                  }}
                >
                  <span className="mt-0.5 shrink-0">
                    {isCurrent ? (
                      <span className="relative flex h-3 w-3 mt-0.5">
                        <span className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 bg-[var(--rp-accent)]" />
                        <span className="relative inline-flex rounded-full h-3 w-3 bg-[var(--rp-accent)]" />
                      </span>
                    ) : (
                      <Check className="w-3.5 h-3.5 text-[var(--rp-accent)]" />
                    )}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold text-[var(--rp-ink)]">
                      {item.message}
                      {isCurrent && <span className="ml-1 text-[var(--rp-accent)] animate-pulse">…</span>}
                    </div>
                    {item.detail && (
                      <div className="text-[11px] text-[var(--rp-muted)] truncate mt-0.5">{item.detail}</div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Live AI Thinking Stream / Output Activity */}
          <div
            className="rounded-xl border overflow-hidden"
            style={{
              backgroundColor: "var(--rp-surface-muted)",
              borderColor: "var(--rp-border)",
            }}
          >
            <div className="px-3.5 py-2 border-b border-[var(--rp-border)] flex items-center justify-between">
              <div className="flex items-center gap-1.5 font-bold text-[var(--rp-ink)]">
                <Sparkles className="w-3.5 h-3.5 text-[var(--rp-accent)]" />
                {hasThinking ? "AI Thinking Stream" : "Real-Time Execution Status"}
              </div>
              <div className="flex items-center gap-2 text-[11px] text-[var(--rp-muted)] font-mono-code">
                {progress.writingChars > 0 && <span>JSON output: {progress.writingChars.toLocaleString()} chars</span>}
                <span className="inline-flex items-center gap-1 text-[var(--rp-accent)] font-semibold">
                  <span className="w-1.5 h-1.5 rounded-full bg-[var(--rp-accent)] animate-pulse" />
                  Active
                </span>
              </div>
            </div>

            <div
              ref={scrollRef}
              className="p-3.5 max-h-48 overflow-y-auto font-mono-code text-[11px] leading-relaxed whitespace-pre-wrap text-[var(--rp-ink)]"
            >
              {hasThinking ? (
                <>
                  {progress.thinkingText}
                  <span className="inline-block w-1.5 h-3.5 align-middle ml-0.5 bg-[var(--rp-accent)] anim-caret" />
                </>
              ) : (
                <div className="text-[var(--rp-muted)] flex items-center gap-2">
                  <span>
                    {currentStep?.message || "Preparing workflow"}
                    {progress.writingChars > 0
                      ? ` — streaming structured JSON (${progress.writingChars.toLocaleString()} chars)…`
                      : " — querying external sources / waiting for first reasoning token…"}
                  </span>
                  <span className="inline-block w-1.5 h-3.5 align-middle bg-[var(--rp-accent)] anim-caret" />
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
