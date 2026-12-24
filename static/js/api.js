export class ApiError extends Error {
  constructor(message, status, body = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

let csrfToken = "";

export function setCsrfToken(token) {
  csrfToken = token || "";
}

async function request(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  headers.set("Accept", "application/json");
  if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) {
    headers.set("X-CSRF-Token", csrfToken);
  }

  let body = options.body;
  if (body && !(body instanceof FormData) && typeof body !== "string") {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(body);
  }

  const response = await fetch(path, {
    ...options,
    method,
    headers,
    body,
    credentials: "same-origin",
  });
  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json")
    ? await response.json()
    : await response.text();
  if (!response.ok) {
    const message =
      typeof payload === "object" && payload?.detail
        ? payload.detail
        : `Request failed (${response.status}).`;
    throw new ApiError(message, response.status, payload);
  }
  return payload;
}

export function getSession() {
  return request("/api/auth/session");
}

export function devLogin(username) {
  return request("/api/auth/dev-login", {
    method: "POST",
    body: { username },
  });
}

export function logout() {
  return request("/api/auth/logout", { method: "POST" });
}

export function getConfig() {
  return request("/api/config");
}

export function getActiveRun() {
  return request("/api/game/active");
}

export function startRun() {
  return request("/api/game/start", { method: "POST" });
}

export function deliverGift(payload) {
  return request("/api/game/jump", {
    method: "POST",
    body: payload,
  });
}

export function getHistory() {
  return request("/api/game/history");
}

export function getLeaderboard() {
  return request("/api/leaderboard");
}

export function updateProfile(username) {
  return request("/api/profile", {
    method: "PATCH",
    body: { username },
  });
}

export function uploadAvatar(file) {
  const body = new FormData();
  body.append("file", file);
  return request("/api/profile/avatar", {
    method: "POST",
    body,
  });
}

export function deleteProfile() {
  return request("/api/profile", { method: "DELETE" });
}

export async function getShareCard() {
  const response = await fetch("/api/share-card", {
    credentials: "same-origin",
    headers: { Accept: "image/svg+xml" },
  });
  if (!response.ok) {
    let detail = "The scorecard is not ready yet.";
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {
      // Keep the safe message for non-JSON responses.
    }
    throw new ApiError(detail, response.status);
  }
  return response.blob();
}
