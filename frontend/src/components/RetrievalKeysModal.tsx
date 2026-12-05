import { useState, type FormEvent } from "react";
import { BookOpenCheck, Eye, EyeOff, KeyRound, ShieldCheck, Trash2, X } from "lucide-react";
import type { RetrievalKeysPayload } from "../api/client";
import type { ApiHealthStatus } from "../types/api";

interface Props {
  open: boolean;
  health: ApiHealthStatus;
  busy: boolean;
  onClose: () => void;
  onSave: (payload: RetrievalKeysPayload) => Promise<void>;
  onClear: () => Promise<void>;
}

export function RetrievalKeysModal({ open, health, busy, onClose, onSave, onClear }: Props) {
  const [openalexKey, setOpenalexKey] = useState("");
  const [openalexEmail, setOpenalexEmail] = useState("");
  const [s2Key, setS2Key] = useState("");
  const [githubToken, setGithubToken] = useState("");

  const [showOpenalex, setShowOpenalex] = useState(false);
  const [showS2, setShowS2] = useState(false);
  const [showGithub, setShowGithub] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    const payload: RetrievalKeysPayload = {};
    if (openalexKey.trim()) payload.openalex_api_key = openalexKey.trim();
    if (openalexEmail.trim()) payload.openalex_email = openalexEmail.trim();
    if (s2Key.trim()) payload.semantic_scholar_api_key = s2Key.trim();
    if (githubToken.trim()) payload.github_token = githubToken.trim();

    if (Object.keys(payload).length === 0) {
      onClose();
      return;
    }

    try {
      await onSave(payload);
      setOpenalexKey("");
      setS2Key("");
      setGithubToken("");
      onClose();
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : "Failed to update retrieval keys.");
    }
  };

  const handleClear = async () => {
    setLocalError(null);
    try {
      await onClear();
      setOpenalexKey("");
      setOpenalexEmail("");
      setS2Key("");
      setGithubToken("");
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : "Failed to clear retrieval keys.");
    }
  };

  const inputStyle = {
    backgroundColor: "var(--rp-surface-muted)",
    borderColor: "var(--rp-border)",
    color: "var(--rp-ink)",
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/45 backdrop-blur-xs flex items-center justify-center p-4">
      <div
        className="w-full max-w-lg rounded-2xl border overflow-hidden shadow-2xl"
        style={{
          backgroundColor: "var(--rp-surface-solid)",
          borderColor: "var(--rp-border-strong)",
        }}
      >
        <div className="px-5 py-4 border-b border-[var(--rp-border)] flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span
              className="w-8 h-8 rounded-lg flex items-center justify-center"
              style={{ backgroundColor: "var(--rp-accent-soft)", color: "var(--rp-accent)" }}
            >
              <KeyRound className="w-4 h-4" />
            </span>
            <div>
              <h3 className="font-serif-editorial text-lg font-bold">Literature Source Keys (Optional)</h3>
              <p className="text-[11px] text-[var(--rp-muted)]">
                Unlock automatic PDF downloads &amp; higher search quotas per session
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg border cursor-pointer border-[var(--rp-border)] hover:opacity-80"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4 text-xs max-h-[80vh] overflow-y-auto">
          <div
            className="p-3 rounded-xl border space-y-1.5 leading-relaxed"
            style={{
              backgroundColor: "var(--rp-accent-soft)",
              borderColor: "var(--rp-border)",
              color: "var(--rp-ink)",
            }}
          >
            <div className="flex items-start gap-2">
              <BookOpenCheck className="w-4 h-4 shrink-0 mt-0.5 text-[var(--rp-accent)]" />
              <span>
                <strong>Built-in Services:</strong> AI reasoning (LLM) is provided automatically by the server.{" "}
                <strong>arXiv search &amp; PDF download require no API key</strong> and work out of the box.
              </span>
            </div>
            <div className="flex items-start gap-2 text-[11px] text-[var(--rp-muted)]">
              <ShieldCheck className="w-3.5 h-3.5 shrink-0 mt-0.5 text-[var(--rp-accent)]" />
              <span>
                Any source keys entered here stay strictly in server RAM for your current session and are never
                written to disk or included in exports.
              </span>
            </div>
          </div>

          {localError && (
            <div
              className="p-3 rounded-xl border text-xs"
              style={{
                backgroundColor: "var(--rp-red-bg)",
                borderColor: "var(--rp-red-bd)",
                color: "var(--rp-red-fg)",
              }}
            >
              {localError}
            </div>
          )}

          {/* OpenAlex Key */}
          <label className="block space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-[var(--rp-ink)]">OpenAlex API Key</span>
              <span
                className="text-[11px] font-semibold"
                style={{ color: health.openalex_has_key ? "var(--rp-accent)" : "var(--rp-muted)" }}
              >
                {health.openalex_has_key ? "Active (Auto-PDF enabled)" : "Optional · Free at openalex.org"}
              </span>
            </div>
            <div className="relative">
              <input
                type={showOpenalex ? "text" : "password"}
                value={openalexKey}
                onChange={(e) => setOpenalexKey(e.target.value)}
                autoComplete="off"
                placeholder={
                  health.openalex_has_key
                    ? "Leave blank to keep active key, or paste new key"
                    : "Unlocks OpenAlex Content API full-text PDFs & higher quota"
                }
                className="w-full px-3 py-2 pr-9 rounded-lg border outline-none font-mono-code"
                style={inputStyle}
              />
              <button
                type="button"
                onClick={() => setShowOpenalex((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--rp-muted)] cursor-pointer"
                title={showOpenalex ? "Hide key" : "Show key"}
              >
                {showOpenalex ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </label>

          {/* Polite Email (OpenAlex & arXiv User-Agent) */}
          <label className="block space-y-1">
            <span className="font-semibold text-[var(--rp-ink)]">Polite Email (OpenAlex &amp; arXiv User-Agent)</span>
            <input
              type="email"
              value={openalexEmail}
              onChange={(e) => setOpenalexEmail(e.target.value)}
              placeholder="you@university.edu (recommended for faster polite pool)"
              className="w-full px-3 py-2 rounded-lg border outline-none"
              style={inputStyle}
            />
          </label>

          {/* Semantic Scholar Key */}
          <label className="block space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-[var(--rp-ink)]">Semantic Scholar API Key</span>
              <span
                className="text-[11px] font-semibold"
                style={{ color: health.semantic_scholar_has_key ? "var(--rp-accent)" : "var(--rp-muted)" }}
              >
                {health.semantic_scholar_has_key ? "Active (3rd search source)" : "Optional · Enables S2 + OA PDFs"}
              </span>
            </div>
            <div className="relative">
              <input
                type={showS2 ? "text" : "password"}
                value={s2Key}
                onChange={(e) => setS2Key(e.target.value)}
                autoComplete="off"
                placeholder={health.semantic_scholar_has_key ? "Leave blank to keep active key" : "Optional x-api-key"}
                className="w-full px-3 py-2 pr-9 rounded-lg border outline-none font-mono-code"
                style={inputStyle}
              />
              <button
                type="button"
                onClick={() => setShowS2((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--rp-muted)] cursor-pointer"
                title={showS2 ? "Hide key" : "Show key"}
              >
                {showS2 ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </label>

          {/* GitHub Token */}
          <label className="block space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-[var(--rp-ink)]">GitHub Token (Stage 5 Repo Verification)</span>
              <span
                className="text-[11px] font-semibold"
                style={{ color: health.github_token_configured ? "var(--rp-accent)" : "var(--rp-muted)" }}
              >
                {health.github_token_configured ? "Active" : "Optional (defaults to public API)"}
              </span>
            </div>
            <div className="relative">
              <input
                type={showGithub ? "text" : "password"}
                value={githubToken}
                onChange={(e) => setGithubToken(e.target.value)}
                autoComplete="off"
                placeholder={health.github_token_configured ? "Leave blank to keep active token" : "ghp_..."}
                className="w-full px-3 py-2 pr-9 rounded-lg border outline-none font-mono-code"
                style={inputStyle}
              />
              <button
                type="button"
                onClick={() => setShowGithub((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--rp-muted)] cursor-pointer"
                title={showGithub ? "Hide token" : "Show token"}
              >
                {showGithub ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </label>

          <div className="pt-2 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--rp-border)]">
            <button
              type="button"
              disabled={busy}
              onClick={handleClear}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border font-semibold cursor-pointer hover:opacity-80 disabled:opacity-50 border-[var(--rp-border)] text-[var(--rp-muted)]"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Clear Session Keys
            </button>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="px-3.5 py-2 rounded-lg border font-semibold cursor-pointer border-[var(--rp-border)]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy}
                className="px-4 py-2 rounded-lg font-bold cursor-pointer hover:opacity-90 disabled:opacity-50"
                style={{ backgroundColor: "var(--rp-accent)", color: "var(--rp-accent-fg)" }}
              >
                {busy ? "Saving…" : "Save Source Keys"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
