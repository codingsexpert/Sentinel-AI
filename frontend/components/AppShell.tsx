"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ThemeToggle } from "@/components/ThemeToggle";
import {
  Activity,
  BarChart3,
  BookOpenCheck,
  Camera,
  LayoutDashboard,
  Menu,
  PlayCircle,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Video,
  X,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/live", label: "Live Camera", icon: Video, badge: "LIVE" },
  { href: "/cameras", label: "Cameras", icon: Camera },
  { href: "/incidents", label: "Incidents", icon: ShieldAlert },
  { href: "/policies", label: "Policies & Search", icon: BookOpenCheck },
  { href: "/benchmarks", label: "Benchmarks", icon: BarChart3 },
  { href: "/demo", label: "Demo", icon: PlayCircle },
  { href: "/settings", label: "Settings", icon: Settings },
];

function NavLinks({
  pathname,
  onNavigate,
}: {
  pathname: string;
  onNavigate?: () => void;
}) {
  return (
    <nav className="flex-1 space-y-1 p-3" aria-label="Primary navigation">
      {NAV_ITEMS.map(({ href, label, icon: Icon, badge }) => {
        const active =
          pathname === href || (href !== "/" && pathname.startsWith(`${href}/`));
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors ${
              active
                ? "bg-surfaceAlt font-medium text-ink ring-1 ring-border"
                : "text-inkMuted hover:bg-surfaceAlt/60 hover:text-ink"
            }`}
          >
            <Icon
              className={`h-4 w-4 shrink-0 ${active ? "text-accent" : ""}`}
              aria-hidden="true"
            />
            <span className="truncate">{label}</span>
            {badge ? (
              <span className="ml-auto rounded bg-ok/15 px-1.5 py-0.5 font-mono text-[10px] font-medium text-ok">
                {badge}
              </span>
            ) : null}
          </Link>
        );
      })}
    </nav>
  );
}

export function AppShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [mobileOpen]);

  return (
    <div className="flex min-h-screen overflow-x-clip bg-canvas text-ink">
      {/* Sticky Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-border bg-surface md:sticky md:top-0 md:flex md:h-screen">
        <Link
          href="/"
          className="flex items-center gap-2.5 border-b border-border px-5 py-4 transition-colors hover:bg-surfaceAlt/40"
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-accent/15 text-accent">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold tracking-tight">SentinelAI</p>
            <p className="truncate text-[11px] text-inkMuted">Incident Intelligence</p>
          </div>
        </Link>

        <NavLinks pathname={pathname} />

        <div className="border-t border-border p-4">
          <div className="flex items-center gap-2 text-xs text-inkMuted">
            <Activity className="h-3.5 w-3.5 shrink-0 text-ok" aria-hidden="true" />
            <span>Human-in-the-loop active</span>
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-inkMuted/80">
            No facial recognition or automated enforcement.
          </p>
        </div>
      </aside>

      {/* Mobile Nav Drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex w-64 max-w-[80vw] flex-col border-r border-border bg-surface shadow-2xl">
            <div className="flex items-center justify-between border-b border-border px-4 py-3.5">
              <Link
                href="/"
                onClick={() => setMobileOpen(false)}
                className="flex items-center gap-2 text-sm font-semibold"
              >
                <ShieldCheck className="h-4 w-4 text-accent" aria-hidden="true" />
                SentinelAI
              </Link>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded-md p-1 text-inkMuted hover:bg-surfaceAlt hover:text-ink"
                aria-label="Close navigation"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <NavLinks pathname={pathname} onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-border bg-surface/95 backdrop-blur">
          <div className="mx-auto flex w-full max-w-7xl flex-col gap-2 px-3.5 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-3 sm:px-4 sm:py-3 md:px-6 md:py-3.5">
            <div className="flex min-w-0 items-center justify-between gap-2.5">
              <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
                <button
                  type="button"
                  onClick={() => setMobileOpen(true)}
                  className="shrink-0 rounded-md border border-border bg-surfaceAlt p-1.5 text-ink hover:bg-border/60 md:hidden"
                  aria-label="Open navigation"
                >
                  <Menu className="h-5 w-5" />
                </button>
                <div className="min-w-0">
                  <h1 className="truncate text-[15px] font-semibold leading-tight tracking-tight sm:text-lg">
                    {title}
                  </h1>
                  {subtitle ? (
                    <p className="mt-0.5 line-clamp-1 text-[11px] text-inkMuted sm:text-xs">
                      {subtitle}
                    </p>
                  ) : null}
                </div>
              </div>
              <div className="shrink-0 sm:hidden">
                <ThemeToggle />
              </div>
            </div>
            {actions ? (
              <div className="flex flex-wrap items-center gap-2 sm:shrink-0">
                {actions}
                <div className="hidden sm:block">
                  <ThemeToggle />
                </div>
              </div>
            ) : (
              <div className="hidden sm:block sm:shrink-0">
                <ThemeToggle />
              </div>
            )}
          </div>
        </header>

        <main className="mx-auto w-full min-w-0 max-w-7xl flex-1 p-3.5 sm:p-4 md:p-6">{children}</main>
      </div>
    </div>
  );
}
