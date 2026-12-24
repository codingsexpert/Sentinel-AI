"use client";

import { useState } from "react";
import Link from "next/link";
import { ShieldCheck } from "lucide-react";
import {
  createSupabaseBrowserClient,
  isSupabaseConfigured,
} from "@/lib/supabase/client";

export default function LoginPage() {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const configured = isSupabaseConfigured();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setStatus(null);
    if (!configured) {
      setError(
        "Supabase env vars are not configured yet. Add them in frontend/.env.local to sign in."
      );
      return;
    }

    setLoading(true);
    try {
      const supabase = createSupabaseBrowserClient();
      if (mode === "signin") {
        const { error: err } = await supabase.auth.signInWithPassword({
          email,
          password,
        });
        if (err) throw err;
        window.location.href = "/dashboard";
      } else {
        const { error: err } = await supabase.auth.signUp({
          email,
          password,
          options: { data: { full_name: fullName } },
        });
        if (err) throw err;
        setStatus("Account created. Check your email if confirmation is enabled.");
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-canvas px-4 text-ink">
      <div className="w-full max-w-md rounded-xl border border-border bg-surface p-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-accent/15 text-accent">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-base font-semibold">SentinelAI</h1>
            <p className="text-xs text-inkMuted">
              {mode === "signin" ? "Sign in to your organization" : "Create reviewer account"}
            </p>
          </div>
        </div>

        {!configured ? (
          <div className="mt-4 rounded-md border border-severity-medium/30 bg-severity-medium/10 p-3 text-xs text-severity-medium">
            Supabase is not configured yet in local env. You can still preview{" "}
            <Link href="/dashboard" className="underline">
              Dashboard
            </Link>{" "}
            or{" "}
            <Link href="/demo" className="underline">
              Demo Mode
            </Link>
            .
          </div>
        ) : null}

        <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
          {mode === "signup" ? (
            <div>
              <label className="mb-1 block text-xs text-inkMuted" htmlFor="fullName">
                Full name
              </label>
              <input
                id="fullName"
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-md border border-border bg-canvas px-3 py-2 text-sm outline-none focus:border-accent"
              />
            </div>
          ) : null}

          <div>
            <label className="mb-1 block text-xs text-inkMuted" htmlFor="email">
              Email
            </label>
            <input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-md border border-border bg-canvas px-3 py-2 text-sm outline-none focus:border-accent"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-inkMuted" htmlFor="password">
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-md border border-border bg-canvas px-3 py-2 text-sm outline-none focus:border-accent"
            />
          </div>

          {error ? (
            <p className="rounded-md border border-severity-critical/30 bg-severity-critical/10 px-3 py-2 text-xs text-severity-critical">
              {error}
            </p>
          ) : null}
          {status ? (
            <p className="rounded-md border border-ok/30 bg-ok/10 px-3 py-2 text-xs text-ok">
              {status}
            </p>
          ) : null}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-md bg-accent px-4 py-2 text-sm font-medium text-white transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {loading
              ? "Please wait..."
              : mode === "signin"
                ? "Sign in"
                : "Create account"}
          </button>
        </form>

        <div className="mt-4 flex items-center justify-between text-xs text-inkMuted">
          <button
            type="button"
            onClick={() => {
              setMode(mode === "signin" ? "signup" : "signin");
              setError(null);
              setStatus(null);
            }}
            className="hover:text-ink"
          >
            {mode === "signin"
              ? "Need an account? Sign up"
              : "Already have an account? Sign in"}
          </button>
          <Link href="/" className="hover:text-ink">
            Back home
          </Link>
        </div>
      </div>
    </main>
  );
}
