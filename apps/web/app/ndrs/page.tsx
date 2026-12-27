"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { ChevronLeft, ChevronRight, MessageSquarePlus, Search, X } from "lucide-react";
import { api, NDRRow } from "@/lib/api";
import { formatDateTime, formatINR, humanizeCode, languageLabel } from "@/lib/utils";
import { BrandAvatar, SkeletonBlock, StatusPill, statusToneFor, ToastBanner } from "@/components/ui";

export default function NDRsPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [reason, setReason] = useState("");
  const [language, setLanguage] = useState("");
  const [status, setStatus] = useState("");
  const [selectedAwb, setSelectedAwb] = useState<string | null>(null);
  const [toast, setToast] = useState<{ msg: string; tone: "success" | "danger" } | null>(null);

  const ndrsQ = useQuery({
    queryKey: ["ndrs", page, search, reason, language, status],
    queryFn: () =>
      api.getNdrs({
        page,
        per_page: 20,
        search: search || undefined,
        reason: reason || undefined,
        language: language || undefined,
        status: status || undefined,
      }),
  });

  const detailQ = useQuery({
    queryKey: ["shipment", selectedAwb],
    queryFn: () => api.getShipment(selectedAwb!),
    enabled: Boolean(selectedAwb),
  });

  const openChatMut = useMutation({
    mutationFn: (awb: string) => api.openConversation(awb),
    onSuccess: (conv) => {
      qc.invalidateQueries({ queryKey: ["conversations"] });
      qc.invalidateQueries({ queryKey: ["ndrs"] });
      router.push(`/inbox?id=${conv.id}`);
    },
    onError: (err: Error) => setToast({ msg: err.message, tone: "danger" }),
  });

  const items: NDRRow[] = ndrsQ.data?.items || [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink">NDR Queue</h1>
          <p className="text-xs text-ink-secondary">
            Searchable, paginated shipments synced with Dellivery TMS.
          </p>
        </div>
        <span className="tabular text-xs font-medium text-ink-muted">
          {ndrsQ.data?.total ?? 0} total shipments
        </span>
      </div>

      {/* Filters */}
      <div className="ui-card grid grid-cols-1 gap-3 p-3.5 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-ink-muted" />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search AWB, customer, city, pincode…"
            className="ui-input w-full pl-8 text-xs"
          />
        </div>
        <select value={reason} onChange={(e) => { setReason(e.target.value); setPage(1); }} className="ui-input text-xs">
          <option value="">All Reasons</option>
          <option value="CUSTOMER_NOT_REACHABLE">Customer Not Reachable</option>
          <option value="ADDRESS_ISSUE">Address Issue</option>
          <option value="FUTURE_DELIVERY_REQUESTED">Future Delivery</option>
          <option value="CUSTOMER_REFUSED">Customer Refused</option>
          <option value="COD_NOT_READY">COD Not Ready</option>
        </select>
        <select value={language} onChange={(e) => { setLanguage(e.target.value); setPage(1); }} className="ui-input text-xs">
          <option value="">All Languages</option>
          <option value="en">English</option>
          <option value="hi">Hindi</option>
          <option value="hinglish">Hinglish</option>
          <option value="ta">Tamil</option>
        </select>
        <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className="ui-input text-xs">
          <option value="">All Statuses</option>
          <option value="uncontacted">Uncontacted</option>
          <option value="active">Active</option>
          <option value="resolved">Resolved</option>
          <option value="handoff">Human Handoff</option>
          <option value="rto_confirmed">RTO Confirmed</option>
          <option value="opted_out">Opted Out</option>
        </select>
      </div>

      {/* Table */}
      <div className="ui-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[960px] text-left text-xs">
            <thead>
              <tr className="border-b border-line bg-subtle text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                <th className="px-4 py-3">Brand / AWB</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Reason</th>
                <th className="px-4 py-3">Language</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Outcome</th>
                <th className="px-4 py-3">TMS Sync</th>
                <th className="px-4 py-3 text-right">COD</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {ndrsQ.isLoading ? (
                Array.from({ length: 8 }).map((_, i) => (
                  <tr key={i}><td colSpan={9} className="px-4 py-3"><SkeletonBlock className="h-6 w-full" /></td></tr>
                ))
              ) : items.length === 0 ? (
                <tr><td colSpan={9} className="px-4 py-10 text-center text-xs text-ink-muted">No NDR shipments match your filters.</td></tr>
              ) : (
                items.map((row) => (
                  <tr key={row.awb} onClick={() => setSelectedAwb(row.awb)} className="cursor-pointer transition hover:bg-subtle">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2.5">
                        <BrandAvatar name={row.brand} />
                        <div>
                          <p className="font-medium text-ink">{row.brand}</p>
                          <p className="font-mono text-[10px] text-ink-muted">{row.awb}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-ink">{row.customer_name}</p>
                      <p className="text-[11px] text-ink-muted">{row.city || "—"} {row.pincode ? `· ${row.pincode}` : ""}</p>
                    </td>
                    <td className="px-4 py-3"><StatusPill label={humanizeCode(row.ndr_reason)} tone={statusToneFor(row.ndr_reason)} /></td>
                    <td className="px-4 py-3 text-ink-secondary">{languageLabel(row.language)}</td>
                    <td className="px-4 py-3">
                      <StatusPill
                        label={row.human_takeover ? "Takeover" : humanizeCode(row.conversation_status)}
                        tone={row.human_takeover ? "warning" : statusToneFor(row.conversation_status)}
                      />
                    </td>
                    <td className="px-4 py-3">{row.outcome ? <StatusPill label={humanizeCode(row.outcome)} tone={statusToneFor(row.outcome)} /> : <span className="text-ink-muted">—</span>}</td>
                    <td className="px-4 py-3"><StatusPill label={humanizeCode(row.tms_sync_status)} tone={statusToneFor(row.tms_sync_status)} /></td>
                    <td className="tabular px-4 py-3 text-right font-semibold text-ink">{formatINR(row.cod_amount)}</td>
                    <td className="px-4 py-3 text-right" onClick={(e) => e.stopPropagation()}>
                      <button
                        onClick={() => openChatMut.mutate(row.awb)}
                        disabled={openChatMut.isPending}
                        className="ui-btn-secondary px-2.5 py-1 text-[11px]"
                      >
                        <MessageSquarePlus className="h-3.5 w-3.5" />
                        {row.conversation_id ? "Open" : "Chat"}
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-line px-4 py-3 text-[11px] text-ink-muted tabular">
          <span>Showing {items.length} of {ndrsQ.data?.total ?? 0} · Page {page} / {Math.max(1, ndrsQ.data?.total_pages ?? 1)}</span>
          <div className="flex items-center gap-1.5">
            <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={page <= 1} className="rounded border border-line p-1 hover:bg-subtle disabled:opacity-40"><ChevronLeft className="h-3.5 w-3.5" /></button>
            <button onClick={() => setPage((p) => p + 1)} disabled={page >= (ndrsQ.data?.total_pages ?? 1)} className="rounded border border-line p-1 hover:bg-subtle disabled:opacity-40"><ChevronRight className="h-3.5 w-3.5" /></button>
          </div>
        </div>
      </div>

      {/* Shipment Detail Drawer */}
      {selectedAwb && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/30 backdrop-blur-[2px]" onClick={() => setSelectedAwb(null)}>
          <div className="h-full w-full max-w-md overflow-y-auto border-l border-line bg-surface p-6 shadow-float" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <div>
                <p className="font-mono text-sm font-semibold text-ink">{selectedAwb}</p>
                <p className="text-xs text-ink-muted">Shipment Timeline & Outbox Ledger</p>
              </div>
              <button onClick={() => setSelectedAwb(null)} className="rounded-lg p-1.5 hover:bg-subtle"><X className="h-4 w-4" /></button>
            </div>
            {detailQ.isLoading ? (
              <SkeletonBlock className="mt-6 h-48" />
            ) : detailQ.data ? (
              <div className="mt-5 space-y-5 text-xs">
                <div className="space-y-1.5 rounded-xl border border-line bg-subtle p-4">
                  <p><span className="text-ink-muted">Customer:</span> <span className="font-medium text-ink">{String(detailQ.data.customer_name)}</span> ({String(detailQ.data.customer_phone_masked || "masked")})</p>
                  <p><span className="text-ink-muted">Brand:</span> {String(detailQ.data.brand)}</p>
                  <p><span className="text-ink-muted">Reason:</span> {humanizeCode(String(detailQ.data.ndr_reason))}</p>
                  <p><span className="text-ink-muted">Status:</span> {humanizeCode(String(detailQ.data.shipment_status))}</p>
                  <p className="tabular"><span className="text-ink-muted">Amount:</span> {formatINR(Number(detailQ.data.cod_amount || 0))} ({String(detailQ.data.payment_mode).toUpperCase()})</p>
                </div>
                <button onClick={() => openChatMut.mutate(selectedAwb)} className="ui-btn-primary w-full py-2.5">
                  Open / Start Recovery Conversation
                </button>
                <div>
                  <h3 className="metric-kicker mb-3">Chronological Timeline</h3>
                  <div className="space-y-3 border-l-2 border-line pl-4">
                    {((detailQ.data.timeline as Array<{ id: string; description: string; verification_tier: string; timestamp: string }>) || []).map((ev) => (
                      <div key={ev.id} className="relative">
                        <span className={`absolute -left-[22px] top-1 h-2.5 w-2.5 rounded-full ${ev.verification_tier === "tms_confirmed" ? "bg-[#22C55E]" : "bg-[#111315] dark:bg-[#A1A1AA]"}`} />
                        <p className="text-ink">{ev.description}</p>
                        <div className="mt-1 flex items-center gap-2">
                          <StatusPill label={humanizeCode(ev.verification_tier)} tone={ev.verification_tier === "tms_confirmed" ? "success" : "neutral"} />
                          <span className="text-[10px] text-ink-muted tabular">{formatDateTime(ev.timestamp)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}

      {toast && <ToastBanner message={toast.msg} tone={toast.tone} onClose={() => setToast(null)} />}
    </div>
  );
}
