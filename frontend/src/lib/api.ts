export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { token?: string } = {}
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (options.token) {
    headers.set("Authorization", `Bearer ${options.token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    const msg = Array.isArray(errBody.detail)
      ? errBody.detail.map((d: { msg?: string }) => d.msg || JSON.stringify(d)).join("; ")
      : typeof errBody.detail === "string"
      ? errBody.detail
      : JSON.stringify(errBody.detail || res.statusText);
    throw new Error(msg || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export interface StreamCallbacks {
  onStatus?: (stage: string, conversationId: string) => void;
  onCitations?: (citations: unknown[]) => void;
  onToken?: (text: string) => void;
  onApproval?: (approval: unknown) => void;
  onDone?: (payload: unknown) => void;
}

export async function streamChat(
  workspaceId: string,
  token: string,
  query: string,
  conversationId: string | null,
  callbacks: StreamCallbacks
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/chat/stream`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ query, conversation_id: conversationId }),
  });

  if (!res.ok || !res.body) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errBody.detail || "Streaming request failed");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() || "";

    for (const frame of frames) {
      let eventName = "message";
      let dataStr = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataStr += line.slice(5).trim();
        }
      }
      if (!dataStr) continue;
      const data = JSON.parse(dataStr);
      if (eventName === "status") {
        callbacks.onStatus?.(data.stage, data.conversation_id);
      } else if (eventName === "citations") {
        callbacks.onCitations?.(data.citations || []);
      } else if (eventName === "token") {
        callbacks.onToken?.(data.text || "");
      } else if (eventName === "approval_required") {
        callbacks.onApproval?.(data);
      } else if (eventName === "done") {
        callbacks.onDone?.(data);
      }
    }
  }
}
