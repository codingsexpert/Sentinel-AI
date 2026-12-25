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

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") message = data.detail;
    } catch {
      // keep default message
    }
    throw new Error(message);
  }

  return response.json() as Promise<T>;
}
