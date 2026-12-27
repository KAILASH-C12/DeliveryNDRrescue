"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  LayoutDashboard,
  MessageSquareText,
  PackageSearch,
  Settings2,
  ShieldCheck,
} from "lucide-react";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/ndrs", label: "NDR Queue", icon: PackageSearch },
  { href: "/inbox", label: "Inbox", icon: MessageSquareText },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/monitoring", label: "Monitoring", icon: Activity },
  { href: "/brands", label: "Brands", icon: Settings2 },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  // Standalone WhatsApp-style customer chat renders without ops chrome
  if (pathname?.startsWith("/chat")) {
    return <>{children}</>;
  }

  return (
    <div className="flex min-h-screen">
      {/* Sidebar */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-white/[0.07] bg-[#0A0F1F]/80 backdrop-blur-xl md:flex">
        <div className="flex items-center gap-3 border-b border-white/[0.07] px-5 py-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#8175FF] to-[#40B9D9] text-sm font-bold text-white shadow-glass">
            DR
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight text-[#F4F5FC]">Dellivery</p>
            <p className="text-[11px] text-[#929BB2]">NDR Rescue Intelligence</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const active = item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all",
                  active
                    ? "bg-[#8175FF]/16 text-[#F4F5FC] border border-[#8175FF]/30 shadow-sm"
                    : "text-[#929BB2] hover:bg-white/[0.04] hover:text-[#F4F5FC] border border-transparent"
                )}
              >
                <Icon className={cn("h-4 w-4", active ? "text-[#8175FF]" : "text-[#646E87]")} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="m-3 rounded-xl border border-white/[0.07] bg-white/[0.03] p-3.5">
          <div className="flex items-center gap-2 text-xs font-medium text-[#26C995]">
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>Idempotent Outbox Active</span>
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-[#929BB2]">
            PII masking, IST non-Sunday guard, and TMS reconciliation enabled.
          </p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile nav */}
        <header className="sticky top-0 z-30 flex items-center gap-2 overflow-x-auto border-b border-white/[0.07] bg-[#0A0F1F]/90 px-4 py-3 backdrop-blur-xl md:hidden">
          {NAV_ITEMS.map((item) => {
            const active = item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium",
                  active ? "bg-[#8175FF]/20 text-[#F4F5FC]" : "text-[#929BB2]"
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
