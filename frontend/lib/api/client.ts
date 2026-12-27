const rawBase = process.env.NEXT_PUBLIC_API_BASE_URL;
export const API_BASE_URL =
  rawBase !== undefined
    ? rawBase.replace(/\/$/, "")
    : process.env.NODE_ENV === "production"
      ? ""
      : "http://localhost:8000";

export interface HealthResponse {
  status: "ok";
  service: string;
  environment: string;
  supabase_configured: boolean;
  vision_provider: string;
  vlm_provider: string;
  timestamp: string;
}

export async function readJsonSafe<T>(response: Response): Promise<T> {
  const text = await response.text();
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    if (text) {
      try {
        const data = JSON.parse(text) as { detail?: unknown };
        if (typeof data?.detail === "string" && data.detail.trim()) {
          message = data.detail;
        }
      } catch {
        const trimmed = text.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
        if (trimmed && trimmed.length <= 160) message = trimmed;
      }
    }
    throw new Error(message);
  }
  if (!text) return {} as T;
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new Error("Server returned an unexpected response format.");
  }
}

export async function fetchApi<T>(
  path: string,
  options: RequestInit & { token?: string } = {}
): Promise<T> {
  const { token, headers, ...rest } = options;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...headers,
    },
    cache: "no-store",
  });

  return readJsonSafe<T>(response);
}
