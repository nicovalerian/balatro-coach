const API_BASE = import.meta.env.VITE_API_URL || "";
const IDLE_TIMEOUT_MS = 90_000;

/** An error that carries the HTTP status and Retry-After seconds, when there were any. */
export class ChatError extends Error {
  constructor(kind, { status, retryAfter } = {}) {
    super(kind);
    this.kind = kind;
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

export function sendChatMessage(
  message,
  imageFiles,
  history,
  handSettings,
  gameState,
  { onState, onText, onDone, onError }
) {
  const ctrl = new AbortController();
  // Abort when the server goes quiet for too long, so a hung request doesn't spin forever.
  let timedOut = false;
  let idleTimer;
  const touch = () => {
    clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      timedOut = true;
      ctrl.abort();
    }, IDLE_TIMEOUT_MS);
  };
  touch();

  const body = new FormData();
  body.append("message", message);

  if (Array.isArray(imageFiles)) {
    imageFiles.forEach((file) => {
      body.append("files", file);
    });
  }

  if (Array.isArray(history) && history.length > 0) {
    body.append("history", JSON.stringify(history));
  }

  if (Array.isArray(handSettings) && handSettings.length > 0) {
    body.append("hand_settings", JSON.stringify(handSettings));
  }

  // The run from an earlier screenshot, so a follow-up question still knows it.
  if (gameState && !imageFiles?.length) {
    const { sidebar: _sidebar, ...run } = gameState;
    body.append("game_state", JSON.stringify(run));
  }

  fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    body,
    signal: ctrl.signal,
  })
    .then(async (res) => {
      if (!res.ok) {
        const retryAfter = parseInt(res.headers.get("Retry-After") ?? "", 10);
        throw new ChatError("http", {
          status: res.status,
          retryAfter: Number.isFinite(retryAfter) ? retryAfter : undefined,
        });
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        touch();

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop();

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const raw = line.slice(6).trim();

          if (raw === "[DONE]") {
            clearTimeout(idleTimer);
            onDone();
            return;
          }

          let event;
          try {
            event = JSON.parse(raw);
          } catch {
            continue;
          }

          if (event.type === "state") onState(event.data);
          else if (event.type === "text") onText(event.data);
          else if (event.type === "error") throw new ChatError("stream");
        }
      }

      clearTimeout(idleTimer);
      onDone();
    })
    .catch((error) => {
      clearTimeout(idleTimer);
      if (error.name === "AbortError") {
        if (timedOut) onError(new ChatError("timeout"));
        return;
      }
      onError(error instanceof ChatError ? error : new ChatError("network"));
    });

  return ctrl;
}
