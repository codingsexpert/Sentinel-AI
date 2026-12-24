import { AppShell } from "@/components/AppShell";

export default function SettingsPage() {
  return (
    <AppShell
      title="Organization Settings"
      subtitle="2-role membership (admin / reviewer), retention policy, and provider summary"
    >
      <div className="rounded-lg border border-border bg-surface p-5">
        <h2 className="text-sm font-semibold">Privacy & Scope Controls</h2>
        <ul className="mt-3 space-y-1.5 text-xs text-inkMuted">
          <li>• Roles supported: <code className="font-mono text-ink">admin</code>, <code className="font-mono text-ink">reviewer</code></li>
          <li>• Private storage bucket with short-lived signed URLs only</li>
          <li>• No billing/Stripe tables or payment flows</li>
          <li>• No facial recognition, identity matching, or intent inference</li>
        </ul>
      </div>
    </AppShell>
  );
}
