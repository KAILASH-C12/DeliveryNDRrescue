"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { api, BrandItem } from "@/lib/api";
import { SkeletonBlock, StatusPill, ToastBanner } from "@/components/ui";

export default function BrandsPage() {
  const qc = useQueryClient();
  const [toast, setToast] = useState<{ msg: string; tone: "success" | "danger" } | null>(null);
  const [edits, setEdits] = useState<Record<string, Partial<BrandItem>>>({});

  const brandsQ = useQuery({ queryKey: ["brands"], queryFn: () => api.getBrands() });

  const saveMut = useMutation({
    mutationFn: ({ id, patch }: { id: string; patch: Partial<BrandItem> }) => api.updateBrand(id, patch),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ["brands"] });
      setEdits((p) => {
        const next = { ...p };
        delete next[updated.id];
        return next;
      });
      setToast({ msg: `Saved configuration for ${updated.name}.`, tone: "success" });
    },
    onError: (e: Error) => setToast({ msg: e.message, tone: "danger" }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5FC]">Brand Configurations</h1>
        <p className="mt-1 text-sm text-[#929BB2]">
          Configure tone, reminder delay, supported languages, and RTO cost assumptions per D2C brand. Secrets are never stored here.
        </p>
      </div>

      {brandsQ.isLoading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {Array.from({ length: 4 }).map((_, i) => <SkeletonBlock key={i} className="h-44 rounded-2xl" />)}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {(brandsQ.data?.items || []).map((b) => {
            const draft = edits[b.id] || {};
            const hasEdit = Object.keys(draft).length > 0;
            return (
              <div key={b.id} className="glass-panel rounded-2xl p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-semibold text-[#F4F5FC]">{b.name}</h2>
                  <div className="flex gap-1.5">
                    {b.supported_languages.map((l) => (
                      <StatusPill key={l} label={l.toUpperCase()} tone="accent" />
                    ))}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 text-xs">
                  <label className="space-y-1">
                    <span className="text-[#929BB2]">Tone</span>
                    <select
                      value={draft.communication_tone ?? b.communication_tone}
                      onChange={(e) => setEdits((p) => ({ ...p, [b.id]: { ...p[b.id], communication_tone: e.target.value } }))}
                      className="glass-input w-full text-xs"
                    >
                      <option value="warm_professional">Warm & Professional</option>
                      <option value="concise_direct">Concise & Direct</option>
                      <option value="friendly_casual">Friendly & Casual</option>
                    </select>
                  </label>
                  <label className="space-y-1">
                    <span className="text-[#929BB2]">Reminder Delay (min)</span>
                    <input
                      type="number"
                      min={5}
                      max={1440}
                      value={draft.reminder_delay_minutes ?? b.reminder_delay_minutes}
                      onChange={(e) => setEdits((p) => ({ ...p, [b.id]: { ...p[b.id], reminder_delay_minutes: Number(e.target.value) } }))}
                      className="glass-input w-full text-xs"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="text-[#929BB2]">RTO Cost (₹)</span>
                    <input
                      type="number"
                      min={50}
                      max={1000}
                      value={draft.rto_cost_inr ?? b.rto_cost_inr}
                      onChange={(e) => setEdits((p) => ({ ...p, [b.id]: { ...p[b.id], rto_cost_inr: Number(e.target.value) } }))}
                      className="glass-input w-full text-xs"
                    />
                  </label>
                </div>

                <div className="flex items-center justify-between pt-1">
                  <span className="text-[11px] text-[#646E87]">Allowed: {b.allowed_actions.join(", ")}</span>
                  <button
                    disabled={!hasEdit || saveMut.isPending}
                    onClick={() => saveMut.mutate({ id: b.id, patch: draft })}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#8175FF] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#7064f0] disabled:opacity-35"
                  >
                    <Save className="h-3.5 w-3.5" /> Save Changes
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {toast && <ToastBanner message={toast.msg} tone={toast.tone} onClose={() => setToast(null)} />}
    </div>
  );
}
