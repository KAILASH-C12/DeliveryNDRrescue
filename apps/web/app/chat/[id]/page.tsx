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
    <div className="flex min-h-screen items-center justify-center bg-[#060913] px-3 py-6">
      <div className="flex h-[88vh] w-full max-w-md flex-col overflow-hidden rounded-3xl border border-white/10 bg-[#0B1220] shadow-2xl">
        {/* WhatsApp-style header */}
        <header className="flex items-center gap-3 border-b border-white/[0.08] bg-[#111B2E] px-4 py-3.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-[#26C995] to-[#40B9D9] text-sm font-bold text-[#061019]">
            {(chat?.brand || "D").slice(0, 1).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5">
              <p className="truncate text-sm font-semibold text-[#F4F5FC]">{chat?.brand || "Dellivery"}</p>
              <ShieldCheck className="h-3.5 w-3.5 text-[#26C995]" />
            </div>
            <p className="truncate text-[11px] text-[#929BB2]">
              Order {chat?.awb || "…"} · {chat ? humanizeCode(chat.ndr_reason) : "Delivery Assistant"}
            </p>
          </div>
        </header>

        {/* Privacy pill */}
        <div className="border-b border-white/[0.05] bg-[#0D1526] px-4 py-2 text-center text-[10px] text-[#929BB2]">
          <Lock className="mr-1 inline h-3 w-3 text-[#40B9D9]" />
          Never share card details, CVV, UPI PINs, or OTPs. Reply <span className="font-semibold text-[#F4F5FC]">STOP</span> to opt out.
        </div>

        {/* Message stream */}
        <div className="flex-1 space-y-2.5 overflow-y-auto bg-[radial-gradient(circle_at_top,rgba(129,117,255,0.08),transparent_55%)] p-4">
          {chatQ.isLoading ? (
            <SkeletonBlock className="h-24 w-3/4 rounded-2xl" />
          ) : chatQ.isError ? (
            <div className="rounded-xl border border-[#F16D7A]/30 bg-[#F16D7A]/10 p-4 text-xs text-[#F7A4AC]">
              This chat link is invalid or expired.
            </div>
          ) : (
            (chat?.messages || []).map((m) => {
              const isCustomer = m.sender_type === "customer";
              return (
                <div key={m.id} className={`flex ${isCustomer ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-[13px] leading-relaxed shadow-sm ${
                      isCustomer
                        ? "rounded-tr-sm bg-[#1F5C4D] text-[#F4F5FC]"
                        : "rounded-tl-sm border border-white/[0.08] bg-[#162138] text-[#F4F5FC]"
                    }`}
                  >
                    <p>{m.message_text}</p>
                    <div className="mt-1 flex items-center justify-end gap-1 text-[10px] text-white/55">
                      <span>{formatDateTime(m.created_at)}</span>
                      {isCustomer && <CheckCheck className="h-3 w-3 text-[#67E5BA]" />}
                    </div>
                  </div>
                </div>
              );
            })
          )}
          {sendMut.isPending && (
            <div className="flex justify-start">
              <div className="rounded-2xl rounded-tl-sm border border-white/[0.08] bg-[#162138] px-4 py-2.5 text-xs text-[#929BB2]">
                Typing…
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        {/* Input */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim() && !chat?.opt_out) {
              sendMut.mutate(text.trim());
            }
          }}
          className="flex items-center gap-2 border-t border-white/[0.08] bg-[#111B2E] p-3"
        >
          <input
            value={text}
            disabled={chat?.opt_out}
            onChange={(e) => setText(e.target.value)}
            placeholder={
              chat?.opt_out
                ? "You have opted out of automated messages."
                : "Type in English, Hindi, Hinglish, or Tamil…"
            }
            className="flex-1 rounded-full border border-white/10 bg-[#0A1020] px-4 py-2.5 text-xs text-[#F4F5FC] placeholder-[#646E87] outline-none focus:border-[#26C995]/60 disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={chat?.opt_out || !text.trim() || sendMut.isPending}
            aria-label="Send message"
            className="flex h-10 w-10 items-center justify-center rounded-full bg-[#26C995] text-[#061019] transition hover:bg-[#34D8A2] disabled:opacity-40"
          >
            <Send className="h-4 w-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
