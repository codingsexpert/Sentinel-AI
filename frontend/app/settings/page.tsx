import { ShieldCheck, Lock, Users, Clock, SlidersHorizontal } from "lucide-react";
import { AppShell } from "@/components/AppShell";

const SECTIONS = [
  {
    icon: Users,
    title: "Access Roles",
    items: [
      "Admin — manage cameras, zones, rules, policies, and team access.",
      "Reviewer — inspect evidence, confirm/dismiss incidents, and add audit notes.",
    ],
  },
  {
    icon: Lock,
    title: "Evidence Security",
    items: [
      "Private storage bucket with short-lived signed URLs for authorized viewing.",
      "Container magic-byte verification (MP4/WebM/JPEG/PNG) on every upload.",
      "Organization-level isolation enforced across all queries.",
    ],
  },
  {
    icon: ShieldCheck,
    title: "Responsible AI Guardrails",
    items: [
      "Human confirmation required before any operational action.",
      "No facial recognition, identity matching, or intent inference.",
      "Explicit uncertainty reporting and deterministic evidence citation checks.",
    ],
  },
  {
    icon: Clock,
    title: "Retention Defaults",
    items: [
      "Evidence retention defaults to 30 days per organization.",
      "Daily VLM spend circuit-breaker and snapshot deduplication enabled.",
    ],
  },
];

const SUMMARY = [
  { label: "Analysis Model", value: "Gemini 3.5 Flash-Lite" },
  { label: "Daily Spend Cap", value: "Env-capped ($0.05 prod)" },
  { label: "Snapshot Cache", value: "120s TTL (SHA-256 + dHash)" },
  { label: "Evidence Storage", value: "Private Bucket" },
];

export default function SettingsPage() {
  return (
    <AppShell
      title="Settings"
      subtitle="Workspace roles, evidence security, retention defaults, and safety guardrails"
    >
      <div className="grid gap-4 md:grid-cols-2">
        {SECTIONS.map(({ icon: Icon, title, items }) => (
          <section key={title} className="card-surface p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <div className="flex h-7 w-7 items-center justify-center rounded-md bg-accent/15 text-accent">
                <Icon className="h-4 w-4" aria-hidden="true" />
              </div>
              {title}
            </h2>
            <ul className="mt-3.5 space-y-2 text-xs leading-relaxed text-inkMuted">
              {items.map((item) => (
                <li key={item} className="flex gap-2">
                  <span className="text-ok">•</span>
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>

      <section className="card-surface mt-6 p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <SlidersHorizontal className="h-4 w-4 text-accent" aria-hidden="true" />
          Active Cost &amp; Storage Policy
        </h2>
        <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {SUMMARY.map(({ label, value }) => (
            <div key={label} className="rounded-lg border border-border bg-canvas p-3.5">
              <dt className="text-[11px] text-inkMuted">{label}</dt>
              <dd className="mt-1 font-mono text-xs font-semibold text-ink">{value}</dd>
            </div>
          ))}
        </dl>
      </section>
    </AppShell>
  );
}
