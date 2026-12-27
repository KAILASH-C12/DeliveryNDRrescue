"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  IndianRupee,
  MessageSquare,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import Link from "next/link";
import { api } from "@/lib/api";
import { formatINR, humanizeCode } from "@/lib/utils";
import { SkeletonBlock, StatusPill, ToastBanner } from "@/components/ui";

const CHART_COLORS = ["#8175FF", "#40B9D9", "#26C995", "#F4B860", "#F16D7A", "#A78BFA"];

export default function OverviewPage() {
  const qc = useQueryClient();
  const [dateRange, setDateRange] = useState<{ start_date?: string; end_date?: string }>({});
  const [toast, setToast] = useState<{ msg: string; tone: "success" | "danger" | "warning" } | null>(null);

  const overviewQ = useQuery({
    queryKey: ["overview", dateRange],
    queryFn: () => api.getOverview(dateRange),
  });
  const analyticsQ = useQuery({
    queryKey: ["analytics"],
    queryFn: () => api.getAnalytics(),
  });

  const syncMut = useMutation({
    mutationFn: () => api.syncTms(2),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["overview"] });
      qc.invalidateQueries({ queryKey: ["analytics"] });
      qc.invalidateQueries({ queryKey: ["ndrs"] });
      setToast({
        msg: `Synced ${res.events_fetched} events (${res.inserted} new, ${res.deduplicated} deduplicated).`,
        tone: "success",
      });
    },
    onError: (err: Error) => {
      setToast({ msg: `TMS sync unavailable: ${err.message}`, tone: "warning" });
    },
  });

  const o = overviewQ.data;
  const a = analyticsQ.data;

  const kpis = o
    ? [
        {
          label: "Total NDR Events",
          value: o.total_ndr_events.toLocaleString("en-IN"),
          sub: `${formatINR(o.cod_value_at_risk_inr)} COD at risk`,
          icon: AlertTriangle,
          tone: "text-[#F4B860]",
        },
        {
          label: "Customers Contacted",
          value: o.customers_contacted.toLocaleString("en-IN"),
          sub: `Contact rate: ${o.contact_rate_pct}%`,
          icon: MessageSquare,
          tone: "text-[#40B9D9]",
        },
        {
          label: "Verified Rescued",
          value: o.rescued_shipments.toLocaleString("en-IN"),
          sub: `Rescue rate: ${o.rescue_rate_pct}% (TMS-confirmed)`,
          icon: CheckCircle2,
          tone: "text-[#26C995]",
        },
        {
          label: "Est. RTO Cost Avoided",
          value: formatINR(o.estimated_rto_cost_avoided_inr),
          sub: `Assumed ₹${o.assumed_rto_cost_inr}/RTO (estimate)`,
          icon: IndianRupee,
          tone: "text-[#8175FF]",
        },
        {
          label: "RTO Confirmed",
          value: o.rto_confirmed.toLocaleString("en-IN"),
          sub: `${o.resolved_conversations} total resolved`,
          icon: ShieldAlert,
          tone: "text-[#F16D7A]",
        },
        {
          label: "Pending TMS Writes",
          value: o.pending_tms_writes.toLocaleString("en-IN"),
          sub: `${o.human_handoffs} human handoffs`,
          icon: Clock,
          tone: o.pending_tms_writes > 0 ? "text-[#F4B860]" : "text-[#26C995]",
        },
        {
          label: "Active Conversations",
          value: o.active_conversations.toLocaleString("en-IN"),
          sub: `Resolution rate: ${o.resolution_rate_pct}%`,
          icon: Users,
          tone: "text-[#40B9D9]",
        },
        {
          label: "Avg Time to Resolve",
          value: o.avg_time_to_resolve_min !== null ? `${o.avg_time_to_resolve_min}m` : "—",
          sub:
            o.estimated_cost_per_rescued_inr !== null
              ? `Est. ₹${o.estimated_cost_per_rescued_inr}/rescue (target ≤₹10)`
              : "Target: median < 120m",
          icon: Sparkles,
          tone: "text-[#8175FF]",
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <StatusPill label="Real PostgreSQL / TMS Metrics" tone="success" />
          <h1 className="mt-2.5 text-2xl font-semibold tracking-tight text-[#F4F5FC] sm:text-3xl">
            Operations Overview
          </h1>
          <p className="mt-1 text-sm text-[#929BB2]">
            Live COD recovery funnel, TMS write-back health, and verified rescue performance.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <input
            type="date"
            aria-label="Start date"
            className="glass-input text-xs"
            onChange={(e) => setDateRange((p) => ({ ...p, start_date: e.target.value || undefined }))}
          />
          <input
            type="date"
            aria-label="End date"
            className="glass-input text-xs"
            onChange={(e) => setDateRange((p) => ({ ...p, end_date: e.target.value || undefined }))}
          />
          <button
            onClick={() => syncMut.mutate()}
            disabled={syncMut.isPending}
            className="inline-flex items-center gap-2 rounded-xl border border-[#8175FF]/40 bg-[#8175FF]/20 px-4 py-2 text-xs font-medium text-[#F4F5FC] transition hover:bg-[#8175FF]/30 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncMut.isPending ? "animate-spin" : ""}`} />
            {syncMut.isPending ? "Syncing TMS…" : "Poll TMS NDRs"}
          </button>
          <Link
            href="/inbox"
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.05] px-4 py-2 text-xs font-medium text-[#F4F5FC] transition hover:bg-white/[0.09]"
          >
            Open Inbox <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>

      {/* KPI Grid */}
      {overviewQ.isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <SkeletonBlock key={i} className="h-28 rounded-2xl" />
          ))}
        </div>
      ) : overviewQ.isError ? (
        <div className="glass-panel rounded-2xl border-[#F16D7A]/30 p-6 text-sm text-[#F7A4AC]">
          Failed to load overview metrics. Make sure the FastAPI backend is running on port 8000.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {kpis.map((item, idx) => {
            const Icon = item.icon;
            return (
              <motion.div
                key={item.label}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, delay: idx * 0.03 }}
                className="glass-panel-hover rounded-2xl p-5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-[#929BB2]">{item.label}</span>
                  <Icon className={`h-4 w-4 ${item.tone}`} />
                </div>
                <p className="mt-3 text-2xl font-semibold tracking-tight text-[#F4F5FC]">{item.value}</p>
                <p className="mt-1 text-xs text-[#646E87]">{item.sub}</p>
              </motion.div>
            );
          })}
        </div>
      )}

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="glass-panel rounded-2xl p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#F4F5FC]">NDR Volume by Failure Reason</h2>
              <p className="text-xs text-[#929BB2]">Actual ingested shipment records</p>
            </div>
            <Link href="/analytics" className="text-xs font-medium text-[#8175FF] hover:underline">
              Full Analytics →
            </Link>
          </div>
          {analyticsQ.isLoading ? (
            <SkeletonBlock className="h-64" />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={(a?.ndr_by_reason || []).map((r) => ({ ...r, name: humanizeCode(r.reason) }))}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="name" tick={{ fill: "#929BB2", fontSize: 11 }} interval={0} angle={-10} height={50} />
                  <YAxis tick={{ fill: "#929BB2", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#101629",
                      border: "1px solid rgba(255,255,255,0.12)",
                      borderRadius: "10px",
                      color: "#F4F5FC",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="total" name="Total NDRs" fill="#8175FF" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="rescued" name="TMS Verified Rescued" fill="#26C995" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="glass-panel rounded-2xl p-5">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-[#F4F5FC]">Top Brands at Risk</h2>
            <p className="text-xs text-[#929BB2]">Share of open COD NDR queue</p>
          </div>
          {analyticsQ.isLoading ? (
            <SkeletonBlock className="h-64" />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={(a?.by_brand || []).slice(0, 6)}
                    dataKey="total"
                    nameKey="brand"
                    innerRadius={52}
                    outerRadius={82}
                    paddingAngle={3}
                  >
                    {(a?.by_brand || []).slice(0, 6).map((_, i) => (
                      <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#101629",
                      border: "1px solid rgba(255,255,255,0.12)",
                      borderRadius: "10px",
                      color: "#F4F5FC",
                      fontSize: "12px",
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Transparency banner */}
      <div className="glass-panel flex flex-col gap-2 rounded-2xl p-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-xs text-[#929BB2]">
          <strong className="text-[#F4F5FC]">Metric honesty guarantee:</strong> Shipments count as rescued{" "}
          <em>only</em> after TMS write-back confirmation or timeline reconciliation. Re-attempt scheduled is never equated with delivered.
        </p>
        <Link href="/monitoring" className="whitespace-nowrap text-xs font-medium text-[#40B9D9] hover:underline">
          Inspect Outbox Ledger →
        </Link>
      </div>

      {toast && <ToastBanner message={toast.msg} tone={toast.tone} onClose={() => setToast(null)} />}
    </div>
  );
}
