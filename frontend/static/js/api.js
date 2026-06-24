// Thin wrapper around fetch() that all pages share.
// Responsibilities: attach the auth token, send/parse JSON, and bounce the
// user back to the login page on 401.

const API_BASE = "/api";
const TOKEN_KEY = "tm_token";
const USER_KEY = "tm_user";

const auth = {
  getToken: () => localStorage.getItem(TOKEN_KEY),
  getUser: () => JSON.parse(localStorage.getItem(USER_KEY) || "null"),
  save: (token, user) => {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  },
  clear: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  },
  isLoggedIn: () => Boolean(localStorage.getItem(TOKEN_KEY)),
};

// Raised for any non-2xx response. `data` holds the parsed error body so
// callers can surface field-level validation messages from DRF.
class ApiError extends Error {
  constructor(status, data) {
    super(`API error ${status}`);
    this.status = status;
    this.data = data;
  }
}

async function apiFetch(path, { method = "GET", body, authed = true } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (authed && auth.getToken()) {
    headers["Authorization"] = `Token ${auth.getToken()}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  // An expired/invalid token means we're effectively logged out.
  if (response.status === 401) {
    auth.clear();
    if (!window.location.pathname.endsWith("/")) window.location.href = "/";
    else if (window.location.pathname !== "/") window.location.href = "/";
    throw new ApiError(401, { detail: "Session expired. Please log in again." });
  }

  // 204 No Content (e.g. logout, delete) has no body to parse.
  if (response.status === 204) return null;

  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(response.status, data);
  return data;
}

// Turn a DRF error body into a single human-readable string.
function formatApiError(error) {
  if (!(error instanceof ApiError)) return "Something went wrong. Please try again.";
  const { data } = error;
  if (typeof data === "string") return data;
  if (data.detail) return data.detail;
  // Field errors arrive as { field: ["msg", ...] }.
  const parts = [];
  for (const [field, msgs] of Object.entries(data)) {
    const text = Array.isArray(msgs) ? msgs.join(" ") : String(msgs);
    parts.push(field === "non_field_errors" ? text : `${field}: ${text}`);
  }
  return parts.join("\n") || "Request failed.";
}
