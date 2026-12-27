"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Moon, Sun } from "lucide-react";
import { cn } from "@/lib/utils";
import { useTheme } from "@/components/providers";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard" },
  { href: "/ndrs", label: "NDR Queue" },
  { href: "/inbox", label: "Inbox" },
  { href: "/analytics", label: "Insights" },
  { href: "/monitoring", label: "Monitoring" },
  { href: "/brands", label: "Brands" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { theme, toggle } = useTheme();

  if (pathname?.startsWith("/chat")) {
    return <>{children}</>;
  }

  return (
    <div className="min-h-screen bg-canvas text-ink">
      {/* Sypher-style crisp top navigation bar */}
      <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          {/* Brand mark */}
          <Link href="/" className="flex shrink-0 items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#111315] text-xs font-bold tracking-tight text-white dark:bg-[#22C55E] dark:text-[#0A0F0C]">
              D
            </div>
            <span className="text-[15px] font-semibold tracking-tight text-ink">Dellivery</span>
          </Link>

          {/* Centered horizontal tabs with crisp bottom indicator */}
          <nav className="hidden h-full items-center gap-1 md:flex">
            {NAV_ITEMS.map((item) => {
              const active = item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "relative flex h-full items-center px-3.5 text-[13px] font-medium transition-colors",
                    active ? "text-ink font-semibold" : "text-ink-secondary hover:text-ink"
                  )}
                >
                  {item.label}
                  {active && (
                    <span className="absolute bottom-0 left-3.5 right-3.5 h-[2px] rounded-t-full bg-[#111315] dark:bg-[#22C55E]" />
                  )}
                </Link>
              );
            })}
          </nav>

          {/* Right actions */}
          <div className="flex shrink-0 items-center gap-2">
            <button
              onClick={toggle}
              aria-label="Toggle light or dark theme"
              title={theme === "light" ? "Switch to obsidian dark mode" : "Switch to light mode"}
              className="ui-btn-secondary h-8 w-8 p-0"
            >
              {theme === "light" ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
            </button>
            <Link href="/inbox" className="ui-btn-secondary h-8 px-3 text-xs font-medium">
              Open Inbox
            </Link>
            <div
              className="hidden h-8 w-8 items-center justify-center rounded-full border border-line bg-subtle text-[11px] font-semibold text-ink sm:flex"
              title="Operations Desk"
            >
              RM
            </div>
          </div>
        </div>

        {/* Mobile nav strip */}
        <nav className="flex items-center gap-1 overflow-x-auto border-t border-line px-4 py-2 md:hidden">
          {NAV_ITEMS.map((item) => {
            const active = item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "whitespace-nowrap rounded-md px-2.5 py-1 text-xs font-medium",
                  active
                    ? "bg-[#111315] text-white dark:bg-[#22C55E] dark:text-[#0A0F0C]"
                    : "text-ink-secondary"
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </header>

      <main className="mx-auto w-full max-w-[1440px] px-4 py-5 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}
