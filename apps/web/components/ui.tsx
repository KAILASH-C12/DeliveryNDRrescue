import { cn } from "@/lib/utils";

type Tone = "neutral" | "accent" | "cyan" | "success" | "warning" | "danger";

const toneStyles: Record<Tone, string> = {
  neutral: "bg-[var(--pill-neut-bg)] text-[var(--pill-neut-fg)]",
  accent: "bg-[var(--pill-neut-bg)] text-[var(--text-primary)]",
  cyan: "bg-[var(--pill-pos-bg)] text-[var(--pill-pos-fg)]",
  success: "bg-[var(--pill-pos-bg)] text-[var(--pill-pos-fg)]",
  warning: "bg-[var(--pill-warn-bg)] text-[var(--pill-warn-fg)]",
  danger: "bg-[var(--pill-neg-bg)] text-[var(--pill-neg-fg)]",
};

export function StatusPill({
  label,
  tone = "neutral",
  className,
}: {
  label: string;
  tone?: Tone;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium whitespace-nowrap tabular",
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
  if (["pending", "in_progress", "reconciling", "handoff", "pending_write", "warning", "future_delivery_requested"].includes(v))
    return "warning";
  if (["failed", "opted_out", "opt_out", "rto_confirmed", "customer_declined", "customer_refused", "danger"].includes(v))
    return "danger";
  if (["active", "en"].includes(v)) return "cyan";
  if (["hi", "hinglish", "ta", "address_issue"].includes(v)) return "warning";
  return "neutral";
}

export function BrandAvatar({ name }: { name: string }) {
  const palette = [
    "bg-[#111315] text-white",
    "bg-[#FCECEF] text-[#BE123C]",
    "bg-[#E7F9EE] text-[#15803D]",
    "bg-[#FEF6E4] text-[#A16207]",
    "bg-[#E8F1FE] text-[#1D4ED8]",
    "bg-[#F3E8FF] text-[#6D28D9]",
  ];
  let hash = 0;
  for (let i = 0; i < name.length; i++) hash = (hash * 31 + name.charCodeAt(i)) % 997;
  const cls = palette[hash % palette.length];
  const initials = name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "")
    .join("");
  return (
    <span className={cn("inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-[10px] font-bold", cls)}>
      {initials || "D"}
    </span>
  );
}

export function SkeletonBlock({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-lg bg-[var(--bg-subtle)]", className)} />;
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="ui-card flex flex-col items-center justify-center p-10 text-center">
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-ink-secondary">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ToastBanner({
  message,
  tone = "success",
  onClose,
}: {
  message: string;
  tone?: "success" | "danger" | "warning";
  onClose: () => void;
}) {
  const cls =
    tone === "danger"
      ? "border-[#DF4D6C]/50 bg-[#FEF2F4] text-[#9F1239] dark:bg-[#2A1419] dark:text-[#FDA4AF]"
      : tone === "warning"
      ? "border-[#F4B731]/50 bg-[#FFFBEB] text-[#92400E] dark:bg-[#271F0E] dark:text-[#FCD34D]"
      : "border-[#22C55E]/50 bg-[#F0FDF4] text-[#166534] dark:bg-[#102418] dark:text-[#86EFAC]";
  return (
    <div className={cn("fixed bottom-5 right-5 z-50 flex items-center gap-3 rounded-xl border px-4 py-3 text-xs font-medium shadow-float", cls)}>
      <span>{message}</span>
      <button onClick={onClose} className="underline opacity-80 hover:opacity-100">Dismiss</button>
    </div>
  );
}
