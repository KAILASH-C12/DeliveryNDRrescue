"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { ChevronLeft, ChevronRight, MessageSquarePlus, Search, X } from "lucide-react";
import { api, NDRRow } from "@/lib/api";
import { formatDateTime, formatINR, humanizeCode, languageLabel } from "@/lib/utils";
import { SkeletonBlock, StatusPill, statusToneFor, ToastBanner } from "@/components/ui";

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
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5FC]">NDR Queue</h1>
        <p className="mt-1 text-sm text-[#929BB2]">
          Searchable, paginated view of ingested NDR shipments and TMS synchronization status.
        </p>
      </div>

      {/* Filters */}
      <div className="glass-panel grid grid-cols-1 gap-3 rounded-2xl p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#646E87]" />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search AWB, customer, city, pincode…"
            className="glass-input w-full pl-9"
          />
        </div>
        <select
          value={reason}
          onChange={(e) => {
            setReason(e.target.value);
            setPage(1);
          }}
          className="glass-input"
        >
          <option value="">All Reasons</option>
          <option value="CUSTOMER_NOT_REACHABLE">Customer Not Reachable</option>
          <option value="ADDRESS_ISSUE">Address Issue</option>
          <option value="FUTURE_DELIVERY_REQUESTED">Future Delivery</option>
          <option value="CUSTOMER_REFUSED">Customer Refused</option>
          <option value="COD_NOT_READY">COD Not Ready</option>
        </select>
        <select
          value={language}
          onChange={(e) => {
            setLanguage(e.target.value);
            setPage(1);
          }}
          className="glass-input"
        >
          <option value="">All Languages</option>
          <option value="en">English</option>
          <option value="hi">Hindi</option>
          <option value="hinglish">Hinglish</option>
          <option value="ta">Tamil</option>
        </select>
        <select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          className="glass-input"
        >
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
      <div className="glass-panel overflow-hidden rounded-2xl">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[960px] text-left text-xs">
            <thead>
              <tr className="border-b border-white/[0.07] bg-white/[0.02] text-[11px] uppercase tracking-wider text-[#929BB2]">
                <th className="px-4 py-3 font-medium">AWB</th>
                <th className="px-4 py-3 font-medium">Customer</th>
                <th className="px-4 py-3 font-medium">Brand</th>
                <th className="px-4 py-3 font-medium">NDR Reason</th>
                <th className="px-4 py-3 font-medium">Language</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Outcome</th>
                <th className="px-4 py-3 font-medium">TMS Sync</th>
                <th className="px-4 py-3 font-medium">Last Activity</th>
                <th className="px-4 py-3 text-right font-medium">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {ndrsQ.isLoading ? (
                Array.from({ length: 8 }).map((_, i) => (
                  <tr key={i}>
                    <td colSpan={10} className="px-4 py-3">
                      <SkeletonBlock className="h-6 w-full" />
                    </td>
                  </tr>
                ))
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={10} className="px-4 py-10 text-center text-sm text-[#929BB2]">
                    No NDR shipments match your filters.
                  </td>
                </tr>
              ) : (
                items.map((row) => (
                  <tr
                    key={row.awb}
                    onClick={() => setSelectedAwb(row.awb)}
                    className="cursor-pointer transition hover:bg-white/[0.03]"
                  >
                    <td className="px-4 py-3 font-mono text-[12px] font-medium text-[#B5ADFF]">{row.awb}</td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-[#F4F5FC]">{row.customer_name}</p>
                      <p className="text-[11px] text-[#646E87]">
                        {row.city || "—"} {row.pincode ? `· ${row.pincode}` : ""} · {formatINR(row.cod_amount)}
                      </p>
                    </td>
                    <td className="px-4 py-3 text-[#F4F5FC]">{row.brand}</td>
                    <td className="px-4 py-3">
                      <StatusPill label={humanizeCode(row.ndr_reason)} tone={statusToneFor(row.ndr_reason)} />
                    </td>
                    <td className="px-4 py-3 text-[#929BB2]">{languageLabel(row.language)}</td>
                    <td className="px-4 py-3">
                      <StatusPill
                        label={row.human_takeover ? "Takeover" : humanizeCode(row.conversation_status)}
                        tone={row.human_takeover ? "warning" : statusToneFor(row.conversation_status)}
                      />
                    </td>
                    <td className="px-4 py-3 text-[#929BB2]">
                      {row.outcome ? <StatusPill label={humanizeCode(row.outcome)} tone={statusToneFor(row.outcome)} /> : "—"}
                    </td>
                    <td className="px-4 py-3">
                      <StatusPill label={humanizeCode(row.tms_sync_status)} tone={statusToneFor(row.tms_sync_status)} />
                    </td>
                    <td className="px-4 py-3 text-[#646E87]">{formatDateTime(row.last_activity)}</td>
                    <td className="px-4 py-3 text-right" onClick={(e) => e.stopPropagation()}>
                      <button
                        onClick={() => openChatMut.mutate(row.awb)}
                        disabled={openChatMut.isPending}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#8175FF]/35 bg-[#8175FF]/15 px-2.5 py-1.5 text-[11px] font-medium text-[#F4F5FC] hover:bg-[#8175FF]/30"
                      >
                        <MessageSquarePlus className="h-3.5 w-3.5" />
                        {row.conversation_id ? "Open" : "Start Chat"}
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex items-center justify-between border-t border-white/[0.07] px-4 py-3 text-xs text-[#929BB2]">
          <span>
            Showing {items.length} of {ndrsQ.data?.total ?? 0} shipments · Page {page} / {Math.max(1, ndrsQ.data?.total_pages ?? 1)}
          </span>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page <= 1}
              className="rounded-lg border border-white/10 p-1.5 hover:bg-white/[0.06] disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              onClick={() => setPage((p) => p + 1)}
              disabled={page >= (ndrsQ.data?.total_pages ?? 1)}
              className="rounded-lg border border-white/10 p-1.5 hover:bg-white/[0.06] disabled:opacity-40"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Shipment Detail Drawer */}
      {selectedAwb && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/50 backdrop-blur-sm" onClick={() => setSelectedAwb(null)}>
          <div
            className="glass-panel h-full w-full max-w-md overflow-y-auto border-l border-white/10 p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <div>
                <p className="font-mono text-sm font-semibold text-[#B5ADFF]">{selectedAwb}</p>
                <p className="text-xs text-[#929BB2]">Chronological Shipment Timeline & TMS Ledger</p>
              </div>
              <button onClick={() => setSelectedAwb(null)} className="rounded-lg p-1.5 hover:bg-white/10">
                <X className="h-4 w-4" />
              </button>
            </div>
            {detailQ.isLoading ? (
              <SkeletonBlock className="mt-6 h-48" />
            ) : detailQ.data ? (
              <div className="mt-5 space-y-5 text-xs">
                <div className="rounded-xl border border-white/[0.07] bg-white/[0.03] p-4 space-y-1.5">
                  <p><span className="text-[#646E87]">Customer:</span> {String(detailQ.data.customer_name)} ({String(detailQ.data.customer_phone_masked || "masked")})</p>
                  <p><span className="text-[#646E87]">Brand:</span> {String(detailQ.data.brand)}</p>
                  <p><span className="text-[#646E87]">Reason:</span> {humanizeCode(String(detailQ.data.ndr_reason))}</p>
                  <p><span className="text-[#646E87]">Status:</span> {humanizeCode(String(detailQ.data.shipment_status))}</p>
                  <p><span className="text-[#646E87]">Amount:</span> {formatINR(Number(detailQ.data.cod_amount || 0))} ({String(detailQ.data.payment_mode).toUpperCase()})</p>
                </div>
                <button
                  onClick={() => openChatMut.mutate(selectedAwb)}
                  className="w-full rounded-xl bg-[#8175FF] py-2.5 text-xs font-semibold text-white hover:bg-[#7064f0]"
                >
                  Open / Initiate Recovery Conversation
                </button>
                <div>
                  <h3 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-[#929BB2]">Timeline</h3>
                  <div className="space-y-3 border-l border-white/10 pl-4">
                    {((detailQ.data.timeline as Array<{ id: string; description: string; verification_tier: string; timestamp: string }>) || []).map((ev) => (
                      <div key={ev.id} className="relative">
                        <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-[#8175FF]" />
                        <p className="text-[#F4F5FC]">{ev.description}</p>
                        <div className="mt-1 flex items-center gap-2">
                          <StatusPill label={humanizeCode(ev.verification_tier)} tone={statusToneFor(ev.verification_tier === "tms_confirmed" ? "confirmed" : "neutral")} />
                          <span className="text-[10px] text-[#646E87]">{formatDateTime(ev.timestamp)}</span>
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
