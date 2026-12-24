import { ShieldCheck, Lock, Users, Clock } from "lucide-react";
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

export default function SettingsPage() {
  return (
    <AppShell
      title="Settings"
      subtitle="Workspace roles, evidence security, retention defaults, and safety guardrails"
    >
      <div className="grid gap-4 md:grid-cols-2">
        {SECTIONS.map(({ icon: Icon, title, items }) => (
          <section
            key={title}
            className="rounded-lg border border-border bg-surface p-5"
          >
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Icon className="h-4 w-4 text-accent" aria-hidden="true" />
              {title}
            </h2>
            <ul className="mt-3 space-y-2 text-xs leading-relaxed text-inkMuted">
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
    </AppShell>
  );
}
