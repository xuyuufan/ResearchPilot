import type { ReviewResult } from "../types/api";

export function ReviewFeedback({ result }: { result: ReviewResult }) {
  const { review, titles } = result;
  return (
    <div className="space-y-4 text-sm leading-relaxed [overflow-wrap:anywhere]">
      {([["Questions to consider", review.questions], ["Optional changes", review.suggestions],
        ["Feasibility to check", review.feasibility ?? []], ["Risks to check", review.risks ?? []]] as const)
        .map(([title, items]) => items.length > 0 && (
          <section key={title}>
            <h3 className="font-semibold mb-1">{title}</h3>
            <ul className="list-disc pl-5 space-y-1">
              {items.map((item, index) => <li key={index}>{item}</li>)}
            </ul>
          </section>
        ))}
      <section className="space-y-2">
        <h3 className="font-semibold">Check the evidence</h3>
        <p>{review.evidence_status === "unknown" || !review.comparisons.length
          ? "No supported comparison was found. Novelty remains uncertain."
          : "Check the cited sentences against the papers before drawing conclusions."}</p>
        {review.warnings.map((w, index) => (
          <p key={index} className="rounded-lg bg-amber-50 px-3 py-2 text-amber-900">{w}</p>
        ))}
        {review.comparisons.map((item, index) => (
          <div key={index} className="border-l-2 border-blue-300 pl-4 space-y-1">
            <strong>{titles[item.paper_id] ?? item.paper_id}</strong>
            <div className="text-xs">{item.paper_id} · Sentence {item.sentence_index + 1}</div>
            <blockquote className="italic">{item.source_sentence}</blockquote>
            <p><strong>AI comparison:</strong> {item.comparison}</p>
          </div>
        ))}
      </section>
    </div>
  );
}
