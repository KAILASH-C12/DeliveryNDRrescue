"use client";

import { Suspense, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { CheckCircle2, ExternalLink, Hand, Play, Send, ShieldCheck, XCircle } from "lucide-react";
import { api, ConversationSummary } from "@/lib/api";
import { formatDateTime, formatINR, humanizeCode, languageLabel } from "@/lib/utils";
import { BrandAvatar, EmptyState, SkeletonBlock, StatusPill, statusToneFor, ToastBanner } from "@/components/ui";

function InboxContent() {
  const qc = useQueryClient();
  const searchParams = useSearchParams();
  const [selectedId, setSelectedId] = useState<string | null>(searchParams.get("id"));
  const [draft, setDraft] = useState("");
  const [composerMode, setComposerMode] = useState<"operator" | "customer">("customer");
  const [search, setSearch] = useState("");
  const [toast, setToast] = useState<{ msg: string; tone: "success" | "danger" } | null>(null);

  const listQ = useQuery({
    queryKey: ["conversations", search],
    queryFn: () => api.getConversations({ search: search || undefined }),
    refetchInterval: 8000,
  });

  useEffect(() => {
    if (!selectedId && listQ.data?.items?.length) setSelectedId(listQ.data.items[0].id);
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
    onSuccess: () => { invalidate(); setToast({ msg: "Human takeover active — AI paused.", tone: "success" }); },
    onError: (e: Error) => setToast({ msg: e.message, tone: "danger" }),
  });
  const resumeMut = useMutation({
    mutationFn: (id: string) => api.resume(id),
    onSuccess: () => { invalidate(); setToast({ msg: "AI automation resumed.", tone: "success" }); },
    onError: (e: Error) => setToast({ msg: e.message, tone: "danger" }),
  });
  const closeMut = useMutation({
    mutationFn: (id: string) => api.closeConversation(id),
    onSuccess: () => { invalidate(); setToast({ msg: "Conversation closed.", tone: "success" }); },
    onError: (e: Error) => setToast({ msg: e.message, tone: "danger" }),
  });
  const replyMut = useMutation({
    mutationFn: ({ id, text }: { id: string; text: string }) => api.sendManualReply(id, text),
    onSuccess: () => { setDraft(""); invalidate(); },
    onError: (e: Error) => setToast({ msg: e.message, tone: "danger" }),
  });
  const customerSimMut = useMutation({
    mutationFn: ({ id, text }: { id: string; text: string }) => api.sendPublicChatMessage(id, text),
    onSuccess: (res) => {
      setDraft("");
      invalidate();
      if (res.human_takeover && res.replies.length === 0) {
        setToast({ msg: "AI is paused (human takeover active). Click 'Resume AI' to get automated replies.", tone: "danger" });
      }
    },
    onError: (e: Error) => setToast({ msg: e.message, tone: "danger" }),
  });

  const convs: ConversationSummary[] = listQ.data?.items || [];
  const d = detailQ.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink">Conversation Inbox</h1>
          <p className="text-xs text-ink-secondary">Split-view workspace with human takeover, outbox ledger, and verified timeline.</p>
        </div>
        {d && (
          <Link href={`/chat/${d.id}`} target="_blank" className="ui-btn-secondary">
            Customer Chat View <ExternalLink className="h-3.5 w-3.5" />
          </Link>
        )}
      </div>

      {!listQ.isLoading && convs.length === 0 ? (
        <EmptyState
          title="No conversations yet"
          description="Open any shipment from the NDR Queue to start a multilingual recovery conversation."
          action={<Link href="/ndrs" className="ui-btn-primary">Go to NDR Queue</Link>}
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* LEFT */}
          <div className="ui-card flex max-h-[75vh] flex-col overflow-hidden lg:col-span-3">
            <div className="border-b border-line p-3">
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Filter AWB or customer…" className="ui-input w-full text-xs" />
            </div>
            <div className="flex-1 divide-y divide-line overflow-y-auto">
              {convs.map((c) => (
                <button
                  key={c.id}
                  onClick={() => setSelectedId(c.id)}
                  className={`w-full p-3.5 text-left transition ${selectedId === c.id ? "bg-subtle" : "hover:bg-subtle/60"}`}
                >
                  <div className="flex items-center gap-2.5">
                    <BrandAvatar name={c.brand} />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-xs font-semibold text-ink">{c.customer_name}</span>
                        {c.unread_count > 0 && (
                          <span className="rounded-full bg-[#22C55E] px-1.5 py-0.5 text-[10px] font-bold text-white tabular">{c.unread_count}</span>
                        )}
                      </div>
                      <p className="font-mono text-[10px] text-ink-muted">{c.awb}</p>
                    </div>
                  </div>
                  <p className="mt-1.5 truncate text-[11px] text-ink-secondary">{c.last_message_preview || "—"}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <StatusPill label={languageLabel(c.language)} tone="neutral" />
                    <StatusPill label={c.human_takeover ? "Takeover" : humanizeCode(c.status)} tone={c.human_takeover ? "warning" : statusToneFor(c.status)} />
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* CENTER */}
          <div className="ui-card flex max-h-[75vh] flex-col overflow-hidden lg:col-span-5">
            {d ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
                  <div>
                    <p className="text-sm font-semibold text-ink">{d.customer_name}</p>
                    <p className="text-[11px] text-ink-muted">
                      {d.awb} · <span className="font-mono text-ink-secondary">{d.current_state}</span>
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {!d.human_takeover ? (
                      <button onClick={() => takeoverMut.mutate(d.id)} disabled={takeoverMut.isPending} className="ui-btn-secondary py-1.5 text-[11px]">
                        <Hand className="h-3.5 w-3.5" /> Take Over
                      </button>
                    ) : !d.opt_out ? (
                      <button onClick={() => resumeMut.mutate(d.id)} disabled={resumeMut.isPending} className="ui-btn-secondary py-1.5 text-[11px]">
                        <Play className="h-3.5 w-3.5 text-[#22C55E]" /> Resume AI
                      </button>
                    ) : null}
                    <button onClick={() => closeMut.mutate(d.id)} disabled={closeMut.isPending} className="ui-btn-secondary py-1.5 text-[11px]">
                      <XCircle className="h-3.5 w-3.5" /> Close
                    </button>
                  </div>
                </div>

                {d.opt_out && (
                  <div className="border-b border-[#DF4D6C]/25 bg-[var(--pill-neg-bg)] px-4 py-2 text-[11px] font-medium text-[var(--pill-neg-fg)]">
                    Customer opted out (STOP). Outbound messaging is strictly blocked.
                  </div>
                )}

                <div className="flex-1 space-y-3 overflow-y-auto bg-subtle/60 p-4">
                  {d.messages.map((m) => {
                    const isCustomer = m.sender_type === "customer";
                    const isHuman = m.sender_type === "human";
                    return (
                      <div key={m.id} className={`flex flex-col ${isCustomer ? "items-start" : "items-end"}`}>
                        <div
                          className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                            isCustomer
                              ? "border border-line bg-surface text-ink"
                              : isHuman
                              ? "bg-[#FEF6E4] border border-[#F4B731]/40 text-[#92400E] dark:bg-[#2A2110] dark:border-[#F4B731]/35 dark:text-[#FDE68A]"
                              : "bg-[#111315] text-white dark:bg-[#13291B] dark:border dark:border-[#22C55E]/35 dark:text-[#ECFDF5]"
                          }`}
                        >
                          <p>{m.message_text}</p>
                        </div>
                        <span className="mt-1 px-1 text-[10px] text-ink-muted tabular">
                          {isCustomer ? "Customer" : isHuman ? "Operator" : "AI Agent"}
                          {m.intent ? ` · ${m.intent}` : ""} · {formatDateTime(m.created_at)}
                        </span>
                      </div>
                    );
                  })}
                </div>

                <div className="border-t border-line p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <div className="inline-flex rounded-lg bg-subtle p-0.5 border border-line">
                      <button
                        type="button"
                        onClick={() => setComposerMode("customer")}
                        className={`rounded-md px-2.5 py-1 font-medium transition ${
                          composerMode === "customer"
                            ? "bg-surface text-ink shadow-sm"
                            : "text-ink-muted hover:text-ink"
                        }`}
                      >
                        Send as Customer (Test AI)
                      </button>
                      <button
                        type="button"
                        onClick={() => setComposerMode("operator")}
                        className={`rounded-md px-2.5 py-1 font-medium transition ${
                          composerMode === "operator"
                            ? "bg-surface text-ink shadow-sm"
                            : "text-ink-muted hover:text-ink"
                        }`}
                      >
                        Send as Operator (Pause AI)
                      </button>
                    </div>
                  </div>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (!draft.trim() || d.opt_out) return;
                      if (composerMode === "customer") {
                        customerSimMut.mutate({ id: d.id, text: draft.trim() });
                      } else {
                        replyMut.mutate({ id: d.id, text: draft.trim() });
                      }
                    }}
                    className="flex gap-2"
                  >
                    <input
                      value={draft}
                      disabled={d.opt_out}
                      onChange={(e) => setDraft(e.target.value)}
                      placeholder={
                        d.opt_out
                          ? "Opted out (STOP)"
                          : composerMode === "customer"
                          ? "Reply as customer (e.g. Kal dopahar bhej do)…"
                          : "Send manual operator reply (pauses AI)…"
                      }
                      className="ui-input flex-1 text-xs disabled:opacity-50"
                    />
                    <button
                      type="submit"
                      disabled={d.opt_out || !draft.trim() || replyMut.isPending || customerSimMut.isPending}
                      className="ui-btn-primary"
                    >
                      <Send className="h-3.5 w-3.5" /> {customerSimMut.isPending ? "Thinking…" : "Send"}
                    </button>
                  </form>
                </div>
              </>
            ) : (
              <div className="p-6"><SkeletonBlock className="h-64" /></div>
            )}
          </div>

          {/* RIGHT */}
          <div className="ui-card max-h-[75vh] space-y-5 overflow-y-auto p-4 text-xs lg:col-span-4">
            {d?.shipment && (
              <>
                <div>
                  <h3 className="metric-kicker">Shipment Context</h3>
                  <div className="mt-2 space-y-1 rounded-xl border border-line bg-subtle p-3">
                    <p><span className="text-ink-muted">Brand:</span> <span className="font-medium text-ink">{d.shipment.brand}</span></p>
                    <p><span className="text-ink-muted">Phone:</span> {d.shipment.customer_phone_masked || "Protected"}</p>
                    <p><span className="text-ink-muted">Reason:</span> {humanizeCode(d.shipment.ndr_reason)}</p>
                    <p className="tabular"><span className="text-ink-muted">COD:</span> {formatINR(d.shipment.cod_amount)} ({d.shipment.payment_mode.toUpperCase()})</p>
                    <p><span className="text-ink-muted">Address:</span> {d.shipment.address?.line1 || "—"}, {d.shipment.city} - {d.shipment.pincode}</p>
                  </div>
                </div>

                <div>
                  <h3 className="metric-kicker">Structured Outcomes</h3>
                  {d.outcomes.length === 0 ? (
                    <p className="mt-1.5 text-ink-muted">No confirmed outcome yet.</p>
                  ) : (
                    <div className="mt-2 space-y-2">
                      {d.outcomes.map((o) => (
                        <div key={o.id} className="rounded-xl border border-line bg-subtle p-3">
                          <div className="flex flex-wrap items-center justify-between gap-1.5">
                            <StatusPill label={humanizeCode(o.outcome_type)} tone={statusToneFor(o.outcome_type)} />
                            <StatusPill label={`TMS: ${o.tms_sync_status}`} tone={statusToneFor(o.tms_sync_status)} />
                          </div>
                          <pre className="mt-2 overflow-x-auto rounded-lg border border-line bg-surface p-2 font-mono text-[10px] text-ink-secondary">
                            {JSON.stringify(o.structured_payload, null, 2)}
                          </pre>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="metric-kicker flex items-center gap-1.5">
                    <ShieldCheck className="h-3.5 w-3.5 text-[#22C55E]" /> TMS Outbox Operations
                  </h3>
                  {d.tms_operations.length === 0 ? (
                    <p className="mt-1.5 text-ink-muted">No write-backs queued.</p>
                  ) : (
                    <div className="mt-2 space-y-2">
                      {d.tms_operations.map((op) => (
                        <div key={op.id} className="rounded-xl border border-line bg-subtle p-2.5">
                          <div className="flex items-center justify-between">
                            <span className="font-medium text-ink">{humanizeCode(op.operation_type)}</span>
                            <StatusPill label={op.status} tone={statusToneFor(op.status)} />
                          </div>
                          <p className="mt-1 truncate font-mono text-[10px] text-ink-muted">{op.idempotency_key}</p>
                          <p className="tabular text-[10px] text-ink-secondary">Attempts: {op.attempts}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="metric-kicker">Verification Timeline</h3>
                  <div className="mt-2.5 space-y-3 border-l-2 border-line pl-3.5">
                    {d.timeline.map((ev) => (
                      <div key={ev.id} className="relative">
                        <CheckCircle2 className={`absolute -left-[22px] top-0.5 h-3.5 w-3.5 rounded-full bg-surface ${ev.verification_tier === "tms_confirmed" ? "text-[#22C55E]" : "text-ink-muted"}`} />
                        <p className="text-ink">{ev.description}</p>
                        <div className="mt-1 flex items-center gap-2">
                          <StatusPill label={humanizeCode(ev.verification_tier)} tone={ev.verification_tier === "tms_confirmed" ? "success" : "neutral"} />
                          <span className="tabular text-[10px] text-ink-muted">{formatDateTime(ev.timestamp)}</span>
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
