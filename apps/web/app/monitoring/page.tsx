"use client";

import { useQuery } from "@tanstack/react-query";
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
        <SkeletonBlock className="h-8 w-56" />
        <SkeletonBlock className="h-28 w-full rounded-2xl" />
        <SkeletonBlock className="h-64 w-full rounded-2xl" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-ink">Agent & TMS Monitoring</h1>
        <p className="text-xs text-ink-secondary">Provider execution telemetry, tokens, retries, and idempotent outbox ledger.</p>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        {[
          { label: "Agent Executions", val: m?.agent_executions ?? 0 },
          { label: "Avg Latency", val: `${m?.avg_llm_latency_ms ?? 0} ms` },
          { label: "Total Tokens", val: (m?.prompt_tokens ?? 0) + (m?.completion_tokens ?? 0) },
          { label: "Pending Outbox", val: m?.pending_operations ?? 0 },
          { label: "TMS Retries", val: m?.total_tms_retries ?? 0 },
        ].map((card) => (
          <div key={card.label} className="ui-card p-4">
            <p className="metric-kicker">{card.label}</p>
            <p className="tabular mt-2 text-2xl font-semibold tracking-tight text-ink">{card.val}</p>
          </div>
        ))}
      </div>

      <div className="ui-card overflow-hidden">
        <div className="border-b border-line px-5 py-3.5">
          <h2 className="text-[14px] font-semibold text-ink">Persistent TMS Outbox Operations</h2>
          <p className="text-[11px] text-ink-muted">Deterministic UUIDv5 idempotency keys surviving restarts & lost responses</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] text-left text-xs">
            <thead>
              <tr className="border-b border-line bg-subtle text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                <th className="px-4 py-2.5">AWB</th>
                <th className="px-4 py-2.5">Operation</th>
                <th className="px-4 py-2.5">Idempotency Key</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Attempts</th>
                <th className="px-4 py-2.5 text-right">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {(m?.recent_operations || []).length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-ink-muted">No TMS write operations yet.</td></tr>
              ) : (
                (m?.recent_operations || []).map((op) => (
                  <tr key={op.id} className="hover:bg-subtle">
                    <td className="px-4 py-3 font-mono font-medium text-ink">{op.awb}</td>
                    <td className="px-4 py-3 text-ink-secondary">{humanizeCode(op.operation_type)}</td>
                    <td className="px-4 py-3 font-mono text-[11px] text-ink-muted">{op.idempotency_key}</td>
                    <td className="px-4 py-3"><StatusPill label={op.status} tone={statusToneFor(op.status)} /></td>
                    <td className="tabular px-4 py-3 text-right font-semibold text-ink">{op.attempts}</td>
                    <td className="tabular px-4 py-3 text-right text-ink-muted">{formatDateTime(op.created_at)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="ui-card overflow-hidden">
        <div className="border-b border-line px-5 py-3.5">
          <h2 className="text-[14px] font-semibold text-ink">Recent Agent Executions</h2>
          <p className="text-[11px] text-ink-muted">Reports deterministic fallback vs external LLM providers faithfully</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] text-left text-xs">
            <thead>
              <tr className="border-b border-line bg-subtle text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                <th className="px-4 py-2.5">Provider / Model</th>
                <th className="px-4 py-2.5">Language</th>
                <th className="px-4 py-2.5">Intent</th>
                <th className="px-4 py-2.5 text-right">Latency</th>
                <th className="px-4 py-2.5 text-right">Tokens</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {(m?.recent_executions || []).length === 0 ? (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-ink-muted">No agent executions yet.</td></tr>
              ) : (
                (m?.recent_executions || []).map((ex) => (
                  <tr key={ex.id} className="hover:bg-subtle">
                    <td className="px-4 py-3 font-medium text-ink">{ex.provider} <span className="font-normal text-ink-muted">({ex.model})</span></td>
                    <td className="px-4 py-3 text-ink-secondary">{ex.language || "—"}</td>
                    <td className="px-4 py-3 font-mono text-[11px] text-ink-secondary">{ex.intent || "—"}</td>
                    <td className="tabular px-4 py-3 text-right text-ink">{ex.latency_ms} ms</td>
                    <td className="tabular px-4 py-3 text-right text-ink-secondary">{ex.tokens}</td>
                    <td className="px-4 py-3"><StatusPill label={ex.status} tone={statusToneFor(ex.status === "ok" ? "confirmed" : "warning")} /></td>
                    <td className="tabular px-4 py-3 text-right text-ink-muted">{formatDateTime(ex.created_at)}</td>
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
