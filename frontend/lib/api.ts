// export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";
export const API_BASE = "http://127.0.0.1:8000"; // Force local backend for desktop app

export type RunSummary = { id: string; timestamp: string; message: string };

/**
 * 백엔드가 준비되었는지 확인합니다.
 * 최대 60초 동안 재시도합니다 (1초 간격).
 */
export async function waitForBackend(maxAttempts: number = 60): Promise<boolean> {
  for (let i = 0; i < maxAttempts; i++) {
    try {
      const response = await fetch(`${API_BASE}/health`, {
        method: "GET",
        signal: AbortSignal.timeout(2000), // 2초 타임아웃
      });
      if (response.ok) {
        return true;
      }
    } catch (error) {
      // 연결 실패는 정상 (백엔드가 아직 시작 중)
    }
    // 1초 대기 후 재시도
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
  return false;
}

export type ChatMode = "build" | "audit" | "idea";

export type ChatRequest = {
  mode: ChatMode;
  message: string;
  include_context_pack?: boolean;
  context_budget_tokens?: number;
};

export async function sendChat(payload: ChatRequest) {
  const r = await fetch(`${API_BASE}/api/chat`, { // Updated to /api/chat
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mode: payload.mode,
      message: payload.message,
      include_context_pack: payload.include_context_pack ?? true,
      context_budget_tokens: payload.context_budget_tokens ?? 6000,
    }),
  });
  if (!r.ok) throw new Error("chat failed");
  return r.json();
}

export async function fetchRuns(): Promise<RunSummary[]> {
  const r = await fetch(`${API_BASE}/runs`, { cache: "no-store" });
  if (!r.ok) throw new Error("runs failed");
  return r.json();
}

export async function fetchRun(id: string) {
  const r = await fetch(`${API_BASE}/runs/${id}`, { cache: "no-store" });
  if (!r.ok) throw new Error("run failed");
  return r.json();
}

export async function fetchDatasets() {
  const r = await fetch(`${API_BASE}/datasets`, { cache: "no-store" });
  if (!r.ok) throw new Error("datasets failed");
  return r.json();
}
