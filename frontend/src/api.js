// Small helpers shared by every component.
export const API = import.meta.env.VITE_API_URL || "http://localhost:8000";
export const WS = API.replace(/^http/, "ws");

export async function request(path, { method = "GET", body, token } = {}) {
  let res;
  try {
    res = await fetch(API + path, {
      method,
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Cannot reach the server. Check your connection and try again.");
  }
  let data = null;
  try { data = await res.json(); } catch { /* empty or non-JSON body */ }
  if (!res.ok) {
    const detail = data && data.detail;
    const message = typeof detail === "string" ? detail
      : Array.isArray(detail) ? detail.map((d) => d.msg).join(", ")
      : `Request failed (${res.status})`;
    const error = new Error(message);
    error.status = res.status;
    throw error;
  }
  return data;
}

// WebSocket that reconnects by itself. buildUrl() is called on every attempt,
// so the caller can put the latest `since` value in the URL.
export function connectSocket(buildUrl, onMessage, onStatus = () => {}) {
  let ws;
  let timer;
  let attempt = 0;
  let stopped = false;

  const open = () => {
    if (stopped) return;
    onStatus(attempt ? "reconnecting" : "connecting");
    ws = new WebSocket(buildUrl());
    ws.onopen = () => { attempt = 0; onStatus("live"); };
    ws.onmessage = (e) => {
      try { onMessage(JSON.parse(e.data)); } catch { /* ignore a bad frame */ }
    };
    ws.onclose = () => {
      if (stopped) return;
      attempt += 1;
      onStatus("reconnecting");
      timer = setTimeout(open, Math.min(1000 * 2 ** attempt, 10000)); // exponential backoff, max 10 s
    };
    ws.onerror = () => ws.close();
  };

  open();
  return () => { stopped = true; clearTimeout(timer); if (ws) ws.close(); };
}