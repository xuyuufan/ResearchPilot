import { useRef, useState } from "react";
import { ArrowUpRight, X } from "lucide-react";
import { requestJson } from "../api/client";
import type { SessionSnapshot } from "../types/api";

type Result = {
  titles: Record<string, string>;
  review: {
    original: string;
    constraints: string[];
    questions: string[];
    suggestions: string[];
    warnings: string[];
    comparisons: { paper_id: string; source_sentence: string; comparison: string }[];
  };
};

export function IdeaReview({ snapshot, busy }: { snapshot: SessionSnapshot; busy: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const demo = snapshot.run_mode === "cached_demo";
  const [result, setResult] = useState<Result>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState({ original: "", keywords: "", constraints: "" });
  const review = result?.review;

  async function run() {
    setLoading(true);
    setError("");
    try {
      const constraints = draft.constraints.split("\n").map(line => line.trim()).filter(Boolean);
      if (!demo && (constraints.length > 10 || constraints.some(line => line.length > 300))) {
        throw new Error("Use up to 10 constraints, each under 301 characters.");
      }
      setResult(await (demo
        ? requestJson<Result>("/api/idea-review/example")
        : requestJson<Result>(`/api/sessions/${encodeURIComponent(snapshot.session_id)}/idea-review`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ...draft, constraints }),
          })));
      dialog.current?.scrollTo(0, 0);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load feedback. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return <>
    <button type="button" className="mt-7 inline-flex items-center gap-2 font-medium text-blue-800 hover:underline"
      disabled={busy} onClick={() => {
        dialog.current?.showModal();
        if (demo && !result && !loading) void run();
      }}>
      Review my own idea {demo && "· Preview"} <ArrowUpRight size={17} />
    </button>
    <dialog ref={dialog} aria-labelledby="review-title"
      className="m-auto w-[min(94vw,680px)] max-h-[88dvh] rounded-3xl bg-white text-left text-slate-800 shadow-xl backdrop:bg-slate-900/40">
      <div className="sticky top-0 flex items-center justify-between bg-white border-b border-slate-200 px-6 py-4">
        <h2 id="review-title" className="font-serif-editorial text-2xl">{demo ? "Saved review · Case B" : "Review my own idea"}</h2>
        <button aria-label="Close review" onClick={() => dialog.current?.close()}><X /></button>
      </div>
      <div className="p-6 space-y-5 leading-relaxed text-sm wrap-anywhere">
        {demo && <p className="text-blue-800">Recorded feedback on one selected Adaptive-RAG summary. Close this preview and choose Tools → Live to review your own question.</p>}
        {error && <p role="alert" className="text-red-700">{error}</p>}
        {loading && <p role="status">{demo ? "Opening example…" : "Searching abstracts and reviewing your question…"}</p>}
        {!demo && !review && <form className="space-y-4" onSubmit={e => { e.preventDefault(); void run(); }}>
          <fieldset disabled={loading} className="space-y-4">
            <label className="block">Your research question
              <textarea required rows={3} maxLength={3000} className="mt-1 block w-full rounded-xl border border-slate-300 p-3"
                placeholder="Can we reduce retrieval calls while keeping answer quality stable?"
                value={draft.original} onChange={e => setDraft({...draft, original: e.target.value})} />
            </label>
            <label className="block">What should stay fixed? (optional, one per line)
              <textarea rows={2} className="mt-1 block w-full rounded-xl border border-slate-300 p-3"
                placeholder="Keep the generator fixed." value={draft.constraints}
                onChange={e => setDraft({...draft, constraints: e.target.value})} />
            </label>
            <label className="block">Literature search keywords
              <input required maxLength={160} className="mt-1 block w-full rounded-xl border border-slate-300 p-3"
                placeholder="adaptive retrieval RAG" value={draft.keywords}
                onChange={e => setDraft({...draft, keywords: e.target.value})} />
            </label>
            <p className="text-slate-600">Search providers receive your keywords. The configured AI provider receives your draft, constraints and retrieved abstracts. Your original wording stays intact.</p>
            {!snapshot.api_health.llm_configured && <p role="alert">Configure the server LLM key to enable feedback.</p>}
            <button type="submit" className="rp-primary-action disabled:opacity-50"
              disabled={!snapshot.api_health.llm_configured || !draft.original.trim() || !draft.keywords.trim()}>Get feedback</button>
          </fieldset>
        </form>}
        {review && result && <>
          <div className="rounded-xl bg-blue-50 p-4">
            <h3 className="font-semibold">{demo ? "Example question" : "Your original question"}</h3>
            <p className="whitespace-pre-wrap">{review.original}</p>
            {review.constraints.length > 0 && <h4 className="mt-3 font-semibold">Constraints</h4>}
            {review.constraints.map((c,i) => <p key={i}>{c}</p>)}
          </div>
          {([["Questions to consider", review.questions], ["Optional changes", review.suggestions]] as const).map(([title,items]) =>
            <section key={title}><h3 className="text-lg font-semibold">{title}</h3>
              <ul className="list-disc pl-5 space-y-2">{items.map((item,i) => <li key={i}>{item}</li>)}</ul>
            </section>)}
          <section><h3 className="text-lg font-semibold">Check the evidence</h3>
            <p>Compare each suggestion with the source before drawing conclusions.</p>
            {review.warnings.map((w,i) => <p className="text-amber-800" key={i}>{w}</p>)}
            {review.comparisons.map((c,i) => <div key={i} className="mt-4 border-l-2 border-blue-300 pl-4 space-y-2">
              <strong>{result.titles[c.paper_id]} · {c.paper_id}</strong>
              <blockquote className="italic text-slate-600">{c.source_sentence}</blockquote>
              <p>{c.comparison}</p>
            </div>)}
          </section>
          {!demo && <button className="rp-primary-action" onClick={() => setResult(undefined)}>Edit my draft</button>}
        </>}
      </div>
    </dialog>
  </>;
}
