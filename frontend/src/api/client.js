const API_BASE = import.meta.env.VITE_API_URL || "";
const IDLE_TIMEOUT_MS = 90_000;

// Hosts cap the size of a request (4.5 MB on Vercel), and three 4K screenshots pass that easily.
const MAX_IMAGE_BYTES = 1_300_000;
const MAX_IMAGE_SIDE = 2560;

/** Wakes the backend while the page is being read: after a quiet spell its first answer takes about ten seconds. */
export function wakeBackend() {
  fetch(`${API_BASE}/api/health`).catch(() => {});
}

/** A smaller JPEG of a big screenshot. Small ones, and any the browser can't read, go as they are. */
async function shrinkImage(file) {
  if (file.size <= MAX_IMAGE_BYTES) return file;
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, MAX_IMAGE_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    for (const quality of [0.92, 0.8, 0.6]) {
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
      if (blob && blob.size <= MAX_IMAGE_BYTES) {
        return new File([blob], file.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" });
      }
    }
  } catch {
    // Fall through to the original.
  }
  return file;
}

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

  Promise.all((Array.isArray(imageFiles) ? imageFiles : []).map(shrinkImage))
    .then((images) => {
      images.forEach((file) => body.append("files", file));
      return fetch(`${API_BASE}/api/chat`, { method: "POST", body, signal: ctrl.signal });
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
