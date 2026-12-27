"use client";

import { Suspense, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  CheckCircle2,
  ExternalLink,
  Hand,
  Play,
  Send,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { api, ConversationSummary } from "@/lib/api";
import { formatDateTime, formatINR, humanizeCode, languageLabel } from "@/lib/utils";
import { EmptyState, SkeletonBlock, StatusPill, statusToneFor, ToastBanner } from "@/components/ui";

function InboxContent() {
  const qc = useQueryClient();
  const searchParams = useSearchParams();
  const initialId = searchParams.get("id");
  const [selectedId, setSelectedId] = useState<string | null>(initialId);
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState("");
  const [toast, setToast] = useState<{ msg: string; tone: "success" | "danger" } | null>(null);

  const listQ = useQuery({
    queryKey: ["conversations", search],
    queryFn: () => api.getConversations({ search: search || undefined }),
    refetchInterval: 8000,
  });

  useEffect(() => {
    if (!selectedId && listQ.data?.items?.length) {
      setSelectedId(listQ.data.items[0].id);
    }
  }, [listQ.data, selectedId]);

  const detailQ = useQuery({
    queryKey: ["conversation", selectedId],
    queryFn: () => api.getConversation(selectedId!),
    enabled: Boolean(selectedId),
    refetchInterval: 5000,
  });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["conversation", selectedId] });
    qc.invalidateQueries({ queryKey: ["conversations"] });
    qc.invalidateQueries({ queryKey: ["overview"] });
  };

  const takeoverMut = useMutation({
    mutationFn: (id: string) => api.takeover(id),
    onSuccess: () => {
      invalidate();
      setToast({ msg: "Human takeover enabled — AI automation paused.", tone: "success" });
    },
    onError: (e: Error) => setToast({ msg: e.message, tone: "danger" }),
  });

  const resumeMut = useMutation({
    mutationFn: (id: string) => api.resume(id),
    onSuccess: () => {
      invalidate();
      setToast({ msg: "AI automation resumed.", tone: "success" });
    },
    onError: (e: Error) => setToast({ msg: e.message, tone: "danger" }),
  });

  const closeMut = useMutation({
    mutationFn: (id: string) => api.closeConversation(id),
    onSuccess: () => {
      invalidate();
      setToast({ msg: "Conversation closed.", tone: "success" });
    },
    onError: (e: Error) => setToast({ msg: e.message, tone: "danger" }),
  });

  const replyMut = useMutation({
    mutationFn: ({ id, text }: { id: string; text: string }) => api.sendManualReply(id, text),
    onSuccess: () => {
      setDraft("");
      invalidate();
    },
    onError: (e: Error) => setToast({ msg: e.message, tone: "danger" }),
  });

  const convs: ConversationSummary[] = listQ.data?.items || [];
  const d = detailQ.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5FC]">Conversation Inbox</h1>
          <p className="text-xs text-[#929BB2]">Split-view operations workspace with human takeover and verified TMS sync.</p>
        </div>
        {d && (
          <Link
            href={`/chat/${d.id}`}
            target="_blank"
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#40B9D9]/35 bg-[#40B9D9]/15 px-3.5 py-2 text-xs font-medium text-[#86DCF2] hover:bg-[#40B9D9]/25"
          >
            Open Customer Chat View <ExternalLink className="h-3.5 w-3.5" />
          </Link>
        )}
      </div>

      {!listQ.isLoading && convs.length === 0 ? (
        <EmptyState
          title="No active conversations yet"
          description="Start a recovery conversation from the NDR Queue to interact with customers and inspect live TMS write-backs."
          action={
            <Link href="/ndrs" className="rounded-xl bg-[#8175FF] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7064f0]">
              Go to NDR Queue
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* LEFT: Conversation list */}
          <div className="glass-panel flex max-h-[75vh] flex-col rounded-2xl lg:col-span-3">
            <div className="border-b border-white/[0.07] p-3">
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter AWB or customer…"
                className="glass-input w-full text-xs"
              />
            </div>
            <div className="flex-1 divide-y divide-white/[0.05] overflow-y-auto">
              {convs.map((c) => (
                <button
                  key={c.id}
                  onClick={() => setSelectedId(c.id)}
                  className={`w-full p-3.5 text-left transition ${
                    selectedId === c.id ? "bg-[#8175FF]/15" : "hover:bg-white/[0.03]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-[#F4F5FC]">{c.customer_name}</span>
                    {c.unread_count > 0 && (
                      <span className="rounded-full bg-[#8175FF] px-1.5 py-0.5 text-[10px] font-bold text-white">
                        {c.unread_count}
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 font-mono text-[11px] text-[#B5ADFF]">{c.awb}</p>
                  <p className="mt-1 truncate text-[11px] text-[#929BB2]">{c.last_message_preview || "—"}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <StatusPill label={languageLabel(c.language)} tone="accent" />
                    <StatusPill label={c.human_takeover ? "Takeover" : humanizeCode(c.status)} tone={c.human_takeover ? "warning" : statusToneFor(c.status)} />
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* CENTER: Chat stream */}
          <div className="glass-panel flex max-h-[75vh] flex-col rounded-2xl lg:col-span-5">
            {d ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.07] px-4 py-3">
                  <div>
                    <p className="text-sm font-semibold text-[#F4F5FC]">{d.customer_name}</p>
                    <p className="text-[11px] text-[#929BB2]">
                      {d.awb} · State: <span className="font-mono text-[#40B9D9]">{d.current_state}</span>
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {!d.human_takeover ? (
                      <button
                        onClick={() => takeoverMut.mutate(d.id)}
                        disabled={takeoverMut.isPending}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#F4B860]/35 bg-[#F4B860]/15 px-2.5 py-1.5 text-[11px] font-medium text-[#F8D08E] hover:bg-[#F4B860]/25"
                      >
                        <Hand className="h-3.5 w-3.5" /> Take Over
                      </button>
                    ) : !d.opt_out ? (
                      <button
                        onClick={() => resumeMut.mutate(d.id)}
                        disabled={resumeMut.isPending}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#26C995]/35 bg-[#26C995]/15 px-2.5 py-1.5 text-[11px] font-medium text-[#67E5BA] hover:bg-[#26C995]/25"
                      >
                        <Play className="h-3.5 w-3.5" /> Resume AI
                      </button>
                    ) : null}
                    <button
                      onClick={() => closeMut.mutate(d.id)}
                      disabled={closeMut.isPending}
                      className="inline-flex items-center gap-1 rounded-lg border border-white/15 bg-white/[0.05] px-2.5 py-1.5 text-[11px] font-medium text-[#929BB2] hover:bg-white/[0.1]"
                    >
                      <XCircle className="h-3.5 w-3.5" /> Close
                    </button>
                  </div>
                </div>

                {d.opt_out && (
                  <div className="border-b border-[#F16D7A]/25 bg-[#F16D7A]/10 px-4 py-2 text-[11px] text-[#F7A4AC]">
                    Customer opted out (STOP). All automated and manual outbound messages are blocked.
                  </div>
                )}

                <div className="flex-1 space-y-3 overflow-y-auto p-4">
                  {d.messages.map((m) => {
                    const isCustomer = m.sender_type === "customer";
                    const isHuman = m.sender_type === "human";
                    return (
                      <div key={m.id} className={`flex flex-col ${isCustomer ? "items-start" : "items-end"}`}>
                        <div
                          className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                            isCustomer
                              ? "border border-white/10 bg-white/[0.07] text-[#F4F5FC]"
                              : isHuman
                              ? "border border-[#F4B860]/35 bg-[#F4B860]/20 text-[#FFF5E2]"
                              : "border border-[#8175FF]/35 bg-[#8175FF]/22 text-[#F4F5FC]"
                          }`}
                        >
                          <p>{m.message_text}</p>
                        </div>
                        <span className="mt-1 px-1 text-[10px] text-[#646E87]">
                          {isCustomer ? "Customer" : isHuman ? "Operator" : "AI Agent"}
                          {m.intent ? ` · ${m.intent}` : ""} · {formatDateTime(m.created_at)}
                        </span>
                      </div>
                    );
                  })}
                </div>

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (draft.trim() && !d.opt_out) {
                      replyMut.mutate({ id: d.id, text: draft.trim() });
                    }
                  }}
                  className="flex gap-2 border-t border-white/[0.07] p-3"
                >
                  <input
                    value={draft}
                    disabled={d.opt_out}
                    onChange={(e) => setDraft(e.target.value)}
                    placeholder={d.opt_out ? "Messaging disabled (OPTED_OUT)" : "Send manual operator reply (pauses AI)…"}
                    className="glass-input flex-1 text-xs disabled:opacity-50"
                  />
                  <button
                    type="submit"
                    disabled={d.opt_out || !draft.trim() || replyMut.isPending}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#8175FF] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#7064f0] disabled:opacity-40"
                  >
                    <Send className="h-3.5 w-3.5" /> Send
                  </button>
                </form>
              </>
            ) : (
              <div className="p-8"><SkeletonBlock className="h-64" /></div>
            )}
          </div>

          {/* RIGHT: Shipment, Outcome, TMS Ops, Timeline */}
          <div className="glass-panel max-h-[75vh] space-y-5 overflow-y-auto rounded-2xl p-4 text-xs lg:col-span-4">
            {d?.shipment && (
              <>
                <div>
                  <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#929BB2]">Shipment Context</h3>
                  <div className="mt-2 space-y-1 rounded-xl border border-white/[0.07] bg-white/[0.03] p-3">
                    <p><span className="text-[#646E87]">Brand:</span> {d.shipment.brand}</p>
                    <p><span className="text-[#646E87]">Phone:</span> {d.shipment.customer_phone_masked || "Protected"}</p>
                    <p><span className="text-[#646E87]">Reason:</span> {humanizeCode(d.shipment.ndr_reason)}</p>
                    <p><span className="text-[#646E87]">COD:</span> {formatINR(d.shipment.cod_amount)} ({d.shipment.payment_mode.toUpperCase()})</p>
                    <p><span className="text-[#646E87]">Address:</span> {d.shipment.address?.line1 || "—"}, {d.shipment.city} - {d.shipment.pincode}</p>
                  </div>
                </div>

                <div>
                  <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#929BB2]">Structured Outcomes</h3>
                  {d.outcomes.length === 0 ? (
                    <p className="mt-1.5 text-[#646E87]">No confirmed outcome yet.</p>
                  ) : (
                    <div className="mt-2 space-y-2">
                      {d.outcomes.map((o) => (
                        <div key={o.id} className="rounded-xl border border-white/[0.07] bg-white/[0.03] p-3">
                          <div className="flex flex-wrap items-center justify-between gap-1.5">
                            <StatusPill label={humanizeCode(o.outcome_type)} tone={statusToneFor(o.outcome_type)} />
                            <StatusPill label={`TMS: ${o.tms_sync_status}`} tone={statusToneFor(o.tms_sync_status)} />
                          </div>
                          <pre className="mt-2 overflow-x-auto rounded-lg bg-[#080B16]/80 p-2 font-mono text-[10px] text-[#929BB2]">
                            {JSON.stringify(o.structured_payload, null, 2)}
                          </pre>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#929BB2]">
                    <ShieldCheck className="h-3.5 w-3.5 text-[#26C995]" /> TMS Operations (Outbox)
                  </h3>
                  {d.tms_operations.length === 0 ? (
                    <p className="mt-1.5 text-[#646E87]">No write-backs queued.</p>
                  ) : (
                    <div className="mt-2 space-y-2">
                      {d.tms_operations.map((op) => (
                        <div key={op.id} className="rounded-xl border border-white/[0.07] bg-white/[0.03] p-2.5">
                          <div className="flex items-center justify-between">
                            <span className="font-medium text-[#F4F5FC]">{humanizeCode(op.operation_type)}</span>
                            <StatusPill label={op.status} tone={statusToneFor(op.status)} />
                          </div>
                          <p className="mt-1 truncate font-mono text-[10px] text-[#646E87]">Key: {op.idempotency_key}</p>
                          <p className="text-[10px] text-[#929BB2]">Attempts: {op.attempts}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#929BB2]">Verification Timeline</h3>
                  <div className="mt-2.5 space-y-3 border-l border-white/10 pl-3.5">
                    {d.timeline.map((ev) => (
                      <div key={ev.id} className="relative">
                        <CheckCircle2
                          className={`absolute -left-[21px] top-0.5 h-3.5 w-3.5 rounded-full bg-[#080B16] ${
                            ev.verification_tier === "tms_confirmed" ? "text-[#26C995]" : "text-[#8175FF]"
                          }`}
                        />
                        <p className="text-[#F4F5FC]">{ev.description}</p>
                        <div className="mt-1 flex items-center gap-2">
                          <StatusPill label={humanizeCode(ev.verification_tier)} tone={ev.verification_tier === "tms_confirmed" ? "success" : "neutral"} />
                          <span className="text-[10px] text-[#646E87]">{formatDateTime(ev.timestamp)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {toast && <ToastBanner message={toast.msg} tone={toast.tone} onClose={() => setToast(null)} />}
    </div>
  );
}

export default function InboxPage() {
  return (
    <Suspense fallback={<SkeletonBlock className="h-96" />}>
      <InboxContent />
    </Suspense>
  );
}
