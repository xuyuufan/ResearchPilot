import type {
  DirectionSelectResponse,
  HealthResponse,
  ReviewDraft,
  ReviewResult,
  RunMode,
  ServiceError,
  SessionSnapshot,
  UploadPdfResponse,
  WorkflowStage,
} from "../types/api";

export class ApiError extends Error {
  readonly status: number;
  readonly serviceError: ServiceError;

  constructor(status: number, serviceError: ServiceError) {
    super(`[${serviceError.code}] ${serviceError.message}`);
    this.name = "ApiError";
    this.status = status;
    this.serviceError = serviceError;
  }
}

async function parseErrorResponse(resp: Response): Promise<never> {
  let serviceError: ServiceError = {
    code: "RP_LLM_API_ERROR",
    message: `Request failed with HTTP ${resp.status}`,
    retryable: resp.status >= 500 || resp.status === 429,
    details: {},
  };
  try {
    const body = (await resp.json()) as { error?: ServiceError };
    if (body && body.error && typeof body.error.code === "string") {
      serviceError = body.error;
    }
  } catch {
    // Keep fallback error envelope when non-JSON body occurs.
  }
  throw new ApiError(resp.status, serviceError);
}

export async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  if (!resp.ok) {
    return parseErrorResponse(resp);
  }
  return (await resp.json()) as T;
}

export async function getHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/api/health");
}

export async function reviewDraft(sessionId: string, draft: ReviewDraft): Promise<ReviewResult> {
  const { original, keywords } = draft;
  const constraints = draft.constraints.split("\n").map(line => line.trim()).filter(Boolean);
  if (!original.trim() || !keywords.trim()) {
    throw new Error("Provide a research question and search keywords.");
  }
  if (constraints.length > 10 || constraints.some(line => line.length > 300)) {
    throw new Error("Use up to 10 constraints, each at most 300 characters.");
  }
  const result = await requestJson<ReviewResult>(`/api/sessions/${encodeURIComponent(sessionId)}/idea-review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ original, keywords: keywords.trim(), constraints }),
  });
  const review = result.review;
  if (review?.original !== original || !Array.isArray(review.constraints) ||
      review.constraints.length !== constraints.length ||
      constraints.some((line, i) => line !== review.constraints[i])) {
    throw new Error("Feedback did not match this draft. Your text is unchanged.");
  }
  if (!result.titles || !Array.isArray(review.questions) || !Array.isArray(review.suggestions) ||
      !Array.isArray(review.warnings) || !Array.isArray(review.comparisons)) {
    throw new Error("Incomplete feedback. Your draft is unchanged.");
  }
  return result;
}

export async function confirmIdea(sessionId: string, ideaId: string): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(`/api/sessions/${encodeURIComponent(sessionId)}/ideas/confirm`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ idea_id: ideaId }),
  });
}

export async function confirmCustomIdea(
  sessionId: string,
  idea: { title: string; description: string; constraints: string }
): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(`/api/sessions/${encodeURIComponent(sessionId)}/ideas/custom`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(idea),
  });
}

export async function createSession(runMode?: RunMode): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>("/api/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(runMode ? { run_mode: runMode } : {}),
  });
}

export async function getSession(sessionId: string): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(`/api/sessions/${encodeURIComponent(sessionId)}`);
}

export async function setMode(sessionId: string, runMode: RunMode): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(`/api/sessions/${encodeURIComponent(sessionId)}/mode`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_mode: runMode }),
  });
}

export async function resetSession(
  sessionId: string,
  stage: WorkflowStage | null = null
): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(`/api/sessions/${encodeURIComponent(sessionId)}/reset`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ stage }),
  });
}

export async function exploreTopic(sessionId: string, topic: string): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(`/api/sessions/${encodeURIComponent(sessionId)}/explore`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ topic }),
  });
}

export async function selectDirection(
  sessionId: string,
  directionId: string,
  forceLive = false
): Promise<DirectionSelectResponse> {
  return requestJson<DirectionSelectResponse>(
    `/api/sessions/${encodeURIComponent(sessionId)}/directions/select`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ direction_id: directionId, force_live: forceLive }),
    }
  );
}

export async function setKeyPapers(
  sessionId: string,
  keyPaperIds: string[]
): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(
    `/api/sessions/${encodeURIComponent(sessionId)}/key-papers`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key_paper_ids: keyPaperIds }),
    }
  );
}

export async function uploadPdf(
  sessionId: string,
  paperId: string,
  file: File
): Promise<UploadPdfResponse> {
  const form = new FormData();
  form.append("paper_id", paperId);
  form.append("file", file);
  return requestJson<UploadPdfResponse>(
    `/api/sessions/${encodeURIComponent(sessionId)}/uploads`,
    {
      method: "POST",
      body: form,
    }
  );
}

export async function revertUpload(sessionId: string, paperId: string): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(
    `/api/sessions/${encodeURIComponent(sessionId)}/uploads/revert`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ paper_id: paperId }),
    }
  );
}

export async function restoreCachedEvidence(sessionId: string): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(
    `/api/sessions/${encodeURIComponent(sessionId)}/restore-cached-evidence`,
    { method: "POST" }
  );
}

export async function runIdeate(
  sessionId: string,
  allowUploadedTextToLlm: boolean,
  forceLive = false
): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(
    `/api/sessions/${encodeURIComponent(sessionId)}/ideate`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        allow_uploaded_text_to_llm: Boolean(allowUploadedTextToLlm),
        force_live: Boolean(forceLive),
      }),
    }
  );
}

export async function runPlan(
  sessionId: string,
  ideaId: string,
  allowUploadedTextToLlm: boolean
): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(
    `/api/sessions/${encodeURIComponent(sessionId)}/plan`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        idea_id: ideaId,
        allow_uploaded_text_to_llm: Boolean(allowUploadedTextToLlm),
      }),
    }
  );
}

function triggerBrowserDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export interface RetrievalKeysPayload {
  openalex_api_key?: string | null;
  openalex_email?: string | null;
  semantic_scholar_api_key?: string | null;
  github_token?: string | null;
}

export type StreamEvent =
  | { type: "phase"; step: string; message: string; detail: string | null }
  | { type: "thinking"; delta: string }
  | { type: "writing"; chars: number }
  | { type: "heartbeat"; elapsed_sec: number };

async function streamPostJson<T>(
  url: string,
  body: unknown,
  onEvent: (event: StreamEvent) => void
): Promise<T> {
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    return parseErrorResponse(resp);
  }
  if (!resp.body) {
    throw new Error("Streaming response body is unavailable.");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let donePayload: T | undefined;

  const processFrame = (rawFrame: string) => {
    if (!rawFrame.trim()) return;
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of rawFrame.split("\n")) {
      if (line.startsWith(":")) continue;
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trimStart());
      }
    }
    if (!dataLines.length) return;
    const rawData = dataLines.join("\n");
    const parsed = JSON.parse(rawData) as Record<string, unknown>;

    if (eventName === "phase") {
      onEvent({
        type: "phase",
        step: String(parsed.step ?? ""),
        message: String(parsed.message ?? ""),
        detail: parsed.detail ? String(parsed.detail) : null,
      });
    } else if (eventName === "thinking") {
      onEvent({ type: "thinking", delta: String(parsed.delta ?? "") });
    } else if (eventName === "writing") {
      onEvent({ type: "writing", chars: Number(parsed.chars ?? 0) });
    } else if (eventName === "heartbeat") {
      onEvent({ type: "heartbeat", elapsed_sec: Number(parsed.elapsed_sec ?? 0) });
    } else if (eventName === "done") {
      donePayload = parsed as unknown as T;
    } else if (eventName === "error") {
      const status = typeof parsed.status === "number" ? parsed.status : 500;
      const errObj = parsed.error as ServiceError | undefined;
      if (errObj && typeof errObj.code === "string") {
        throw new ApiError(status, errObj);
      }
      throw new Error("Stream failed with an unknown server error.");
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (value) {
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const frame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        processFrame(frame);
        boundary = buffer.indexOf("\n\n");
      }
    }
    if (done) break;
  }

  buffer += decoder.decode().replace(/\r\n/g, "\n");
  if (buffer.trim()) {
    for (const trailing of buffer.split("\n\n")) {
      processFrame(trailing);
    }
  }

  if (donePayload === undefined) {
    throw new Error("Stream ended before completion.");
  }
  return donePayload;
}

export async function updateRetrievalKeys(
  sessionId: string,
  payload: RetrievalKeysPayload
): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(
    `/api/sessions/${encodeURIComponent(sessionId)}/retrieval-keys`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }
  );
}

export async function clearRetrievalKeys(sessionId: string): Promise<SessionSnapshot> {
  return requestJson<SessionSnapshot>(
    `/api/sessions/${encodeURIComponent(sessionId)}/retrieval-keys`,
    { method: "DELETE" }
  );
}

export async function exploreTopicStream(
  sessionId: string,
  topic: string,
  onEvent: (event: StreamEvent) => void
): Promise<SessionSnapshot> {
  return streamPostJson<SessionSnapshot>(
    `/api/sessions/${encodeURIComponent(sessionId)}/explore/stream`,
    { topic },
    onEvent
  );
}

export async function selectDirectionStream(
  sessionId: string,
  directionId: string,
  forceLive: boolean,
  onEvent: (event: StreamEvent) => void
): Promise<DirectionSelectResponse> {
  return streamPostJson<DirectionSelectResponse>(
    `/api/sessions/${encodeURIComponent(sessionId)}/directions/select/stream`,
    { direction_id: directionId, force_live: forceLive },
    onEvent
  );
}

export async function runIdeateStream(
  sessionId: string,
  allowUploadedTextToLlm: boolean,
  forceLive: boolean,
  onEvent: (event: StreamEvent) => void
): Promise<SessionSnapshot> {
  return streamPostJson<SessionSnapshot>(
    `/api/sessions/${encodeURIComponent(sessionId)}/ideate/stream`,
    {
      allow_uploaded_text_to_llm: Boolean(allowUploadedTextToLlm),
      force_live: Boolean(forceLive),
    },
    onEvent
  );
}

export async function runPlanStream(
  sessionId: string,
  ideaId: string,
  allowUploadedTextToLlm: boolean,
  onEvent: (event: StreamEvent) => void,
  checkPriorArt = false
): Promise<SessionSnapshot> {
  return streamPostJson<SessionSnapshot>(
    `/api/sessions/${encodeURIComponent(sessionId)}/plan/stream`,
    {
      ...(checkPriorArt ? { check_prior_art: true } : {}),
      idea_id: ideaId,
      allow_uploaded_text_to_llm: Boolean(allowUploadedTextToLlm),
    },
    onEvent
  );
}

export async function downloadSessionJson(sessionId: string): Promise<void> {
  const resp = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}/export/json`);
  if (!resp.ok) {
    return parseErrorResponse(resp);
  }
  const blob = await resp.blob();
  triggerBrowserDownload(blob, "researchpilot-session.json");
}

export async function downloadPlanMarkdown(sessionId: string, ideaId: string): Promise<void> {
  const resp = await fetch(
    `/api/sessions/${encodeURIComponent(sessionId)}/export/markdown?idea_id=${encodeURIComponent(ideaId)}`
  );
  if (!resp.ok) {
    return parseErrorResponse(resp);
  }
  const blob = await resp.blob();
  triggerBrowserDownload(blob, `researchpilot-plan-${ideaId}.md`);
}
