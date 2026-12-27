"use client";

import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import { humanizeCode, languageLabel } from "@/lib/utils";
import { BrandAvatar, SkeletonBlock } from "@/components/ui";
import { useTheme } from "@/components/providers";

const COLORS = ["#22C55E", "#C4E137", "#F4B731", "#DF4D6C", "#111315", "#94A3B8"];

export default function AnalyticsPage() {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const gridColor = isDark ? "rgba(255,255,255,0.06)" : "#EBEEF0";
  const tooltipStyle = {
    backgroundColor: isDark ? "#1C1C1C" : "#FFFFFF",
    border: `1px solid ${isDark ? "#2F2F2F" : "#E5E7EB"}`,
    borderRadius: "10px",
    boxShadow: "0 10px 28px rgba(0,0,0,0.08)",
    color: isDark ? "#F5F5F5" : "#111315",
    fontSize: "12px",
  };

  const analyticsQ = useQuery({ queryKey: ["analytics"], queryFn: () => api.getAnalytics() });
  const a = analyticsQ.data;

  if (analyticsQ.isLoading) {
    return (
      <div className="space-y-4">
        <SkeletonBlock className="h-8 w-52" />
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {Array.from({ length: 4 }).map((_, i) => <SkeletonBlock key={i} className="h-72 rounded-2xl" />)}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-ink">Insights & Analytics</h1>
        <p className="text-xs text-ink-secondary">Real database metrics across failure reasons, languages, daily trends, and brands.</p>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="ui-card p-5">
          <h2 className="text-[14px] font-semibold text-ink">Rescue Rate by Failure Reason</h2>
          <p className="mb-4 text-[11px] text-ink-muted">Only TMS-confirmed/reconciled writes count as rescued</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={(a?.ndr_by_reason || []).map((r) => ({ ...r, label: humanizeCode(r.reason) }))}>
                <CartesianGrid vertical={false} stroke={gridColor} strokeDasharray="2 2" />
                <XAxis dataKey="label" tick={{ fill: "#8E959E", fontSize: 10 }} axisLine={false} tickLine={false} interval={0} angle={-10} height={46} />
                <YAxis tick={{ fill: "#8E959E", fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Bar dataKey="total" name="Total" fill={isDark ? "#3F3F46" : "#E2E5E9"} radius={[5, 5, 0, 0]} />
                <Bar dataKey="rescued" name="Rescued" fill="#22C55E" radius={[5, 5, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="ui-card p-5">
          <h2 className="text-[14px] font-semibold text-ink">Daily NDR & Recovery Volume</h2>
          <p className="mb-4 text-[11px] text-ink-muted">Chronological ingestion and resolution counts</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={a?.daily_volume || []}>
                <CartesianGrid vertical={false} stroke={gridColor} strokeDasharray="2 2" />
                <XAxis dataKey="date" tick={{ fill: "#8E959E", fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: "#8E959E", fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Line type="monotone" dataKey="ndrs" name="NDRs" stroke={isDark ? "#F5F5F5" : "#111315"} strokeWidth={1.75} />
                <Line type="monotone" dataKey="conversations" name="Conversations" stroke="#C4E137" strokeWidth={2} />
                <Line type="monotone" dataKey="rescued" name="Rescued" stroke="#22C55E" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="ui-card p-5">
          <h2 className="text-[14px] font-semibold text-ink">Resolution by Language</h2>
          <p className="mb-4 text-[11px] text-ink-muted">Detected dynamically from customer messages</p>
          <div className="h-64">
            {(a?.resolution_by_language || []).length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-ink-muted">No conversations yet.</div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={(a?.resolution_by_language || []).map((l) => ({ ...l, label: languageLabel(l.language) }))}>
                  <CartesianGrid vertical={false} stroke={gridColor} strokeDasharray="2 2" />
                  <XAxis dataKey="label" tick={{ fill: "#8E959E", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fill: "#8E959E", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Bar dataKey="total" name="Total" fill={isDark ? "#3F3F46" : "#E2E5E9"} radius={[5, 5, 0, 0]} />
                  <Bar dataKey="resolved" name="Resolved" fill="#22C55E" radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="ui-card p-5">
          <h2 className="text-[14px] font-semibold text-ink">Structured Outcome Breakdown</h2>
          <p className="mb-4 text-[11px] text-ink-muted">Verified customer outcomes captured</p>
          <div className="h-64">
            {(a?.action_breakdown || []).length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-ink-muted">No outcomes recorded yet.</div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={a?.action_breakdown || []} dataKey="count" nameKey="outcome" innerRadius={52} outerRadius={84} paddingAngle={3}>
                    {(a?.action_breakdown || []).map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                  </Pie>
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      <div className="ui-card overflow-hidden">
        <div className="border-b border-line px-5 py-3.5">
          <h2 className="text-[14px] font-semibold text-ink">Brand Performance</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-line bg-subtle text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                <th className="px-5 py-2.5">Brand</th>
                <th className="px-5 py-2.5 text-right">NDR Shipments</th>
                <th className="px-5 py-2.5 text-right">Verified Rescued</th>
                <th className="px-5 py-2.5 text-right">Rescue Rate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {(a?.by_brand || []).map((b) => (
                <tr key={b.brand} className="hover:bg-subtle">
                  <td className="px-5 py-3">
                    <div className="flex items-center gap-2.5">
                      <BrandAvatar name={b.brand} />
                      <span className="font-medium text-ink">{b.brand}</span>
                    </div>
                  </td>
                  <td className="tabular px-5 py-3 text-right text-ink-secondary">{b.total}</td>
                  <td className="tabular px-5 py-3 text-right font-semibold text-[#16A34A]">{b.rescued}</td>
                  <td className="tabular px-5 py-3 text-right font-semibold text-ink">{b.rescue_rate_pct}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
