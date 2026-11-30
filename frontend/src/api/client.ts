export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function extractErrorDetail(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;
  const record = payload as Record<string, unknown>;
  const detail = record.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) =>
        item && typeof item === "object" && "msg" in item
          ? String((item as { msg: unknown }).msg)
          : null,
      )
      .filter((msg): msg is string => Boolean(msg));
    if (messages.length > 0) return messages.join("; ");
  }
  return fallback;
}

export async function requestJson<T>(
  url: string,
  body?: unknown,
  fallbackError = "The request failed. Try again.",
): Promise<T> {
  const encoded = body === undefined ? undefined : JSON.stringify(body);
  const headers: Record<string, string> = {};
  if (encoded !== undefined) {
    headers["Content-Type"] = "application/json";
    const hash = await crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(encoded),
    );
    headers["X-Amz-Content-Sha256"] = Array.from(
      new Uint8Array(hash),
      (value) => value.toString(16).padStart(2, "0"),
    ).join("");
  }
  const response = await fetch(url, {
    method: body === undefined ? "GET" : "POST",
    headers,
    body: encoded,
  });

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      if (!response.ok) {
        throw new ApiError(
          `Request failed with status ${response.status}.`,
          response.status,
        );
      }
      throw new ApiError(
        "Unexpected non-JSON response from server.",
        response.status,
      );
    }
  }

  if (!response.ok) {
    if (response.status === 401 && window.location.pathname !== "/login") {
      window.location.assign("/login");
    }
    throw new ApiError(
      extractErrorDetail(parsed, fallbackError),
      response.status,
    );
  }

  return parsed as T;
}

export function docsOrigin(): string {
  return window.location.port === "5173"
    ? "http://127.0.0.1:8000"
    : window.location.origin;
}
