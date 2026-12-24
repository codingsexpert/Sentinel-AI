"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, XCircle, Loader2 } from "lucide-react";
import { fetchApi, type HealthResponse } from "@/lib/api/client";

export function BackendStatusBadge() {
  const [state, setState] = useState<
    | { kind: "loading" }
    | { kind: "ok"; data: HealthResponse }
    | { kind: "error"; message: string }
  >({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetchApi<HealthResponse>("/api/v1/health", { signal: controller.signal })
      .then((data) => {
        setState({ kind: "ok", data });
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setState({
          kind: "error",
          message: err instanceof Error ? err.message : "API unreachable",
        });
      });
    return () => controller.abort();
  }, []);

  if (state.kind === "loading") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surfaceAlt px-2.5 py-1 text-xs text-inkMuted">
        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
        Checking API
      </span>
    );
  }

  if (state.kind === "error") {
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-full border border-severity-critical/30 bg-severity-critical/10 px-2.5 py-1 text-xs text-severity-critical"
        title={state.message}
      >
        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
        API Offline
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-ok/30 bg-ok/10 px-2.5 py-1 font-mono text-xs text-ok">
      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
      API OK · {state.data.vision_provider}
    </span>
  );
}
