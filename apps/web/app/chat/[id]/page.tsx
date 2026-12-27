"use client";

import { use, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCheck, Lock, Send, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { formatDateTime, humanizeCode } from "@/lib/utils";
import { SkeletonBlock } from "@/components/ui";

export default function CustomerChatPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  const chatQ = useQuery({
    queryKey: ["public-chat", id],
    queryFn: () => api.getPublicChat(id),
    refetchInterval: 4000,
  });

  const sendMut = useMutation({
    mutationFn: (msg: string) => api.sendPublicChatMessage(id, msg),
    onSuccess: () => {
      setText("");
      qc.invalidateQueries({ queryKey: ["public-chat", id] });
    },
  });

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatQ.data?.messages?.length]);

  const chat = chatQ.data;

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-3 py-6">
      <div className="flex h-[88vh] w-full max-w-md flex-col overflow-hidden rounded-3xl border border-line bg-surface shadow-float">
        <header className="flex items-center gap-3 border-b border-line bg-surface px-4 py-3.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#111315] text-xs font-bold text-white dark:bg-[#22C55E] dark:text-[#0B0F0C]">
            {(chat?.brand || "D").slice(0, 1).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5">
              <p className="truncate text-sm font-semibold text-ink">{chat?.brand || "Dellivery"}</p>
              <ShieldCheck className="h-3.5 w-3.5 text-[#22C55E]" />
            </div>
            <p className="truncate text-[11px] text-ink-muted">
              Order {chat?.awb || "…"} · {chat ? humanizeCode(chat.ndr_reason) : "Delivery Assistant"}
            </p>
          </div>
        </header>

        <div className="border-b border-line bg-subtle px-4 py-2 text-center text-[10px] text-ink-secondary">
          <Lock className="mr-1 inline h-3 w-3 text-[#22C55E]" />
          Never share card details, CVV, UPI PINs, or OTPs. Reply <span className="font-semibold text-ink">STOP</span> to opt out.
        </div>

        <div className="flex-1 space-y-2.5 overflow-y-auto bg-subtle/50 p-4">
          {chatQ.isLoading ? (
            <SkeletonBlock className="h-24 w-3/4 rounded-2xl" />
          ) : chatQ.isError ? (
            <div className="rounded-xl bg-[var(--pill-neg-bg)] p-4 text-xs text-[var(--pill-neg-fg)]">
              This chat link is invalid or expired.
            </div>
          ) : (
            (chat?.messages || []).map((m) => {
              const isCustomer = m.sender_type === "customer";
              return (
                <div key={m.id} className={`flex ${isCustomer ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-[13px] leading-relaxed ${
                      isCustomer
                        ? "rounded-tr-sm bg-[#22C55E] text-white"
                        : "rounded-tl-sm border border-line bg-surface text-ink"
                    }`}
                  >
                    <p>{m.message_text}</p>
                    <div className={`mt-1 flex items-center justify-end gap-1 text-[10px] tabular ${isCustomer ? "text-white/80" : "text-ink-muted"}`}>
                      <span>{formatDateTime(m.created_at)}</span>
                      {isCustomer && <CheckCheck className="h-3 w-3" />}
                    </div>
                  </div>
                </div>
              );
            })
          )}
          {sendMut.isPending && (
            <div className="flex justify-start">
              <div className="rounded-2xl rounded-tl-sm border border-line bg-surface px-4 py-2 text-xs text-ink-muted">
                Typing…
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim() && !chat?.opt_out) sendMut.mutate(text.trim());
          }}
          className="flex items-center gap-2 border-t border-line bg-surface p-3"
        >
          <input
            value={text}
            disabled={chat?.opt_out}
            onChange={(e) => setText(e.target.value)}
            placeholder={chat?.opt_out ? "You opted out of automated messages." : "Type in EN, HI, Hinglish, or Tamil…"}
            className="ui-input flex-1 rounded-full px-4 py-2 text-xs disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={chat?.opt_out || !text.trim() || sendMut.isPending}
            aria-label="Send message"
            className="flex h-9 w-9 items-center justify-center rounded-full bg-[#111315] text-white transition hover:bg-[#2A2D31] dark:bg-[#22C55E] dark:text-[#0B0F0C] disabled:opacity-40"
          >
            <Send className="h-4 w-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
