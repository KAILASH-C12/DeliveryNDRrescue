"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowDown,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  Clock,
  RefreshCw,
  Search,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import { formatINR, humanizeCode } from "@/lib/utils";
import { BrandAvatar, SkeletonBlock, ToastBanner } from "@/components/ui";
import { useTheme } from "@/components/providers";

const REASON_COLORS = ["#22C55E", "#C4E137", "#F4B731", "#DF4D6C", "#94A3B8"];

export default function OverviewPage() {
  const qc = useQueryClient();
  const router = useRouter();
  const { theme } = useTheme();
  const isDark = theme === "dark";

  const [dateRange, setDateRange] = useState<{ start_date?: string; end_date?: string }>({});
  const [queueTab, setQueueTab] = useState<string>("");
  const [queueSearch, setQueueSearch] = useState<string>("");
  const [queuePage, setQueuePage] = useState<number>(1);
  const [toast, setToast] = useState<{ msg: string; tone: "success" | "danger" | "warning" } | null>(null);

  const overviewQ = useQuery({
    queryKey: ["overview", dateRange],
    queryFn: () => api.getOverview(dateRange),
  });
  const analyticsQ = useQuery({
    queryKey: ["analytics"],
    queryFn: () => api.getAnalytics(),
  });
  const queueQ = useQuery({
    queryKey: ["overview-queue", queueTab, queueSearch, queuePage],
    queryFn: () =>
      api.getNdrs({
        page: queuePage,
        per_page: 8,
        status: queueTab || undefined,
        search: queueSearch || undefined,
      }),
  });

  const syncMut = useMutation({
    mutationFn: () => api.syncTms(2),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["overview"] });
      qc.invalidateQueries({ queryKey: ["analytics"] });
      qc.invalidateQueries({ queryKey: ["overview-queue"] });
      setToast({
        msg: `Synced ${res.events_fetched} events (${res.inserted} new, ${res.deduplicated} deduplicated).`,
        tone: "success",
      });
    },
    onError: (err: Error) => {
      setToast({ msg: `TMS sync unavailable: ${err.message}`, tone: "warning" });
    },
  });

  const openChatMut = useMutation({
    mutationFn: (awb: string) => api.openConversation(awb),
    onSuccess: (conv) => router.push(`/inbox?id=${conv.id}`),
    onError: (err: Error) => setToast({ msg: err.message, tone: "danger" }),
  });

  const o = overviewQ.data;
  const a = analyticsQ.data;

  // Derived real segmented ratios
  const contactPct = o ? Math.min(100, Math.max(0, o.contact_rate_pct)) : 0;
  const resolvePct = o ? Math.min(100, Math.max(0, o.resolution_rate_pct)) : 0;
  const rescuedShare = o && o.eligible_shipments ? (o.rescued_shipments / o.eligible_shipments) * 100 : 0;
  const activeShare = o && o.eligible_shipments ? (o.active_conversations / o.eligible_shipments) * 100 : 0;
  const pendingShare = Math.max(0, 100 - rescuedShare - activeShare);

  const reasons = a?.ndr_by_reason || [];
  const totalReasons = reasons.reduce((acc, r) => acc + r.total, 0) || 1;
  const dailyData = a?.daily_volume || [];

  // Conversion funnel stages (Skymetrics pill bar visual)
  const funnelMax = Math.max(1, o?.eligible_shipments || 1);
  const funnelStages = [
    { label: "Eligible", value: o?.eligible_shipments ?? 0, pct: 100 },
    { label: "Contacted", value: o?.customers_contacted ?? 0, pct: Math.round(((o?.customers_contacted ?? 0) / funnelMax) * 100) },
    { label: "Resolved", value: o?.resolved_conversations ?? 0, pct: Math.round(((o?.resolved_conversations ?? 0) / funnelMax) * 100) },
    { label: "Rescued", value: o?.rescued_shipments ?? 0, pct: Math.round(((o?.rescued_shipments ?? 0) / funnelMax) * 100) },
  ];

  const tickCount = 24;
  const filledTicks = Math.max(1, Math.round((contactPct / 100) * tickCount));
  const strokePrimary = isDark ? "#F5F5F5" : "#111315";
  const gridColor = isDark ? "rgba(255,255,255,0.06)" : "#EBEEF0";
  const tooltipBg = isDark ? "#1C1C1C" : "#FFFFFF";
  const tooltipBorder = isDark ? "#2F2F2F" : "#E5E7EB";

  return (
    <div className="space-y-4">
      {/* Sub-header toolbar (Sypher style) */}
      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-ink-secondary">
        <div className="flex flex-wrap items-center gap-3">
          <div className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-2.5 py-1.5">
            <input
              type="date"
              aria-label="Start date"
              className="bg-transparent text-[11px] text-ink outline-none"
              onChange={(e) => setDateRange((p) => ({ ...p, start_date: e.target.value || undefined }))}
            />
            <span className="text-ink-muted">–</span>
            <input
              type="date"
              aria-label="End date"
              className="bg-transparent text-[11px] text-ink outline-none"
              onChange={(e) => setDateRange((p) => ({ ...p, end_date: e.target.value || undefined }))}
            />
          </div>
          <span className="inline-flex items-center gap-1.5 text-[11px] text-ink-muted">
            <Clock className="h-3.5 w-3.5" />
            Live DB · Est. ₹{o?.assumed_rto_cost_inr ?? 175}/RTO
          </span>
        </div>

        <button
          onClick={() => syncMut.mutate()}
          disabled={syncMut.isPending}
          className="ui-btn-primary h-8 px-3"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${syncMut.isPending ? "animate-spin" : ""}`} />
          {syncMut.isPending ? "Syncing TMS…" : "Poll TMS NDRs"}
        </button>
      </div>

      {/* Main Split Grid (Sypher 2-column editorial layout) */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* ══ LEFT COLUMN (7 cols) ══ */}
        <div className="space-y-4 xl:col-span-7">
          {/* Card 1: Deliveries / Recovery summary (3 KPIs + micro-visuals) */}
          <section className="ui-card p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-[15px] font-semibold tracking-tight text-ink">Deliveries & Recovery</h2>
              <Link href="/analytics" className="text-[11px] font-medium text-ink-secondary hover:text-ink">
                Full report →
              </Link>
            </div>

            {overviewQ.isLoading ? (
              <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
                <SkeletonBlock className="h-24" />
                <SkeletonBlock className="h-24" />
                <SkeletonBlock className="h-24" />
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
                {/* KPI 1: Contact rate + segmented tick strip */}
                <div>
                  <p className="metric-kicker">Contact Rate</p>
                  <div className="mt-1 flex items-baseline gap-2">
                    <span className="tabular text-2xl font-semibold tracking-tight text-ink">
                      {o?.contact_rate_pct ?? 0}%
                    </span>
                    <span className="text-[11px] text-ink-muted tabular">{o?.customers_contacted ?? 0} sent</span>
                  </div>
                  <div className="mt-3 flex h-5 items-end gap-[2px]">
                    {Array.from({ length: tickCount }).map((_, idx) => {
                      const active = idx < filledTicks;
                      const color = active
                        ? idx === filledTicks - 1
                          ? "bg-[#C4E137]"
                          : "bg-[#22C55E]"
                        : "bg-[var(--bg-subtle)]";
                      return <span key={idx} className={`h-full flex-1 rounded-[2px] ${color}`} />;
                    })}
                  </div>
                </div>

                {/* KPI 2: Resolution rate + gradient gauge bar */}
                <div>
                  <p className="metric-kicker">Resolution Rate</p>
                  <div className="mt-1 flex items-baseline gap-2">
                    <span className="tabular text-2xl font-semibold tracking-tight text-ink">
                      {o?.resolution_rate_pct ?? 0}%
                    </span>
                    <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-[var(--pill-pos-bg)] text-[var(--pill-pos-fg)]">
                      <ArrowUp className="h-2.5 w-2.5" />
                    </span>
                  </div>
                  <div className="relative mt-5">
                    <div
                      className="h-2 w-full rounded-full"
                      style={{
                        background: "linear-gradient(90deg, #F4B731 0%, #C4E137 45%, #22C55E 100%)",
                      }}
                    />
                    <span
                      className="absolute -top-2 h-0 w-0 -translate-x-1/2 border-x-[4px] border-t-[5px] border-x-transparent border-t-ink"
                      style={{ left: `${Math.min(98, Math.max(2, resolvePct))}%` }}
                    />
                  </div>
                </div>

                {/* KPI 3: Total NDRs + emerald sparkline */}
                <div>
                  <p className="metric-kicker">Total NDR Events</p>
                  <div className="mt-1 flex items-baseline gap-2">
                    <span className="tabular text-2xl font-semibold tracking-tight text-ink">
                      {(o?.total_ndr_events ?? 0).toLocaleString("en-IN")}
                    </span>
                    <span className="inline-flex items-center gap-0.5 rounded-md bg-[var(--pill-pos-bg)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--pill-pos-fg)] tabular">
                      {o?.rescued_shipments ?? 0} rescued
                    </span>
                  </div>
                  <div className="mt-2 h-10 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={dailyData.length > 0 ? dailyData : [{ date: "Now", ndrs: o?.total_ndr_events ?? 0 }]}>
                        <defs>
                          <linearGradient id="ndrSpark" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#22C55E" stopOpacity={0.25} />
                            <stop offset="95%" stopColor="#22C55E" stopOpacity={0} />
                          </linearGradient>
                        </defs>
                        <Area type="monotone" dataKey="ndrs" stroke="#22C55E" strokeWidth={1.75} fill="url(#ndrSpark)" />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>
            )}
          </section>

          {/* Card 2: Daily Volume & Outcomes crisp multi-line chart */}
          <section className="ui-card p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-[15px] font-semibold tracking-tight text-ink">NDR Volume & Outcomes</h2>
                <p className="text-[11px] text-ink-muted">Real daily counts from PostgreSQL/SQLite</p>
              </div>
              <div className="flex items-center gap-3 text-[11px] text-ink-secondary">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-[2px] bg-[#22C55E]" /> Rescued
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-[2px] bg-[#DF4D6C]" /> RTO
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-[2px]" style={{ backgroundColor: strokePrimary }} /> Total NDRs
                </span>
              </div>
            </div>

            {analyticsQ.isLoading ? (
              <SkeletonBlock className="h-56" />
            ) : (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={dailyData} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke={gridColor} strokeDasharray="2 2" />
                    <XAxis dataKey="date" tick={{ fill: "#8E959E", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fill: "#8E959E", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: tooltipBg,
                        border: `1px solid ${tooltipBorder}`,
                        borderRadius: "10px",
                        boxShadow: "0 10px 28px rgba(0,0,0,0.08)",
                        fontSize: "12px",
                        color: isDark ? "#F5F5F5" : "#111315",
                      }}
                    />
                    <Line type="monotone" dataKey="ndrs" name="Total NDRs" stroke={strokePrimary} strokeWidth={1.75} dot={false} />
                    <Line type="monotone" dataKey="rescued" name="Rescued" stroke="#22C55E" strokeWidth={2} dot={{ r: 3, fill: "#22C55E" }} />
                    <Line type="monotone" dataKey="rto" name="RTO" stroke="#DF4D6C" strokeWidth={1.75} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </section>

          {/* Bottom dual mini-cards (Skymetrics vertical bar funnel + Sypher costs by category) */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {/* Recovery Funnel — vertical rounded bar pills */}
            <section className="ui-card p-5">
              <div className="mb-3 flex items-baseline justify-between">
                <div>
                  <h3 className="text-[14px] font-semibold tracking-tight text-ink">Rescue Funnel</h3>
                  <p className="text-[11px] text-ink-muted">Verified TMS outcomes only</p>
                </div>
                <span className="tabular text-lg font-semibold text-ink">{o?.rescue_rate_pct ?? 0}%</span>
              </div>
              <div className="mt-4 flex h-32 items-end justify-between gap-2">
                {funnelStages.map((st) => {
                  const barH = Math.max(10, st.pct);
                  return (
                    <div key={st.label} className="flex flex-1 flex-col items-center gap-1.5">
                      <span className="tabular text-[10px] font-medium text-ink-secondary">{st.pct}%</span>
                      <div className="flex h-20 w-full items-end gap-1">
                        <span
                          className="w-2.5 rounded-full bg-[#22C55E] transition-all"
                          style={{ height: `${barH}%` }}
                        />
                        <span
                          className="flex-1 rounded-full bg-[var(--bg-subtle)]"
                          style={{ height: `${Math.max(14, barH * 0.92)}%` }}
                        />
                      </div>
                      <div className="text-center">
                        <p className="text-[10px] font-medium text-ink-secondary">{st.label}</p>
                        <p className="tabular text-[11px] font-semibold text-ink">{st.value}</p>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>

            {/* NDRs by Reason — segmented bar + compact dotted rows */}
            <section className="ui-card p-5">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-[14px] font-semibold tracking-tight text-ink">NDRs by Reason</h3>
                <span className="metric-kicker">Share</span>
              </div>

              {/* Multi-segment horizontal strip */}
              <div className="mb-4 flex h-2 w-full gap-[2px] overflow-hidden rounded-full">
                {reasons.map((r, i) => (
                  <span
                    key={r.reason}
                    className="h-full first:rounded-l-full last:rounded-r-full"
                    style={{
                      width: `${(r.total / totalReasons) * 100}%`,
                      backgroundColor: REASON_COLORS[i % REASON_COLORS.length],
                    }}
                  />
                ))}
              </div>

              <div className="space-y-2.5">
                {reasons.map((r, i) => {
                  const pct = Math.round((r.total / totalReasons) * 100);
                  return (
                    <div key={r.reason} className="flex items-center justify-between gap-2 text-xs">
                      <span className="flex min-w-0 items-center gap-2 truncate text-ink-secondary">
                        <span
                          className="h-2 w-2 shrink-0 rounded-[2px]"
                          style={{ backgroundColor: REASON_COLORS[i % REASON_COLORS.length] }}
                        />
                        <span className="truncate">{humanizeCode(r.reason)}</span>
                      </span>
                      <span className="flex shrink-0 items-center gap-3 tabular">
                        <span className="font-semibold text-ink">{r.total}</span>
                        <span className="w-8 text-right text-[11px] text-ink-muted">{pct}%</span>
                      </span>
                    </div>
                  );
                })}
              </div>
            </section>
          </div>
        </div>

        {/* ══ RIGHT COLUMN (5 cols — Sypher Invoices-style panel) ══ */}
        <section className="ui-card flex flex-col p-5 xl:col-span-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-[15px] font-semibold tracking-tight text-ink">COD Value & Queue</h2>
            <span className="inline-flex items-center gap-1 rounded-md bg-[var(--pill-pos-bg)] px-2 py-0.5 text-[10px] font-semibold text-[var(--pill-pos-fg)] tabular">
              {o?.estimated_cost_per_rescued_inr !== null && o?.estimated_cost_per_rescued_inr !== undefined
                ? `Est. ₹${o.estimated_cost_per_rescued_inr}/rescue`
                : "Target ≤₹10"}
            </span>
          </div>

          {/* 3-block top summary */}
          <div className="grid grid-cols-3 gap-3 border-b border-line pb-4">
            <div>
              <p className="metric-kicker">COD at Risk</p>
              <p className="tabular mt-1 text-lg font-semibold tracking-tight text-ink">
                {formatINR(o?.cod_value_at_risk_inr ?? 0)}
              </p>
              <p className="tabular mt-1 text-[11px] text-ink-muted">{o?.eligible_shipments ?? 0} AWBs</p>
            </div>
            <div className="border-l border-line pl-3">
              <p className="metric-kicker">RTO Avoided</p>
              <p className="tabular mt-1 text-lg font-semibold tracking-tight text-ink">
                {formatINR(o?.estimated_rto_cost_avoided_inr ?? 0)}
              </p>
              <p className="tabular mt-1 text-[11px] text-[#16A34A]">
                {o?.rescued_shipments ?? 0} verified
              </p>
            </div>
            <div className="border-l border-line pl-3">
              <p className="metric-kicker">Pending Sync</p>
              <p className="tabular mt-1 text-lg font-semibold tracking-tight text-ink">
                {o?.pending_tms_writes ?? 0}
              </p>
              <p className="tabular mt-1 inline-flex items-center gap-0.5 text-[11px] text-ink-muted">
                {(o?.pending_tms_writes ?? 0) === 0 ? (
                  <>All synced</>
                ) : (
                  <>
                    <ArrowDown className="h-3 w-3 text-[#DF4D6C]" /> Retrying
                  </>
                )}
              </p>
            </div>
          </div>

          {/* Horizontal segmented bar */}
          <div className="my-4 flex h-2 w-full gap-[2px] overflow-hidden rounded-full bg-[var(--bg-subtle)]">
            <span className="h-full bg-[#22C55E]" style={{ width: `${Math.max(rescuedShare, 1)}%` }} />
            <span className="h-full bg-[#C4E137]" style={{ width: `${activeShare}%` }} />
            <span className="h-full bg-transparent" style={{ width: `${pendingShare}%` }} />
          </div>

          {/* Filter tabs + search */}
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1 rounded-lg bg-[var(--bg-subtle)] p-0.5 text-[11px]">
              {[
                { key: "", label: "All" },
                { key: "uncontacted", label: "Open" },
                { key: "active", label: "Active" },
                { key: "resolved", label: "Rescued" },
              ].map((t) => (
                <button
                  key={t.key}
                  onClick={() => {
                    setQueueTab(t.key);
                    setQueuePage(1);
                  }}
                  className={`rounded-md px-2.5 py-1 font-medium transition ${
                    queueTab === t.key
                      ? "bg-surface text-ink shadow-sm"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-ink-muted" />
              <input
                value={queueSearch}
                onChange={(e) => {
                  setQueueSearch(e.target.value);
                  setQueuePage(1);
                }}
                placeholder="Search AWB…"
                className="ui-input h-7 w-36 pl-8 text-[11px]"
              />
            </div>
          </div>

          {/* Clean embedded table */}
          <div className="flex-1 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-line text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                  <th className="py-2 pr-2">Brand / AWB</th>
                  <th className="py-2 pr-2">Reason</th>
                  <th className="py-2 text-right">COD</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {queueQ.isLoading ? (
                  Array.from({ length: 6 }).map((_, i) => (
                    <tr key={i}>
                      <td colSpan={3} className="py-2.5">
                        <SkeletonBlock className="h-6" />
                      </td>
                    </tr>
                  ))
                ) : (queueQ.data?.items || []).length === 0 ? (
                  <tr>
                    <td colSpan={3} className="py-8 text-center text-xs text-ink-muted">
                      No shipments in this tab.
                    </td>
                  </tr>
                ) : (
                  (queueQ.data?.items || []).map((row) => (
                    <tr
                      key={row.awb}
                      onClick={() => openChatMut.mutate(row.awb)}
                      className="cursor-pointer transition hover:bg-[var(--bg-subtle)]"
                    >
                      <td className="py-2.5 pr-2">
                        <div className="flex items-center gap-2.5">
                          <BrandAvatar name={row.brand} />
                          <div className="min-w-0">
                            <p className="truncate font-medium text-ink">{row.brand}</p>
                            <p className="font-mono text-[10px] text-ink-muted">{row.awb}</p>
                          </div>
                        </div>
                      </td>
                      <td className="py-2.5 pr-2">
                        <span className="text-[11px] text-ink-secondary">{humanizeCode(row.ndr_reason)}</span>
                      </td>
                      <td className="tabular py-2.5 text-right font-semibold text-ink">
                        {formatINR(row.cod_amount)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* Pagination footer */}
          <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-[11px] text-ink-muted">
            <Link href="/ndrs" className="font-medium text-ink hover:underline">
              View all {queueQ.data?.total ?? 0} →
            </Link>
            <div className="flex items-center gap-1.5 tabular">
              <button
                onClick={() => setQueuePage((p) => Math.max(1, p - 1))}
                disabled={queuePage <= 1}
                className="rounded border border-line p-1 hover:bg-[var(--bg-subtle)] disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>
              <span>
                {queuePage} / {Math.max(1, queueQ.data?.total_pages ?? 1)}
              </span>
              <button
                onClick={() => setQueuePage((p) => p + 1)}
                disabled={queuePage >= (queueQ.data?.total_pages ?? 1)}
                className="rounded border border-line p-1 hover:bg-[var(--bg-subtle)] disabled:opacity-40"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </section>
      </div>

      {toast && <ToastBanner message={toast.msg} tone={toast.tone} onClose={() => setToast(null)} />}
    </div>
  );
}
