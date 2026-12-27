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
import { SkeletonBlock } from "@/components/ui";

const COLORS = ["#8175FF", "#40B9D9", "#26C995", "#F4B860", "#F16D7A", "#A78BFA"];
const tooltipStyle = {
  backgroundColor: "#101629",
  border: "1px solid rgba(255,255,255,0.12)",
  borderRadius: "10px",
  color: "#F4F5FC",
  fontSize: "12px",
};

export default function AnalyticsPage() {
  const analyticsQ = useQuery({ queryKey: ["analytics"], queryFn: () => api.getAnalytics() });
  const a = analyticsQ.data;

  if (analyticsQ.isLoading) {
    return (
      <div className="space-y-4">
        <SkeletonBlock className="h-10 w-64" />
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {Array.from({ length: 4 }).map((_, i) => <SkeletonBlock key={i} className="h-72 rounded-2xl" />)}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5FC]">Analytics</h1>
        <p className="mt-1 text-sm text-[#929BB2]">
          Real database aggregations across NDR reasons, languages, daily trends, outcomes, and D2C brands.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="glass-panel rounded-2xl p-5">
          <h2 className="mb-1 text-sm font-semibold text-[#F4F5FC]">Rescue Rate by Failure Reason</h2>
          <p className="mb-4 text-xs text-[#929BB2]">Only TMS-confirmed/reconciled writes count as rescued</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={(a?.ndr_by_reason || []).map((r) => ({ ...r, label: humanizeCode(r.reason) }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                <XAxis dataKey="label" tick={{ fill: "#929BB2", fontSize: 10 }} interval={0} angle={-10} height={48} />
                <YAxis tick={{ fill: "#929BB2", fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Bar dataKey="total" name="Total" fill="#8175FF" radius={[6, 6, 0, 0]} />
                <Bar dataKey="rescued" name="Rescued" fill="#26C995" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-5">
          <h2 className="mb-1 text-sm font-semibold text-[#F4F5FC]">Daily NDR & Recovery Volume</h2>
          <p className="mb-4 text-xs text-[#929BB2]">Chronological ingestion and resolution counts</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={a?.daily_volume || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                <XAxis dataKey="date" tick={{ fill: "#929BB2", fontSize: 11 }} />
                <YAxis tick={{ fill: "#929BB2", fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Line type="monotone" dataKey="ndrs" name="NDRs" stroke="#8175FF" strokeWidth={2} />
                <Line type="monotone" dataKey="conversations" name="Conversations" stroke="#40B9D9" strokeWidth={2} />
                <Line type="monotone" dataKey="rescued" name="Rescued" stroke="#26C995" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-5">
          <h2 className="mb-1 text-sm font-semibold text-[#F4F5FC]">Resolution by Language</h2>
          <p className="mb-4 text-xs text-[#929BB2]">Detected from actual customer messages</p>
          <div className="h-64">
            {(a?.resolution_by_language || []).length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-[#646E87]">
                No conversations yet — start chats from the NDR Queue.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={(a?.resolution_by_language || []).map((l) => ({ ...l, label: languageLabel(l.language) }))}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="label" tick={{ fill: "#929BB2", fontSize: 11 }} />
                  <YAxis tick={{ fill: "#929BB2", fontSize: 11 }} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Bar dataKey="total" name="Total" fill="#40B9D9" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="resolved" name="Resolved" fill="#26C995" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-5">
          <h2 className="mb-1 text-sm font-semibold text-[#F4F5FC]">Structured Outcome Breakdown</h2>
          <p className="mb-4 text-xs text-[#929BB2]">Verified customer outcomes captured</p>
          <div className="h-64">
            {(a?.action_breakdown || []).length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-[#646E87]">
                No confirmed outcomes recorded yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={a?.action_breakdown || []} dataKey="count" nameKey="outcome" innerRadius={50} outerRadius={85} paddingAngle={3}>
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

      {/* Brand Table */}
      <div className="glass-panel overflow-hidden rounded-2xl">
        <div className="border-b border-white/[0.07] px-5 py-4">
          <h2 className="text-sm font-semibold text-[#F4F5FC]">Brand Performance</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-white/[0.06] bg-white/[0.02] text-[#929BB2]">
                <th className="px-5 py-3 font-medium">Brand</th>
                <th className="px-5 py-3 font-medium">NDR Shipments</th>
                <th className="px-5 py-3 font-medium">Verified Rescued</th>
                <th className="px-5 py-3 font-medium">Rescue Rate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {(a?.by_brand || []).map((b) => (
                <tr key={b.brand} className="hover:bg-white/[0.02]">
                  <td className="px-5 py-3 font-medium text-[#F4F5FC]">{b.brand}</td>
                  <td className="px-5 py-3 text-[#929BB2]">{b.total}</td>
                  <td className="px-5 py-3 text-[#26C995]">{b.rescued}</td>
                  <td className="px-5 py-3 text-[#F4F5FC]">{b.rescue_rate_pct}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
