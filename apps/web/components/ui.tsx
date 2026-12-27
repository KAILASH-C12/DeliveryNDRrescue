import { cn } from "@/lib/utils";

type Tone = "neutral" | "accent" | "cyan" | "success" | "warning" | "danger";

const toneStyles: Record<Tone, string> = {
  neutral: "bg-white/[0.06] text-[#929BB2] border-white/10",
  accent: "bg-[#8175FF]/15 text-[#B5ADFF] border-[#8175FF]/30",
  cyan: "bg-[#40B9D9]/15 text-[#86DCF2] border-[#40B9D9]/30",
  success: "bg-[#26C995]/15 text-[#67E5BA] border-[#26C995]/30",
  warning: "bg-[#F4B860]/15 text-[#F8D08E] border-[#F4B860]/30",
  danger: "bg-[#F16D7A]/15 text-[#F7A4AC] border-[#F16D7A]/30",
};

export function StatusPill({ label, tone = "neutral", className }: { label: string; tone?: Tone; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide whitespace-nowrap",
        toneStyles[tone],
        className
      )}
    >
      {label}
    </span>
  );
}

export function statusToneFor(value: string | null | undefined): Tone {
  const v = (value || "").toLowerCase();
  if (["completed", "reconciled", "confirmed", "resolved", "reattempt_scheduled", "address_updated", "prepaid_selected"].includes(v))
    return "success";
  if (["pending", "in_progress", "reconciling", "handoff", "pending_write", "warning"].includes(v))
    return "warning";
  if (["failed", "opted_out", "opt_out", "rto_confirmed", "customer_declined", "danger"].includes(v))
    return "danger";
  if (["active", "customer_not_reachable", "en"].includes(v)) return "cyan";
  if (["hi", "hinglish", "ta", "address_issue"].includes(v)) return "accent";
  return "neutral";
}

export function SkeletonBlock({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-lg bg-white/[0.06]", className)} />;
}

export function EmptyState({ title, description, action }: { title: string; description: string; action?: React.ReactNode }) {
  return (
    <div className="glass-panel flex flex-col items-center justify-center rounded-2xl p-10 text-center">
      <h3 className="text-base font-semibold text-[#F4F5FC]">{title}</h3>
      <p className="mt-1.5 max-w-md text-sm text-[#929BB2]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ToastBanner({ message, tone = "success", onClose }: { message: string; tone?: "success" | "danger" | "warning"; onClose: () => void }) {
  const cls =
    tone === "danger"
      ? "border-[#F16D7A]/40 bg-[#F16D7A]/15 text-[#FFD1D6]"
      : tone === "warning"
      ? "border-[#F4B860]/40 bg-[#F4B860]/15 text-[#FFE5B8]"
      : "border-[#26C995]/40 bg-[#26C995]/15 text-[#C2F5E3]";
  return (
    <div className={cn("fixed bottom-5 right-5 z-50 flex items-center gap-3 rounded-xl border px-4 py-3 text-sm backdrop-blur-xl shadow-glass", cls)}>
      <span>{message}</span>
      <button onClick={onClose} className="text-xs opacity-75 hover:opacity-100">Dismiss</button>
    </div>
  );
}
