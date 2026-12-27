"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, Cpu, RefreshCw, ShieldCheck, Timer } from "lucide-react";
import { api } from "@/lib/api";
import { formatDateTime, humanizeCode } from "@/lib/utils";
import { SkeletonBlock, StatusPill, statusToneFor } from "@/components/ui";

export default function MonitoringPage() {
  const q = useQuery({
    queryKey: ["monitoring"],
    queryFn: () => api.getMonitoring(),
    refetchInterval: 6000,
  });
  const m = q.data;

  if (q.isLoading) {
    return (
      <div className="space-y-4">
        <SkeletonBlock className="h-10 w-64" />
        <SkeletonBlock className="h-32 w-full rounded-2xl" />
        <SkeletonBlock className="h-64 w-full rounded-2xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5FC]">Agent & TMS Monitoring</h1>
        <p className="mt-1 text-sm text-[#929BB2]">
          Real LLM provider execution telemetry, token usage, retries, and persistent TMS outbox ledger.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {[
          { label: "Agent Executions", val: m?.agent_executions ?? 0, icon: Cpu, cls: "text-[#8175FF]" },
          { label: "Avg Latency", val: `${m?.avg_llm_latency_ms ?? 0} ms`, icon: Timer, cls: "text-[#40B9D9]" },
          { label: "Total Tokens", val: (m?.prompt_tokens ?? 0) + (m?.completion_tokens ?? 0), icon: Activity, cls: "text-[#26C995]" },
          { label: "Pending Outbox Ops", val: m?.pending_operations ?? 0, icon: RefreshCw, cls: "text-[#F4B860]" },
          { label: "TMS Retries", val: m?.total_tms_retries ?? 0, icon: ShieldCheck, cls: "text-[#F16D7A]" },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className="glass-panel rounded-2xl p-5">
              <div className="flex items-center justify-between text-xs text-[#929BB2]">
                <span>{card.label}</span>
                <Icon className={`h-4 w-4 ${card.cls}`} />
              </div>
              <p className="mt-2.5 text-2xl font-semibold text-[#F4F5FC]">{card.val}</p>
            </div>
          );
        })}
      </div>

      {/* Outbox Ledger */}
      <div className="glass-panel overflow-hidden rounded-2xl">
        <div className="border-b border-white/[0.07] px-5 py-4">
          <h2 className="text-sm font-semibold text-[#F4F5FC]">Persistent TMS Outbox Operations</h2>
          <p className="text-xs text-[#929BB2]">Deterministic UUIDv5 idempotency keys surviving restarts & dropped responses</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] text-left text-xs">
            <thead>
              <tr className="border-b border-white/[0.06] bg-white/[0.02] text-[#929BB2]">
                <th className="px-4 py-3 font-medium">AWB</th>
                <th className="px-4 py-3 font-medium">Operation</th>
                <th className="px-4 py-3 font-medium">Idempotency Key</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Attempts</th>
                <th className="px-4 py-3 font-medium">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {(m?.recent_operations || []).length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-[#646E87]">No TMS write operations recorded yet.</td></tr>
              ) : (
                (m?.recent_operations || []).map((op) => (
                  <tr key={op.id} className="hover:bg-white/[0.02]">
                    <td className="px-4 py-3 font-mono text-[#B5ADFF]">{op.awb}</td>
                    <td className="px-4 py-3 text-[#F4F5FC]">{humanizeCode(op.operation_type)}</td>
                    <td className="px-4 py-3 font-mono text-[11px] text-[#929BB2]">{op.idempotency_key}</td>
                    <td className="px-4 py-3"><StatusPill label={op.status} tone={statusToneFor(op.status)} /></td>
                    <td className="px-4 py-3 text-[#F4F5FC]">{op.attempts}</td>
                    <td className="px-4 py-3 text-[#646E87]">{formatDateTime(op.created_at)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Agent Executions */}
      <div className="glass-panel overflow-hidden rounded-2xl">
        <div className="border-b border-white/[0.07] px-5 py-4">
          <h2 className="text-sm font-semibold text-[#F4F5FC]">Recent Agent Executions</h2>
          <p className="text-xs text-[#929BB2]">Faithfully reports deterministic fallback vs external LLM providers</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] text-left text-xs">
            <thead>
              <tr className="border-b border-white/[0.06] bg-white/[0.02] text-[#929BB2]">
                <th className="px-4 py-3 font-medium">Provider / Model</th>
                <th className="px-4 py-3 font-medium">Language</th>
                <th className="px-4 py-3 font-medium">Intent</th>
                <th className="px-4 py-3 font-medium">Latency</th>
                <th className="px-4 py-3 font-medium">Tokens</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {(m?.recent_executions || []).length === 0 ? (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-[#646E87]">No agent turns executed yet.</td></tr>
              ) : (
                (m?.recent_executions || []).map((ex) => (
                  <tr key={ex.id} className="hover:bg-white/[0.02]">
                    <td className="px-4 py-3 text-[#F4F5FC]">{ex.provider} <span className="text-[#646E87]">({ex.model})</span></td>
                    <td className="px-4 py-3 text-[#929BB2]">{ex.language || "—"}</td>
                    <td className="px-4 py-3 font-mono text-[11px] text-[#40B9D9]">{ex.intent || "—"}</td>
                    <td className="px-4 py-3 text-[#F4F5FC]">{ex.latency_ms} ms</td>
                    <td className="px-4 py-3 text-[#929BB2]">{ex.tokens}</td>
                    <td className="px-4 py-3"><StatusPill label={ex.status} tone={statusToneFor(ex.status === "ok" ? "confirmed" : "warning")} /></td>
                    <td className="px-4 py-3 text-[#646E87]">{formatDateTime(ex.created_at)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
