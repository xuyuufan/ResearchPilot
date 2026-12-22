import { IdeaReview } from "./IdeaReview";
import { useState, type FormEvent } from "react";
import { ArrowUpRight } from "lucide-react";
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

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (topic.trim()) onExplore(topic.trim());
  };

  return (
    <div className="rp-seed-shell anim-fade-up">
      <div className="rp-seed-grid">
        <section className="rp-seed-copy">
          <h1 className="font-serif-editorial rp-seed-title">From a question<br />to a <em>direction.</em></h1>
          <p className="rp-seed-description">
            Explore the literature, find promising directions, and shape an idea you can test.
          </p>

          <form onSubmit={handleSubmit} className="rp-seed-form">
            <label htmlFor="research-topic" className="sr-only">What would you like to research?</label>
            <div className="rp-seed-input-row">
              <input
                id="research-topic"
                type="text"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="Enter a broad research topic"
                className="rp-seed-input"
              />
              <button type="submit" disabled={busy || !topic.trim()} className="rp-primary-action">
                {busy ? "Exploring…" : "Explore topic"}
                <ArrowUpRight className="w-4 h-4" />
              </button>
            </div>
          </form>

          <div className="rp-example-row">
            <span>Try an example</span>
            {EXAMPLES.map((item) => (
              <button key={item} type="button" onClick={() => setTopic(item)}
                className={topic === item ? "rp-example active" : "rp-example"}>
                {item}
              </button>
            ))}
          </div>

          <IdeaReview key={snapshot.session_id + snapshot.run_mode} snapshot={snapshot} busy={busy} />

          <p className="rp-mode-note">
            {snapshot.run_mode === "cached_demo"
              ? "Preview with a saved research example."
              : snapshot.api_health.llm_configured
                ? "Live research is ready."
                : "Live mode needs a server-side LLM key; the demo remains available."}
          </p>
        </section>

        <div className="rp-seed-visual" aria-hidden="true">
          <div className="rp-signal-field" />
        </div>
      </div>
    </div>
  );
}
